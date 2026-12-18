"""
Catalogue et statuts : ajout d'un titre depuis TMDB/IGDB, statut de chaque personne, episodes coches,
acteurs croises avec les titres deja vus.

Series : l'etat (a voir, en cours, vue, terminee) est toujours calcule d'apres les episodes vus et diffuses et
l'episode annonce (series_state) ; seul "abandonnee" se decide a la main (drapeau a part, set_abandoned).
Doublons : un titre est reconnu par son nom normalise (titre francais, d'origine ou importe) et son annee,
jamais par son image : une fiche importee sans image (ou sans affiche TMDB) est fusionnee avec la bonne.
"""

import json
import logging
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta

import httpx
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.media import igdb, tmdb
from app.models import EpisodeView, PersonTitle, Title
from app.textmatch import normalize

LOG = logging.getLogger(__name__)

KINDS = ("FILM", "SERIE", "JEU")
REFRESHABLE = ("tmdb", "igdb")
TMDB_WORKERS = 8  # fiches lues en meme temps (environ 20 requetes par seconde, TMDB en accepte une quarantaine)
STATUS_RANK = {"A_VOIR": 0, "EN_COURS": 1, "VU": 2, "TERMINE": 3}
# Statuts "vu" : une serie terminee a ete vue elle aussi.
SEEN = ("VU", "TERMINE")
# Erreurs attendues quand TMDB/IGDB ne repond pas ou repond de travers.
SOURCE_ERRORS = (httpx.HTTPError, ValueError, KeyError, TypeError)


def naive(now: datetime) -> datetime:
    return now.replace(tzinfo=None)


def data_of(title: Title) -> dict:
    return json.loads(title.data or "{}")


def fetch(
    client: httpx.Client,
    settings: Settings,
    kind: str,
    source: str,
    external_id: str,
    today: date,
    known_episodes: dict | None = None,
):
    """(champs, donnees) d'une fiche ; known_episodes : dates et noms deja connus, pour ne pas les relire."""
    if source == "igdb":
        return igdb.details(client, settings, external_id)
    base, data = tmdb.details(client, settings, kind, external_id, today)
    if kind == "SERIE":
        data["episodes"] = tmdb.episodes(client, settings, external_id, data["seasons"], known_episodes or {})
    return base, data


def _apply(title: Title, base: dict, data: dict, now: datetime) -> None:
    title.name = base["name"] or title.name
    title.year = base["year"]
    title.poster_url = base["posterUrl"]
    # Les infos importees (notes, personnages...) survivent aux mises a jour.
    previous = data_of(title) if title.data else {}
    if "import" in previous:
        data["import"] = previous["import"]
    title.data = json.dumps(data, ensure_ascii=False)
    title.fetched_at = naive(now)


def names_of(title: Title) -> set[str]:
    """Noms normalises d'un titre : nom affiche, nom d'origine, nom du fichier importe."""
    data = data_of(title)
    imported = data.get("import") or {}
    raw = [title.name, data.get("originalName")]
    raw += [v for k, v in imported.items() if normalize(str(k)) in ("titre", "title", "nom", "name")]
    return {normalize(str(n)) for n in raw if n and normalize(str(n))}


def _close_years(a: int | None, b: int | None) -> bool:
    return a is None or b is None or abs(a - b) <= 1


def _weak(title: Title) -> bool:
    """Fiche "faible" : importee sans fiche TMDB, ou sans image."""
    return title.source == "manual" or not title.poster_url


def find_twin(session: Session, kind: str, names: set[str], year: int | None, exclude_id: int | None = None):
    """Un titre du catalogue de meme type, meme nom (normalise) et annee proche : le meme titre en double."""
    if not names:
        return None
    for other in session.scalars(select(Title).where(Title.kind == kind).order_by(Title.id)).all():
        if other.id != exclude_id and names_of(other) & names and _close_years(other.year, year):
            return other
    return None


def ensure_title(
    session: Session, client: httpx.Client, settings: Settings, kind: str, source: str, external_id: str, now: datetime
) -> Title:
    """
    Le titre du catalogue ; s'il n'y est pas encore, sa fiche est lue chez TMDB/IGDB. Si le meme titre y est
    deja sous une autre fiche (importee sans fiche, ou sans image), on garde un seul titre : la fiche avec image.
    """
    title = session.scalars(select(Title).where(Title.source == source, Title.external_id == external_id)).first()
    if title:
        return title
    base, data = fetch(client, settings, kind, source, external_id, now.date())
    names = {normalize(n) for n in (base["name"], data.get("originalName")) if n} - {""}
    twin = find_twin(session, kind, names, base["year"])
    if twin is not None and (twin.source == "manual" or (not twin.poster_url and base["posterUrl"])):
        # La fiche faible devient la bonne fiche : meme id, les listes de chacun sont gardees.
        twin.source, twin.external_id = source, external_id
        _apply(twin, base, data, now)
        session.flush()
        return twin
    if twin is not None and twin.poster_url and not base["posterUrl"]:
        return twin
    title = Title(kind=kind, source=source, external_id=external_id, name=base["name"], created_at=naive(now))
    _apply(title, base, data, now)
    session.add(title)
    session.flush()
    return title


def refresh(
    session: Session, client: httpx.Client, settings: Settings, title: Title, now: datetime, force: bool = False
) -> bool:
    """
    Relit une fiche ancienne (prochain episode, plateformes), ou toujours si force ; garde l'ancienne si la
    source ne repond pas. Les statuts de la serie suivent la nouvelle fiche. Vrai si la fiche a ete relue.
    """
    # "manual" : titre importe sans fiche ; "rawg" : ancienne source des jeux, fiche gardee telle quelle.
    if title.source not in REFRESHABLE or not title.external_id:
        return False
    recent = title.fetched_at and naive(now) - title.fetched_at < timedelta(days=settings.media_refresh_days)
    # L'episode annonce est sorti depuis la derniere lecture : la fiche est perimee.
    if not force and recent and not _announced_aired(title, now.date()):
        return False
    return _store(session, title, _read(client, settings, _reading(title), now.date()), now)


def _reading(title: Title) -> dict:
    """Ce qu'il faut pour relire une fiche sans toucher a la base (utilisable dans un autre thread)."""
    return {
        "name": title.name,
        "kind": title.kind,
        "source": title.source,
        "external_id": title.external_id,
        "known_episodes": data_of(title).get("episodes"),
    }


def _read(client: httpx.Client, settings: Settings, reading: dict, today: date) -> tuple[dict, dict] | None:
    """La fiche relue chez TMDB/IGDB ; None si la source ne repond pas."""
    known = reading["known_episodes"]
    try:
        return fetch(client, settings, reading["kind"], reading["source"], reading["external_id"], today, known)
    except (*SOURCE_ERRORS, tmdb.NotConfiguredError) as e:
        LOG.warning("Fiche %s non mise a jour : %s", reading["name"], e)
        return None


def _store(session: Session, title: Title, read: tuple[dict, dict] | None, now: datetime) -> bool:
    if read is None:
        return False
    _apply(title, *read, now)
    reclassify_title(session, title, now)
    session.commit()
    return True


def _announced_aired(title: Title, today: date) -> bool:
    nxt = _next_episode(title)
    return nxt is not None and nxt["date"] < today.isoformat()


def refresh_all(
    session: Session, client: httpx.Client, settings: Settings, now: datetime, kind: str | None = None
) -> dict:
    """
    Relit les fiches des titres suivis par quelqu'un (tache de 5h et bouton "Rafraichir") : les series a
    chaque fois (nouveaux episodes), films et jeux seulement quand leur fiche est ancienne. Les series en cours
    passent d'abord, et TMDB est lu par plusieurs threads : une par une, 300 series prenaient pres de 2 minutes.
    Seul ce thread-ci touche a la base, et chaque fiche est enregistree des qu'elle est lue.
    """
    query = select(Title).where(Title.source.in_(REFRESHABLE), Title.id.in_(select(PersonTitle.title_id)))
    if kind:
        query = query.where(Title.kind == kind)
    old = naive(now) - timedelta(days=settings.media_refresh_days)
    titles = [
        t
        for t in session.scalars(query.order_by(Title.id)).all()
        if t.external_id and (t.kind == "SERIE" or not t.fetched_at or t.fetched_at <= old)
    ]
    watching = set(session.scalars(select(PersonTitle.title_id).where(PersonTitle.status == "EN_COURS")).all())
    titles.sort(key=lambda t: t.id not in watching)

    report = {"refreshed": 0, "failed": 0}
    # IGDB limite a 4 requetes par seconde : ses fiches restent lues une par une.
    for source, workers in (("tmdb", TMDB_WORKERS), ("igdb", 1)):
        batch = [t for t in titles if t.source == source]
        readings = [_reading(t) for t in batch]
        with ThreadPoolExecutor(max_workers=workers) as pool:
            reads = pool.map(lambda reading: _read(client, settings, reading, now.date()), readings)
            for title, read in zip(batch, reads, strict=True):
                report["refreshed" if _store(session, title, read, now) else "failed"] += 1
    report["reclassified"] = reclassify_all(session, now)
    return report


def link(session: Session, person: int, title_id: int) -> PersonTitle | None:
    return session.scalars(
        select(PersonTitle).where(PersonTitle.person_id == person, PersonTitle.title_id == title_id)
    ).first()


def _next_episode(title: Title) -> dict | None:
    nxt = data_of(title).get("nextEpisode")
    return nxt if nxt and nxt.get("date") and nxt.get("season") and nxt.get("episode") else None


def upcoming(title: Title, today: date) -> bool:
    """Un episode futur est annonce : date de sortie connue et pas encore passee."""
    nxt = _next_episode(title)
    return nxt is not None and nxt["date"] >= today.isoformat()


def _dated(data: dict, nxt: dict) -> bool:
    """L'episode annonce est deja dans la liste datee de sa saison : sa date suffit a le compter."""
    return any(e.get("date") == nxt["date"] for e in (data.get("episodes") or {}).get(str(nxt["season"]), []))


def aired_seasons(title: Title, today: date) -> list[dict]:
    """
    Saisons et episodes deja diffuses. La fiche est relue chaque matin, mais l'episode qu'elle annoncait
    peut etre sorti depuis : il compte alors deja comme diffuse. Les numeros sont ceux dans la saison : TMDB
    continue parfois la numerotation d'une saison a l'autre (saison 2 a partir de l'episode 62). Il ne dit alors
    pas combien d'episodes de la derniere saison sont sortis : leurs dates le disent.
    """
    data = data_of(title)
    seasons = [dict(s) for s in data.get("seasons", [])]
    for s in seasons:
        dates = [e.get("date") for e in (data.get("episodes") or {}).get(str(s["number"]), [])]
        future = next((i for i, d in enumerate(dates) if d and d > today.isoformat()), None)
        if future is not None:
            s["episodes"] = min(s["episodes"], future)
    seasons = [s for s in seasons if s["episodes"]]
    nxt = _next_episode(title)
    if nxt is not None and nxt["date"] < today.isoformat():
        season = next((s for s in seasons if s["number"] == nxt["season"]), None)
        if season is None:
            seasons.append({"number": nxt["season"], "name": f"Saison {nxt['season']}", "episodes": 1})
            seasons.sort(key=lambda s: s["number"])
        elif not _dated(data, nxt):
            season["episodes"] = max(season["episodes"], min(nxt["episode"], season["episodes"] + 1))
    return seasons


def all_episodes(title: Title, today: date) -> list[tuple[int, int]]:
    """Episodes deja diffuses, dans l'ordre."""
    return [(s["number"], e) for s in aired_seasons(title, today) for e in range(1, s["episodes"] + 1)]


def to_watch(title: Title, seen: set[tuple[int, int]], today: date) -> list[dict]:
    """
    Episodes deja diffuses pas encore vus, dans l'ordre : [{season, episode, date, name}]. Date None et nom vide
    s'ils sont inconnus (fiche pas encore relue, serie importee sans fiche).
    """
    by_season = data_of(title).get("episodes") or {}
    nxt = _next_episode(title)
    aired = {s["number"]: s["episodes"] for s in aired_seasons(title, today)}
    result = []
    for season, episode in all_episodes(title, today):
        if (season, episode) in seen:
            continue
        known = by_season.get(str(season), [])
        info = known[episode - 1] if episode <= len(known) else {}
        newest = (
            nxt is not None and nxt["date"] < today.isoformat() and (season, episode) == (nxt["season"], aired[season])
        )
        if newest and not info.get("date"):
            info = nxt  # annonce par la fiche, sorti depuis
        result.append({"season": season, "episode": episode, "date": info.get("date"), "name": info.get("name") or ""})
    return result


def all_to_watch(session: Session, person: int, status: str, today: date) -> list[dict]:
    """Les episodes a voir des series d'une personne dans cet etat (hors abandonnees), par date ; sans date a la fin."""
    seen = seen_by_title(session, person)
    titles = session.scalars(
        select(Title)
        .join(PersonTitle, PersonTitle.title_id == Title.id)
        .where(
            PersonTitle.person_id == person,
            PersonTitle.status == status,
            PersonTitle.abandoned.is_(False),
            Title.kind == "SERIE",
        )
    ).all()
    rows = [{"series": t.name, **e} for t in titles for e in to_watch(t, seen.get(t.id, set()), today)]
    rows.sort(key=lambda r: (r["date"] is None, r["date"] or "", r["series"], r["season"], r["episode"]))
    return rows


def seen_episodes(session: Session, person: int, title_id: int) -> set[tuple[int, int]]:
    rows = session.execute(
        select(EpisodeView.season, EpisodeView.episode).where(
            EpisodeView.person_id == person, EpisodeView.title_id == title_id
        )
    ).all()
    return {(r.season, r.episode) for r in rows}


def seen_by_title(session: Session, person: int) -> dict[int, set[tuple[int, int]]]:
    """Episodes vus par une personne, pour toutes ses series d'un coup."""
    seen: dict[int, set[tuple[int, int]]] = {}
    rows = session.execute(
        select(EpisodeView.title_id, EpisodeView.season, EpisodeView.episode).where(EpisodeView.person_id == person)
    ).all()
    for r in rows:
        seen.setdefault(r.title_id, set()).add((r.season, r.episode))
    return seen


def remaining(session: Session, person: int, kind: str, today: date) -> dict:
    """
    Ce qui reste a voir pour une personne, en tout et par annee de sortie. Series : episodes deja diffuses pas
    encore vus (les series abandonnees ne comptent pas), chacun dans l'annee de sa propre diffusion et non celle
    du debut de la serie ; date inconnue : annee None. Films : ceux "a voir" (hors archives), un film = un.
    "titles" : titres concernes (une serie peut compter dans plusieurs annees, mais une fois dans le total).
    """
    query = (
        select(Title, PersonTitle)
        .join(PersonTitle, PersonTitle.title_id == Title.id)
        .where(PersonTitle.person_id == person, Title.kind == kind)
    )
    if kind == "SERIE":
        query = query.where(PersonTitle.abandoned.is_(False))
    else:
        query = query.where(PersonTitle.status == "A_VOIR", PersonTitle.archived.is_(False))
    seen = seen_by_title(session, person) if kind == "SERIE" else {}
    by_year: dict[int | None, dict] = {}
    titles = 0
    for title, _pt in session.execute(query).all():
        if kind == "SERIE":
            episodes = to_watch(title, seen.get(title.id, set()), today)
            counts = Counter(int(e["date"][:4]) if e["date"] else None for e in episodes)
        else:
            counts = Counter([title.year])
        titles += bool(counts)
        for value, count in counts.items():
            year = by_year.setdefault(value, {"year": value, "count": 0, "titles": 0})
            year["count"] += count
            year["titles"] += 1
    # Annees les plus recentes d'abord, annee inconnue a la fin.
    years = sorted(by_year.values(), key=lambda y: (y["year"] is None, -(y["year"] or 0)))
    return {
        "total": sum(y["count"] for y in years),
        "titles": titles,
        "byYear": years,
    }


def series_state(session: Session, title: Title, pt: PersonTitle, today: date) -> str:
    """
    Etat d'une serie pour une personne, toujours calcule (jamais choisi a la main) :
    A_VOIR : aucun episode vu ; EN_COURS : un episode deja diffuse n'est pas vu ; VU : tous les episodes
    diffuses sont vus et un episode futur est annonce ; TERMINE : tout est vu et rien n'est annonce.
    Une fiche sans liste d'episodes (importee sans TMDB) garde son avancement, seul "vu" / "termine" suit.
    """
    episodes = all_episodes(title, today)
    if not episodes:
        if pt.status not in SEEN:
            return pt.status
        return "VU" if upcoming(title, today) else "TERMINE"
    seen = seen_episodes(session, pt.person_id, title.id)
    if not seen:
        return "A_VOIR"
    if any(e not in seen for e in episodes):
        return "EN_COURS"
    return "VU" if upcoming(title, today) else "TERMINE"


def classify(session: Session, title: Title, pt: PersonTitle, now: datetime) -> bool:
    """
    Recalcule l'etat d'une serie pour une personne (apres un episode coche, une fiche relue...). Une serie
    abandonnee reste dans "Abandonnees" : son etat calcule ne sert qu'au moment de la reprendre.
    Vrai si l'etat a change.
    """
    state = series_state(session, title, pt, now.date())
    pt.archived = False  # "archived" ne sert qu'aux films et jeux
    if pt.status == state:
        return False
    pt.status = state
    pt.updated_at = naive(now)
    return True


def _ensure_link(session: Session, person: int, title: Title, now: datetime) -> PersonTitle:
    pt = link(session, person, title.id)
    if pt is None:
        pt = PersonTitle(person_id=person, title_id=title.id, status="A_VOIR", archived=False, abandoned=False)
        pt.updated_at = naive(now)
        session.add(pt)
    return pt


def set_status(session: Session, person: int, title: Title, status: str | None, now: datetime) -> PersonTitle | None:
    """
    Change le statut d'une personne pour un titre (None = retirer de sa liste).
    Serie : l'etat ne se choisit pas ; "VU" coche tous les episodes deja diffuses, tout autre statut ajoute
    seulement la serie a la liste. L'etat est ensuite calcule (series_state).
    """
    pt = link(session, person, title.id)
    if status is None:
        if pt:
            session.delete(pt)
        session.execute(delete(EpisodeView).where(EpisodeView.person_id == person, EpisodeView.title_id == title.id))
        session.commit()
        return None
    pt = _ensure_link(session, person, title, now)
    if title.kind == "SERIE":
        episodes = all_episodes(title, now.date())
        if status == "VU":
            _mark(session, person, title, episodes, True, now)
        if not episodes and title.source == "manual":
            # Fiche importee sans TMDB : aucun episode a cocher, l'avancement donne est le seul connu.
            pt.status = status
        classify(session, title, pt, now)
    else:
        pt.status = status
        pt.updated_at = naive(now)
    session.commit()
    return pt


def wish(session: Session, person: int, title: Title, now: datetime) -> tuple[PersonTitle, bool]:
    """
    Ajoute un titre a la liste "a voir" de la personne, sans jamais toucher un titre deja dans sa liste
    (un film deja vu ne redevient pas "a voir"). (lien, vrai si ajoute).
    """
    pt = link(session, person, title.id)
    if pt is not None:
        return pt, False
    return set_status(session, person, title, "A_VOIR", now), True


def set_abandoned(session: Session, person: int, title: Title, abandoned: bool, now: datetime) -> PersonTitle:
    """Abandonner une serie (la fige dans "Abandonnees") ou la reprendre (elle retrouve son etat calcule)."""
    if title.kind != "SERIE":
        raise ValueError("Seule une série peut être abandonnée.")
    pt = link(session, person, title.id)
    if pt is None:
        raise LookupError("Titre hors de la liste")
    pt.abandoned = abandoned
    pt.updated_at = naive(now)
    classify(session, title, pt, now)
    session.commit()
    return pt


def _mark(session: Session, person: int, title: Title, episodes, seen: bool, now: datetime) -> None:
    already = seen_episodes(session, person, title.id)
    for season, episode in episodes:
        if seen and (season, episode) not in already:
            session.add(
                EpisodeView(person_id=person, title_id=title.id, season=season, episode=episode, seen_at=naive(now))
            )
        elif not seen and (season, episode) in already:
            session.execute(
                delete(EpisodeView).where(
                    EpisodeView.person_id == person,
                    EpisodeView.title_id == title.id,
                    EpisodeView.season == season,
                    EpisodeView.episode == episode,
                )
            )
    session.flush()


def mark_first(session: Session, person: int, title: Title, count: int, now: datetime) -> None:
    """Coche les `count` premiers episodes (import : "episodes restants") ; l'etat suit."""
    _mark(session, person, title, all_episodes(title, now.date())[:count], True, now)
    classify(session, title, _ensure_link(session, person, title, now), now)


def mark_episodes(
    session: Session, person: int, title: Title, season: int, episode: int | None, seen: bool, now: datetime
) -> PersonTitle:
    """Coche/decoche un episode (ou toute la saison si episode est None) ; l'etat de la serie suit les cases."""
    episodes = [(s, e) for s, e in all_episodes(title, now.date()) if s == season and (episode is None or e == episode)]
    if not episodes:
        raise ValueError("Episode inconnu")
    _mark(session, person, title, episodes, seen, now)
    pt = _ensure_link(session, person, title, now)
    classify(session, title, pt, now)
    pt.updated_at = naive(now)
    session.commit()
    return pt


def reclassify_title(session: Session, title: Title, now: datetime, person: int | None = None) -> int:
    """Recalcule l'etat de la serie pour chaque personne qui la suit (ou une seule). Nombre de changements."""
    if title.kind != "SERIE":
        return 0
    query = select(PersonTitle).where(PersonTitle.title_id == title.id)
    if person is not None:
        query = query.where(PersonTitle.person_id == person)
    return sum(classify(session, title, pt, now) for pt in session.scalars(query).all())


def reclassify_all(session: Session, now: datetime, person: int | None = None) -> int:
    """Recalcule l'etat de toutes les series (au demarrage, apres le rafraichissement, avant un affichage)."""
    query = select(Title).where(Title.kind == "SERIE")
    if person is not None:
        query = query.where(Title.id.in_(select(PersonTitle.title_id).where(PersonTitle.person_id == person)))
    changed = sum(reclassify_title(session, title, now, person) for title in session.scalars(query).all())
    session.commit()
    if changed:
        LOG.info("%s etat(s) de serie recalcule(s)", changed)
    return changed


def _merge(session: Session, weak: Title, strong: Title) -> None:
    """Fusionne un doublon dans la bonne fiche : listes, episodes, notes et infos importees."""
    for pt in session.scalars(select(PersonTitle).where(PersonTitle.title_id == weak.id)).all():
        kept = link(session, pt.person_id, strong.id)
        if kept is None:
            pt.title_id = strong.id
        else:
            if STATUS_RANK.get(pt.status, 0) > STATUS_RANK.get(kept.status, 0):
                kept.status, kept.archived = pt.status, pt.archived
            kept.abandoned = kept.abandoned or pt.abandoned
            kept.rating = kept.rating or pt.rating
            kept.note = kept.note or pt.note
            session.delete(pt)
    session.flush()
    views = session.scalars(select(EpisodeView).where(EpisodeView.title_id == weak.id)).all()
    for view in views:
        if (view.season, view.episode) in seen_episodes(session, view.person_id, strong.id):
            session.delete(view)
        else:
            view.title_id = strong.id
        session.flush()
    weak_data, strong_data = data_of(weak), data_of(strong)
    if weak_data.get("import") and not strong_data.get("import"):
        strong_data["import"] = weak_data["import"]
        strong.data = json.dumps(strong_data, ensure_ascii=False)
    session.delete(weak)
    session.flush()


def merge_duplicates(session: Session) -> int:
    """
    Repere les titres en double deja en base (meme type, meme nom normalise, annee proche, l'un sans fiche ou
    sans image) et les fusionne dans la fiche avec image. Renvoie le nombre de doublons supprimes.
    """
    merged = 0
    for kind in KINDS:
        titles = list(session.scalars(select(Title).where(Title.kind == kind).order_by(Title.id)).all())
        names = {t.id: names_of(t) for t in titles}
        gone: set[int] = set()
        for weak in titles:
            if weak.id in gone or not _weak(weak):
                continue
            strong = next(
                (
                    t
                    for t in titles
                    if t.id != weak.id
                    and t.id not in gone
                    and (not _weak(t) or (weak.source == "manual" and t.source != "manual"))
                    and names[t.id] & names[weak.id]
                    and _close_years(t.year, weak.year)
                ),
                None,
            )
            if strong is not None:
                LOG.info("Doublon fusionne : %s (%s) -> %s", weak.name, weak.id, strong.id)
                _merge(session, weak, strong)
                gone.add(weak.id)
                merged += 1
    session.commit()
    return merged


def shared_cast(session: Session, person: int, title: Title) -> dict[int, list[str]]:
    """Pour chaque acteur de la fiche, les autres titres deja vus par la personne ou il joue."""
    cast_ids = {c["id"] for c in data_of(title).get("cast", [])}
    if not cast_ids:
        return {}
    seen = session.scalars(
        select(Title)
        .join(PersonTitle, PersonTitle.title_id == Title.id)
        .where(PersonTitle.person_id == person, PersonTitle.status.in_(SEEN), Title.id != title.id)
        .order_by(Title.year)
    ).all()
    shared: dict[int, list[str]] = {}
    for other in seen:
        for c in data_of(other).get("cast", []):
            if c["id"] in cast_ids:
                shared.setdefault(c["id"], []).append(other.name)
    return shared


def statuses_by_ref(session: Session, person: int, refs: list[tuple[str, str]]) -> dict[tuple[str, str], dict]:
    """Pour des resultats TMDB/IGDB : ceux deja au catalogue (id) et le statut de la personne."""
    if not refs:
        return {}
    ids = [ext for _, ext in refs]
    rows = session.execute(
        select(Title.id, Title.source, Title.external_id, PersonTitle.status)
        .outerjoin(PersonTitle, (PersonTitle.title_id == Title.id) & (PersonTitle.person_id == person))
        .where(Title.external_id.in_(ids))
    ).all()
    return {(r.source, r.external_id): {"titleId": r.id, "status": r.status} for r in rows}
