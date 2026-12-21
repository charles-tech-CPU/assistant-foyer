"""
Liste films et series a la voix (Alexa) : retrouve chez TMDB le titre entendu, comme la recherche de la page, puis
change le statut d'une seule personne. TMDB tolere mal les ecarts ("dark" donne d'abord "Dark Shadows", "games of
thrones" rien du tout) : on choisit donc parmi ses resultats, et a defaut parmi les titres deja au catalogue.
"""

import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.media import library, tmdb
from app.models import PersonTitle, Title
from app.textmatch import distance, normalize, sound

ARTICLES = r"^(les?|la|l|the|un|une)\s+"
NUMBERS = {"deux": "2", "trois": "3", "quatre": "4", "cinq": "5", "six": "6", "sept": "7", "huit": "8", "neuf": "9"}
FAR_MORE_KNOWN = 10  # fois plus de votes, pour passer devant le premier resultat de TMDB
SERIES_STATES = {
    "A_VOIR": "déjà dans les séries à voir",
    "EN_COURS": "déjà en cours",
    "VU": "déjà vue",
    "TERMINE": "déjà terminée",
}


def _digits(text: str) -> str:
    """'deadpool deux' -> 'deadpool 2' : TMDB ne rapproche pas les nombres en lettres."""
    return " ".join(NUMBERS.get(word, word) for word in text.split())


def _key(name: str) -> tuple[str, list[str]]:
    """(son du titre sans article ni pluriel, ses nombres) : 'Les Intouchables' et 'Intouchables' se valent."""
    text = _digits(re.sub(ARTICLES, "", re.sub(r"['’]", " ", name).strip().lower()))
    text = normalize(re.sub(ARTICLES, "", text))
    return sound(text.rstrip("s")), re.findall(r"\d+", text)


def _gap(said: str, names: list[str]) -> int | None:
    """Ecart de prononciation avec le nom le plus proche, None s'il est trop grand. Les nombres doivent etre egaux :
    "Deadpool 3" n'est pas une faute pour "Deadpool 2"."""
    heard, numbers = _key(said)
    keys = [_key(n) for n in names if n]
    gaps = [distance(heard, key) for key, found in keys if key and found == numbers]
    best = min(gaps, default=99)
    return best if best <= (len(heard) // 5 if len(heard) >= 7 else 0) else None


def _votes(result: dict) -> int:
    return result.get("vote_count") or 0


def _results(client: httpx.Client, settings: Settings, kind: str, said: str) -> list[dict]:
    """Resultats TMDB du titre tel qu'entendu, puis avec les nombres en chiffres et sans article."""
    digits = _digits(said.lower())
    queries = list(dict.fromkeys([said.lower(), digits, re.sub(ARTICLES, "", digits)]))
    with ThreadPoolExecutor(max_workers=len(queries)) as pool:
        pages = list(pool.map(lambda q: tmdb.search(client, settings, kind, q), queries))
    return list({r["id"]: r for page in pages for r in page}.values())


def find(session: Session, client: httpx.Client, settings: Settings, kind: str, said: str, now: datetime):
    """
    Le titre du catalogue qui correspond (ajoute au besoin), None si rien ne correspond : le nom le plus proche et, a
    egalite, le plus connu (nombre de votes) ; sinon un titre du catalogue au nom proche ; sinon l'ordre de TMDB.
    """
    results = _results(client, settings, kind, said)
    fields = ("title", "original_title") if kind == "FILM" else ("name", "original_name")
    close = [(gap, r) for r in results if (gap := _gap(said, [r.get(f) for f in fields])) is not None]
    if close:
        best = min(close, key=lambda c: (c[0], -_votes(c[1])))[1]
    else:
        titles = session.scalars(select(Title).where(Title.kind == kind)).all()
        known = [(gap, t.id, t) for t in titles if (gap := _gap(said, list(library.names_of(t)))) is not None]
        if known:
            return min(known)[2]
        if not results:
            return None
        # "la reine des neiges 2" : un film obscur en tete, le bon juste derriere avec cent fois plus de votes.
        best = max(results[:5], key=_votes)
        if _votes(best) < FAR_MORE_KNOWN * _votes(results[0]):
            best = results[0]
    return library.ensure_title(session, client, settings, kind, "tmdb", str(best["id"]), now)


def _not_found(kind: str, said: str) -> str:
    return f"Je n'ai trouvé {'aucun film' if kind == 'FILM' else 'aucune série'} qui s'appelle {said}."


def mark_film_seen(
    session: Session, client: httpx.Client, settings: Settings, person: int, now: datetime, said: str
) -> str:
    title = find(session, client, settings, "FILM", said, now)
    if title is None:
        return _not_found("FILM", said)
    before = library.link(session, person, title.id)
    if before and before.status == "VU":
        return f"{title.name} est déjà marqué comme vu."
    library.set_status(session, person, title, "VU", now)
    return f"J'ai marqué {title.name} comme vu."


def _add_film(session: Session, person: int, title: Title, before: PersonTitle | None, now: datetime) -> str:
    if before and before.status == "A_VOIR" and not before.archived:
        return f"Le film {title.name} est déjà dans les films à voir."
    seen = before is not None and before.status == "VU"
    if before:
        before.archived = False  # un film archive n'apparait pas dans "a voir"
    library.set_status(session, person, title, "A_VOIR", now)
    if seen:
        return f"Le film {title.name} était marqué comme vu, je l'ai remis à voir."
    return f"J'ai ajouté le film {title.name} à voir plus tard."


def add_to_watch(
    session: Session, client: httpx.Client, settings: Settings, person: int, now: datetime, kind: str, said: str
) -> str:
    """Une serie deja dans la liste n'est pas touchee : son etat se calcule d'apres les episodes coches."""
    title = find(session, client, settings, kind, said, now)
    if title is None:
        return _not_found(kind, said)
    before = library.link(session, person, title.id)
    if kind == "FILM":
        return _add_film(session, person, title, before, now)
    if before:
        state = "dans les séries abandonnées" if before.abandoned else SERIES_STATES[before.status]
        return f"La série {title.name} est {state}, je n'ai rien changé."
    library.set_status(session, person, title, "A_VOIR", now)
    return f"J'ai ajouté la série {title.name} à voir plus tard."
