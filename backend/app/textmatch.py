"""Comparaison tolerante de textes saisis (quiz Pokemon, exercices d'apprentissage)."""

import re
import unicodedata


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
