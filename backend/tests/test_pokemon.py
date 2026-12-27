import json
from datetime import timedelta

import httpx
import pytest

from app.models import Pokemon, QuizRound
from app.pokemon import importer, quiz
from app.pokemon import pokedex as dex_table
from tests.conftest import NOW

ME, WIFE = 1, 2
API = "https://pokeapi.co/api/v2"


def mon(dex, fr, en, gen, type1, type2=None, evolves_from=None, **stats):
    base = {"hp": 50, "attack": 50, "defense": 50, "sp_attack": 50, "sp_defense": 50, "speed": 50}
    return Pokemon(
        id=dex,
        name_fr=fr,
        name_en=en,
        generation=gen,
        type1=type1,
        type2=type2,
        **{**base, **stats},
        height=10,
        weight=100,
        image_url=f"https://img/{dex}.png",
        evolves_from=evolves_from,
        chain_id=1,
        imported_at=NOW.replace(tzinfo=None),
    )


POKEDEX = [
    (1, "Bulbizarre", "Bulbasaur", 1, "grass", "poison", None, {"hp": 45, "attack": 49}),
    (2, "Herbizarre", "Ivysaur", 1, "grass", "poison", 1, {"hp": 60, "attack": 62}),
    (3, "Florizarre", "Venusaur", 1, "grass", "poison", 2, {"hp": 80}),
    (4, "Salamèche", "Charmander", 1, "fire", None, None, {}),
    (5, "Reptincel", "Charmeleon", 1, "fire", None, 4, {}),
    (6, "Dracaufeu", "Charizard", 1, "fire", "flying", 5, {}),
    (7, "Carapuce", "Squirtle", 1, "water", None, None, {}),
    (25, "Pikachu", "Pikachu", 1, "electric", None, 172, {}),
    (29, "Nidoran♀", "Nidoran♀", 1, "poison", None, None, {}),
    (32, "Nidoran♂", "Nidoran♂", 1, "poison", None, None, {}),
    (122, "M. Mime", "Mr. Mime", 1, "psychic", "fairy", None, {}),
    (133, "Évoli", "Eevee", 1, "normal", None, None, {}),
    (134, "Aquali", "Vaporeon", 1, "water", None, 133, {}),
    (135, "Voltali", "Jolteon", 1, "electric", None, 133, {}),
    (172, "Pichu", "Pichu", 2, "electric", None, None, {}),
]


class FakeRng:
    """Tirage previsible : choice prend l'element `index`, random() renvoie `roll`, pas de melange."""

    def __init__(self, index=0, roll=0.0):
        self.index, self.roll = index, roll

    def choice(self, seq):
        return list(seq)[self.index % len(seq)]

    def random(self):
        return self.roll

    def sample(self, seq, k):
        return list(seq)[:k]

    def shuffle(self, seq):
        pass


@pytest.fixture
def pokedex(session):
    for dex, fr, en, gen, t1, t2, parent, stats in POKEDEX:
        session.add(mon(dex, fr, en, gen, t1, t2, parent, **stats))
    session.commit()


@pytest.fixture
def pick(monkeypatch):
    def set_rng(index=0, roll=0.0):
        monkeypatch.setattr(quiz, "rng", FakeRng(index, roll))

    set_rng()
    return set_rng


def start(client, mode, person=ME, **options):
    r = client.post("/api/pokemon/rounds", json={"person": person, "mode": mode, **options})
    assert r.status_code == 201, r.text
    return r.json()


def answer(client, round_, text):
    r = client.post(f"/api/pokemon/rounds/{round_['id']}/answer", json={"answer": text})
    assert r.status_code == 200, r.text
    return r.json()


def hint(client, round_, kind):
    r = client.post(f"/api/pokemon/rounds/{round_['id']}/hint", json={"kind": kind})
    assert r.status_code == 200, r.text
    return r.json()


def scores(client, person=ME):
    rows = client.get("/api/pokemon/scores", params={"person": person}).json()
    return {r["mode"]: (r["points"], r["played"], r["best"]) for r in rows}


# ----- Noms -----


def test_reconnaissance_des_noms(session, pokedex):
    everyone = quiz._all(session)
    assert quiz.recognize("salameche", everyone) == [4]
    assert quiz.recognize("Charmander", everyone) == [4]  # anglais
    assert quiz.recognize("Salamche", everyone) == [4]  # une faute
    assert quiz.recognize("Salmche", everyone) == []  # deux fautes
    assert quiz.recognize("mmime", everyone) == quiz.recognize("Mr Mime", everyone) == [122]
    assert quiz.recognize("Nidoran♂", everyone) == [32]
    assert quiz.recognize("Nidoran", everyone) == [29, 32]  # sans le symbole : les deux (une lettre d'ecart)
    assert quiz.recognize("Pichi", everyone) == [172]  # 5 lettres : une faute toleree
    assert quiz.recognize("Pika", everyone) == []  # 4 lettres : pas de faute toleree
    assert quiz.recognize("", everyone) == []
    # Faute de frappe : d'abord parmi les reponses attendues.
    assert quiz.recognize("Herbizare", everyone, {2}) == [2]


def test_statut_et_modes(client, pokedex):
    st = client.get("/api/pokemon/status").json()
    assert st["count"] == 15
    assert st["generations"] == [1, 2]
    assert st["types"][1] == {"value": "fire", "label": "Feu"}
    modes = client.get("/api/pokemon/modes").json()
    assert [m["key"] for m in modes] == [
        "qui",
        "types",
        "generation",
        "numero",
        "citer",
        "draft",
        "compare",
        "evolution",
        "intrus",
        "fort",
        "devine",
        "tout",
        "morpion",
    ]
    assert modes[0]["hints"][0] == {"kind": "image", "label": "Image en couleur"}


# ----- Modes -----


def test_qui_est_ce(client, pokedex, pick):
    r = start(client, "qui", generation=1)
    assert r["question"] == {"prompt": "Qui est-ce ?", "imageUrl": "https://img/1.png", "silhouette": True}
    assert r["solution"] is None  # la reponse reste cachee
    assert [h["kind"] for h in r["availableHints"]] == ["image", "types", "number", "generation"]

    r = answer(client, r, "Carapuce")
    assert r["feedback"] == {"ok": False, "message": "Non, ce n'est pas Carapuce."}
    r = answer(client, r, "Toto")
    assert r["feedback"]["message"] == "Je ne connais pas « Toto »."
    assert r["wrong"] == 1  # un nom inconnu ne compte pas comme erreur

    r = hint(client, r, "types")
    assert r["hints"] == [{"kind": "types", "label": "Type(s)", "value": "Plante / Poison"}]
    assert "types" not in [h["kind"] for h in r["availableHints"]]
    assert client.post(f"/api/pokemon/rounds/{r['id']}/hint", json={"kind": "types"}).status_code == 409

    r = answer(client, r, "bulbizare")  # une faute
    assert r["finished"]
    assert r["points"] == 3  # 5 - 1 indice - 1 erreur
    assert r["solution"][0]["name"] == "Bulbizarre"
    assert client.post(f"/api/pokemon/rounds/{r['id']}/answer", json={"answer": "x"}).status_code == 409
    assert scores(client)["qui"] == (3, 1, 3)
    assert scores(client, WIFE)["qui"] == (0, 0, 0)  # score par personne


def test_trop_d_erreurs_et_abandon(client, pokedex, pick):
    r = start(client, "qui", generation=1)
    for name in ("Carapuce", "Pikachu", "Évoli"):
        r = answer(client, r, name)
    assert r["finished"] and r["points"] == 0

    r = start(client, "qui")
    r = client.post(f"/api/pokemon/rounds/{r['id']}/finish").json()
    assert r["finished"] and r["points"] == 0
    assert r["solution"][0]["name"] == "Bulbizarre"
    assert scores(client)["qui"] == (0, 2, 0)


def test_devine_les_stats(client, pokedex, pick):
    # Tirage : les 6 premiers du Pokedex. Bulbizarre (PV 45, Attaque 49, le reste a 50), Herbizarre (Attaque 62),
    # Florizarre (PV 80), puis Salameche, Reptincel et Dracaufeu (tout a 50).
    r = start(client, "draft", generation=1)
    q = r["question"]
    assert q["prompt"] == "Tour 1 / 6 : quelle est la statistique la plus haute de Bulbizarre ?"
    assert (q["name"], q["types"], q["imageUrl"]) == ("Bulbizarre", ["Plante", "Poison"], "https://img/1.png")
    assert [(c["key"], c["used"]) for c in q["choices"]][:2] == [("hp", False), ("attack", False)]
    assert r["turns"] == [] and r["solution"] is None

    r = answer(client, r, "hp")  # rate : 45, la plus basse
    assert r["question"]["name"] == "Herbizarre"
    assert [c["key"] for c in r["question"]["choices"] if c["used"]] == ["hp"]
    # Rien ne trahit le verdict avant la fin.
    assert r["turns"] == [{**r["turns"][0], "stat": "hp", "statLabel": "PV"}] and "ok" not in r["turns"][0]
    assert r["feedback"]["message"] == "PV pour Bulbizarre : noté."
    # Une statistique deja attribuee n'est plus proposable.
    assert client.post(f"/api/pokemon/rounds/{r['id']}/answer", json={"answer": "hp"}).status_code == 409
    assert client.post(f"/api/pokemon/rounds/{r['id']}/answer", json={"answer": "x"}).status_code == 409

    r = answer(client, r, "attack")  # Herbizarre : Attaque 62, bien vu
    assert r["question"]["prompt"].startswith("Tour 3 / 6")
    for stat in ("defense", "sp_attack", "sp_defense"):  # Florizarre : PV 80, rate ; puis egalites a 50 : bien vus
        r = answer(client, r, stat)
    assert not r["finished"] and r["question"]["name"] == "Dracaufeu"
    r = answer(client, r, "speed")
    assert r["finished"] and r["points"] == 4
    assert r["feedback"]["message"] == "4 / 6 bien vus."
    assert r["question"] == {"prompt": "Ta statistique était-elle la plus haute de chaque Pokémon ?"}
    assert [(t["name"], t["stat"], t["ok"]) for t in r["turns"]] == [
        ("Bulbizarre", "hp", False),
        ("Herbizarre", "attack", True),
        ("Florizarre", "defense", False),
        ("Salamèche", "sp_attack", True),
        ("Reptincel", "sp_defense", True),
        ("Dracaufeu", "speed", True),
    ]
    assert r["turns"][0]["value"] == 45
    assert r["turns"][2]["best"] == [{"label": "PV", "value": 80}]
    assert scores(client)["draft"] == (4, 1, 4)


def test_devine_les_stats_pokedex_trop_petit(client, pokedex, pick):
    r = client.post("/api/pokemon/rounds", json={"person": ME, "mode": "draft", "generation": 2})
    assert r.status_code == 422


def test_numero_dans_les_deux_sens(client, pokedex, pick):
    pick(index=7, roll=0.0)  # Pikachu, numero -> nom
    r = start(client, "numero")
    assert r["question"]["prompt"] == "Quel Pokémon porte le numéro 25 ?"
    assert r["kind"] == "single"
    assert answer(client, r, "pikachu")["points"] == 3

    pick(index=7, roll=0.9)  # nom -> numero
    r = start(client, "numero")
    assert r["kind"] == "number"
    assert r["question"]["prompt"] == "Quel est le numéro de Pikachu dans le Pokédex ?"
    assert answer(client, r, "dix")["feedback"]["message"] == "Donne un numéro."
    assert answer(client, r, "10")["feedback"]["message"] == "Non, c'est plus grand que 10."
    assert answer(client, r, "30")["feedback"]["message"] == "Non, c'est plus petit que 30."
    r = answer(client, r, "25")
    assert r["points"] == 2  # 3 - 2 erreurs / 2

    r = start(client, "numero")
    for guess in ("1", "2", "3", "4", "5"):
        r = answer(client, r, guess)
    assert r["finished"] and r["points"] == 0 and r["maxWrong"] == 5


def test_double_type(client, pokedex, pick):
    pick(index=1)  # (grass, poison)
    r = start(client, "types", generation=1)
    assert r["question"]["prompt"] == ("Génération 1 : quels Pokémon sont de type 1 Plante et de type 2 Poison ?")
    assert r["question"]["count"] == 3
    r = answer(client, r, "Bulbizarre")
    assert r["feedback"] == {"ok": True, "message": "Bulbizarre : oui !"}
    assert answer(client, r, "bulbizarre")["feedback"]["message"] == "Déjà trouvé."
    r = answer(client, r, "Pikachu")
    assert (r["wrong"], r["feedback"]["message"]) == (1, "Pikachu : non.")
    r = hint(client, r, "number")  # le plus petit numero restant
    assert r["hints"][-1]["value"] == 2
    r = hint(client, r, "number")  # repetable dans un mode liste
    assert [h["kind"] for h in r["availableHints"]] == ["number", "silhouette"]
    r = answer(client, r, "Herbizare")
    r = answer(client, r, "Venusaur")
    assert r["finished"]
    assert r["feedback"]["message"] == "Tu les as tous trouvés, bravo !"
    assert r["points"] == 1  # 3 trouves - 2 indices
    assert [p["name"] for p in r["found"]] == ["Bulbizarre", "Herbizarre", "Florizarre"]


def test_toute_une_generation(client, pokedex, pick):
    r = start(client, "generation", generation=2)
    assert r["question"] == {
        "prompt": "Cite tous les Pokémon de la génération 2.",
        "generation": 2,
        "count": 1,
        "dex": [172],
    }
    r = client.post(f"/api/pokemon/rounds/{r['id']}/finish").json()  # rien trouve
    assert r["points"] == 0
    assert [p["name"] for p in r["solution"]] == ["Pichu"]

    r = start(client, "generation", generation=1)
    assert r["question"]["dex"] == [1, 2, 3, 4, 5, 6, 7, 25, 29, 32, 122, 133, 134, 135]  # ordre du Pokedex
    answer(client, r, "Pikachu")
    r = answer(client, r, "Carapuce")
    r = client.post(f"/api/pokemon/rounds/{r['id']}/finish").json()
    assert r["points"] == 2
    assert scores(client)["generation"] == (2, 2, 2)


def test_generation_reprise_et_terminee(client, pokedex, pick):
    r = start(client, "generation", generations=[2])
    assert r["resumed"] is True
    # Plus tard : la meme generation reprend la ou on en etait ; une autre repart de zero.
    assert start(client, "generation", generations=[2])["id"] == r["id"]
    other = start(client, "generation", generations=[1, 2])
    assert other["id"] != r["id"]
    assert start(client, "generation", generations=[1, 2])["id"] == other["id"]
    assert start(client, "generation", person=WIFE, generations=[2])["id"] != r["id"]  # chacun sa partie

    r = answer(client, r, "Pichu")  # le seul Pokemon de la generation 2
    assert r["finished"] is True
    assert r["complete"] is True
    assert r["feedback"]["message"] == "🎉 Génération 2 terminée : les 1 Pokémon sont trouvés, bravo !"
    assert start(client, "generation", generations=[2])["id"] != r["id"]  # finie : la suivante est neuve


def test_indices_de_la_grille(client, pokedex, pick):
    r = start(client, "generation", generation=1)
    hints = r["dexHints"]
    assert hints["1"] == {"stage": "Base", "types": ["Plante", "Poison"]}  # type 1 puis type 2, dans l'ordre
    assert hints["5"] == {"stage": "Évolution 1", "types": ["Feu"]}  # un seul type : pas de type 2
    assert hints["6"] == {"stage": "Évolution 2", "types": ["Feu", "Vol"]}
    assert hints["25"]["stage"] == "Évolution 1"  # Pikachu vient de Pichu
    r = answer(client, r, "Salamèche")
    assert "4" not in r["dexHints"]  # trouve : plus besoin d'indice
    assert "dexHints" not in start(client, "qui")  # seulement les grilles du Pokedex


def test_plusieurs_generations_cochees(client, pokedex, pick):
    r = start(client, "generation", generations=[2, 1])
    assert r["question"]["prompt"] == "Cite tous les Pokémon de toutes les générations."
    assert r["question"]["generations"] == [1, 2]
    assert r["question"]["dex"] == [1, 2, 3, 4, 5, 6, 7, 25, 29, 32, 122, 133, 134, 135, 172]  # une seule grille
    answer(client, r, "Pichu")
    r = answer(client, r, "Pikachu")
    assert len(r["found"]) == 2

    one = start(client, "generation", generations=[2])  # une seule cochee : comme avant
    expected = {"prompt": "Cite tous les Pokémon de la génération 2.", "generation": 2, "count": 1, "dex": [172]}
    assert one["question"] == expected

    bad = client.post("/api/pokemon/rounds", json={"person": ME, "mode": "generation", "generations": [1, 9]})
    assert bad.status_code == 422  # generation 9 pas importee


def test_libelle_des_generations_cochees():
    from app.pokemon.quiz import _gens_label

    every = list(range(1, 10))
    assert _gens_label([1, 3, 5], every) == "des générations 1, 3 et 5"
    assert _gens_label([4], every) == "de la génération 4"
    assert _gens_label(every, every) == "de toutes les générations"


def test_tout_un_type_sans_chrono(client, pokedex, pick, clock):
    r = start(client, "citer", type="poison")
    assert r["question"] == {"prompt": "Cite tous les Pokémon de type Poison !", "count": 5}  # type 1 ou type 2
    assert r["deadline"] is None and r["maxWrong"] is None
    answer(client, r, "Bulbizarre")  # Plante / Poison : le second type compte
    clock["now"] = NOW + timedelta(hours=2)  # pas de chrono
    for name in ("Carapuce", "Évoli", "Salamèche", "Pikachu"):  # ni de limite d'erreurs
        r = answer(client, r, name)
    assert not r["finished"] and r["wrong"] == 4
    for name in ("Herbizarre", "Florizarre", "Nidoran♀", "Nidoran♂"):
        r = answer(client, r, name)
    assert r["finished"] and r["points"] == 5
    assert r["feedback"]["message"] == "Tu les as tous trouvés, bravo !"


def test_ancienne_partie_chronometree_close(client, session, pokedex, pick, clock):
    r = start(client, "citer", type="electric")
    round_ = session.get(QuizRound, r["id"])
    state = json.loads(round_.state)
    state["deadline"] = "2027-01-19T06:01:30"  # partie lancee avant la suppression du chrono
    round_.state = json.dumps(state)
    session.commit()
    clock["now"] = NOW + timedelta(minutes=5)
    assert client.get(f"/api/pokemon/rounds/{r['id']}").json()["finished"]


def test_duel_de_stats(client, pokedex, pick):
    r = start(client, "compare", generation=1)  # PV : Bulbizarre 45, Herbizarre 60
    assert r["question"]["prompt"] == "Lequel a le plus de PV ?"
    assert [c["key"] for c in r["question"]["choices"]] == ["a", "b"]
    r = answer(client, r, "b")
    assert r["finished"] and r["points"] == 1
    assert r["values"] == {"a": "45", "b": "60"}

    r = start(client, "compare", generation=1)
    assert answer(client, r, "a")["points"] == 0


def test_point_fort(client, pokedex, pick):
    pick(1)  # Herbizarre : Attaque 62, la plus haute
    r = start(client, "fort", generation=1)
    q = r["question"]
    assert q["prompt"] == "Quel est le point fort de Herbizarre ?"
    assert (q["name"], q["types"]) == ("Herbizarre", ["Plante", "Poison"])
    assert q["imageUrl"] == "https://img/2.png"
    assert [(c["key"], c["name"]) for c in q["choices"]] == [
        ("hp", "PV"),
        ("attack", "Attaque"),
        ("defense", "Défense"),
        ("sp_attack", "Attaque Spéciale"),
        ("sp_defense", "Défense Spéciale"),
        ("speed", "Vitesse"),
    ]
    # Rien ne trahit la reponse avant la fin : ni les stats, ni la bonne proposition.
    assert ("values" not in r, "right" not in r, r["availableHints"]) == (True, True, [])
    r = answer(client, r, "hp")
    assert (r["finished"], r["points"], r["feedback"]["ok"]) == (True, 0, False)
    assert (r["right"], r["picked"]) == (["attack"], "hp")
    assert r["values"] == {
        "hp": "60", "attack": "62", "defense": "50", "sp_attack": "50", "sp_defense": "50", "speed": "50"
    }  # fmt: skip

    pick(1)
    r = answer(client, start(client, "fort", generation=1), "attack")
    assert (r["points"], r["feedback"]["message"]) == (2, "Bravo !")

    # Egalite au sommet (Bulbizarre : Defense, Attaque Spe, Defense Spe et Vitesse a 50) : chacune compte.
    pick(0)
    r = answer(client, start(client, "fort", generation=1), "speed")
    assert (r["points"], r["right"]) == (2, ["defense", "sp_attack", "sp_defense", "speed"])
    assert scores(client)["fort"] == (4, 3, 2)
    assert client.post(f"/api/pokemon/rounds/{r['id']}/answer", json={"answer": "hp"}).status_code == 409


def test_devine_le(client, session, pokedex, pick):
    salameche = session.get(Pokemon, 4)
    salameche.height, salameche.weight = 6, 85
    session.commit()
    r = start(client, "devine", generation=1)  # secret : Bulbizarre (Plante/Poison, gen 1, total 294)
    assert (r["kind"], r["maxWrong"], r["guesses"], r["availableHints"]) == ("guess", 8, [], [])
    assert r["question"]["prompt"] == "Devine le Pokémon secret de la génération 1 !"

    r = answer(client, r, "Salamèche")
    guess = r["guesses"][0]
    assert (guess["name"], guess["types"], guess["generation"]) == ("Salamèche", ["Feu"], 1)
    assert (guess["height"], guess["weight"], guess["total"]) == ("0.6 m", "8.5 kg", 300)
    assert (guess["type1"], guess["type2"], guess["stage"]) == ("Feu", None, "Base")
    assert guess["match"] == {
        "types": "none", "type1": "none", "type2": None, "stage": "equal",
        "generation": "equal", "height": "higher", "weight": "higher", "total": "lower"
    }  # fmt: skip
    assert (r["wrong"], r["feedback"]["message"], r["finished"]) == (1, "Non, ce n'est pas Salamèche.", False)
    # La reponse reste cachee tant que la partie dure.
    assert r["solution"] is None and r["found"] == []

    # Nidoran♀ (Poison) : son type 1 est le type 2 du secret, a l'autre emplacement
    nidoran = answer(client, r, "Nidoran♀")["guesses"][-1]["match"]
    assert (nidoran["types"], nidoran["type1"], nidoran["type2"]) == ("partial", "partial", None)
    herbizarre = answer(client, r, "Herbizarre")["guesses"][-1]
    assert herbizarre["stage"] == "Évolution 1"
    assert herbizarre["match"] == {
        "types": "exact", "type1": "exact", "type2": "exact", "stage": "lower",  # secret moins evolue
        "generation": "equal", "height": "equal", "weight": "equal", "total": "lower"
    }  # fmt: skip
    assert answer(client, r, "Pichu")["guesses"][-1]["match"]["generation"] == "lower"  # secret plus ancien
    # Nom inconnu ou deja propose : pas compte comme un essai.
    assert answer(client, r, "Zorglub")["feedback"]["message"] == "Je ne connais pas « Zorglub »."
    r = answer(client, r, "pichu")
    assert (r["feedback"]["message"], r["wrong"], len(r["guesses"])) == ("Déjà proposé.", 4, 4)

    r = answer(client, r, "Bulbizare")  # une faute toleree
    assert (r["finished"], r["points"], r["feedback"]["ok"]) == (True, 4, True)  # 8 - 4 erreurs
    assert r["guesses"][-1]["match"] == {
        "types": "exact", "type1": "exact", "type2": "exact", "stage": "equal",
        "generation": "equal", "height": "equal", "weight": "equal", "total": "equal"
    }  # fmt: skip
    assert [p["name"] for p in r["solution"]] == ["Bulbizarre"]


def test_devine_le_essais_epuises(client, pokedex, pick):
    r = start(client, "devine")
    for name in ["Herbizarre", "Florizarre", "Salamèche", "Reptincel", "Dracaufeu", "Carapuce", "Pikachu"]:
        r = answer(client, r, name)
    assert (r["wrong"], r["finished"]) == (7, False)
    r = answer(client, r, "Pichu")
    assert (r["finished"], r["points"], len(r["guesses"])) == (True, 0, 8)
    assert [p["name"] for p in r["solution"]] == ["Bulbizarre"]
    assert scores(client)["devine"] == (0, 1, 0)


def test_evolutions(client, pokedex, pick):
    pick(index=7)  # Evoli
    r = start(client, "evolution")
    assert r["question"]["prompt"] == "En quoi évolue Évoli ?"
    r = answer(client, r, "Voltali")  # une des evolutions suffit
    assert r["finished"] and r["points"] == 4
    assert [p["name"] for p in r["solution"]] == ["Aquali", "Voltali"]

    pick(index=1, roll=0.9)  # Herbizarre : on demande d'ou il vient
    r = start(client, "evolution")
    assert r["question"]["prompt"] == "De quel Pokémon évolue Herbizarre ?"
    assert hint(client, r, "number")["hints"][0]["value"] == 1


def test_l_intrus(client, pokedex, pick):
    r = start(client, "intrus", generation=1)  # 3 Feu + Bulbizarre
    choices = r["question"]["choices"]
    assert [c["name"] for c in choices] == ["Salamèche", "Reptincel", "Dracaufeu", "Bulbizarre"]
    assert all(c["types"] == [] for c in choices)  # les types sont caches
    r = hint(client, r, "types")
    assert r["hints"][0]["value"] == "Feu"
    r = answer(client, r, "1")
    assert r["finished"] and r["points"] == 1  # 2 - 1 indice
    assert r["shared"] == "Feu"
    assert r["question"]["choices"][3]["types"] == ["Plante", "Poison"]


def test_erreurs(client, pokedex, pick):
    assert client.post("/api/pokemon/rounds", json={"person": ME, "mode": "inconnu"}).status_code == 422
    r = client.post("/api/pokemon/rounds", json={"person": ME, "mode": "qui", "generation": 9})
    assert r.status_code == 422
    assert r.json()["detail"] == "Aucun Pokémon importé pour la génération 9."
    assert client.get("/api/pokemon/rounds/999").status_code == 404
    r = start(client, "qui")
    assert client.post(f"/api/pokemon/rounds/{r['id']}/hint", json={"kind": "size"}).status_code == 409
    # Pas de double type en generation 2.
    r = client.post("/api/pokemon/rounds", json={"person": ME, "mode": "types", "generation": 2})
    assert r.status_code == 422


def test_pokedex_pas_importe(client):
    r = client.post("/api/pokemon/rounds", json={"person": ME, "mode": "qui"})
    assert r.status_code == 422
    assert "python -m app.pokemon.importer" in r.json()["detail"]


# ----- Import PokeAPI -----


def species(dex, name, fr, generation, evolves_from=None):
    return {
        "name": name,
        "names": [{"language": {"name": "fr"}, "name": fr}, {"language": {"name": "en"}, "name": name.capitalize()}],
        "generation": {"name": f"generation-{generation}"},
        "varieties": [{"is_default": True, "pokemon": {"url": f"{API}/pokemon/{dex}/"}}],
        "evolves_from_species": {"url": f"{API}/pokemon-species/{evolves_from}/"} if evolves_from else None,
        "evolution_chain": {"url": f"{API}/evolution-chain/10/"},
    }


def pokemon_data(dex, types):
    names = ["hp", "attack", "defense", "special-attack", "special-defense", "speed"]
    return {
        "types": [{"slot": i + 1, "type": {"name": t}} for i, t in reversed(list(enumerate(types)))],
        "stats": [{"stat": {"name": n}, "base_stat": 10 * (i + 1)} for i, n in enumerate(names)],
        "height": 4,
        "weight": 60,
        "sprites": {"front_default": "petit.png", "other": {"official-artwork": {"front_default": f"art{dex}.png"}}},
    }


def evolution(trigger, item=None, form=None, **conditions):
    return {
        "trigger": {"name": trigger},
        "item": {"name": item} if item else None,
        "evolved_pokemon_form": {"name": form} if form else None,
        **conditions,
    }


def test_methodes_d_evolution():
    methods = importer.evolution_methods
    level = evolution("level-up", min_level=22)
    alola = evolution("use-item", item="ice-stone", form="sandslash-alola")
    assert methods([level, alola]) == "level"  # la forme regionale ne compte pas...
    assert methods([alola]) == "stone"  # ... sauf s'il n'y a qu'elle
    assert methods([evolution("trade"), evolution("level-up", min_happiness=160)]) == "happiness,trade"
    assert methods([evolution("use-item", item="black-augurite")]) == methods([]) == ""


def test_details_d_evolution():
    def details(*ways):
        return importer.evolution_details(list(ways), lambda item: f"<{item}>")

    held = {"name": "metal-coat"}
    alola = evolution("use-item", item="ice-stone", form="sandslash-alola")
    place = evolution("level-up", location={"name": "eterna-forest"})
    assert details() == ""
    assert details(evolution("level-up", min_level=22), alola) == "Niveau 22"
    trade = evolution("trade", held_item=held)
    assert details(trade, evolution("use-item", item="metal-coat")) == "Échange en tenant <metal-coat>"
    assert details(place, place, evolution("use-item", item="leaf-stone")) == "<leaf-stone>"
    assert details(place) == "Gain de niveau dans un lieu précis"
    assert details(evolution("level-up", min_happiness=160, time_of_day="day")) == "Bonheur (jour)"
    assert details(evolution("level-up", known_move={"name": "x"})) == "Gain de niveau avec une capacité précise"
    assert details(evolution("level-up", held_item=held, time_of_day="night")) == (
        "Gain de niveau en tenant <metal-coat> (nuit)"
    )
    assert details(evolution("spin")) == "Condition spéciale"


def test_import_pokeapi(session, mock_http):
    mock_http.get(f"{API}/pokemon-species", params={"limit": "100000"}).respond(
        json={"results": [{"url": f"{API}/pokemon-species/26/"}, {"url": f"{API}/pokemon-species/25/"}]}
    )
    mock_http.get(f"{API}/pokemon-species/25").respond(json=species(25, "pikachu", "Pikachu", "i"))
    mock_http.get(f"{API}/pokemon-species/26").respond(json=species(26, "raichu", "Raichu", "i", evolves_from=25))
    chain = mock_http.get(f"{API}/evolution-chain/10").respond(
        json={
            "chain": {
                "species": {"url": f"{API}/pokemon-species/25/"},
                "evolution_details": [],
                "evolves_to": [
                    {
                        "species": {"url": f"{API}/pokemon-species/26/"},
                        "evolution_details": [evolution("use-item", item="thunder-stone")],
                        "evolves_to": [],
                    }
                ],
            }
        }
    )
    names = [{"language": {"name": "fr"}, "name": "Pierre Foudre"}]
    mock_http.get(f"{API}/item/thunder-stone").respond(json={"names": names})
    mock_http.get(f"{API}/pokemon/25").respond(json=pokemon_data(25, ["electric"]))
    # Une erreur passagere est retentee.
    responses = iter([httpx.Response(500), httpx.Response(200, json=pokemon_data(26, ["electric", "fairy"]))])
    mock_http.get(f"{API}/pokemon/26").mock(side_effect=lambda r: next(responses))

    with httpx.Client() as client:
        assert importer.import_all(session, client, NOW) == 2
    raichu = session.get(Pokemon, 26)
    assert (raichu.name_fr, raichu.name_en, raichu.generation) == ("Raichu", "Raichu", 1)
    assert (raichu.type1, raichu.type2) == ("electric", "fairy")  # dans l'ordre des slots
    assert (raichu.hp, raichu.speed, raichu.height, raichu.weight) == (10, 60, 4, 60)
    assert (raichu.evolves_from, raichu.chain_id, raichu.image_url) == (25, 10, "art26.png")
    assert session.get(Pokemon, 25).type2 is None
    assert (session.get(Pokemon, 25).evolution_methods, raichu.evolution_methods) == ("", "stone")
    assert (session.get(Pokemon, 25).evolution_details, raichu.evolution_details) == ("", "Pierre Foudre")
    assert chain.call_count == 1  # une famille n'est lue qu'une fois

    with httpx.Client() as client:  # relancer met a jour sans doublon, --max limite
        assert importer.import_all(session, client, NOW, limit=1) == 1
    assert len(quiz._all(session)) == 2


def test_import_ligne_de_commande(settings, monkeypatch, tmp_path, mock_http, capsys):
    settings.database_url = f"sqlite:///{tmp_path / 'p.db'}"
    monkeypatch.setattr(importer, "get_settings", lambda: settings)
    monkeypatch.setattr(importer, "species_ids", lambda client, limit=None: list(range(1, 101)))
    monkeypatch.setattr(
        importer,
        "fetch",
        lambda client, dex: {
            "id": dex,
            "name_fr": f"P{dex}",
            "name_en": f"P{dex}",
            "generation": 1,
            "type1": "normal",
            "type2": None,
            "hp": 1,
            "attack": 1,
            "defense": 1,
            "sp_attack": 1,
            "sp_defense": 1,
            "speed": 1,
            "height": 1,
            "weight": 1,
            "image_url": None,
            "evolves_from": None,
            "chain_id": None,
        },
    )
    importer.main(["--max", "100"])
    out = capsys.readouterr().out
    assert "100 / 100" in out
    assert "100 Pokemon importes." in out


def test_tous_les_pokemon_garde_et_repris(client, session, pokedex, pick):
    r = start(client, "tout", generation=2)  # la generation choisie ne compte pas : tout le Pokedex
    assert r["question"]["count"] == 15
    assert r["question"]["dex"] == [1, 2, 3, 4, 5, 6, 7, 25, 29, 32, 122, 133, 134, 135, 172]  # ordre national
    assert r["saved"] is True
    assert r["byGeneration"] == [
        {"generation": 1, "found": 0, "total": 14},
        {"generation": 2, "found": 0, "total": 1},
    ]
    answer(client, r, "Pichu")
    r = answer(client, r, "Pikachu")
    assert r["points"] == 2  # acquis tout de suite, sans finir la partie
    assert scores(client)["tout"] == (2, 1, 2)

    # Plus tard (autre visite) : on reprend la meme partie, pas une nouvelle.
    again = start(client, "tout")
    assert again["id"] == r["id"]
    assert [p["name"] for p in again["found"]] == ["Pichu", "Pikachu"]
    assert again["byGeneration"][1] == {"generation": 2, "found": 1, "total": 1}
    r = hint(client, again, "number")
    assert r["points"] == 1  # un indice coute 1 point
    assert start(client, "tout", person=WIFE)["id"] != r["id"]  # chacun sa partie

    # Partie commencee avant la grille (question sans "dex") : la grille s'affiche quand meme.
    row = session.get(QuizRound, r["id"])
    state = json.loads(row.state)
    del state["question"]["dex"]
    row.state = json.dumps(state)
    session.commit()
    assert client.get(f"/api/pokemon/rounds/{r['id']}").json()["question"]["dex"][-1] == 172

    # "J'ai fini" : la partie est close ; la suivante repart de zero.
    done = client.post(f"/api/pokemon/rounds/{r['id']}/finish").json()
    assert done["finished"] is True
    assert start(client, "tout")["found"] == []


def test_classement(client, pokedex, pick):
    assert client.get("/api/pokemon/leaderboard").json() == []
    r = start(client, "generation", generation=1)
    for name in ("Pikachu", "Carapuce", "Evoli"):
        r = answer(client, r, name)
    client.post(f"/api/pokemon/rounds/{r['id']}/finish")
    r = start(client, "generation", person=WIFE, generation=1)
    r = answer(client, r, "Pikachu")
    client.post(f"/api/pokemon/rounds/{r['id']}/finish")
    r = start(client, "tout", person=WIFE)
    answer(client, r, "Pichu")
    answer(client, r, "Aquali")  # partie gardee, pas finie : ses points comptent deja

    board = client.get("/api/pokemon/leaderboard").json()
    assert [(b["person"], b["points"], b["rank"]) for b in board] == [(ME, 3, 1), (WIFE, 3, 1)]
    assert board[0]["best"] == 3  # meme total : le meilleur record d'abord
    by_mode = client.get("/api/pokemon/leaderboard", params={"mode": "generation"}).json()
    assert [(b["person"], b["points"], b["rank"]) for b in by_mode] == [(ME, 3, 1), (WIFE, 1, 2)]
    assert client.get("/api/pokemon/leaderboard", params={"mode": "zz"}).status_code == 422


def test_import_des_evolutions_seules(settings, monkeypatch, tmp_path, mock_http, capsys):
    settings.database_url = f"sqlite:///{tmp_path / 'p.db'}"
    monkeypatch.setattr(importer, "get_settings", lambda: settings)
    importer.main(["--evolutions"])
    assert "0 familles d'evolution lues." in capsys.readouterr().out


# ----- Pokedex -----


def table(client):
    data = client.get("/api/pokemon/pokedex").json()
    return data, {p["name"]: p for p in data["pokemon"]}


def test_pokedex(client, session, pokedex):
    data, rows = table(client)
    assert data["detailed"] is False
    assert [p["id"] for p in data["pokemon"]] == sorted(row[0] for row in POKEDEX)
    assert rows["Herbizarre"]["evolution1"] == "Pas encore importé"

    details = {2: ("level", "Niveau 16"), 3: ("level", "Niveau 32"), 134: ("stone", "Pierre Eau"), 135: ("stone", None)}
    for dex, (methods, text) in details.items():
        session.get(Pokemon, dex).evolution_methods = methods
        session.get(Pokemon, dex).evolution_details = text
    session.get(Pokemon, 5).evolution_methods = ""
    session.commit()
    data, rows = table(client)
    assert data["detailed"] is True
    # Toute la famille montre les deux evolutions ; le stade suit la chaine.
    family = [rows[n] for n in ("Bulbizarre", "Herbizarre", "Florizarre")]
    assert [p["stage"] for p in family] == ["Base", "2e stade", "3e stade"]
    assert {(p["evolution1"], p["evolution2"]) for p in family} == {("Niveau 16", "Niveau 32")}
    # Plusieurs evolutions possibles : toutes pour Evoli, la sienne pour Aquali.
    assert rows["Évoli"]["evolution1"] == "Aquali : Pierre Eau ; Voltali : Pierre d'évolution"
    assert (rows["Aquali"]["evolution1"], rows["Aquali"]["evolution2"]) == ("Pierre Eau", "")
    assert rows["Reptincel"]["evolution1"] == "Autre condition"
    assert (rows["M. Mime"]["stage"], rows["M. Mime"]["evolution1"]) == ("Base", "")

    bulbi = rows["Bulbizarre"]
    assert (bulbi["type1"], bulbi["type2"]) == ({"value": "grass", "label": "Plante"}, "Poison")
    assert (bulbi["hp"], bulbi["average"], bulbi["height"], bulbi["weight"]) == (45, 49.0, 1.0, 10.0)


def test_statuts():
    known = {1: "Starter", 494: "Fabuleux", 495: "Starter", 150: "Légendaire", 151: "Fabuleux", 25: "Pikachu-like"}
    known |= {149: "Pseudo-légendaire", 172: "Bébé", 793: "Ultra-Chimère", 984: "Paradoxe", 142: "Fossile", 19: ""}
    assert {dex: dex_table.status_of(dex) for dex in known} == known
    counted = sum(len(ids) for ids in dex_table.STATUSES.values())
    assert counted == len(frozenset().union(*dex_table.STATUSES.values()))  # un seul statut par Pokemon
