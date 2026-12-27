import json
import random

import pytest
from sqlalchemy import create_engine, inspect, text

from app import db
from app.models import QuizRound
from app.pokemon import grid, quiz
from tests.test_pokemon import ME, WIFE, mon, scores, start

TYPES = ["fire", "water", "grass", "rock"]


def big_dex():
    """120 Pokemon varies : familles de trois stades, types et statistiques qui se croisent."""
    dice = random.Random(1)
    dex = []
    for i in range(1, 121):
        stage = (i - 1) % 3
        type1, type2 = dice.sample(TYPES, 2)
        p = mon(
            i,
            f"Monstre{i:03d}",
            f"Monster{i:03d}",
            dice.choice([1, 2, 3]),
            type1,
            type2 if dice.random() < 0.5 else None,
            i - 1 if stage else None,
            **{column: dice.randrange(20, 150) for column in quiz.STATS},
        )
        p.evolution_methods = dice.choice(["stone", "level", "level,trade"]) if stage else ""
        dex.append(p)
    return dex


@pytest.fixture
def seeded(session, monkeypatch):
    session.add_all(big_dex())
    session.commit()
    monkeypatch.setattr(quiz, "rng", random.Random(7))


def play(client, round_, text_, cell):
    return client.post(f"/api/pokemon/rounds/{round_['id']}/answer", json={"answer": text_, "cell": cell})


def set_cells(session, round_, cells):
    """Impose les reponses valables, pour une partie previsible."""
    row = session.get(QuizRound, round_["id"])
    state = json.loads(row.state)
    state["cells"] = cells
    row.state = json.dumps(state)
    session.commit()


def distant_names(session):
    """Des noms sans voisin a une lettre : la tolerance aux fautes ne doit pas brouiller les tests."""
    words = ["Alakazam", "Bulbizarre", "Carapuce", "Dracaufeu", "Ectoplasma", "Florizarre", "Galopa", "Hypnomade"]
    words += ["Insecateur", "Joliflor", "Kangourex", "Leviator"]
    for p in quiz._all(session)[: len(words)]:
        p.name_fr = p.name_en = words[p.id - 1]
    session.commit()
    return dict(enumerate(words, start=1))


# ----- Criteres et tirage -----


def test_criteres():
    dex = [
        mon(1, "A", "A", 1, "fire", None, None, attack=120, speed=40),
        mon(2, "B", "B", 1, "fire", "rock", 1, attack=100),
        mon(3, "C", "C", 2, "water", None, 2),
        mon(4, "D", "D", 2, "water", None, None),
    ]
    dex[1].evolution_methods = "level,trade"
    dex[2].evolution_methods = "stone"
    dex[3].height, dex[3].weight = 20, 1000
    dex[0].height, dex[0].weight = 5, 50
    found = {c.label: set(c.ids) for c in grid.criteria(dex, dex)}
    assert found["Type Feu"] == {1, 2} and found["Type Roche"] == {2} and found["Double type"] == {2}
    assert found["Génération 2"] == {3, 4}
    assert found["Stade de base (évolue ensuite)"] == {1}
    assert found["Stade intermédiaire (a évolué et évolue encore)"] == {2}
    assert found["Stade final (a évolué)"] == {3}
    assert found["Sans évolution (ni avant, ni après)"] == {4}
    assert found["Obtenu avec une pierre d'évolution"] == {3}
    assert found["Obtenu en évoluant à un niveau précis"] == found["Obtenu par échange"] == {2}
    assert not [label for label in found if ":" in label]  # aucun seuil de statistique
    assert found["Mesure 2 m ou plus"] == found["Pèse 100 kg ou plus"] == {4}
    assert found["Mesure 50 cm ou moins"] == found["Pèse 5 kg ou moins"] == {1}
    # Un critere que tout le monde remplit n'apprend rien ; le stade tient compte de tout le Pokedex.
    assert "Génération 1" not in {c.label for c in grid.criteria(dex[:2], dex)}
    assert "Stade final (a évolué)" not in {c.label for c in grid.criteria(dex[:2], dex)}


def test_le_second_type_compte():
    # Fantominus : Spectre / Poison, 1,3 m et 0,1 kg (PokeAPI) : "Type Poison" oui, "50 cm ou moins" non.
    gastly = mon(92, "Fantominus", "Gastly", 1, "ghost", "poison")
    gastly.height, gastly.weight = 13, 1
    nidoran = mon(29, "Nidoran♀", "Nidoran♀", 1, "poison")
    pichu = mon(172, "Pichu", "Pichu", 2, "electric")
    pichu.height = 3
    dex = [nidoran, gastly, pichu]
    found = {c.label: set(c.ids) for c in grid.criteria(dex, dex)}
    assert found["Type Poison"] == {29, 92}
    assert found["Type Spectre"] == {92}
    assert found["Mesure 50 cm ou moins"] == {172}
    assert found["Pèse 5 kg ou moins"] == {92}


def test_grilles_toujours_jouables():
    dex = big_dex()
    families = {c.label: c.family for c in grid.criteria(dex, dex)}
    ids = {c.label: c.ids for c in grid.criteria(dex, dex)}
    seen = set()
    for seed in range(60):
        rows, cols, cells = grid.build(random.Random(seed), dex, dex)
        labels = rows + cols
        seen |= {families[label] for label in labels}
        assert len(set(labels)) == 6
        for label in labels:
            same = sum(families[other] == families[label] for other in labels)
            assert same <= grid.FAMILY_MAX.get(families[label], 1)
        assert cells == [sorted(ids[r] & ids[c]) for r in rows for c in cols]
        assert min(map(len, cells)) >= 1
        assert grid._fillable([frozenset(c) for c in cells])
    assert {"type", "typing", "generation", "stage", "method"} <= seen  # des criteres varies


def test_remplissage_possible():
    assert grid._fillable([frozenset({1, 2}), frozenset({1})])  # la premiere case cede le 1
    assert not grid._fillable([frozenset({1}), frozenset({1})])


def test_points_selon_la_rarete():
    assert [grid.points(n) for n in (1, 5, 6, 15, 40, 100, 101)] == [5, 5, 4, 4, 3, 2, 1]


def test_pokedex_trop_petit(client, session):
    session.add_all([mon(i, f"P{i}", f"P{i}", 1, "fire") for i in range(1, 6)])
    session.commit()
    r = client.post("/api/pokemon/rounds", json={"person": ME, "mode": "morpion"})
    assert r.status_code == 422
    assert r.json()["detail"] == "Pas assez de Pokémon pour construire une grille."


# ----- Partie -----


def test_partie_sans_reveler_les_reponses(client, session, seeded):
    r = start(client, "morpion")
    assert (r["kind"], r["label"]) == ("grid", "Pokémorpion")
    assert len(r["question"]["rows"]) == len(r["question"]["cols"]) == 3
    assert len(r["cells"]) == 9
    assert all(c["pokemon"] is None and c["possible"] is None and 1 <= c["points"] <= 5 for c in r["cells"])
    assert r["availableHints"] == [] and r["solution"] is None
    assert "answer" not in r and "Monstre" not in json.dumps(r)


def test_reponses_erreurs_et_unicite(client, session, seeded):
    names = distant_names(session)
    r = start(client, "morpion")
    set_cells(session, r, [[1, 2], [1, 3], [4], [5], [6], [7], [8], [9], [10]])

    r = play(client, r, names[4], 0).json()  # bon Pokemon, mauvaise case
    assert r["feedback"] == {"ok": False, "message": "Dracaufeu : non."}
    assert r["wrong"] == 1 and r["cells"][0]["points"] == 4 and r["cells"][1]["points"] == 5
    r = play(client, r, "Toto", 0).json()
    assert r["feedback"]["message"] == "Je ne connais pas « Toto »."
    assert r["wrong"] == 1

    r = play(client, r, "alakazan", 0).json()  # une faute de frappe
    assert r["feedback"] == {"ok": True, "message": "Alakazam : oui ! +4"}
    assert r["cells"][0]["pokemon"]["name"] == "Alakazam" and r["cells"][0]["points"] == 4

    r = play(client, r, "Alakazam", 1).json()  # valable ici aussi, mais deja utilise : refuse, sans penalite
    assert r["feedback"] == {"ok": False, "message": "Alakazam est déjà dans la grille."}
    assert r["wrong"] == 1 and r["cells"][1]["pokemon"] is None and r["cells"][1]["points"] == 5

    assert play(client, r, "Carapuce", 0).status_code == 409  # case deja remplie
    assert play(client, r, "Carapuce", None).status_code == 409  # pas de case
    assert play(client, r, "Carapuce", 9).status_code == 422

    for cell, dex in enumerate([3, 4, 5, 6, 7, 8, 9, 10], start=1):
        r = play(client, r, names[dex], cell).json()
    assert r["finished"] and r["feedback"]["message"] == "Grille complète, bravo !"
    assert r["points"] == 4 + 8 * 5
    assert r["cells"][0]["possible"] == 2  # combien, pas lesquels
    assert scores(client)["morpion"] == (44, 1, 44)
    assert scores(client, WIFE)["morpion"] == (0, 0, 0)


def test_une_case_garde_au_moins_un_point(client, session, seeded):
    names = distant_names(session)
    r = start(client, "morpion")
    set_cells(session, r, [[1], [2], [3], [4], [5], [6], [7], [8], [9]])
    for _ in range(7):
        r = play(client, r, names[2], 0).json()
    assert r["cells"][0]["points"] == 1 and not r["finished"]


def test_arreter_garde_les_points_sans_solution(client, session, seeded):
    names = distant_names(session)
    r = start(client, "morpion")
    set_cells(session, r, [[1], [2], [3], [4], [5], [6], [7], [8], [9]])
    play(client, r, names[1], 0)
    r = client.post(f"/api/pokemon/rounds/{r['id']}/finish").json()
    assert r["finished"] and r["points"] == 5
    assert r["solution"] == [] and r["cells"][1]["pokemon"] is None
    assert "Bulbizarre" not in json.dumps(r)


def test_colonne_ajoutee_a_une_base_existante(tmp_path):
    url = f"sqlite:///{tmp_path / 'ancienne.db'}"
    engine = db.init_engine(url)
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE pokemon DROP COLUMN evolution_methods"))
        conn.execute(text("ALTER TABLE pokemon DROP COLUMN evolution_details"))
    engine.dispose()
    db.init_engine(url).dispose()
    check = create_engine(url)
    columns = {c["name"] for c in inspect(check).get_columns("pokemon")}
    assert {"evolution_methods", "evolution_details"} <= columns
    check.dispose()
