import pytest

from app.sources.teams import find_team

FOOT = [
    {"id": 1, "name": "Olympique Lyonnais", "shortName": "Lyon"},
    {"id": 7, "name": "Lyon B"},
    {"id": 2, "name": "PSG"},
    {"id": 3, "name": "Real Madrid CF"},
    {"id": 4, "name": "Paris FC"},
    {"id": 5, "name": "Olympique de Marseille"},
    {"id": 6, "name": "FC Barcelona", "tla": "BAR"},
]


@pytest.mark.parametrize(
    ("followed", "expected"),
    [
        ("Paris Saint Germain", 2),  # alias connu
        ("Paris Saint-Germain", 2),
        ("paris sg", 2),
        ("Lyon", 1),  # nom court donne par l'appli, pas "Lyon B"
        ("OL", 1),
        ("Real Madrid", 3),  # memes mots, sans "CF"
        ("Marseile", 5),  # faute de frappe : alias "marseille" -> pas dans la liste, puis distance
        ("OM", 5),
        ("Barca", 6),
        ("BAR", 6),
        ("Paris FC", 4),
        ("Nantes", None),
        ("", None),
    ],
)
def test_equipe_retrouvee(followed, expected):
    found = find_team(followed, FOOT)
    assert (found or {}).get("id") == expected


def test_sigle_dans_les_deux_sens():
    assert find_team("PSG", [{"id": 1, "name": "Paris Saint-Germain"}])["id"] == 1
    assert find_team("Paris Saint Germain", [{"id": 1, "name": "P.S.G."}])["id"] == 1
    assert find_team("Karmine Corp", [{"id": 9, "name": "KC"}])["id"] == 9
