"""
"Decouvrir" (films, series, jeux video) : un titre a la fois, "vu" / "pas vu" ("joue" / "pas joue" pour les
jeux, plus "a jouer plus tard" qui le met dans la liste d'envie), a la demande. Apres un "vu", le titre suivant
est un titre proche, qu'on a de bonnes chances d'avoir vu aussi : meme saga (films TMDB) ou meme licence (jeux
IGDB), puis recommandations du titre ; sinon on reprend les titres les plus connus. Un titre deja repondu ou
deja dans la liste de la personne n'est plus propose.

Diversite : titres de la saga et recommandations sont melanges, et jamais plus de MAX_IN_A_ROW titres d'une
meme saga / licence (ex. tous les GTA) a la suite.
"""

import json
import re
from datetime import date, datetime
from itertools import chain, zip_longest

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.media import igdb, library, tmdb
from app.models import DiscoverSwipe, PersonTitle, Title
from app.textmatch import normalize

# Les "vu" recents dont on explore encore les titres proches.
RECENT_SEEN = 10
MAX_POPULAR_PAGES = 25
# Titres d'une meme saga / licence proposes a la suite, au plus.
MAX_IN_A_ROW = 2
# Fin de nom qui ne change pas la saga : numero, chiffre romain, edition.
_SUFFIX = re.compile(
    r"(\s+(\d+|[ivx]+|remastered|remaster|definitive|edition|hd|deluxe|complete|goty|collection|trilogy))+$"
)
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


def family_of(item: dict) -> str:
    """
    Saga / licence d'un titre : celle donnee (licence IGDB, saga TMDB), sinon tiree du nom ("Grand Theft Auto:
    Vice City", "Grand Theft Auto V" -> "grand theft auto").
    """
    if item.get("family"):
        return normalize(item["family"])
    name = re.split(r"\s*[:\-–—]\s+|\s*:\s*", item.get("name") or "")[0]
    return _SUFFIX.sub("", normalize(name)) or normalize(item.get("name") or "")


def same_family(a: str, b: str) -> bool:
    """Meme saga, l'un pouvant preciser l'autre : "assassins creed" ~ "assassins creed odyssey"."""
    short, long = sorted((a, b), key=len)
    return long == short or long.startswith(f"{short} ")


def _popular_items(client: httpx.Client, settings: Settings, kind: str, today: date):
    for page in range(1, MAX_POPULAR_PAGES + 1):
        items = _popular_page(client, settings, kind, today, page)
        if not items:  # plus de page chez la source
            return
        yield from ({**item, "reason": None} for item in items)


def next_item(
    session: Session, client: httpx.Client, settings: Settings, person: int, kind: str, today: date
) -> dict | None:
    _require(settings, kind)
    excluded = _excluded(session, person, kind)
    answers = session.scalars(
        select(DiscoverSwipe)
        .where(DiscoverSwipe.person_id == person, DiscoverSwipe.kind == kind)
        .order_by(DiscoverSwipe.id.desc())
        .limit(max(RECENT_SEEN, MAX_IN_A_ROW))
    ).all()
    # Les derniers titres proposes sont tous de la meme saga : on passe a une autre.
    last = [s.family for s in answers[:MAX_IN_A_ROW]]
    blocked = None
    if len(last) == MAX_IN_A_ROW and all(last) and all(same_family(f, last[0]) for f in last):
        blocked = min(last, key=len)
    related = (
        {**item, "reason": item.get("reason")} for swipe in answers if swipe.seen for item in json.loads(swipe.related)
    )
    fallback = None
    for item in chain(related, _popular_items(client, settings, kind, today)):
        if item["externalId"] in excluded:
            continue
        if blocked is None or not same_family(family_of(item), blocked):
            return item
        fallback = fallback or item
    return fallback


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
    name: str | None = None,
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
    row.family = family_of({"name": name}) if name else _proposed_family(session, person, kind, external_id)
    session.add(row)
    if seen:
        title = library.ensure_title(session, client, settings, kind, source_of(kind), external_id, now)
        franchise = (library.data_of(title).get("franchise") or {}).get("name")
        row.family = family_of({"name": title.name, "family": franchise})
        row.related = json.dumps(_related(client, settings, title), ensure_ascii=False)
        library.set_status(session, person, title, SEEN_STATUS.get(kind, "VU"), now)
    elif later:
        title = library.ensure_title(session, client, settings, kind, source_of(kind), external_id, now)
        library.set_status(session, person, title, "A_VOIR", now)
    session.commit()


def _proposed_family(session: Session, person: int, kind: str, external_id: str) -> str | None:
    """La saga d'un titre propose comme proche d'un titre vu (quand le nom n'est pas donne)."""
    swipes = session.scalars(
        select(DiscoverSwipe)
        .where(DiscoverSwipe.person_id == person, DiscoverSwipe.kind == kind, DiscoverSwipe.seen.is_(True))
        .order_by(DiscoverSwipe.id.desc())
        .limit(RECENT_SEEN)
    ).all()
    for swipe in swipes:
        for item in json.loads(swipe.related):
            if item["externalId"] == external_id:
                return family_of(item)
    return None


def _same_saga(client: httpx.Client, settings: Settings, title: Title) -> list[dict]:
    """Suites et titres de la meme saga / licence, du plus ancien au plus recent."""
    data = library.data_of(title)
    if title.kind == "JEU":
        franchise = (data.get("franchise") or {}).get("name") or title.name
        reason = f"Même licence que « {title.name} »"
        return [{**g, "reason": reason, "family": franchise} for g in data.get("saga", [])]
    collection = data.get("collection")
    if title.kind != "FILM" or not collection:
        return []
    try:
        parts = tmdb.collection_parts(client, settings, collection["id"])
    except library.SOURCE_ERRORS:
        return []
    reason = f"Même saga que « {title.name} »"
    return [
        {**tmdb.summary(p, "FILM"), "reason": reason, "family": collection["name"]}
        for p in parts
        if str(p["id"]) != title.external_id
    ]


def _related(client: httpx.Client, settings: Settings, title: Title) -> list[dict]:
    """
    Titres de la meme saga / licence et recommandations du titre (TMDB, ou jeux similaires IGDB), en
    alternance : un de la saga, une recommandation, etc.
    """
    reason = f"Proche de « {title.name} »"
    saga = _same_saga(client, settings, title)
    recos = [{**r, "reason": reason} for r in library.data_of(title).get("recommendations", [])]
    related = [item for pair in zip_longest(saga, recos) for item in pair if item]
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
