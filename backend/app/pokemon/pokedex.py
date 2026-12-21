"""
Pokedex : le tableau de reference de tous les Pokemon de la base locale (stade, evolutions, statistiques, statut).
Une ligne par Pokemon ; le tri se fait a l'ecran.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Pokemon
from app.pokemon.labels import STATS, TYPES_FR

# Methode seule, tant que le detail (niveau, pierre precise...) n'a pas ete importe.
METHODS = {"stone": "Pierre d'évolution", "level": "Par niveau", "trade": "Échange", "happiness": "Bonheur"}
STAGES = {1: "Base", 2: "2e stade", 3: "3e stade"}


def _ids(*parts: int | range) -> frozenset[int]:
    return frozenset(i for part in parts for i in (part if isinstance(part, range) else [part]))


# Statuts d'apres le numero du Pokedex national, qui ne change jamais (la base ne les contient pas).
STATUSES = {
    # Les 9 premiers de chaque generation : trois familles de trois (la 5e commence par Victini, n° 494).
    "Starter": _ids(*(range(first, first + 9) for first in (1, 152, 252, 387, 495, 650, 722, 810, 906))),
    "Légendaire": _ids(
        144, 145, 146, 150, range(243, 246), 249, 250, range(377, 385), range(480, 489), range(638, 647),
        716, 717, 718, 772, 773, range(785, 793), 800, range(888, 893), range(894, 899), 905,
        range(1001, 1005), 1007, 1008, range(1014, 1018), 1024,
    ),
    "Fabuleux": _ids(
        151, 251, 385, 386, range(489, 495), 647, 648, 649, 719, 720, 721, 801, 802, 807, 808, 809, 893, 1025
    ),
    "Ultra-Chimère": _ids(range(793, 800), range(803, 807)),
    "Paradoxe": _ids(range(984, 996), 1005, 1006, 1009, 1010, range(1020, 1024)),
    "Pseudo-légendaire": _ids(149, 248, 373, 376, 445, 635, 706, 784, 887, 998),
    "Pikachu-like": _ids(25, 311, 312, 417, 587, 702, 777, 877, 921),
    "Fossile": _ids(
        range(138, 143), range(345, 349), range(408, 412), range(564, 568), range(696, 700), range(880, 884)
    ),
    "Bébé": _ids(172, 173, 174, 175, 236, 238, 239, 240, 298, 360, 406, 433, 438, 439, 440, 446, 447, 458, 848),
}  # fmt: skip


def status_of(dex: int) -> str:
    return next((label for label, ids in STATUSES.items() if dex in ids), "")


def _method(p: Pokemon) -> str:
    """Comment on obtient ce Pokemon depuis celui d'avant : 'Niveau 16', 'Pierre Eau', 'Échange'..."""
    if p.evolution_details:
        return p.evolution_details
    if p.evolution_methods is None:
        return "Pas encore importé"
    return " ou ".join(METHODS[m] for m in p.evolution_methods.split(",") if m in METHODS) or "Autre condition"


def _describe(evolved: list[Pokemon]) -> str:
    """Le nom n'est precise que s'il y a plusieurs evolutions possibles (Evoli)."""
    if len(evolved) == 1:
        return _method(evolved[0])
    return " ; ".join(f"{p.name_fr} : {_method(p)}" for p in evolved)


def table(session: Session) -> dict:
    """
    detailed : le detail des evolutions (niveaux) est importe. Évolution 1 = de la base au 2e stade, évolution 2 = du
    2e au 3e, pour la lignee du Pokemon : les memes sur les trois lignes d'une famille simple, et seulement sa propre
    branche pour un Pokemon deja evolue (Aquali n'affiche pas les autres evolutions d'Evoli).
    """
    everyone = list(session.scalars(select(Pokemon).order_by(Pokemon.id)))
    by_id = {p.id: p for p in everyone}
    children: dict[int, list[Pokemon]] = {}
    for p in everyone:
        if p.evolves_from in by_id:
            children.setdefault(p.evolves_from, []).append(p)

    def row(p: Pokemon) -> dict:
        line = [p]  # de la base jusqu'a ce Pokemon
        while line[0].evolves_from in by_id:
            line.insert(0, by_id[line[0].evolves_from])
        steps = [[q] for q in line[1:]]
        ahead = children.get(p.id, [])
        while ahead:
            steps.append(ahead)
            ahead = [c for q in ahead for c in children.get(q.id, [])]
        evolutions = [_describe(step) for step in steps[:2]] + ["", ""]
        stats = {column: getattr(p, column) for column in STATS}
        return {
            "id": p.id,
            "name": p.name_fr,
            "generation": p.generation,
            "stage": STAGES.get(len(line), f"{len(line)}e stade"),
            "type1": {"value": p.type1, "label": TYPES_FR.get(p.type1, p.type1)},
            "type2": TYPES_FR.get(p.type2, p.type2) if p.type2 else "",
            "evolution1": evolutions[0],
            "evolution2": evolutions[1],
            **stats,
            "average": round(sum(stats.values()) / len(stats), 1),
            "height": p.height / 10,  # metres
            "weight": p.weight / 10,  # kilos
            "status": status_of(p.id),
        }

    return {"detailed": any(p.evolution_details for p in everyone), "pokemon": [row(p) for p in everyone]}
