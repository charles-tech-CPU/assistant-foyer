"""
Parcours personnalise de l'enfant (CHILD_NAME) dans Apprendre : pas de niveaux figes, des exercices tires du
contenu qu'elle a vraiment vu, et qui reviennent plus souvent sur ce qui lui pose probleme.

La seance du jour, en blocs successifs, est dans child_session.py ; ici : le contenu, les series d'entrainement
libre, la correction et le suivi.

- Francais : lecture, ecoute, dictee et ecriture, a partir des sons etudies (methode syllabique). Chaque son
  (graphie, syllabes, mots, phrases) est ajoute depuis la page, au fil de l'ecole.
- Maths : surtout les nombres (chiffres <-> lettres, dizaines et unites, nombres dictes), avec une large place
  pour 70-99, la zone irreguliere en francais ; un peu de calcul sans retenue.

La correction reutilise celle des lecons (engine.check : sans majuscules ni ponctuation, une faute de frappe
toleree et signalee) et signale en plus les accents ou traits d'union oublies.
"""

import json
import random
import re
from collections import Counter
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.learning.catalog import TEXT, Question
from app.learning.engine import check
from app.learning.numbers import in_words, spellings
from app.models import ChildAttempt, ChildSession, ChildSound

FRENCH, MATHS = "francais", "maths"
EXERCISES_PER_SERIES = 10
REVIEW_DAYS = 30  # une erreur de moins de 30 jours fait revenir l'element plus souvent
REVIEW_WEIGHT = 4
RECENT_SOUNDS = 2  # les deux derniers sons vus reviennent plus souvent
IRREGULAR = range(70, 100)  # soixante-dix ... quatre-vingt-dix-neuf

# Mots-outils frequents, utilisables dans les mots et phrases de tous les sons.
TOOL_WORDS = ("le", "la", "les", "un", "une", "et", "est", "dans", "il", "elle", "a", "de", "sur")

# Sons deja vus en classe (methode syllabique de CP ; voyelles a, e, i, o, u, é supposees connues).
SEED = (
    ("f", "fa fe fi fo fu fé", "fil, fée, folie, rafale", "La fée a un fil."),
    ("j", "ja je ji jo ju jé", "joli, jolie, Julie, Jojo", "Julie est jolie."),
    ("r", "ra re ri ro ru ré", "rire, rue, rare, allure", "Julie a ri."),
    ("l", "la le li lo lu lé", "Lili, lire, lu, île", "Lili a lu."),
    ("ou", "fou jou rou lou", "fou, joue, roue, four, jour, foule, roule", "Lili joue dans la rue.\nLa roue roule."),
    ("eu", "feu jeu leu reu", "feu, jeu, fleur, leur, rieur", "Le feu est joli.\nLa fleur est jolie."),
)

FRENCH_SERIES = (
    "lecture",
    "lecture",
    "ecoute",
    "ecoute",
    "dictee",
    "dictee",
    "dictee",
    "ecriture",
    "ecriture",
    "ecriture",
)
# Calcul en petite part : la difficulte est la nomination des nombres, pas le calcul.
MATHS_SERIES = (
    "lettres",
    "lettres",
    "lettres",
    "chiffres",
    "chiffres",
    "dictee",
    "dictee",
    "dizaines",
    "dizaines",
    "calcul",
)
# Etapes de lecture de la seance, de la plus facile a la plus difficile.
READING_STEPS = ("lettre", "syllabe", "mot", "phrase")
KINDS = {
    FRENCH: {"lecture", "ecoute", "dictee", "ecriture", "son", *READING_STEPS},
    MATHS: {"lettres", "chiffres", "dictee", "dizaines", "calcul", "pose", "nombre_lu", "nombre_ecoute"},
}
# Lus a voix haute : c'est l'enfant (ou un parent) qui dit si c'etait juste.
SELF_CHECKED = {"lecture", "nombre_lu", *READING_STEPS}
# Une proposition a choisir : comparee telle quelle (« fe » n'est pas « fé »).
CHOSEN = {"ecoute", "son", "nombre_ecoute"}
# Temps de reponse plausible : en dehors, la mesure est ignoree.
MIN_DURATION_MS, MAX_DURATION_MS = 300, 120_000


class ChildError(ValueError):
    """Donnees refusees (422)."""


class NotFoundError(ValueError):
    """Son ou seance introuvable (404)."""


# ----- Sons (contenu modifiable depuis la page) -----


def _split(text: str, words: bool) -> list[str]:
    """Syllabes : separees par espaces, virgules ou lignes ; mots : virgules ou lignes ; phrases : lignes."""
    pattern = r"[,;\n]+" if words else r"[\s,;]+"
    return [v.strip() for v in re.split(pattern, text or "") if v.strip()]


def _lines(text: str) -> list[str]:
    return [v.strip() for v in (text or "").splitlines() if v.strip()]


def ensure_seed(session: Session, now: datetime) -> None:
    """Premiere utilisation : charge les sons deja vus en classe."""
    if session.scalar(select(func.count()).select_from(ChildSound)):
        return
    stamp = now.replace(tzinfo=None)
    for n, (grapheme, syllables, words, sentences) in enumerate(SEED):
        session.add(
            ChildSound(
                grapheme=grapheme,
                syllables="\n".join(_split(syllables, False)),
                words="\n".join(_split(words, True)),
                sentences=sentences,
                created_at=stamp - timedelta(minutes=len(SEED) - n),  # ordre d'apprentissage, avant les ajouts
            )
        )
    session.commit()


def sounds(session: Session) -> list[ChildSound]:
    return list(session.scalars(select(ChildSound).order_by(ChildSound.created_at, ChildSound.id)))


def sound_dict(s: ChildSound) -> dict:
    return {
        "id": s.id,
        "grapheme": s.grapheme,
        "syllables": _lines(s.syllables),
        "words": _lines(s.words),
        "sentences": _lines(s.sentences),
    }


def save_sound(session: Session, data: dict, now: datetime, sound_id: int | None = None) -> dict:
    """Ajoute (ou modifie) un son : graphie obligatoire et unique, au moins une syllabe ou un mot."""
    grapheme = (data.get("grapheme") or "").strip().lower()
    syllables = _split(data.get("syllables", ""), False)
    words = _split(data.get("words", ""), True)
    sentences = _lines(data.get("sentences", ""))
    if not grapheme:
        raise ChildError("Indique le son (par exemple « ch »).")
    if not syllables and not words:
        raise ChildError("Ajoute au moins une syllabe ou un mot.")
    taken = session.scalar(select(ChildSound).where(ChildSound.grapheme == grapheme))
    if taken and taken.id != sound_id:
        raise ChildError(f"Le son « {grapheme} » existe déjà.")
    if sound_id is None:
        sound = ChildSound(created_at=now.replace(tzinfo=None))
        session.add(sound)
    else:
        sound = session.get(ChildSound, sound_id)
        if sound is None:
            raise NotFoundError(f"Son introuvable : {sound_id}")
    sound.grapheme = grapheme
    sound.syllables = "\n".join(dict.fromkeys(syllables))
    sound.words = "\n".join(dict.fromkeys(words))
    sound.sentences = "\n".join(sentences)
    session.commit()
    return sound_dict(sound)


def delete_sound(session: Session, sound_id: int) -> None:
    sound = session.get(ChildSound, sound_id)
    if sound is None:
        raise NotFoundError(f"Son introuvable : {sound_id}")
    session.delete(sound)
    session.commit()


# ----- Adaptation : ce qui a ete rate recemment revient plus souvent -----


def to_review(session: Session, subject: str, now: datetime) -> set[str]:
    """Elements dont la derniere reponse (sur REVIEW_DAYS jours) etait fausse."""
    since = now.replace(tzinfo=None) - timedelta(days=REVIEW_DAYS)
    rows = session.execute(
        select(ChildAttempt.item, ChildAttempt.correct)
        .where(ChildAttempt.subject == subject, ChildAttempt.created_at >= since)
        .order_by(ChildAttempt.created_at, ChildAttempt.id)
    )
    last = {item: correct for item, correct in rows}
    return {item for item, correct in last.items() if not correct}


def _pick(rng: random.Random, weighted: dict[str, float], used: set[str]) -> str | None:
    """Tirage pondere, sans repeter un element de la serie tant qu'il en reste d'autres."""
    pool = {k: w for k, w in weighted.items() if k not in used} or weighted
    if not pool:
        return None
    item = rng.choices(list(pool), weights=list(pool.values()))[0]
    used.add(item)
    return item


# ----- Exercices de francais -----


def _french_pools(all_sounds: list[ChildSound], review: set[str]) -> dict[str, dict[str, float]]:
    recent = {s.id for s in all_sounds[-RECENT_SOUNDS:]}
    syllables: dict[str, float] = {}
    words: dict[str, float] = {}
    sentences: dict[str, float] = {}
    for s in all_sounds:
        boost = 2.0 if s.id in recent else 1.0
        for target, values in ((syllables, _lines(s.syllables)), (words, _lines(s.words))):
            for v in values:
                target[v] = max(target.get(v, 0), boost)
        for v in _lines(s.sentences):
            sentences[v] = boost
    for pool in (syllables, words, sentences):
        for k in pool:
            if k in review:
                pool[k] *= REVIEW_WEIGHT
    return {"syllables": syllables, "words": words, "sentences": sentences}


def _french_one(kind: str, pools: dict, rng: random.Random, used: set[str]) -> dict | None:
    syl, words, sentences = pools["syllables"], pools["words"], pools["sentences"]
    if kind == "lecture":
        text = _pick(rng, {**syl, **words}, used)
        return text and {
            "instruction": "Lis à voix haute, puis écoute pour vérifier.",
            "show": text,
            "say": text,
            "input": "self",
            "data": {"text": text},
        }
    if kind == "ecoute":
        if len(syl) < 2:
            return None
        text = _pick(rng, syl, used)
        others = rng.sample([s for s in syl if s != text], min(3, len(syl) - 1))
        choices = [text, *others]
        rng.shuffle(choices)
        return {
            "instruction": "Écoute et trouve ce que tu entends.",
            "say": text,
            "choices": choices,
            "input": "choice",
            "data": {"text": text},
        }
    if kind == "dictee":
        # Surtout syllabes et mots ; une phrase de temps en temps.
        pool = {**syl, **words, **{k: w * 0.3 for k, w in sentences.items()}}
        text = _pick(rng, pool, used)
        return text and {
            "instruction": "Écoute et écris ce que tu entends.",
            "say": text,
            "input": "text",
            "data": {"text": text},
        }
    text = _pick(rng, {**words, **sentences}, used)  # ecriture : recopier
    return text and {
        "instruction": "Recopie.",
        "show": text,
        "input": "text",
        "data": {"text": text},
    }


def french_series(session: Session, now: datetime, rng: random.Random) -> list[dict]:
    all_sounds = sounds(session)
    if not all_sounds:
        return []
    pools = _french_pools(all_sounds, to_review(session, FRENCH, now))
    used: set[str] = set()
    kinds = list(FRENCH_SERIES)
    rng.shuffle(kinds)
    series = []
    for kind in kinds:
        one = _french_one(kind, pools, rng, used)
        if one is None:  # pas assez de syllabes pour "ecoute" : une dictee a la place
            kind, one = "dictee", _french_one("dictee", pools, rng, used)
        if one:
            series.append({"subject": FRENCH, "kind": kind, **one})
    return series


# ----- Exercices de maths -----


def _number_weights(review: set[str]) -> dict[str, float]:
    weights = {}
    for n in range(0, 101):
        w = 4.0 if n in IRREGULAR else 1.0  # 70-99 : environ six nombres sur dix
        if n < 10:
            w = 0.3  # deja connus
        if str(n) in review:
            w *= REVIEW_WEIGHT
        weights[str(n)] = w
    return weights


def _calculation(rng: random.Random) -> dict:
    """Addition ou soustraction a deux chiffres, sans retenue."""
    tens_a, units_a = rng.randint(1, 8), rng.randint(0, 8)
    if rng.random() < 0.5:
        tens_b, units_b = rng.randint(1, 9 - tens_a), rng.randint(0, 9 - units_a)
        a, b, op = 10 * tens_a + units_a, 10 * tens_b + units_b, "+"
    else:
        tens_a, units_a = tens_a + 1, units_a + 1
        a, b, op = 10 * tens_a + units_a, 10 * rng.randint(0, tens_a - 1) + rng.randint(0, units_a), "−"
    return {
        "instruction": "Calcule.",
        "show": f"{a} {op} {b} = ?",
        "input": "number",
        "data": {"a": a, "b": b, "op": op},
    }


def _maths_one(kind: str, n: int, rng: random.Random) -> dict:
    words = in_words(n)
    if kind == "lettres":
        return {"instruction": "Écris ce nombre en lettres.", "show": str(n), "input": "text", "data": {"n": n}}
    if kind == "chiffres":
        return {"instruction": "Écris ce nombre en chiffres.", "show": words, "input": "number", "data": {"n": n}}
    if kind == "dictee":
        return {
            "instruction": "Écoute et écris le nombre en chiffres.",
            "say": words,
            "input": "number",
            "data": {"n": n},
        }
    ask = rng.choice(("dizaines", "unites", "nombre"))
    tens, units = divmod(n, 10)
    if ask == "nombre":
        show = f"{tens} dizaine{'s' if tens > 1 else ''} et {units} unité{'s' if units > 1 else ''}"
        instruction = "Quel est ce nombre ? Écris-le en chiffres."
    else:
        show = words
        instruction = f"Combien de {'dizaines' if ask == 'dizaines' else 'unités'} dans ce nombre ?"
    return {"instruction": instruction, "show": show, "input": "number", "data": {"n": n, "ask": ask}}


def maths_series(session: Session, now: datetime, rng: random.Random) -> list[dict]:
    weights = _number_weights(to_review(session, MATHS, now))
    used: set[str] = set()
    kinds = list(MATHS_SERIES)
    rng.shuffle(kinds)
    series = []
    for kind in kinds:
        one = _calculation(rng) if kind == "calcul" else _maths_one(kind, int(_pick(rng, weights, used)), rng)
        series.append({"subject": MATHS, "kind": kind, **one})
    return series


def series(session: Session, subject: str, now: datetime, seed: int | None = None) -> list[dict]:
    rng = random.Random(seed)
    if subject == FRENCH:
        return french_series(session, now, rng)
    if subject == MATHS:
        return maths_series(session, now, rng)
    raise ChildError(f"Matière inconnue : {subject}")


# ----- Correction -----


def _int(data: dict, key: str, low: int, high: int) -> int:
    value = data.get(key)
    if not isinstance(value, int) or isinstance(value, bool) or not low <= value <= high:
        raise ChildError(f"Exercice invalide ({key}).")
    return value


def expected(subject: str, kind: str, data: dict) -> tuple[list[str], str]:
    """(reponses acceptees, element travaille) d'un exercice, recalcules a partir de ses donnees."""
    if kind not in KINDS.get(subject, ()):
        raise ChildError(f"Exercice inconnu : {subject} / {kind}")
    if subject == FRENCH:
        text = str(data.get("text") or "").strip()
        if not text or len(text) > 300:
            raise ChildError("Exercice invalide (texte).")
        return [text], text
    if kind in ("calcul", "pose"):
        a, b = _int(data, "a", 0, 99), _int(data, "b", 0, 99)
        op = data.get("op")
        if op not in ("+", "−"):
            raise ChildError("Exercice invalide (op).")
        return [str(a + b if op == "+" else a - b)], f"{a} {op} {b}"
    n = _int(data, "n", 0, 999 if kind in ("nombre_lu", "nombre_ecoute") else 100)
    if kind == "lettres":
        return spellings(n), str(n)
    if kind == "dizaines":
        ask = data.get("ask")
        if ask not in ("dizaines", "unites", "nombre"):
            raise ChildError("Exercice invalide (ask).")
        return [str({"dizaines": n // 10, "unites": n % 10, "nombre": n}[ask])], str(n)
    return [str(n)], str(n)


def _plain(text: str) -> str:
    """Pour comparer l'ecriture exacte : sans majuscules, espaces en trop ni ponctuation finale."""
    return re.sub(r"\s+", " ", text.strip().rstrip(".!?").strip()).casefold()


def _advance(session: Session, session_id: int, position: int | None, now: datetime) -> bool:
    """Avance la seance d'un exercice. Faux si cet exercice y etait deja fait (reponse envoyee deux fois)."""
    current = session.get(ChildSession, session_id)
    if current is None:
        raise NotFoundError(f"Séance introuvable : {session_id}")
    total = len(json.loads(current.content))
    if position is None or not 0 <= position < total or position > current.position:
        raise ChildError("Exercice hors de la séance.")
    if position < current.position:
        return False
    current.position += 1
    if current.position == total:
        current.finished_at = now.replace(tzinfo=None)
    return True


def answer(session: Session, data: dict, now: datetime) -> dict:
    """Corrige une reponse (ou enregistre l'auto-evaluation de lecture) et la garde pour le suivi."""
    subject, kind = data.get("subject"), data.get("kind")
    answers, item = expected(subject, kind, data.get("data") or {})
    given = str(data.get("answer") or "").strip()[:300]
    note = None
    if kind in SELF_CHECKED:
        correct = bool(data.get("known"))
    elif kind in CHOSEN:
        correct = given == answers[0]
    else:
        correct, note = check(Question(TEXT, "", tuple(answers)), given)
        if correct and not note and _plain(given) not in {_plain(a) for a in answers}:
            note = f"Attention à l'écriture : « {answers[0]} »."  # accents, traits d'union...
    duration = data.get("durationMs")
    if duration is not None and not MIN_DURATION_MS <= duration <= MAX_DURATION_MS:
        duration = None
    session_id = data.get("sessionId")
    if session_id is None or _advance(session, session_id, data.get("position"), now):
        session.add(
            ChildAttempt(
                subject=subject,
                kind=kind,
                item=item[:300],
                given=given,
                correct=correct,
                created_at=now.replace(tzinfo=None),
                session_id=session_id,
                duration_ms=duration,
            )
        )
        session.commit()
    return {"correct": correct, "expected": answers, "note": note}


# ----- Suivi (page Progres, page du parcours) -----


def stats(session: Session, start: datetime, end: datetime) -> dict:
    """Exercices faits entre start (inclus) et end (exclu) : par matiere et par type, et ce qu'il faut revoir."""
    rows = list(
        session.scalars(
            select(ChildAttempt)
            .where(ChildAttempt.created_at >= start, ChildAttempt.created_at < end)
            .order_by(ChildAttempt.created_at, ChildAttempt.id)
        )
    )
    by_subject = {
        subject: {
            "done": sum(r.subject == subject for r in rows),
            "correct": sum(r.subject == subject and r.correct for r in rows),
        }
        for subject in (FRENCH, MATHS)
    }
    by_kind = Counter((r.subject, r.kind) for r in rows)
    good_kind = Counter((r.subject, r.kind) for r in rows if r.correct)
    last = {(r.subject, r.item): r.correct for r in rows}
    review = [item for (_, item), ok in last.items() if not ok]
    return {
        "done": len(rows),
        "correct": sum(r.correct for r in rows),
        "subjects": by_subject,
        "kinds": [
            {"subject": s, "kind": k, "done": count, "correct": good_kind[(s, k)]} for (s, k), count in by_kind.items()
        ],
        "toReview": review,
    }
