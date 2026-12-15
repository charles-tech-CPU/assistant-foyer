"""
Catalogue et statuts : ajout d'un titre depuis TMDB/IGDB, statut de chaque personne, episodes coches,
acteurs croises avec les titres deja vus, suggestion d'archiver une serie terminee.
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

LOG = logging.getLogger(__name__)

KINDS = ("FILM", "SERIE", "JEU")
STATUSES = ("A_VOIR", "EN_COURS", "VU")
REFRESHABLE = ("tmdb", "igdb")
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


def ensure_title(
    session: Session, client: httpx.Client, settings: Settings, kind: str, source: str, external_id: str, now: datetime
) -> Title:
    """Le titre du catalogue ; s'il n'y est pas encore, sa fiche est lue chez TMDB/IGDB."""
    title = session.scalars(select(Title).where(Title.source == source, Title.external_id == external_id)).first()
    if title:
        return title
    base, data = fetch(client, settings, kind, source, external_id, now.date())
    title = Title(kind=kind, source=source, external_id=external_id, name=base["name"], created_at=naive(now))
    _apply(title, base, data, now)
    session.add(title)
    session.flush()
    return title


def refresh_if_stale(session: Session, client: httpx.Client, settings: Settings, title: Title, now: datetime) -> None:
    """Relit une fiche ancienne (prochain episode, plateformes) ; garde l'ancienne si la source ne repond pas."""
    # "manual" : titre importe sans fiche ; "rawg" : ancienne source des jeux, fiche gardee telle quelle.
    if title.source not in REFRESHABLE or not title.external_id:
        return
    if title.fetched_at and naive(now) - title.fetched_at < timedelta(days=settings.media_refresh_days):
        return
    try:
        base, data = fetch(client, settings, title.kind, title.source, title.external_id, now.date())
    except (*SOURCE_ERRORS, tmdb.NotConfiguredError) as e:
        LOG.warning("Fiche %s non mise a jour : %s", title.name, e)
        return
    _apply(title, base, data, now)
    session.commit()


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
    if status == "VU" and title.kind == "SERIE":
        _mark(session, person, title, all_episodes(title), True, now)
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
    elif done >= total:
        pt.status = "VU"
    else:
        pt.status = "EN_COURS"
    pt.updated_at = naive(now)
    session.commit()
    return pt


def suggest_archive(title: Title, pt: PersonTitle | None) -> bool:
    """Serie entierement vue, pas encore archivee, sans nouvel episode annonce."""
    if title.kind != "SERIE" or pt is None or pt.status != "VU" or pt.archived:
        return False
    return not data_of(title).get("nextEpisode")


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
