"""Depense dictee a Alexa : la categorie est retrouvee parmi celles de budget-foyer, jamais creee."""

import re
from datetime import date
from decimal import Decimal

import httpx

from app.sources import get_json
from app.textmatch import heard

LABEL_MAX = 160  # taille du libelle dans budget-foyer

# Mots courants qui ne sont pas des categories de budget-foyer, ranges sous un nom (ou une partie de nom) existant.
SYNONYMS = {"Loisirs": ["cadeau", "cadeaux"], "Alimentation": ["courses"], "Carburant": ["essence"]}


class UnknownCategory(Exception):
    """Aucune categorie de depense ne correspond ; `names` : celles qui existent, pretes a etre dites."""

    def __init__(self, names: list[str]):
        super().__init__("categorie inconnue")
        self.names = names


class NotConfirmed(Exception):
    """budget-foyer n'a pas confirme l'enregistrement : la depense a pu etre enregistree quand meme."""


def _parts(name: str) -> list[str]:
    """'Logement (credit/loyer)' -> le nom entier, puis 'Logement', 'credit', 'loyer'."""
    return [name, *(part.strip() for part in re.split(r"[/()]", name) if part.strip())]


def _synonyms(name: str) -> list[str]:
    return [word for part in _parts(name) for word in SYNONYMS.get(part, [])]


def _singular(text: str) -> str:
    """Sans article ni pluriel, qu'Alexa ajoute ou retire : 'les loisirs' -> 'loisir'."""
    return re.sub(r"^(les?|la|des?|du|l['’])\s*\b", "", text.strip(), flags=re.IGNORECASE).rstrip("s")


def _find(said: list[str], categories: list[dict]) -> dict | None:
    """Les vrais noms d'abord : une categorie "Cadeaux" creee plus tard l'emporterait sur le synonyme."""
    for names in (_parts, _synonyms):
        named = [(c, [_singular(n) for n in names(c["name"])]) for c in categories]
        named = [(c, words) for c, words in named if words]
        for text in said:
            found = heard(_singular(text), named, lambda item: item[1])
            if len(found) == 1:
                return found[0][0]
    return None


def spoken(name: str) -> str:
    """'Electricite / Gaz' -> 'Electricite et Gaz', 'Logement (credit/loyer)' -> 'Logement'."""
    return re.sub(r"\s*\(.*?\)", "", name).replace(" / ", " et ")


def add_expense(client: httpx.Client, base_url: str, today: date, amount: Decimal, said: list[str], source: str) -> str:
    """
    Enregistre la depense a la date du jour ; `said` : la categorie entendue, sous une ou plusieurs formes. Le lieu
    va dans le libelle de la ligne, comme a la saisie ("Carrefour"). Renvoie le nom de la categorie retenue.
    """
    categories = [c for c in get_json(client, f"{base_url}/api/categories") if c["type"] == "DEPENSE"]
    category = _find(said, categories)
    if category is None:
        raise UnknownCategory([spoken(c["name"]) for c in categories])
    line = {
        "year": today.year,
        "month": today.month,
        "day": today.day,
        "categoryId": category["id"],
        "label": source[:LABEL_MAX],
        "amount": str(amount),
    }
    try:
        client.post(f"{base_url}/api/transactions", json=line).raise_for_status()
    except httpx.HTTPError as e:
        raise NotConfirmed(f"{type(e).__name__} : {e}") from e
    return spoken(category["name"])
