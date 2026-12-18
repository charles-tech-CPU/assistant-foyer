"""Aventure dont l'enfant est le heros : format des histoires, jets de de, sauvegarde."""

import copy
import json

import pytest
from pydantic import ValidationError

from app.learning import adventure
from app.models import ChildAdventure, ChildAttempt

BASE = "/api/learning/adventures"
POINTS = {"courage": 2, "force": 0, "ruse": 3}


@pytest.fixture(autouse=True)
def own_folder(settings, tmp_path):
    settings.adventures_dir = str(tmp_path)
    return tmp_path


@pytest.fixture
def die(monkeypatch):
    value = {"n": 6}
    monkeypatch.setattr(adventure, "roll_die", lambda: value["n"])
    return value


def demo() -> dict:
    return json.loads((adventure.BUILT_IN / "demo.json").read_text(encoding="utf-8"))


def start(client, key="demo", stats=POINTS):
    return client.post(f"{BASE}/{key}/start", json={"stats": stats})


def advance(client, node, choice=None, key="demo"):
    return client.post(f"{BASE}/{key}/advance", json={"node": node, "choice": choice})


def test_histoire_de_demonstration_jusqu_au_bout(client, session, die):
    assert client.get(BASE).json() == {
        "stories": [
            {
                "key": "demo",
                "title": "Le lampion perdu",
                "intro": "Une toute petite aventure pour découvrir le jeu.",
                "chapter": None,
                "finished": False,
            }
        ],
        "problems": [],
    }
    assert client.get(f"{BASE}/demo").json()["game"] is None
    game = start(client).json()["game"]
    assert game["node"]["text"][0] == "Lea marche dans le bois."  # le prenom vient de CHILD_NAME
    assert game["node"]["choices"][0] == {"label": "Entrer dans le tronc creux", "stat": "courage"}

    die["n"] = 3  # 3 + 2 de courage : reussi de justesse
    game = advance(client, "bois", 0).json()["game"]
    assert game["last"]["roll"] == {"stat": "courage", "die": 3, "bonus": 2, "total": 5, "success": True}
    assert "pas sûr" in game["last"]["text"][0] and game["node"]["key"] == "porte"
    assert client.get(f"{BASE}/demo").json()["game"] == game  # gardee : on reprend ici

    assert advance(client, "bois", 0).json()["game"] == game  # double clic : rien ne bouge
    die["n"] = 1  # rate : l'histoire continue, racontee autrement
    game = advance(client, "porte", 0).json()["game"]
    assert game["last"]["roll"]["success"] is False and game["node"]["key"] == "hibou"

    reading = game["node"]["reading"]
    assert reading["kind"] == "phrase" and game["node"]["after"]
    body = {k: reading[k] for k in ("subject", "kind", "data")}
    assert client.post("/api/learning/child/answers", json={**body, "known": True}).json()["correct"] is True
    assert session.query(ChildAttempt).one().item == reading["show"]

    game = advance(client, "hibou").json()["game"]
    assert (game["finished"], game["node"]["end"], game["last"]) == (True, True, None)
    assert client.get(BASE).json()["stories"][0]["finished"] is True
    assert advance(client, "fin").json()["game"]["node"]["key"] == "fin"
    assert start(client).json()["game"]["node"]["key"] == "bois"  # on peut recommencer


def test_effacer_la_partie(client, own_folder, session):
    for name in ("une", "deux"):
        (own_folder / f"{name}.json").write_text(json.dumps(demo()), encoding="utf-8")
        start(client, key=name)
        advance(client, "bois", 1, key=name)
    assert client.delete(f"{BASE}/une/game").json()["game"] is None
    assert client.get(f"{BASE}/une").json()["game"] is None
    assert session.query(ChildAdventure).one().story == "deux"  # l'autre partie est gardee
    assert client.delete(f"{BASE}/une/game").status_code == 200  # deja effacee : sans effet
    assert client.delete(f"{BASE}/inconnue/game").status_code == 404
    assert start(client, key="une").json()["game"]["node"]["key"] == "bois"


def test_choix_sans_jet(client):
    start(client)
    last = advance(client, "bois", 1).json()["game"]["last"]
    assert last == {"label": "Suivre les petites traces", "text": ["Les traces font le tour de l'arbre."], "roll": None}


@pytest.mark.parametrize(
    "stats",
    [{"courage": 5}, {"courage": 5, "force": 1, "ruse": 0}, {"courage": 6, "force": -1, "ruse": 0}, {}],
)
def test_points_mal_repartis(client, stats):
    assert start(client, stats=stats).status_code == 422


def test_demandes_refusees(client):
    assert client.get(f"{BASE}/inconnue").status_code == 404
    assert start(client, key="inconnue").status_code == 404
    assert advance(client, "bois", 0).status_code == 404  # pas commencee
    start(client)
    assert advance(client, "bois").status_code == 422
    assert advance(client, "bois", 9).status_code == 422


def test_histoires_du_serveur_et_fichier_mal_ecrit(client, own_folder):
    story = demo() | {"title": "À nous"}
    (own_folder / "a-nous.json").write_text(json.dumps(story), encoding="utf-8")
    (own_folder / "cassee.json").write_text('{"title": "Oups"}', encoding="utf-8")
    data = client.get(BASE).json()
    assert [s["key"] for s in data["stories"]] == ["a-nous"]  # la demonstration laisse la place
    assert len(data["problems"]) == 1 and data["problems"][0].startswith("cassee.json : ")

    # Le chapitre ou on etait a disparu du fichier : l'histoire se recommence, sans erreur.
    start(client, key="a-nous")
    story["nodes"]["depart"] = story["nodes"].pop("bois")
    story["start"] = "depart"
    (own_folder / "a-nous.json").write_text(json.dumps(story), encoding="utf-8")
    assert client.get(f"{BASE}/a-nous").json()["game"] is None


def _no_start(s):
    s["start"] = "nulle-part"


def _unknown_goto(s):
    s["nodes"]["hibou"]["next"] = "nulle-part"


def _unknown_stat(s):
    s["nodes"]["bois"]["choices"][0]["stat"] = "magie"


def _blocking_failure(s):
    del s["nodes"]["bois"]["choices"][0]["otherwise"]


def _no_end(s):
    s["nodes"]["fin"] |= {"end": False, "next": "bois"}


def _two_ways_out(s):
    s["nodes"]["hibou"]["end"] = True


def _roll_without_stat(s):
    del s["nodes"]["bois"]["choices"][0]["stat"]


def _typo(s):
    s["nodes"]["fin"]["txt"] = []


def _same_stat_twice(s):
    s["stats"][0]["key"] = "ruse"


@pytest.mark.parametrize(
    ("spoil", "message"),
    [
        (_no_start, "depart inconnu"),
        (_unknown_goto, "suite inconnue"),
        (_unknown_stat, "caracteristique inconnue"),
        (_blocking_failure, "success et otherwise"),
        (_no_end, "aucune fin possible"),
        (_two_ways_out, "soit choices"),
        (_roll_without_stat, "sans jet"),
        (_typo, "txt"),
        (_same_stat_twice, "meme cle"),
    ],
)
def test_histoire_invalide(spoil, message):
    story = copy.deepcopy(demo())
    adventure.Story.model_validate(story)
    spoil(story)
    with pytest.raises(ValidationError, match=message):
        adventure.Story.model_validate(story)


def test_de_et_dossier_par_defaut(settings, tmp_path):
    assert {adventure.roll_die() for _ in range(300)} == {1, 2, 3, 4, 5, 6}
    settings.adventures_dir = ""
    settings.database_url = f"sqlite:///{tmp_path / 'assistant.db'}"
    assert adventure.folder(settings) == tmp_path.resolve() / "adventures"
