"""
Defilement des films (premier remplissage de l'onglet Films) : un film a la fois, "vu" ou "pas vu".
Apres un "vu", le film suivant est un film proche (suite ou meme licence, puis recommandations TMDB de ce
film), qu'on a de bonnes chances d'avoir vu aussi ; sinon on reprend les films les plus populaires.
"""

import json
from datetime import date, datetime

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.media import library, tmdb
from app.models import FilmSwipe, PersonTitle, Title

# Les "vu" recents dont on explore encore les films proches.
RECENT_SEEN = 10
MAX_POPULAR_PAGES = 25

# Films populaires du jour, par page (les memes pour toutes les personnes) : evite de les redemander.
_popular: dict[tuple[date, int], list[dict]] = {}


def _excluded(session: Session, person: int) -> set[str]:
    swiped = set(session.scalars(select(FilmSwipe.tmdb_id).where(FilmSwipe.person_id == person)).all())
    known = session.scalars(
        select(Title.external_id)
        .join(PersonTitle, PersonTitle.title_id == Title.id)
        .where(PersonTitle.person_id == person, Title.kind == "FILM", Title.source == "tmdb")
    ).all()
    return swiped | set(known)


def _popular_page(client: httpx.Client, settings: Settings, today: date, page: int) -> list[dict]:
    key = (today, page)
    if key not in _popular:
        if len(_popular) > 200:
            _popular.clear()
        _popular[key] = [tmdb.summary(r, "FILM") for r in tmdb.popular_films(client, settings, page)]
    return _popular[key]


def next_film(session: Session, client: httpx.Client, settings: Settings, person: int, today: date) -> dict | None:
    if not settings.tmdb_api_key.strip():
        raise tmdb.NotConfiguredError("TMDB")
    excluded = _excluded(session, person)
    recent = session.scalars(
        select(FilmSwipe)
        .where(FilmSwipe.person_id == person, FilmSwipe.seen.is_(True))
        .order_by(FilmSwipe.id.desc())
        .limit(RECENT_SEEN)
    ).all()
    for swipe in recent:
        for film in json.loads(swipe.related):
            if film["externalId"] not in excluded:
                return {**film, "reason": film.get("reason")}
    for page in range(1, MAX_POPULAR_PAGES + 1):
        films = _popular_page(client, settings, today, page)
        if not films:  # plus de page chez TMDB
            break
        for film in films:
            if film["externalId"] not in excluded:
                return {**film, "reason": None}
    return None


def swipe(
    session: Session, client: httpx.Client, settings: Settings, person: int, tmdb_id: str, seen: bool, now: datetime
) -> None:
    """Enregistre la reponse ; un film vu entre dans la liste de la personne et ses films proches sont notes."""
    row = session.scalars(
        select(FilmSwipe).where(FilmSwipe.person_id == person, FilmSwipe.tmdb_id == tmdb_id)
    ).first() or FilmSwipe(person_id=person, tmdb_id=tmdb_id, related="[]", created_at=library.naive(now))
    row.seen = seen
    session.add(row)
    if seen:
        title = library.ensure_title(session, client, settings, "FILM", "tmdb", tmdb_id, now)
        row.related = json.dumps(_related(client, settings, title), ensure_ascii=False)
        library.set_status(session, person, title, "VU", now)
    session.commit()


def _related(client: httpx.Client, settings: Settings, title: Title) -> list[dict]:
    """Suites et films de la meme licence d'abord, puis recommandations TMDB."""
    data = library.data_of(title)
    related: list[dict] = []
    collection = data.get("collection")
    if collection:
        try:
            parts = tmdb.collection_parts(client, settings, collection["id"])
        except library.SOURCE_ERRORS:
            parts = []
        reason = f"Même saga que « {title.name} »"
        related += [{**tmdb.summary(p, "FILM"), "reason": reason} for p in parts if str(p["id"]) != title.external_id]
    reason = f"Proche de « {title.name} »"
    related += [{**r, "reason": reason} for r in data.get("recommendations", [])]
    unique: dict[str, dict] = {}
    for film in related:
        unique.setdefault(film["externalId"], film)
    return list(unique.values())


def progress(session: Session, person: int) -> dict:
    rows = session.scalars(select(FilmSwipe.seen).where(FilmSwipe.person_id == person)).all()
    return {"answered": len(rows), "seen": sum(1 for s in rows if s)}
