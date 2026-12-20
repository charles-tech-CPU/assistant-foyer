"""
Pokemorpion : une grille 3x3 dont chaque ligne et chaque colonne porte un critere (type, generation, stade ou
methode d'evolution, statistique, taille, poids). Ce module tire les criteres et calcule, pour chaque case, les
Pokemon valables ; la partie elle-meme (reponses, points) est geree par quiz.py.

Une grille n'est gardee que si chaque case a plusieurs reponses et si les 9 cases peuvent etre remplies avec
9 Pokemon differents.
"""

import random
from dataclasses import dataclass

from app.models import Pokemon
from app.pokemon.labels import STATS, TYPES_FR

SIZE = 3
CELLS = SIZE * SIZE
MIN_ANSWERS = (4, 2, 1)  # reponses par case : on vise 4, moins si le Pokedex choisi est trop petit
ATTEMPTS = 300  # tirages de lignes pour chaque palier

STAT_THRESHOLDS = {"min": (100, 120), "max": (50, 40)}
# Points d'une case selon le nombre de Pokemon valables : plus c'est rare, plus ca vaut.
RARITY = ((5, 5), (15, 4), (40, 3), (100, 2))
METHODS = {
    "stone": "Obtenu avec une pierre d'évolution",
    "level": "Obtenu en évoluant à un niveau précis",
    "trade": "Obtenu par échange",
    "happiness": "Obtenu grâce au bonheur ou à l'affection",
}
# Combien de criteres d'une meme famille dans une grille (1 par defaut : pas deux seuils d'une meme statistique)
FAMILY_MAX = {"type": 3, "generation": 2, "stage": 2}
# Poids du tirage : chaque statistique est une famille, sans cela elles prendraient presque toute la grille.
FAMILY_WEIGHT = {"type": 8, "generation": 4, "stage": 4, "method": 4}


@dataclass(frozen=True)
class Criterion:
    family: str
    label: str
    ids: frozenset[int]


def points(count: int) -> int:
    """Valeur d'une case qui a `count` Pokemon valables."""
    return next((value for limit, value in RARITY if count <= limit), 1)


def _stage(p: Pokemon, parents: set[int]) -> str:
    if p.evolves_from:
        return "Stade intermédiaire (a évolué et évolue encore)" if p.id in parents else "Stade final (a évolué)"
    return "Stade de base (évolue ensuite)" if p.id in parents else "Sans évolution (ni avant, ni après)"


def criteria(pool: list[Pokemon], everyone: list[Pokemon]) -> list[Criterion]:
    """Tous les criteres possibles, avec les Pokemon de `pool` qui les remplissent (jamais aucun, jamais tous)."""
    parents = {p.evolves_from for p in everyone if p.evolves_from}
    groups: dict[tuple[str, str], set[int]] = {}

    def add(family: str, label: str, p: Pokemon) -> None:
        groups.setdefault((family, label), set()).add(p.id)

    for p in pool:
        for t in {p.type1, p.type2} - {None}:
            add("type", f"Type {TYPES_FR.get(t, t)}", p)
        add("typing", "Double type" if p.type2 else "Un seul type", p)
        add("generation", f"Génération {p.generation}", p)
        add("stage", _stage(p, parents), p)
        for method in (p.evolution_methods or "").split(","):
            if method in METHODS:
                add("method", METHODS[method], p)
        for column, name in STATS.items():
            value = getattr(p, column)
            for limit in STAT_THRESHOLDS["min"]:
                if value >= limit:
                    add(column, f"{name} : {limit} ou plus", p)
            for limit in STAT_THRESHOLDS["max"]:
                if value <= limit:
                    add(column, f"{name} : {limit} ou moins", p)
        # Taille en decimetres, poids en hectogrammes
        if p.height >= 20:
            add("height", "Mesure 2 m ou plus", p)
        if p.height <= 5:
            add("height", "Mesure 50 cm ou moins", p)
        if p.weight >= 1000:
            add("weight", "Pèse 100 kg ou plus", p)
        if p.weight <= 50:
            add("weight", "Pèse 5 kg ou moins", p)
    return [Criterion(f, label, frozenset(ids)) for (f, label), ids in sorted(groups.items()) if len(ids) < len(pool)]


def _fillable(cells: list[frozenset[int]]) -> bool:
    """Peut-on donner un Pokemon different a chaque case ? (couplage : on deplace les cases deja servies)"""
    owner: dict[int, int] = {}

    def place(cell: int, seen: set[int]) -> bool:
        for p in cells[cell] - seen:
            seen.add(p)
            if p not in owner or place(owner[p], seen):
                owner[p] = cell
                return True
        return False

    return all(place(cell, set()) for cell in range(len(cells)))


def _draw(
    rng: random.Random, available: list[Criterion], used: list[Criterion], rows: list[Criterion], minimum: int
) -> Criterion | None:
    """Un critere au hasard (la famille d'abord), compatible avec la grille deja tiree et avec chaque ligne."""
    by_family: dict[str, list[Criterion]] = {}
    for c in available:
        if c in used or sum(u.family == c.family for u in used) >= FAMILY_MAX.get(c.family, 1):
            continue
        # Ni case trop pauvre, ni critere qui en implique un autre (la case ne poserait plus qu'une seule question)
        if all(len(c.ids & r.ids) >= minimum and not (c.ids <= r.ids or r.ids <= c.ids) for r in rows):
            by_family.setdefault(c.family, []).append(c)
    if not by_family:
        return None
    families = list(by_family)
    family = rng.choices(families, weights=[FAMILY_WEIGHT.get(f, 1) for f in families])[0]
    return rng.choice(by_family[family])


def build(
    rng: random.Random, pool: list[Pokemon], everyone: list[Pokemon]
) -> tuple[list[str], list[str], list[list[int]]] | None:
    """(criteres des lignes, criteres des colonnes, Pokemon valables des 9 cases ligne par ligne), ou None."""
    available = criteria(pool, everyone)
    for minimum in MIN_ANSWERS:
        for _attempt in range(ATTEMPTS):
            used: list[Criterion] = []
            while len(used) < 2 * SIZE:
                # Les lignes sont libres ; chaque colonne doit croiser les trois lignes.
                drawn = _draw(rng, available, used, used[:SIZE] if len(used) >= SIZE else [], minimum)
                if drawn is None:
                    break
                used.append(drawn)
            if len(used) < 2 * SIZE:
                continue
            rows, cols = used[:SIZE], used[SIZE:]
            cells = [r.ids & c.ids for r in rows for c in cols]
            if _fillable(cells):
                return [r.label for r in rows], [c.label for c in cols], [sorted(c) for c in cells]
    return None
