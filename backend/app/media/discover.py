"""
"Decouvrir" (films, series, jeux video) : un titre a la fois, "vu" / "pas vu" ("joue" / "pas joue" pour les
jeux, plus "a jouer plus tard" qui le met dans la liste d'envie), a la demande. Apres un "vu", le titre suivant
est un titre proche, qu'on a de bonnes chances d'avoir vu aussi : meme saga (films TMDB) ou meme licence (jeux
IGDB), puis recommandations du titre ; sinon on reprend les titres les plus connus. Un titre deja repondu ou
deja dans la liste de la personne n'est plus propose.
"""

import json
from datetime import date, datetime

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.media import igdb, library, tmdb
from app.models import DiscoverSwipe, PersonTitle, Title

# Les "vu" recents dont on explore encore les titres proches.
RECENT_SEEN = 10
MAX_POPULAR_PAGES = 25
# Liste ou entre un titre "vu" ; "joue" ne veut pas dire "termine" pour un jeu.
SEEN_STATUS = {"JEU": "EN_COURS"}

# Titres populaires du jour, par type et par page (les memes pour toutes les personnes) : evite de les redemander.
_popular: dict[tuple[str, date, int], list[dict]] = {}


def source_of(kind: str) -> str:
    return "igdb" if kind == "JEU" else "tmdb"


def _require(settings: Settings, kind: str) -> None:
    if kind == "JEU":
        if not igdb.configured(settings):
            raise tmdb.NotConfiguredError("IGDB")
    elif not settings.tmdb_api_key.strip():
        raise tmdb.NotConfiguredError("TMDB")


def _excluded(session: Session, person: int, kind: str) -> set[str]:
    swiped = session.scalars(
        select(DiscoverSwipe.external_id).where(DiscoverSwipe.person_id == person, DiscoverSwipe.kind == kind)
    ).all()
    known = session.scalars(
        select(Title.external_id)
        .join(PersonTitle, PersonTitle.title_id == Title.id)
        .where(PersonTitle.person_id == person, Title.kind == kind, Title.source == source_of(kind))
    ).all()
    return set(swiped) | set(known)


def _popular_page(client: httpx.Client, settings: Settings, kind: str, today: date, page: int) -> list[dict]:
    key = (kind, today, page)
    if key not in _popular:
        if len(_popular) > 200:
            _popular.clear()
        if kind == "JEU":
            _popular[key] = [igdb.summary(g) for g in igdb.popular(client, settings, page)]
        else:
            _popular[key] = [tmdb.summary(r, kind) for r in tmdb.popular(client, settings, kind, page)]
    return _popular[key]


def next_item(
    session: Session, client: httpx.Client, settings: Settings, person: int, kind: str, today: date
) -> dict | None:
    _require(settings, kind)
    excluded = _excluded(session, person, kind)
    recent = session.scalars(
        select(DiscoverSwipe)
        .where(DiscoverSwipe.person_id == person, DiscoverSwipe.kind == kind, DiscoverSwipe.seen.is_(True))
        .order_by(DiscoverSwipe.id.desc())
        .limit(RECENT_SEEN)
    ).all()
    for swipe in recent:
        for item in json.loads(swipe.related):
            if item["externalId"] not in excluded:
                return {**item, "reason": item.get("reason")}
    for page in range(1, MAX_POPULAR_PAGES + 1):
        items = _popular_page(client, settings, kind, today, page)
        if not items:  # plus de page chez la source
            break
        for item in items:
            if item["externalId"] not in excluded:
                return {**item, "reason": None}
    return None


def answer(
    session: Session,
    client: httpx.Client,
    settings: Settings,
    person: int,
    kind: str,
    external_id: str,
    seen: bool,
    now: datetime,
    later: bool = False,
) -> None:
    """
    Enregistre la reponse ; un titre vu entre dans la liste de la personne (un jeu joue en "en cours" : on le
    termine rarement aussi vite qu'un film) et ses titres proches sont notes. "Plus tard" (pas vu, mais envie)
    le met dans la liste "a voir" / "a jouer", sans explorer ses titres proches ; "pas vu" ne garde rien.
    """
    _require(settings, kind)
    row = session.scalars(
        select(DiscoverSwipe).where(
            DiscoverSwipe.person_id == person, DiscoverSwipe.kind == kind, DiscoverSwipe.external_id == external_id
        )
    ).first() or DiscoverSwipe(
        person_id=person, kind=kind, external_id=external_id, related="[]", created_at=library.naive(now)
    )
    row.seen = seen
    session.add(row)
    if seen:
        title = library.ensure_title(session, client, settings, kind, source_of(kind), external_id, now)
        row.related = json.dumps(_related(client, settings, title), ensure_ascii=False)
        library.set_status(session, person, title, SEEN_STATUS.get(kind, "VU"), now)
    elif later:
        title = library.ensure_title(session, client, settings, kind, source_of(kind), external_id, now)
        library.set_status(session, person, title, "A_VOIR", now)
    session.commit()


def _same_saga(client: httpx.Client, settings: Settings, title: Title) -> list[dict]:
    """Suites et titres de la meme saga / licence, du plus ancien au plus recent."""
    data = library.data_of(title)
    if title.kind == "JEU":
        return [{**g, "reason": f"Même licence que « {title.name} »"} for g in data.get("saga", [])]
    collection = data.get("collection")
    if title.kind != "FILM" or not collection:
        return []
    try:
        parts = tmdb.collection_parts(client, settings, collection["id"])
    except library.SOURCE_ERRORS:
        return []
    reason = f"Même saga que « {title.name} »"
    return [{**tmdb.summary(p, "FILM"), "reason": reason} for p in parts if str(p["id"]) != title.external_id]


def _related(client: httpx.Client, settings: Settings, title: Title) -> list[dict]:
    """Meme saga / licence d'abord, puis recommandations du titre (TMDB, ou jeux similaires IGDB)."""
    reason = f"Proche de « {title.name} »"
    related = _same_saga(client, settings, title)
    related += [{**r, "reason": reason} for r in library.data_of(title).get("recommendations", [])]
    unique: dict[str, dict] = {}
    for item in related:
        if item["externalId"] != title.external_id:
            unique.setdefault(item["externalId"], item)
    return list(unique.values())


def progress(session: Session, person: int, kind: str) -> dict:
    rows = session.scalars(
        select(DiscoverSwipe.seen).where(DiscoverSwipe.person_id == person, DiscoverSwipe.kind == kind)
    ).all()
    return {"answered": len(rows), "seen": sum(1 for s in rows if s)}
