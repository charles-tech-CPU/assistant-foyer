from datetime import timedelta

import httpx
import pytest

from app import surprise
from app.models import PersonTitle, Title
from tests.conftest import NOW

RECIPES = "http://recettes.test"
APP = "https://recettes.app.test"


class FirstRng:
    """Ordre des sources inchange (recettes, films/series, activites) et premiere idee de la liste."""

    def shuffle(self, seq):
        pass

    def choice(self, seq):
        return list(seq)[0]


@pytest.fixture(autouse=True)
def setup(settings, monkeypatch):
    settings.recipes_url = RECIPES
    settings.recipes_app_url = APP
    monkeypatch.setattr(surprise, "rng", FirstRng())


def recipes(mock_http, mine=None, favorites=None):
    mock_http.get(f"{RECIPES}/api/my-recipes").respond(json=mine or [])
    mock_http.get(f"{RECIPES}/api/favorites").respond(json=favorites or [])


MINE = [
    {"id": 3, "title": "Marbré", "totalTimeMinutes": 60, "thermomix": True, "imageUrl": "https://img.test/m.jpg"},
    {"id": 1, "title": "Rôti de bœuf", "totalTimeMinutes": None, "thermomix": False, "imageUrl": None},
]
FAVORITES = [
    {"recipeKey": "perso:3", "title": "Marbré", "imageUrl": None},  # deja dans les recettes perso
    {"recipeKey": "mealdb:52772", "title": "Teriyaki Chicken", "imageUrl": "https://img.test/t.jpg"},
]


def test_recette_puis_relance_sans_la_meme(client, mock_http):
    recipes(mock_http, MINE, FAVORITES)

    idea = client.get("/api/surprise").json()
    assert idea == {
        "key": "recette:perso:3",
        "kind": "RECETTE",
        "label": "Une recette à cuisiner",
        "icon": "🍽️",
        "title": "Marbré",
        "subtitle": "Recette perso · 60 min · Thermomix",
        "imageUrl": "https://img.test/m.jpg",
        "link": f"{APP}/mes-recettes/3",
        "external": True,
    }
    again = client.get("/api/surprise", params={"exclude": idea["key"]}).json()
    assert (again["title"], again["subtitle"]) == ("Rôti de bœuf", "Recette perso")

    ideas = surprise._recipes(httpx.Client(), surprise_settings(client))
    assert [i["key"] for i in ideas] == ["recette:perso:3", "recette:perso:1", "recette:mealdb:52772"]
    assert ideas[2]["link"] == APP
    assert ideas[2]["subtitle"] == "Recette favorite"


def surprise_settings(client):
    from app.config import get_settings

    return client.app.dependency_overrides[get_settings]()


def test_idee_retenue_plus_proposee_pendant_30_jours(client, mock_http, clock):
    recipes(mock_http, MINE[:1])
    assert client.post("/api/surprise/picks", json={"key": "recette:perso:3", "label": "Marbré"}).status_code == 204

    clock["now"] = NOW + timedelta(days=29)
    assert client.get("/api/surprise").json()["kind"] == "ACTIVITE"  # plus de recette ni de film
    clock["now"] = NOW + timedelta(days=31)
    assert client.get("/api/surprise").json()["key"] == "recette:perso:3"


def test_film_a_voir_si_recettes_frigo_en_panne(client, mock_http, session):
    mock_http.get(f"{RECIPES}/api/my-recipes").mock(side_effect=httpx.ConnectError("refus"))
    created = NOW.replace(tzinfo=None)
    film = Title(
        kind="FILM", source="tmdb", external_id="1", name="Coco", year=2017, poster_url="p.jpg", created_at=created
    )
    game = Title(kind="JEU", source="igdb", external_id="2", name="Zelda", created_at=created)
    seen = Title(kind="SERIE", source="tmdb", external_id="3", name="Arcane", created_at=created)
    session.add_all([film, game, seen])
    session.flush()
    for person, title, status in ((1, film, "A_VOIR"), (2, film, "A_VOIR"), (1, game, "A_VOIR"), (1, seen, "VU")):
        session.add(PersonTitle(person_id=person, title_id=title.id, status=status, updated_at=created))
    session.commit()

    idea = client.get("/api/surprise").json()

    assert idea == {
        "key": f"titre:{film.id}",
        "kind": "FILM",
        "label": "Un film à regarder",
        "title": "Coco",
        "subtitle": "Film · 2017",
        "icon": "🎬",
        "imageUrl": "p.jpg",
        "link": f"/a-regarder/{film.id}",
        "external": False,
        "personIds": [1, 2],
    }


def test_activite_quand_rien_d_autre(client, mock_http):
    recipes(mock_http)
    idea = client.get("/api/surprise").json()
    assert idea["kind"] == "ACTIVITE"
    assert idea["key"] == "activite:0"
    assert idea["icon"] == "🌲"
    assert client.get("/api/surprise", params={"exclude": "activite:0"}).json()["key"] == "activite:1"


def test_tout_retenu_recemment_une_activite_quand_meme(client, mock_http):
    recipes(mock_http)
    for i in range(len(surprise.ACTIVITIES)):
        client.post("/api/surprise/picks", json={"key": f"activite:{i}", "label": "x"})
    assert client.get("/api/surprise", params={"exclude": "activite:0"}).json()["key"] == "activite:1"
    pokemon = next(a for a in surprise._activities() if "Pokémon" in a["title"])
    assert pokemon["link"] == "/pokemon"
