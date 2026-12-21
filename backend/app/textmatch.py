"""Comparaison tolerante de textes saisis (quiz Pokemon, exercices d'apprentissage) ou entendus (Alexa)."""

import re
import unicodedata
from collections.abc import Callable, Iterable

# Ecritures differentes d'un meme son : "Djokovitch" et "Djokovic", "Roublev" et "Rublev", "Alcarasse" et "Alcaraz".
_SOUNDS = [
    ("tch", "c"), ("ph", "f"), ("h", ""), ("ou", "u"), ("oo", "u"), ("ck", "k"), ("c", "k"), ("q", "k"),
    ("x", "ks"), ("z", "s"), ("w", "v"), ("v", "f"), ("y", "i"),
]  # fmt: skip


def distance(a: str, b: str) -> int:
    """Distance de Levenshtein (petits mots : pas besoin de plus rapide)."""
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, start=1):
        current = [i]
        for j, cb in enumerate(b, start=1):
            current.append(min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (ca != cb)))
        previous = current
    return previous[-1]


def normalize(text: str) -> str:
    """'¿Cómo estás?' -> 'como estas', "I'm fine!" -> 'im fine' : sans accents, ponctuation ni majuscules."""
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().casefold()
    text = re.sub(r"['’`]", "", text)
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return text.strip()


def sound(text: str) -> str:
    text = normalize(text).replace(" ", "")
    for written, heard in _SOUNDS:
        text = text.replace(written, heard)
    return re.sub(r"(.)\1+", r"\1", text).rstrip("e")


def heard[T](said: str, items: list[T], names: Callable[[T], Iterable[str]]) -> list[T]:
    """
    Les elements dont un nom se prononce comme le mot entendu, sinon les plus proches a une petite difference pres
    (mots d'au moins 7 lettres : "Nadal" ne doit pas devenir "Nagal").
    """
    key = sound(said)
    if not key:
        return []
    gaps = [(min(distance(key, sound(n)) for n in names(item)), item) for item in items]
    best = min((gap for gap, _ in gaps), default=99)
    allowed = len(key) // 5 if len(key) >= 7 else 0
    return [item for gap, item in gaps if gap == best] if best <= allowed else []


def nice(text: str) -> str:
    """Noms ecrits en capitales, qu'Alexa pourrait epeler : "O'CONNELL" -> "O'Connell"."""
    return re.sub(r"(?<![\w'])([od]')?\w", lambda m: m[0].upper(), text.lower())
