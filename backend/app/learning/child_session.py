"""
Seance du jour de l'enfant (environ 30 minutes), en quatre blocs toujours dans le meme ordre :

1. Lecture : lettres deja vues, puis syllabes, mots et phrases (du plus facile au plus difficile), chronometree.
2. Ecriture : trouver la lettre entendue, ecouter, dictee, recopier.
3. Problemes : additions et soustractions posees, sans retenue, jusqu'a la centaine.
4. Nombres : lire un nombre jusqu'a 999, ou le retrouver a l'oreille ; 70-99 domine nettement.

Le contenu vient des sons etudies (child.py) et garde le meme tirage : ce qui a ete rate revient plus souvent.
Une seance est preparee d'un coup et gardee en base : on la reprend la ou elle s'est arretee.
"""

import json
import random
import re
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.learning import child
from app.learning.child import FRENCH, MATHS
from app.learning.numbers import in_words
from app.models import ChildSession, ChildSound

# Duree visee (minutes) et nombre d'exercices de chaque bloc : a ajuster ici selon le rythme de l'enfant.
BLOCKS = (
    {"key": "lecture", "label": "Lecture", "icon": "📖", "minutes": 10},
    {"key": "ecriture", "label": "Écriture", "icon": "✏️", "minutes": 8},
    {"key": "problemes", "label": "Problèmes", "icon": "➕", "minutes": 6},
    {"key": "nombres", "label": "Nombres", "icon": "🔢", "minutes": 6},
)
READING = {"lettre": 8, "syllabe": 8, "mot": 8, "phrase": 5}
WRITING = ("son", "son", "son", "ecoute", "ecoute", "dictee", "dictee", "dictee", "ecriture", "ecriture")
PROBLEMS = 6
PROBLEMS_AGAIN = 2  # au plus deux operations ratees reproposees par seance
NUMBERS_READ, NUMBERS_HEARD = 8, 4

VOWELS = ("a", "e", "i", "o", "u", "é")  # supposees connues, sans fiche de son
CHOICES = 4
# Part des tirages par zone : 70-99 seule en prend la moitie, et revient encore a la fin des centaines.
NUMBER_SHARES = {
    "70-99": 0.5,
    "centaines finissant par 70-99": 0.2,
    "autres centaines": 0.15,
    "10-69": 0.15,
}


# ----- Bloc 1 : lecture -----


def letters(all_sounds: list[ChildSound], review: set[str]) -> dict[str, float]:
    """Les lettres et sons deja vus (voyelles comprises), avec leur poids de tirage."""
    recent = {s.grapheme for s in all_sounds[-child.RECENT_SOUNDS :]}
    pool = {v: 1.0 for v in VOWELS}
    for s in all_sounds:
        pool[s.grapheme] = 2.0 if s.grapheme in recent else 1.0
    return {k: w * (child.REVIEW_WEIGHT if k in review else 1) for k, w in pool.items()}


def _draw(rng: random.Random, pool: dict[str, float], count: int) -> list[str]:
    """`count` elements differents au plus (moins si le contenu n'en a pas assez)."""
    used: set[str] = set()
    return [child._pick(rng, pool, used) for _ in range(min(count, len(pool)))]


def _spoken_letter(letter: str, all_sounds: list[ChildSound]) -> str:
    """« f, comme fil » : la voix dit le nom de la lettre, le mot fait entendre le son."""
    sound = next((s for s in all_sounds if s.grapheme == letter), None)
    word = next((w for w in child._lines(sound.words) if letter in w), None) if sound else None
    return f"{letter}, comme {word}" if word else letter


def reading(all_sounds: list[ChildSound], review: set[str], rng: random.Random) -> list[dict]:
    pools = child._french_pools(all_sounds, review)
    sources = {
        "lettre": letters(all_sounds, review),
        "syllabe": pools["syllables"],
        "mot": pools["words"],
        "phrase": pools["sentences"],
    }
    return [
        {
            "subject": FRENCH,
            "kind": step,
            "instruction": "Lis à voix haute.",
            "show": text,
            "say": _spoken_letter(text, all_sounds) if step == "lettre" else text,
            "input": "self",
            "data": {"text": text},
        }
        for step, count in READING.items()
        for text in _draw(rng, sources[step], count)
    ]


# ----- Bloc 2 : ecriture -----


def _find_letter(letter: str, all_sounds: list[ChildSound], rng: random.Random) -> dict:
    """Entendre un son et trouver la lettre : au debut d'une syllabe pour une consonne, seul pour une voyelle."""
    sound = next((s for s in all_sounds if s.grapheme == letter), None)
    starts = [v for v in child._lines(sound.syllables) if v.startswith(letter) and v != letter] if sound else []
    others = sorted({*VOWELS, *(s.grapheme for s in all_sounds)} - {letter})
    say = rng.choice(starts) if starts else letter
    # Pas de proposition qui serait juste aussi : « c » et « ch » au debut de « cha ».
    others = [o for o in others if not say.startswith(o)]
    choices = [letter, *rng.sample(others, min(CHOICES - 1, len(others)))]
    rng.shuffle(choices)
    return {
        "instruction": "Quel son entends-tu au début ?" if starts else "Quel son entends-tu ?",
        "say": say,
        "choices": choices,
        "input": "choice",
        "data": {"text": letter},
    }


def writing(all_sounds: list[ChildSound], review: set[str], rng: random.Random) -> list[dict]:
    pools = child._french_pools(all_sounds, review)
    to_find = _draw(rng, letters(all_sounds, review), WRITING.count("son"))
    used: set[str] = set()
    block = []
    for kind in WRITING:
        if kind == "son":
            one = _find_letter(to_find.pop(), all_sounds, rng) if to_find else None
        else:
            one = child._french_one(kind, pools, rng, used)
        if one:
            block.append({"subject": FRENCH, "kind": kind, **one})
    return block


# ----- Bloc 3 : operations posees -----


def _operation(rng: random.Random) -> tuple[int, int, str]:
    """Sans retenue, resultat de 0 a 99 ; une fois sur trois, le deuxieme nombre n'a qu'un chiffre."""
    tens, units = rng.randint(1, 8), rng.randint(1, 8)
    small = rng.random() < 1 / 3
    if rng.random() < 0.5:
        b = rng.randint(1, 9 - units) + (0 if small else 10 * rng.randint(1, 9 - tens))
        return 10 * tens + units, b, "+"
    tens += 1
    b = rng.randint(1, units) + (0 if small else 10 * rng.randint(1, tens))
    return 10 * tens + units, b, "−"


def problems(review: set[str], rng: random.Random) -> list[dict]:
    failed = [m for m in (re.fullmatch(r"(\d+) ([+−]) (\d+)", item) for item in sorted(review)) if m]
    again = rng.sample(failed, min(PROBLEMS_AGAIN, len(failed)))
    chosen = [(int(m[1]), int(m[3]), m[2]) for m in again]
    while len(chosen) < PROBLEMS:
        one = _operation(rng)
        if one not in chosen:
            chosen.append(one)
    rng.shuffle(chosen)
    return [
        {
            "subject": MATHS,
            "kind": "pose",
            "instruction": "Pose et calcule. Commence par les unités.",
            "input": "column",
            "data": {"a": a, "b": b, "op": op},
        }
        for a, b, op in chosen
    ]


# ----- Bloc 4 : nombres jusqu'a 999 -----


def _number_group(n: int) -> str:
    irregular = n % 100 in child.IRREGULAR
    if n < 100:
        return "70-99" if irregular else "10-69"
    return "centaines finissant par 70-99" if irregular else "autres centaines"


def number_weights(review: set[str]) -> dict[str, float]:
    """Poids de 10 a 999 selon NUMBER_SHARES ; un nombre rate pese au moins 4 fois un nombre de 70-99."""
    groups: dict[str, list[int]] = {}
    for n in range(10, 1000):
        groups.setdefault(_number_group(n), []).append(n)
    weights = {str(n): NUMBER_SHARES[group] / len(values) for group, values in groups.items() for n in values}
    again = child.REVIEW_WEIGHT * NUMBER_SHARES["70-99"] / len(groups["70-99"])
    return {n: again if n in review else w for n, w in weights.items()}


def _lookalikes(n: int, rng: random.Random) -> list[str]:
    """Quatre nombres qui se confondent a l'oreille (72 / 62 / 82 / 27), dans le desordre."""
    hundreds, (tens, units) = n - n % 100, divmod(n % 100, 10)
    near = [n + 10, n - 10, n + 20, n - 20, hundreds + 10 * units + tens, n + 1, n - 1]
    others = sorted({v for v in near if 10 <= v <= 999} - {n})
    choices = [str(v) for v in (n, *rng.sample(others, CHOICES - 1))]
    rng.shuffle(choices)
    return choices


def numbers(review: set[str], rng: random.Random) -> list[dict]:
    drawn = _draw(rng, number_weights(review), NUMBERS_READ + NUMBERS_HEARD)
    block = []
    for i, value in enumerate(drawn):
        n = int(value)
        base = {"subject": MATHS, "say": in_words(n), "data": {"n": n}}
        if i % 3 == 2:  # deux lectures, une ecoute
            heard = {"instruction": "Écoute et trouve le nombre.", "choices": _lookalikes(n, rng), "input": "choice"}
            block.append({**base, "kind": "nombre_ecoute", **heard})
        else:
            read = {"instruction": "Lis ce nombre à voix haute.", "show": value, "input": "self"}
            block.append({**base, "kind": "nombre_lu", **read})
    return block


# ----- Seance : preparation et reprise -----


def build(session: Session, now: datetime, rng: random.Random) -> list[dict]:
    """Tous les exercices de la seance, dans l'ordre des blocs."""
    all_sounds = child.sounds(session)
    french, maths = child.to_review(session, FRENCH, now), child.to_review(session, MATHS, now)
    blocks = {
        "lecture": reading(all_sounds, french, rng),
        "ecriture": writing(all_sounds, french, rng),
        "problemes": problems(maths, rng),
        "nombres": numbers(maths, rng),
    }
    return [{"block": b["key"], **exercise} for b in BLOCKS for exercise in blocks[b["key"]]]


def _view(row: ChildSession) -> dict:
    exercises = json.loads(row.content)
    return {
        "id": row.id,
        "position": row.position,
        "finished": row.finished_at is not None,
        "minutes": sum(b["minutes"] for b in BLOCKS),
        "blocks": [{**b, "count": sum(e["block"] == b["key"] for e in exercises)} for b in BLOCKS],
        "exercises": exercises,
    }


def _create(session: Session, now: datetime, seed: int | None) -> ChildSession:
    row = ChildSession(
        day=now.date(),
        content=json.dumps(build(session, now, random.Random(seed)), ensure_ascii=False),
        position=0,
        created_at=now.replace(tzinfo=None),
    )
    session.add(row)
    session.commit()
    return row


def _last_today(session: Session, now: datetime) -> ChildSession | None:
    return session.scalars(
        select(ChildSession).where(ChildSession.day == now.date()).order_by(ChildSession.id.desc())
    ).first()


def state(session: Session, now: datetime) -> str:
    """ "new" (pas commencee), "started" ou "finished" ; ne prepare pas la seance."""
    row = _last_today(session, now)
    if row is None or (row.finished_at is None and not row.position):
        return "new"
    return "started" if row.finished_at is None else "finished"


def current(session: Session, now: datetime, seed: int | None = None) -> dict:
    """La derniere seance du jour, finie ou non ; preparee s'il n'y en a pas encore."""
    return _view(_last_today(session, now) or _create(session, now, seed))


def another(session: Session, now: datetime, seed: int | None = None) -> dict:
    """Une nouvelle seance si celle du jour est finie ; sinon celle qui est en cours."""
    row = _last_today(session, now)
    if row is None or row.finished_at is not None:
        row = _create(session, now, seed)
    return _view(row)
