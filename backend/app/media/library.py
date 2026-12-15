"""
Catalogue et statuts : ajout d'un titre depuis TMDB/IGDB, statut de chaque personne, episodes coches,
acteurs croises avec les titres deja vus.

Series : "terminee" (archived) = entierement vue ET finie chez TMDB (plus aucun episode a venir) ; une serie
vue qui annonce un nouvel episode repasse "en cours". Une serie archivee sans etre vue est "abandonnee".
Doublons : un titre est reconnu par son nom normalise (titre francais, d'origine ou importe) et son annee,
jamais par son image : une fiche importee sans image (ou sans affiche TMDB) est fusionnee avec la bonne.
"""

import json
import logging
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
STATUSES = ("A_VOIR", "EN_COURS", "VU")
REFRESHABLE = ("tmdb", "igdb")
ENDED = ("Ended", "Canceled")
ENDED_LABELS = {"Terminée": "Ended", "Annulée": "Canceled"}
STATUS_RANK = {"A_VOIR": 0, "EN_COURS": 1, "VU": 2}
# Erreurs attendues quand TMDB/IGDB ne repond pas ou repond de travers.
SOURCE_ERRORS = (httpx.HTTPError, ValueError, KeyError, TypeError)


def naive(now: datetime) -> datetime:
    return now.replace(tzinfo=None)


def data_of(title: Title) -> dict:
    return json.loads(title.data or "{}")


def fetch(client: httpx.Client, settings: Settings, kind: str, source: str, external_id: str, today: date):
    if source == "igdb":
        return igdb.details(client, settings, external_id)
    return tmdb.details(client, settings, kind, external_id, today)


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
    if not force and title.fetched_at and naive(now) - title.fetched_at < timedelta(days=settings.media_refresh_days):
        return False
    try:
        base, data = fetch(client, settings, title.kind, title.source, title.external_id, now.date())
    except (*SOURCE_ERRORS, tmdb.NotConfiguredError) as e:
        LOG.warning("Fiche %s non mise a jour : %s", title.name, e)
        return False
    _apply(title, base, data, now)
    follow_new_episodes(session, title, now)
    session.commit()
    return True


def refresh_all(
    session: Session, client: httpx.Client, settings: Settings, now: datetime, kind: str | None = None
) -> dict:
    """
    Relit les fiches des titres suivis par quelqu'un (tache de 5h et bouton "Rafraichir") : les series a
    chaque fois (nouveaux episodes), films et jeux seulement quand leur fiche est ancienne.
    """
    query = select(Title).where(Title.source.in_(REFRESHABLE), Title.id.in_(select(PersonTitle.title_id)))
    if kind:
        query = query.where(Title.kind == kind)
    report = {"refreshed": 0, "failed": 0}
    for title in session.scalars(query.order_by(Title.id)).all():
        stale = not title.fetched_at or naive(now) - title.fetched_at >= timedelta(days=settings.media_refresh_days)
        if title.kind != "SERIE" and not stale:
            continue
        report["refreshed" if refresh(session, client, settings, title, now, force=True) else "failed"] += 1
    report["reclassified"] = reclassify_all(session, now)
    return report


def link(session: Session, person: int, title_id: int) -> PersonTitle | None:
    return session.scalars(
        select(PersonTitle).where(PersonTitle.person_id == person, PersonTitle.title_id == title_id)
    ).first()


def all_episodes(title: Title) -> list[tuple[int, int]]:
    return [(s["number"], e) for s in data_of(title).get("seasons", []) for e in range(1, s["episodes"] + 1)]


def seen_episodes(session: Session, person: int, title_id: int) -> set[tuple[int, int]]:
    rows = session.execute(
        select(EpisodeView.season, EpisodeView.episode).where(
            EpisodeView.person_id == person, EpisodeView.title_id == title_id
        )
    ).all()
    return {(r.season, r.episode) for r in rows}


def set_status(session: Session, person: int, title: Title, status: str | None, now: datetime) -> PersonTitle | None:
    """
    Change le statut d'une personne pour un titre (None = retirer de sa liste). Une serie marquee vue a
    tous ses episodes coches, pour que les cases restent coherentes avec le statut.
    """
    pt = link(session, person, title.id)
    if status is None:
        if pt:
            session.delete(pt)
        session.execute(delete(EpisodeView).where(EpisodeView.person_id == person, EpisodeView.title_id == title.id))
        session.commit()
        return None
    if pt is None:
        pt = PersonTitle(person_id=person, title_id=title.id, archived=False)
        session.add(pt)
    pt.status = status
    pt.updated_at = naive(now)
    if title.kind == "SERIE":
        if status == "VU":
            _mark(session, person, title, all_episodes(title), True, now)
        # Vue : terminee seulement si la serie est finie ; un autre statut la remet dans les listes actives.
        pt.archived = status == "VU" and series_finished(title)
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
    """Coche les `count` premiers episodes (import : "episodes restants"), sans toucher au statut."""
    _mark(session, person, title, all_episodes(title)[:count], True, now)


def mark_episodes(
    session: Session, person: int, title: Title, season: int, episode: int | None, seen: bool, now: datetime
) -> PersonTitle:
    """Coche/decoche un episode (ou toute la saison si episode est None) ; le statut suit les cases."""
    episodes = [(s, e) for s, e in all_episodes(title) if s == season and (episode is None or e == episode)]
    if not episodes:
        raise ValueError("Episode inconnu")
    _mark(session, person, title, episodes, seen, now)
    total = len(all_episodes(title))
    done = len(seen_episodes(session, person, title.id))
    pt = link(session, person, title.id) or PersonTitle(
        person_id=person, title_id=title.id, status="A_VOIR", archived=False
    )
    session.add(pt)
    if done == 0:
        pt.status = "A_VOIR"
    elif done >= total and not data_of(title).get("nextEpisode"):
        pt.status = "VU"
    else:
        # Episodes restants, ou tout vu mais un nouvel episode annonce : on suit la serie.
        pt.status = "EN_COURS"
    pt.archived = pt.status == "VU" and series_finished(title)
    pt.updated_at = naive(now)
    session.commit()
    return pt


def series_finished(title: Title) -> bool:
    """Serie finie chez TMDB (terminee ou annulee) et sans episode annonce : plus rien a venir."""
    data = data_of(title)
    raw = data.get("tmdbStatus") or ENDED_LABELS.get(data.get("statusLabel") or "")
    return title.kind == "SERIE" and raw in ENDED and not data.get("nextEpisode")


def _classify(session: Session, title: Title, pt: PersonTitle, now: datetime) -> bool:
    """
    Range une serie vue : nouvel episode annonce ou diffuse -> en cours ; sinon terminee (archivee) seulement
    si elle est finie. Une serie abandonnee (archivee sans etre vue) ou pas encore vue n'est pas touchee.
    Vrai si quelque chose a change.
    """
    if pt.status != "VU":
        return False
    data = data_of(title)
    total = data.get("episodeCount") or 0
    if data.get("nextEpisode") or (total and len(seen_episodes(session, pt.person_id, title.id)) < total):
        status, archived = "EN_COURS", False
    else:
        status, archived = "VU", series_finished(title)
    if (pt.status, pt.archived) == (status, archived):
        return False
    pt.status, pt.archived = status, archived
    pt.updated_at = naive(now)
    return True


def follow_new_episodes(session: Session, title: Title, now: datetime) -> int:
    """Applique _classify a toutes les personnes qui suivent la serie."""
    if title.kind != "SERIE":
        return 0
    links = session.scalars(select(PersonTitle).where(PersonTitle.title_id == title.id)).all()
    return sum(_classify(session, title, pt, now) for pt in links)


def reclassify_all(session: Session, now: datetime) -> int:
    """Corrige le statut de toutes les series mal rangees (ex. "archivee" alors que la suite est annoncee)."""
    changed = sum(
        follow_new_episodes(session, title, now)
        for title in session.scalars(select(Title).where(Title.kind == "SERIE")).all()
    )
    session.commit()
    if changed:
        LOG.info("%s statut(s) de serie corrige(s)", changed)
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
        .where(PersonTitle.person_id == person, PersonTitle.status == "VU", Title.id != title.id)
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
