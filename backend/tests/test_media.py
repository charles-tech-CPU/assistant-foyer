import re
import sqlite3
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import inspect, select

from app.db import init_engine, new_session
from app.media import discover, igdb, importer, library
from app.models import DiscoverSwipe, EpisodeView, Title
from tests.conftest import CAL, NOW

TMDB = "https://api.themoviedb.org/3"
IGDB = "https://api.igdb.com/v4/games"
TWITCH = "https://id.twitch.tv/oauth2/token"
ME, WIFE = 1, 2
KEANU = {"id": 6384, "name": "Keanu Reeves", "character": "Neo", "profile_path": "/k.jpg"}


def movie(tmdb_id: int, title: str, year: int, **extra) -> dict:
    return {
        "id": tmdb_id,
        "title": title,
        "release_date": f"{year}-03-31",
        "poster_path": f"/{tmdb_id}.jpg",
        "genre_ids": [28],
        "genres": [{"id": 28, "name": "Action"}],
        "overview": f"Resume de {title}",
        "runtime": 136,
        "belongs_to_collection": None,
        "credits": {"cast": []},
        "keywords": {"keywords": []},
        "videos": {"results": []},
        "recommendations": {"results": []},
        "watch/providers": {"results": {}},
        **extra,
    }


MATRIX = movie(
    603,
    "Matrix",
    1999,
    belongs_to_collection={"id": 2344, "name": "Matrix - Saga"},
    credits={"cast": [KEANU]},
    keywords={"keywords": [{"id": 1, "name": "simulated reality"}]},
    videos={
        "results": [
            {"site": "YouTube", "type": "Teaser", "iso_639_1": "fr", "key": "teaser-fr"},
            {"site": "YouTube", "type": "Trailer", "iso_639_1": "en", "key": "trailer-en"},
            {"site": "YouTube", "type": "Trailer", "iso_639_1": "fr", "key": "trailer-fr"},
            {"site": "Vimeo", "type": "Trailer", "iso_639_1": "fr", "key": "x"},
        ]
    },
    recommendations={"results": [{"id": 550, "title": "Fight Club", "release_date": "1999-10-15", "genre_ids": [18]}]},
    **{
        "watch/providers": {
            "results": {
                "FR": {
                    "flatrate": [{"provider_name": "Netflix"}, {"provider_name": "Canal+"}],
                    "ads": [{"provider_name": "Netflix"}],
                    "rent": [{"provider_name": "Apple TV"}],
                }
            }
        }
    },
)
PARTS = [
    {"id": 605, "title": "Matrix Revolutions", "release_date": "2003-11-05", "genre_ids": [28]},
    {"id": 603, "title": "Matrix", "release_date": "1999-03-31", "genre_ids": [28]},
    {"id": 604, "title": "Matrix Reloaded", "release_date": "2003-05-15", "genre_ids": [28]},
]
POPULAR = [
    {"id": 603, "title": "Matrix", "release_date": "1999-03-31", "genre_ids": [28], "poster_path": "/603.jpg"},
    {"id": 27205, "title": "Inception", "release_date": "2010-07-15", "genre_ids": [28]},
    {"id": 862, "title": "Toy Story", "release_date": "1995-11-22", "genre_ids": [16, 35]},
]


def series(tmdb_id: int, name: str, year: int, **extra) -> dict:
    return {
        "id": tmdb_id,
        "name": name,
        "original_name": name,
        "first_air_date": f"{year}-01-10",
        "last_air_date": f"{year + 1}-02-01",
        "poster_path": None,
        "origin_country": ["FR"],
        "genres": [{"id": 10765, "name": "Science-Fiction & Fantastique"}],
        "type": "Scripted",
        "status": "Ended",
        "seasons": [
            {"season_number": 0, "episode_count": 4, "name": "Episodes speciaux"},
            {"season_number": 1, "episode_count": 3, "name": "Saison 1"},
            {"season_number": 2, "episode_count": 2, "name": "Saison 2"},
        ],
        "last_episode_to_air": {"season_number": 2, "episode_number": 2},
        "next_episode_to_air": None,
        "credits": {"cast": [KEANU]},
        "keywords": {"results": [{"id": 9, "name": "time travel"}, {"id": 10, "name": "Spin-off"}]},
        "videos": {"results": []},
        "recommendations": {"results": [{"id": 77, "name": "Dark", "first_air_date": "2017-12-01", "genre_ids": [18]}]},
        "watch/providers": {"results": {"US": {"flatrate": [{"provider_name": "Hulu"}]}}},
        **extra,
    }


@pytest.fixture(autouse=True)
def empty_cache():
    discover._popular.clear()
    igdb.forget_token()


@pytest.fixture
def tmdb_on(settings, mock_http):
    settings.tmdb_api_key = "cle-v3"
    TV_OVERRIDES.clear()
    mock_http.get(f"{TMDB}/movie/603").respond(json=MATRIX)
    mock_http.get(f"{TMDB}/collection/2344").respond(json={"parts": PARTS})
    mock_http.get(f"{TMDB}/movie/popular", params={"page": "1"}).respond(json={"results": POPULAR})
    mock_http.get(f"{TMDB}/movie/popular", params={"page": "2"}).respond(json={"results": []})
    mock_http.get(f"{TMDB}/tv/popular", params={"page": "1"}).respond(
        json={"results": [{"id": 42, "name": "Serie 42", "first_air_date": "2020-01-10", "genre_ids": [18]}]}
    )
    mock_http.get(f"{TMDB}/tv/popular", params={"page": "2"}).respond(json={"results": []})
    mock_http.get(host="api.themoviedb.org", path__regex=r"^/3/tv/\d+$").mock(side_effect=_tv_details)
    return mock_http


# Reponses particulieres d'un test, par id de serie : une reponse (dict) ou un code d'erreur (int).
TV_OVERRIDES: dict[int, dict | int] = {}


def _tv_details(request: httpx.Request) -> httpx.Response:
    tmdb_id = int(request.url.path.rsplit("/", 1)[1])
    override = TV_OVERRIDES.get(tmdb_id)
    if isinstance(override, int):
        return httpx.Response(override)
    return httpx.Response(200, json=override or series(tmdb_id, f"Serie {tmdb_id}", 2020))


def add(client, kind, external_id, person=ME, status="A_VOIR"):
    r = client.post(
        "/api/media/titles", json={"person": person, "kind": kind, "externalId": external_id, "status": status}
    )
    assert r.status_code == 201, r.text
    return r.json()


def listing(client, kind, status, person=ME):
    return client.get("/api/media/titles", params={"person": person, "kind": kind, "status": status}).json()


def test_recherche_ajout_et_fiche_film(client, tmdb_on):
    route = tmdb_on.get(f"{TMDB}/search/movie", params={"query": "matrix"}).respond(
        json={"results": [POPULAR[0], {"id": 862, "title": "Toy Story", "release_date": "", "genre_ids": [16]}]}
    )
    found = client.get("/api/media/search", params={"person": ME, "kind": "FILM", "q": "matrix"}).json()
    assert found[0] == {
        "kind": "FILM",
        "source": "tmdb",
        "externalId": "603",
        "name": "Matrix",
        "year": 1999,
        "posterUrl": "https://image.tmdb.org/t/p/w342/603.jpg",
        "typeLabel": "Film",
        "titleId": None,
        "status": None,
    }
    assert found[1]["typeLabel"] == "Film d'animation"
    assert found[1]["year"] is None
    sent = route.calls.last.request.url.params
    assert sent["api_key"] == "cle-v3"
    assert sent["language"] == "fr-FR"

    fiche = add(client, "FILM", "603", status="VU")
    assert fiche["status"] == "VU"
    assert fiche["genres"] == ["Action"]
    assert fiche["themes"] == ["simulated reality"]
    assert fiche["providers"] == ["Netflix", "Canal+"]  # abonnements et gratuit, pas la location
    assert fiche["trailer"] == "https://www.youtube.com/watch?v=trailer-fr"
    assert fiche["cast"][0]["alsoIn"] == []
    assert fiche["recommendations"][0]["name"] == "Fight Club"
    assert fiche["progress"] is None
    assert fiche["upcoming"] is False
    assert fiche["abandoned"] is False

    found = client.get("/api/media/search", params={"person": ME, "kind": "FILM", "q": "matrix"}).json()
    assert found[0]["titleId"] == fiche["id"]
    assert found[0]["status"] == "VU"
    assert [t["name"] for t in listing(client, "FILM", "VU")] == ["Matrix"]
    assert listing(client, "FILM", "VU", person=WIFE) == []


def test_jeton_tmdb_v4(client, settings, tmdb_on):
    settings.tmdb_api_key = "eyJjeton"
    route = tmdb_on.get(f"{TMDB}/search/tv").respond(json={"results": []})
    client.get("/api/media/search", params={"person": ME, "kind": "SERIE", "q": "x"})
    request = route.calls.last.request
    assert request.headers["Authorization"] == "Bearer eyJjeton"
    assert "api_key" not in request.url.params


def test_serie_episodes_statut_et_archivage(client, tmdb_on):
    add(client, "FILM", "603", status="VU")
    fiche = add(client, "SERIE", "42")
    assert fiche["typeLabel"] == "Série (spin-off)"
    assert fiche["themes"] == ["time travel"]
    assert fiche["seasonCount"] == 2
    assert fiche["episodeCount"] == 5
    assert fiche["years"] == "2020-2021"
    assert fiche["statusLabel"] == "Terminée"
    assert fiche["providers"] == []  # rien en France : "non disponible" cote ecran
    assert fiche["cast"][0]["alsoIn"] == ["Matrix"]  # Keanu, deja vu par moi dans Matrix
    title_id = fiche["id"]

    def episodes(season, episode, seen, person=ME):
        body = {"person": person, "season": season, "episode": episode, "seen": seen}
        return client.put(f"/api/media/titles/{title_id}/episodes", json=body)

    fiche = episodes(1, 1, True).json()
    assert fiche["status"] == "EN_COURS"
    assert fiche["progress"] == {"seen": 1, "total": 5}
    assert fiche["seasons"][0]["seen"] == [1]
    assert listing(client, "SERIE", "EN_COURS")[0]["progress"] == {"seen": 1, "total": 5}

    episodes(2, None, True)
    fiche = episodes(1, None, True).json()
    # Tout vu et aucun episode annonce : terminee tout de suite, sans rien demander.
    assert fiche["status"] == "TERMINE"
    assert fiche["upcoming"] is False
    assert fiche["archived"] is False
    assert listing(client, "SERIE", "VU") == []
    assert [t["id"] for t in listing(client, "SERIE", "TERMINE")] == [title_id]
    assert [t["id"] for t in listing(client, "SERIE", "ARCHIVES")] == [title_id]  # ancien nom de l'onglet

    # Une serie ne s'archive pas : "archived" est ignore (l'abandon a son propre bouton).
    r = client.put(
        f"/api/media/titles/{title_id}/review", json={"person": ME, "rating": 8, "note": " Top ", "archived": True}
    )
    assert r.json()["rating"] == 8
    assert r.json()["note"] == "Top"
    assert (r.json()["status"], r.json()["archived"], r.json()["abandoned"]) == ("TERMINE", False, False)

    fiche = episodes(1, 2, False).json()
    assert fiche["status"] == "EN_COURS"
    assert episodes(3, 1, True).status_code == 422
    assert episodes(1, 9, True).status_code == 422
    fiche = episodes(1, None, False).json()
    fiche = episodes(2, None, False).json()
    assert fiche["status"] == "A_VOIR"

    # Ma femme n'a rien vu : son statut est independant du mien.
    fiche = client.get(f"/api/media/titles/{title_id}", params={"person": WIFE}).json()
    assert fiche["status"] is None
    assert fiche["cast"][0]["alsoIn"] == []
    assert client.put(f"/api/media/titles/{title_id}/review", json={"person": WIFE, "rating": 5}).status_code == 409
    assert client.put(f"/api/media/titles/{title_id}/status", json={"person": WIFE, "status": "VU"}).json()[
        "progress"
    ] == {"seen": 5, "total": 5}


def test_retirer_de_sa_liste(client, session, tmdb_on):
    title_id = add(client, "SERIE", "42", status="VU")["id"]
    add(client, "SERIE", "42", person=WIFE, status="VU")
    fiche = client.put(f"/api/media/titles/{title_id}/status", json={"person": ME, "status": None}).json()
    assert fiche["status"] is None
    assert fiche["progress"] == {"seen": 0, "total": 5}
    views = session.query(EpisodeView).all()
    assert {v.person_id for v in views} == {WIFE}
    assert client.get("/api/media/titles/999", params={"person": ME}).status_code == 404


def test_fiche_relue_quand_elle_est_ancienne(client, clock, tmdb_on):
    title_id = add(client, "SERIE", "42")["id"]
    nxt = {"air_date": "2027-02-01", "season_number": 3, "episode_number": 1, "name": "Retour"}
    returning = series(42, "Serie 42", 2020, status="Returning Series", next_episode_to_air=nxt)
    TV_OVERRIDES[42] = returning

    clock["now"] = NOW + timedelta(days=3)
    assert client.get(f"/api/media/titles/{title_id}", params={"person": ME}).json()["nextEpisode"] is None

    clock["now"] = NOW + timedelta(days=8)
    fiche = client.get(f"/api/media/titles/{title_id}", params={"person": ME}).json()
    assert fiche["nextEpisode"] == {"date": "2027-02-01", "season": 3, "episode": 1, "name": "Retour"}
    assert fiche["statusLabel"] == "En cours de diffusion"
    fiche = client.put(f"/api/media/titles/{title_id}/status", json={"person": ME, "status": "VU"}).json()
    assert (fiche["status"], fiche["upcoming"]) == ("VU", True)  # tout vu, la suite est annoncee

    # TMDB en panne : on garde la fiche connue.
    TV_OVERRIDES[42] = 500
    clock["now"] = NOW + timedelta(days=20)
    assert client.get(f"/api/media/titles/{title_id}", params={"person": ME}).json()["statusLabel"] == (
        "En cours de diffusion"
    )


def discover_next(client, kind, person=ME):
    r = client.get("/api/media/discover/next", params={"person": person, "kind": kind})
    assert r.status_code == 200, r.text
    return r.json()


def discover_answer(client, kind, external_id, seen, person=ME, later=False):
    body = {"person": person, "kind": kind, "externalId": external_id, "seen": seen, "later": later}
    r = client.post("/api/media/discover", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def test_decouvrir_des_films(client, tmdb_on):
    def answer(tmdb_id, seen):
        return discover_answer(client, "FILM", tmdb_id, seen)

    start = discover_next(client, "FILM")
    assert start["answered"] == 0
    assert start["item"]["externalId"] == "603"  # le plus populaire
    assert start["item"]["reason"] is None

    # Vu -> on enchaine sur la saga (dans l'ordre de sortie) et les recommandations TMDB, en alternance,
    # et jamais plus de 2 titres de la meme saga a la suite.
    step = answer("603", True)
    assert step["item"]["externalId"] == "604"
    assert step["item"]["reason"] == "Même saga que « Matrix »"
    step = answer("604", False)
    assert step["item"]["externalId"] == "550"  # deux Matrix a la suite : autre chose
    assert step["item"]["reason"] == "Proche de « Matrix »"
    assert answer("550", False)["item"]["externalId"] == "605"
    step = answer("605", False)
    assert step["item"]["externalId"] == "27205"  # retour a la popularite, Matrix deja repondu
    assert step["item"]["reason"] is None
    assert step["answered"] == 4
    assert step["seen"] == 1
    assert [t["name"] for t in listing(client, "FILM", "VU")] == ["Matrix"]

    answer("27205", False)
    answer("862", False)
    assert discover_next(client, "FILM")["item"] is None
    # Chacun son defilement, et chaque type le sien.
    assert discover_next(client, "FILM", person=WIFE)["item"]["externalId"] == "603"
    series_step = discover_next(client, "SERIE")
    assert (series_step["answered"], series_step["item"]["externalId"]) == (0, "42")


def test_films_deja_dans_la_liste_pas_reproposes(client, tmdb_on):
    add(client, "FILM", "603", status="A_VOIR")
    tmdb_on.get(f"{TMDB}/collection/2344").respond(500)
    assert discover_next(client, "FILM")["item"]["externalId"] == "27205"
    # Saga illisible : on se rabat sur les recommandations.
    assert discover_answer(client, "FILM", "603", True)["item"]["externalId"] == "550"


def test_decouvrir_des_series(client, tmdb_on):
    start = discover_next(client, "SERIE")
    assert start["item"]["externalId"] == "42"
    assert start["item"]["typeLabel"] == "Série"
    step = discover_answer(client, "SERIE", "42", True)
    # Pas de saga chez TMDB pour les series : directement les recommandations.
    assert step["item"]["externalId"] == "77"
    assert step["item"]["reason"] == "Proche de « Serie 42 »"
    assert [t["name"] for t in listing(client, "SERIE", "TERMINE")] == ["Serie 42"]  # tout vu, rien d'annonce
    assert discover_answer(client, "SERIE", "77", False)["item"] is None


def test_sans_cle_ou_source_en_panne(client, settings, mock_http):
    params = {"person": ME, "kind": "FILM", "q": "x"}
    r = client.get("/api/media/search", params=params)
    assert r.status_code == 503
    assert r.json()["detail"] == "Recherche TMDB non configurée (clé API manquante)."
    assert client.get("/api/media/search", params={**params, "kind": "JEU"}).status_code == 503
    assert client.get("/api/media/discover/next", params={"person": ME, "kind": "FILM"}).status_code == 503
    r = client.get("/api/media/discover/next", params={"person": ME, "kind": "JEU"})
    assert r.status_code == 503
    assert r.json()["detail"] == "Recherche IGDB non configurée (clé API manquante)."

    settings.tmdb_api_key = "k"
    mock_http.get(f"{TMDB}/search/movie").respond(500)
    assert client.get("/api/media/search", params=params).status_code == 502
    mock_http.get(f"{TMDB}/movie/1").mock(side_effect=httpx.ConnectTimeout("lent"))
    r = client.post("/api/media/titles", json={"person": ME, "kind": "FILM", "externalId": "1", "status": "VU"})
    assert r.status_code == 502
    assert listing(client, "FILM", "VU") == []


def game(game_id: int, name: str, year: int, **extra) -> dict:
    stamp = int(datetime(year, 11, 17, tzinfo=UTC).timestamp())
    return {"id": game_id, "name": name, "cover": {"image_id": f"c{game_id}"}, "first_release_date": stamp, **extra}


AC2 = game(
    5,
    "Assassin's Creed II",
    2009,
    summary="Ezio",
    genres=[{"name": "Adventure"}],
    themes=[{"name": "Historical"}, {"name": "Open world"}],
    platforms=[{"name": "PC"}, {"name": "PlayStation 3"}],
    involved_companies=[
        {"developer": True, "company": {"name": "Ubisoft Montreal"}},
        {"developer": False, "company": {"name": "Ubisoft"}},
    ],
    franchises=[{"id": 7, "name": "Assassin's Creed"}],
    collections=[{"id": 9, "name": "Assassin's Creed (serie)"}],
    videos=[{"video_id": "yt-ac2"}],
    similar_games=[game(20, "Prince of Persia", 2003), game(3, "Assassin's Creed", 2007)],
)
SAGA = [game(3, "Assassin's Creed", 2007), game(9, "Assassin's Creed Unity", 2014)]
TOP_GAMES = [AC2, game(30, "Minecraft", 2011), {"id": 40, "name": "Tetris"}]


def _igdb(request: httpx.Request) -> httpx.Response:
    """Faux IGDB : repond selon la requete Apicalypse."""
    body = request.content.decode()
    assert request.headers["Client-ID"] == "client-igdb"
    assert request.headers["Authorization"] == "Bearer jeton-1"
    if body.startswith('search "assassin"'):
        return httpx.Response(200, json=[{k: AC2[k] for k in ("id", "name", "cover", "first_release_date")}])
    if "where id = 5;" in body:
        return httpx.Response(200, json=[AC2])
    if "where id = 404;" in body:
        return httpx.Response(200, json=[])
    if "franchises = (7) | collections = (9)" in body and "id != 5" in body:
        return httpx.Response(200, json=SAGA)
    if "sort total_rating_count desc" in body:
        return httpx.Response(200, json=TOP_GAMES if "offset 0;" in body else [])
    return httpx.Response(400, json=[{"title": "Syntax Error", "body": body}])


@pytest.fixture
def igdb_on(settings, tmdb_on):
    settings.igdb_client_id = "client-igdb"
    settings.igdb_client_secret = "secret-igdb"
    tmdb_on.post(TWITCH).respond(json={"access_token": "jeton-1", "expires_in": 5000000, "token_type": "bearer"})
    tmdb_on.post(IGDB).mock(side_effect=_igdb)
    return tmdb_on


def test_jeux_et_licences(client, igdb_on):
    found = client.get("/api/media/search", params={"person": ME, "kind": "JEU", "q": "assassin"}).json()
    assert found[0] == {
        "kind": "JEU",
        "source": "igdb",
        "externalId": "5",
        "name": "Assassin's Creed II",
        "year": 2009,
        "posterUrl": "https://images.igdb.com/igdb/image/upload/t_cover_big/c5.jpg",
        "typeLabel": "Jeu vidéo",
        "titleId": None,
        "status": None,
    }
    fiche = add(client, "JEU", "5", status="EN_COURS")
    assert fiche["franchise"] == "Assassin's Creed"
    assert fiche["releaseDate"] == "2009-11-17"
    assert fiche["overview"] == "Ezio"
    assert fiche["platforms"] == ["PC", "PlayStation 3"]
    assert fiche["developers"] == ["Ubisoft Montreal"]
    assert fiche["themes"] == ["Historical", "Open world"]
    assert fiche["trailer"] == "https://www.youtube.com/watch?v=yt-ac2"
    # La licence d'abord (du plus ancien au plus recent), puis les jeux similaires, sans doublon.
    assert [r["name"] for r in fiche["recommendations"]] == [
        "Assassin's Creed",
        "Assassin's Creed Unity",
        "Prince of Persia",
    ]
    assert listing(client, "JEU", "EN_COURS")[0]["franchise"] == "Assassin's Creed"
    # Un seul jeton Twitch pour toutes les requetes.
    assert len([c for c in igdb_on.calls if c.request.url.host == "id.twitch.tv"]) == 1


def test_jeu_introuvable(client, igdb_on):
    r = client.post("/api/media/titles", json={"person": ME, "kind": "JEU", "externalId": "404", "status": "VU"})
    assert r.status_code == 502
    r = client.post("/api/media/titles", json={"person": ME, "kind": "JEU", "externalId": "abc", "status": "VU"})
    assert r.status_code == 502


def test_decouvrir_des_jeux(client, igdb_on):
    assert discover_next(client, "JEU")["item"]["externalId"] == "5"  # le plus note
    step = discover_answer(client, "JEU", "5", True)
    assert step["item"]["externalId"] == "3"
    assert step["item"]["reason"] == "Même licence que « Assassin's Creed II »"
    # Deux Assassin's Creed a la suite : un jeu d'une autre licence avant le suivant.
    step = discover_answer(client, "JEU", "3", False)
    assert step["item"]["externalId"] == "20"
    assert step["item"]["reason"] == "Proche de « Assassin's Creed II »"
    assert discover_answer(client, "JEU", "20", False)["item"]["externalId"] == "9"
    step = discover_answer(client, "JEU", "9", False)
    assert step["item"]["externalId"] == "30"
    assert step["item"]["reason"] is None
    assert (step["answered"], step["seen"]) == (4, 1)
    # Joue = en cours, pas termine.
    assert [t["name"] for t in listing(client, "JEU", "EN_COURS")] == ["Assassin's Creed II"]
    assert listing(client, "JEU", "VU") == []
    step = discover_answer(client, "JEU", "30", False)
    assert step["item"] == {**igdb.summary(TOP_GAMES[2]), "reason": None}  # sans jaquette ni date
    assert discover_answer(client, "JEU", "40", False)["item"] is None


def test_jeu_a_jouer_plus_tard(client, igdb_on):
    """A jouer plus tard : dans la liste d'envie ("a jouer"), sans enchainer sur sa licence ; pas joue : rien."""
    step = discover_answer(client, "JEU", "5", False, later=True)
    assert step["item"]["externalId"] == "30"  # popularite : pas de licence explorée
    assert step["item"]["reason"] is None
    assert (step["answered"], step["seen"]) == (1, 0)
    assert [t["name"] for t in listing(client, "JEU", "A_VOIR")] == ["Assassin's Creed II"]
    assert listing(client, "JEU", "EN_COURS") == []

    discover_answer(client, "JEU", "30", False)
    assert [t["name"] for t in listing(client, "JEU", "A_VOIR")] == ["Assassin's Creed II"]  # Minecraft pas garde
    assert discover_answer(client, "JEU", "40", False)["item"] is None  # AC II deja dans la liste : pas repropose

    body = {"person": ME, "kind": "JEU", "externalId": "40", "seen": True, "later": True}
    assert client.post("/api/media/discover", json=body).status_code == 422


def test_jeton_igdb_expire(client, igdb_on):
    """IGDB refuse un jeton (expire, revoque) : il est redemande une fois, puis la requete repart."""
    tokens = iter(["jeton-0", "jeton-1", "jeton-2"])
    igdb_on.post(TWITCH).mock(
        side_effect=lambda r: httpx.Response(200, json={"access_token": next(tokens), "expires_in": 5000000})
    )

    def games(request: httpx.Request) -> httpx.Response:
        if request.headers["Authorization"] == "Bearer jeton-0":
            return httpx.Response(401)
        return _igdb(request)

    igdb_on.post(IGDB).mock(side_effect=games)
    found = client.get("/api/media/search", params={"person": ME, "kind": "JEU", "q": "assassin"})
    assert found.status_code == 200
    assert found.json()[0]["externalId"] == "5"

    # Un refus persistant n'est pas retente en boucle.
    igdb_on.post(IGDB).respond(401)
    assert client.get("/api/media/search", params={"person": ME, "kind": "JEU", "q": "x"}).status_code == 502


def test_licence_igdb():
    assert igdb.franchise(AC2) == {"key": "f7", "name": "Assassin's Creed"}
    assert igdb.franchise({"collections": [{"id": 9, "name": "Zelda"}]}) == {"key": "c9", "name": "Zelda"}
    assert igdb.franchise({}) is None


def test_ancien_defilement_des_films_repris(tmp_path):
    """Les reponses de l'ancienne table film_swipe passent dans discover_swipe au demarrage."""
    path = tmp_path / "ancienne.db"
    with sqlite3.connect(path) as conn:
        conn.execute(
            "CREATE TABLE film_swipe (id INTEGER PRIMARY KEY, person_id INTEGER, tmdb_id VARCHAR(20), "
            "seen BOOLEAN, related TEXT, created_at DATETIME)"
        )
        conn.execute("INSERT INTO film_swipe VALUES (1, 1, '603', 1, '[]', '2027-01-18 20:00:00')")
    conn.close()
    engine = init_engine(f"sqlite:///{path}")
    with new_session() as session:
        swipes = session.scalars(select(DiscoverSwipe)).all()
        assert [(s.person_id, s.kind, s.external_id, s.seen) for s in swipes] == [(1, "FILM", "603", True)]
    assert not inspect(engine).has_table("film_swipe")
    engine.dispose()
    init_engine(f"sqlite:///{path}").dispose()  # deuxieme demarrage : rien a reprendre


def test_ancienne_fiche_rawg_gardee(client, session):
    """Un jeu ajoute du temps de RAWG garde sa fiche : elle n'est plus relue."""
    old = Title(
        kind="JEU",
        source="rawg",
        external_id="5",
        name="Ancien jeu",
        data='{"overview": "garde"}',
        fetched_at=NOW.replace(tzinfo=None) - timedelta(days=60),
        created_at=NOW.replace(tzinfo=None),
    )
    session.add(old)
    session.commit()
    fiche = client.get(f"/api/media/titles/{old.id}", params={"person": ME}).json()
    assert fiche["overview"] == "garde"


def test_personnes_du_foyer(client, mock_http):
    route = mock_http.get(f"{CAL}/api/persons")
    route.respond(json=[{"id": 1, "firstName": "Charles", "color": "#2f6fdb", "lastName": "X"}])
    assert client.get("/api/media/persons").json() == [{"id": 1, "firstName": "Charles", "color": "#2f6fdb"}]
    route.respond(500)
    assert client.get("/api/media/persons").status_code == 503


def test_suggestion_du_brief(client, tmdb_on, session):
    from app.sources.local import watch_section

    assert watch_section(session, NOW.date()).lines == []
    # Une serie a decouvrir : "a voir" pour ma femme, personne ne l'a commencee.
    TV_OVERRIDES[42] = series(
        42, "Serie 42", 2020, overview="Une histoire de voyage dans le temps.",
        **{"watch/providers": {"results": {"FR": {"flatrate": [{"provider_name": "Netflix"}]}}}},
    )  # fmt: skip
    add(client, "SERIE", "42", person=WIFE)
    add(client, "FILM", "603", status="VU")  # deja vu : pas propose, mais sa recommandation oui
    assert watch_section(session, NOW.date()).lines == [
        'A decouvrir : la serie "Serie 42" (Science-Fiction & Fantastique ; sur Netflix). '
        "Une histoire de voyage dans le temps.",
        'Plutot un film ? "Fight Club" (proche de "Matrix", 1999).',
    ]

    # Une serie en cours : le prochain episode a voir, pour qui.
    title_id = add(client, "SERIE", "43")["id"]
    client.put(f"/api/media/titles/{title_id}/episodes", json={"person": ME, "season": 1, "seen": True})
    lines = watch_section(session, NOW.date(), {ME: "Charles"}).lines
    assert lines[0] == 'Pour continuer : la serie "Serie 43" (Charles : saison 2, episode 1, 2 restant(s)).'
    assert lines[1].startswith('A decouvrir : la serie "Serie 42"')

    # Plus rien "a voir" : une recommandation d'une serie deja commencee ; et un film "a voir".
    serie_42 = session.query(Title).filter_by(external_id="42").one().id
    client.put(f"/api/media/titles/{serie_42}/status", json={"person": WIFE, "status": None})
    add(client, "FILM", "603", person=WIFE)
    lines = watch_section(session, NOW.date()).lines
    assert lines[1] == 'A decouvrir : la serie "Dark" (proche de "Serie 43", pas encore dans vos listes).'
    assert lines[2] == 'Plutot un film ? "Matrix" (sur Netflix, Canal+).'
    # Le film propose a son bouton "a voir" (pour qui ne l'a pas encore dans sa liste).
    assert watch_section(session, NOW.date()).actions == [
        {"line": 2, "type": "wish", "kind": "FILM", "externalId": "603", "name": "Matrix"}
    ]


# ----- Import initial des series -----


def _search_tv(request: httpx.Request) -> httpx.Response:
    query = request.url.params["query"]
    year = request.url.params.get("first_air_date_year")
    if query == "Inconnue":
        return httpx.Response(200, json={"results": []})
    if query == "Reset":
        return httpx.Response(
            200,
            json={
                "results": [
                    {"id": 500, "name": "Reset", "first_air_date": "2024-03-01", "origin_country": ["KR"]},
                    {"id": 501, "name": "Reset", "first_air_date": "2024-09-01", "origin_country": ["FR"]},
                ]
            },
        )
    if query == "Sans annee" and year:
        return httpx.Response(200, json={"results": []})
    tmdb_id = 1000 + sum(map(ord, query)) % 9000
    return httpx.Response(200, json={"results": [{"id": tmdb_id, "name": query, "first_air_date": "2022-01-01"}]})


def test_import_des_series(client, session, settings, tmdb_on):
    tmdb_on.get(f"{TMDB}/search/tv").mock(side_effect=_search_tv)
    vues = [  # format reel des fichiers
        {
            "Titre": "Dark",
            "Nationalité": "DE",
            "Année début": 2017,
            "Année fin": 2020,
            "Statut": "En cours",  # statut de la serie, pas le mien
            "Mon suivi": "Terminé",
            "Épisodes restants": 0.0,
            "Note /20": 14.75,
            "Remarque": "Genial",
        },
        {"Titre": "Inconnue", "Année début": 2019, "Genre (groupe)": "Drame", "Note /20": None, "Remarque": ""},
        {"Titre": "Sans annee", "Mon suivi": "En cours", "Épisodes restants": 2.0, "Note /20": 0.5},
        {"Titre": "Lachee", "Année début": 2021, "Mon suivi": "Abandonné", "Épisodes restants": 9.0},
        {"Remarque": "ligne sans titre"},
    ]
    a_voir = [{"titre": "Severance", "annees": "2022", "nationalite": "US"}]

    report = importer.run(
        session, client=httpx.Client(), settings=settings, person=ME, vues=vues, a_voir=a_voir, now=NOW
    )

    assert report["vues"] == {
        "imported": 4,
        "alreadyThere": 0,
        "notFoundOnTmdb": ["Inconnue"],
        # meme nom mais ni annee ni pays confirmes
        "toCheck": [
            "Dark -> Dark (2022-01-01)",
            "Sans annee -> Sans annee (2022-01-01)",
            "Lachee -> Lachee (2022-01-01)",
        ],
    }
    # Reset : meme nom, annee et pays (FR) confirmes ; Dark Matter (2024) : annee differente
    assert not any(c.startswith("Reset") for c in report["aVoir"]["toCheck"])
    assert "Dark Matter -> Dark Matter (2022-01-01)" in report["aVoir"]["toCheck"]
    assert report["aVoir"]["imported"] == 7  # Severance + les 6 series validees
    # Dark est finie chez TMDB (Ended) : vue et terminee ; Inconnue (sans fiche) : vue.
    vu = {t["name"]: t for t in listing(client, "SERIE", "VU") + listing(client, "SERIE", "ARCHIVES")}
    assert set(vu) == {"Serie " + str(1000 + sum(map(ord, "Dark")) % 9000), "Inconnue"}
    dark = next(t for t in vu.values() if t["name"] != "Inconnue")
    assert dark["progress"] == {"seen": 5, "total": 5}  # vue = tous les episodes coches
    assert dark["rating"] == 7  # 14.75/20
    assert vu["Inconnue"]["rating"] is None
    en_cours = listing(client, "SERIE", "EN_COURS")
    assert len(en_cours) == 1
    assert en_cours[0]["progress"] == {"seen": 3, "total": 5}  # 2 episodes restants
    assert en_cours[0]["rating"] == 1
    archived = listing(client, "SERIE", "ABANDONNEES")
    assert archived[0]["abandoned"] is True
    assert archived[0]["status"] == "A_VOIR"  # etat calcule (aucun episode coche), garde pour la reprise
    assert archived[0]["progress"] == {"seen": 0, "total": 5}  # plus d'episodes restants que d'episodes

    inconnue = client.get(f"/api/media/titles/{vu['Inconnue']['id']}", params={"person": ME}).json()
    assert inconnue["source"] == "manual"
    assert inconnue["year"] == 2019
    assert inconnue["imported"] == {"Titre": "Inconnue", "Année début": 2019, "Genre (groupe)": "Drame"}
    fiche_dark = client.get(f"/api/media/titles/{dark['id']}", params={"person": ME}).json()
    assert fiche_dark["imported"]["Remarque"] == "Genial"

    a_voir_names = {t["name"] for t in listing(client, "SERIE", "A_VOIR")}
    assert "Serie 501" in a_voir_names  # Reset : la version francaise, pas la coreenne
    assert len(a_voir_names) == 7
    reset = session.query(Title).filter_by(external_id="501").one()
    assert "Voyage dans le temps" in reset.data

    again = importer.run(session, httpx.Client(), settings, ME, vues, a_voir, NOW)
    assert again["vues"]["imported"] == 0
    assert again["vues"]["alreadyThere"] == 4
    assert session.query(Title).filter_by(source="manual").count() == 1


def test_import_tmdb_en_panne(client, session, settings, tmdb_on):
    tmdb_on.get(f"{TMDB}/search/tv").respond(500)
    report = importer.run(session, httpx.Client(), settings, ME, [{"titre": "Dark"}], [], NOW)
    assert report["vues"]["notFoundOnTmdb"] == ["Dark"]
    assert len(report["aVoir"]["notFoundOnTmdb"]) == 6


def test_import_ligne_de_commande(settings, monkeypatch, tmp_path):
    monkeypatch.setattr(importer, "get_settings", lambda: settings)
    with pytest.raises(SystemExit):
        importer.main(["--person", "1"])

    settings.tmdb_api_key = "k"
    settings.database_url = f"sqlite:///{tmp_path / 'a.db'}"
    vues = tmp_path / "vues.json"
    vues.write_text('[{"titre": "Inconnue"}]', encoding="utf-8")
    monkeypatch.setattr(importer, "EXTRA_A_VOIR", [])
    monkeypatch.setattr(importer.tmdb, "search", lambda *a, **k: [])
    importer.main(["--person", "1", "--vues", str(vues)])
    importer.main(["--person", "1", "--vues", "vues.json"])  # relatif au dossier de la base

    # Hors du dossier de la base : refuse.
    outside = tmp_path.parent / "ailleurs.json"
    for path in (str(outside), "../ailleurs.json"):
        with pytest.raises(SystemExit):
            importer.main(["--person", "1", "--vues", path])


def test_annee_et_pays():
    assert importer.first_year("2022-2023") == 2022
    assert importer.first_year(None) is None
    assert importer.countries("UK / Etats-Unis") == {"GB", "US"}
    assert importer.countries(["France"]) == {"FR"}
    assert importer.countries("KOR") == {"KR"}
    assert importer.rating({"Note /20": "abc"}) is None
    assert importer.remaining({"Épisodes restants": None}) is None
    assert re.match(r"^\d{4}$", str(importer.first_year(2024)))


def _manual_title(session, name, year=None, person=ME, status="VU", archived=False):
    from app.models import PersonTitle

    title = Title(kind="SERIE", source="manual", name=name, year=year, data="{}", created_at=NOW.replace(tzinfo=None))
    session.add(title)
    session.flush()
    session.add(
        PersonTitle(
            person_id=person, title_id=title.id, status=status, archived=archived, updated_at=NOW.replace(tzinfo=None)
        )
    )
    session.commit()
    return title


def test_doublon_sans_image_reconnu_a_l_ajout(client, session, tmdb_on):
    """Une serie importee sans fiche (donc sans image), puis ajoutee depuis la recherche : un seul titre."""
    manual = _manual_title(session, "Serie 42", year=2020, status="EN_COURS")
    TV_OVERRIDES[42] = series(42, "Serie 42", 2020, poster_path="/42.jpg")
    fiche = add(client, "SERIE", "42", person=WIFE)
    assert fiche["id"] == manual.id  # la fiche importee devient la fiche TMDB
    assert fiche["posterUrl"].endswith("/42.jpg")
    assert session.query(Title).count() == 1
    # Importee "en cours" sans episode coche : l'etat calcule est "a voir".
    assert [t["id"] for t in listing(client, "SERIE", "A_VOIR")] == [manual.id]

    # Nom d'origine (fiche TMDB en francais, import sous le nom anglais) : reconnu aussi.
    other = _manual_title(session, "The Original", year=2021)
    TV_OVERRIDES[43] = series(43, "Le Titre Francais", 2021, original_name="The Original")
    assert add(client, "SERIE", "43")["id"] == other.id


def test_fiche_avec_image_gardee_plutot_qu_un_doublon_sans_image(client, session, tmdb_on):
    TV_OVERRIDES[50] = series(50, "Même Série", 2020, poster_path="/50.jpg")
    TV_OVERRIDES[51] = series(51, "Meme serie", 2020)  # doublon TMDB sans affiche
    first = add(client, "SERIE", "50")
    assert add(client, "SERIE", "51", person=WIFE)["id"] == first["id"]
    assert session.query(Title).count() == 1


def test_doublons_existants_fusionnes(client, session, tmdb_on):
    from app.media import library
    from app.models import PersonTitle

    TV_OVERRIDES[60] = series(60, "Fusion", 2020, poster_path="/60.jpg")
    good = add(client, "SERIE", "60", status="A_VOIR")
    # Doublons crees avant la correction : une fiche manuelle et une fiche TMDB sans image.
    manual = _manual_title(session, "Fusion", status="EN_COURS")
    session.add(EpisodeView(person_id=ME, title_id=manual.id, season=1, episode=1, seen_at=NOW.replace(tzinfo=None)))
    bare = Title(
        kind="SERIE", source="tmdb", external_id="61", name="FUSION", year=2020, data="{}",
        created_at=NOW.replace(tzinfo=None),
    )  # fmt: skip
    session.add(bare)
    session.flush()
    session.add(PersonTitle(person_id=WIFE, title_id=bare.id, status="VU", archived=False, updated_at=NOW))
    other_year = _manual_title(session, "Fusion", year=1990, person=WIFE)  # remake d'une autre epoque
    session.commit()

    assert library.merge_duplicates(session) == 2
    ids = {t.id for t in session.query(Title).all()}
    assert ids == {good["id"], other_year.id}
    fiche = client.get(f"/api/media/titles/{good['id']}", params={"person": ME}).json()
    assert fiche["status"] == "EN_COURS"  # le statut le plus avance est garde
    assert fiche["progress"]["seen"] == 1
    assert client.get(f"/api/media/titles/{good['id']}", params={"person": WIFE}).json()["status"] == "VU"


# ----- Series : 4 etats calcules, l'abandon seul est manuel -----


def episodes(client, title_id, season, episode, seen, person=ME):
    body = {"person": person, "season": season, "episode": episode, "seen": seen}
    r = client.put(f"/api/media/titles/{title_id}/episodes", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def ids(client, status, person=ME):
    return [t["id"] for t in listing(client, "SERIE", status, person)]


def returning(tmdb_id, name="Serie", next_date=None, aired=((1, 3), (2, 2)), next_ep=(3, 1)):
    """Serie en cours de diffusion : saisons diffusees `aired`, prochain episode `next_ep` le `next_date`."""
    nxt = {"air_date": next_date, "season_number": next_ep[0], "episode_number": next_ep[1]} if next_date else None
    return series(
        tmdb_id, name, 2020, status="Returning Series",
        seasons=[{"season_number": n, "episode_count": c} for n, c in aired],
        last_episode_to_air={"season_number": aired[-1][0], "episode_number": aired[-1][1]},
        next_episode_to_air=nxt,
    )  # fmt: skip


def test_transitions_automatiques_des_series(client, clock, tmdb_on):
    TV_OVERRIDES[80] = returning(80)  # 5 episodes diffuses, rien d'annonce
    title_id = add(client, "SERIE", "80")["id"]
    assert ids(client, "A_VOIR") == [title_id]  # aucun episode vu

    assert episodes(client, title_id, 1, 1, True)["status"] == "EN_COURS"  # des episodes diffuses restent
    episodes(client, title_id, 1, None, True)
    fiche = episodes(client, title_id, 2, None, True)
    assert (fiche["status"], fiche["upcoming"]) == ("TERMINE", False)  # tout vu, rien d'annonce
    assert ids(client, "TERMINE") == [title_id]

    # Terminee -> Vue : TMDB annonce un episode futur (et pas "en cours" : rien de diffuse n'est a voir).
    TV_OVERRIDES[80] = returning(80, next_date="2027-02-21")
    clock["now"] = NOW + timedelta(days=1)
    client.post("/api/media/refresh", params={"kind": "SERIE"})
    assert (ids(client, "VU"), ids(client, "EN_COURS"), ids(client, "TERMINE")) == ([title_id], [], [])
    card = listing(client, "SERIE", "VU")[0]
    assert card["nextEpisode"]["date"] == "2027-02-21"
    assert card["progress"] == {"seen": 5, "total": 5}

    # Vue -> En cours : l'episode annonce est sorti et n'est pas vu, sans attendre la relecture de la fiche.
    clock["now"] = datetime(2027, 2, 22, 6, 0, tzinfo=NOW.tzinfo)
    TV_OVERRIDES[80] = 500  # TMDB en panne : la fiche connue suffit
    assert (ids(client, "EN_COURS"), ids(client, "VU")) == ([title_id], [])
    card = listing(client, "SERIE", "EN_COURS")[0]
    assert (card["progress"], card["nextEpisode"]) == ({"seen": 5, "total": 6}, None)
    fiche = client.get(f"/api/media/titles/{title_id}", params={"person": ME}).json()
    assert fiche["seasons"][-1] == {"number": 3, "name": "Saison 3", "episodes": 1, "seen": []}
    # Plus rien d'annonce une fois l'episode vu : terminee.
    assert episodes(client, title_id, 3, 1, True)["status"] == "TERMINE"

    # La fiche relue annonce l'episode suivant : vue ; il sort : en cours.
    TV_OVERRIDES[80] = returning(80, next_date="2027-03-01", aired=((1, 3), (2, 2), (3, 1)), next_ep=(3, 2))
    fiche = client.post(f"/api/media/titles/{title_id}/refresh", params={"person": ME}).json()
    assert (fiche["status"], fiche["progress"]) == ("VU", {"seen": 6, "total": 6})
    clock["now"] = datetime(2027, 3, 1, 6, 0, tzinfo=NOW.tzinfo)  # sort aujourd'hui : pas encore "passe"
    assert ids(client, "VU") == [title_id]
    clock["now"] = datetime(2027, 3, 2, 6, 0, tzinfo=NOW.tzinfo)
    assert ids(client, "EN_COURS") == [title_id]

    # Decocher tout : a voir.
    for season in (1, 2, 3):
        fiche = episodes(client, title_id, season, None, False)
    assert fiche["status"] == "A_VOIR"


def test_aucun_etat_de_serie_choisi_a_la_main(client, tmdb_on):
    title_id = add(client, "SERIE", "42")["id"]
    episodes(client, title_id, 1, 1, True)
    put = client.put(f"/api/media/titles/{title_id}/status", json={"person": ME, "status": "EN_COURS"})
    assert put.status_code == 422
    # "A_VOIR" ne fait qu'ajouter a la liste : la serie commencee reste en cours.
    put = client.put(f"/api/media/titles/{title_id}/status", json={"person": ME, "status": "A_VOIR"})
    assert put.json()["status"] == "EN_COURS"
    # "VU" coche les episodes diffuses ; l'etat suit (ici terminee : rien d'annonce).
    put = client.put(f"/api/media/titles/{title_id}/status", json={"person": ME, "status": "VU"})
    assert (put.json()["status"], put.json()["progress"]) == ("TERMINE", {"seen": 5, "total": 5})


def test_knight_of_the_seven_kingdoms_vue_et_pas_en_cours(client, session, tmdb_on):
    """Saison diffusee entierement vue, prochain episode le 21/02 : "Vue", pas "En cours"."""
    from app.media import library
    from app.models import PersonTitle

    TV_OVERRIDES[90] = returning(
        90, "A Knight of the Seven Kingdoms", next_date="2027-02-21", aired=((1, 6),), next_ep=(2, 1)
    )
    title_id = add(client, "SERIE", "90", status="VU")["id"]
    assert (ids(client, "VU"), ids(client, "EN_COURS")) == ([title_id], [])

    # Rangee "en cours" par l'ancienne logique : corrigee par le recalcul (celui du demarrage).
    pt = session.query(PersonTitle).filter_by(title_id=title_id).one()
    pt.status = "EN_COURS"
    session.commit()
    assert library.reclassify_all(session, NOW) == 1
    assert pt.status == "VU"


def test_abandonner_et_reprendre(client, tmdb_on):
    def abandon(title_id, abandoned, person=ME):
        return client.put(f"/api/media/titles/{title_id}/abandon", json={"person": person, "abandoned": abandoned})

    def cycle(title_id, state):
        assert ids(client, state) == [title_id]
        fiche = abandon(title_id, True).json()
        assert fiche["abandoned"] is True
        # Figee dans "Abandonnees", quel que soit son etat.
        assert (ids(client, "ABANDONNEES"), ids(client, state)) == ([title_id], [])
        fiche = abandon(title_id, False).json()
        assert (fiche["abandoned"], fiche["status"]) == (False, state)
        assert (ids(client, "ABANDONNEES"), ids(client, state)) == ([], [title_id])

    TV_OVERRIDES[42] = returning(42)
    title_id = add(client, "SERIE", "42")["id"]
    cycle(title_id, "A_VOIR")
    episodes(client, title_id, 1, 1, True)
    cycle(title_id, "EN_COURS")
    episodes(client, title_id, 1, None, True)
    episodes(client, title_id, 2, None, True)
    cycle(title_id, "TERMINE")
    TV_OVERRIDES[42] = returning(42, next_date="2027-02-21")
    client.post("/api/media/refresh")
    cycle(title_id, "VU")

    # Abandonnee, elle le reste meme si on coche/decoche ; reprise, elle retombe dans l'etat calcule.
    abandon(title_id, True)
    episodes(client, title_id, 2, 2, False)
    assert ids(client, "ABANDONNEES") == [title_id]
    assert abandon(title_id, False).json()["status"] == "EN_COURS"

    assert abandon(title_id, True, person=WIFE).status_code == 409  # pas dans sa liste
    film_id = add(client, "FILM", "603")["id"]
    assert abandon(film_id, True).status_code == 422  # seulement les series
    assert abandon(999, True).status_code == 404


def test_reste_a_voir_par_annee_et_au_total(client, tmdb_on):
    def remaining(kind, person=ME):
        return client.get("/api/media/remaining", params={"person": person, "kind": kind}).json()

    assert remaining("SERIE") == {"total": 0, "titles": 0, "byYear": []}
    # Chaque episode compte dans l'annee de sa diffusion, pas celle du debut de la serie.
    dates = seasons_dates(s1=["2020-01-10", "2020-01-17", "2020-01-24"], s2=["2026-01-25", "2026-02-01"])
    TV_OVERRIDES[42] = {**series(42, "Serie 42", 2020), **dates}
    recent = add(client, "SERIE", "42")["id"]
    dates = seasons_dates(s1=["2018-01-10", "2018-01-17", "2018-01-24"], s2=["2026-03-01", None])
    TV_OVERRIDES[43] = {**series(43, "Serie 43", 2018), **dates}
    old = add(client, "SERIE", "43")
    assert old["remaining"] == 5  # sur la fiche
    fiche = episodes(client, recent, 1, 1, True)
    assert fiche["remaining"] == 4
    assert listing(client, "SERIE", "EN_COURS")[0]["remaining"] == 4
    assert remaining("SERIE") == {
        "total": 9,
        "titles": 2,
        "byYear": [
            {"year": 2026, "count": 3, "titles": 2},
            {"year": 2020, "count": 2, "titles": 1},
            {"year": 2018, "count": 3, "titles": 1},
            {"year": None, "count": 1, "titles": 1},
        ],
    }

    # Abandonnee : ne compte plus ; finie : rien a voir.
    client.put(f"/api/media/titles/{old['id']}/abandon", json={"person": ME, "abandoned": True})
    assert remaining("SERIE")["total"] == 4
    client.put(f"/api/media/titles/{recent}/status", json={"person": ME, "status": "VU"})
    assert remaining("SERIE") == {"total": 0, "titles": 0, "byYear": []}
    assert remaining("SERIE", person=WIFE)["total"] == 0

    # Films : un film "a voir" = un, hors archives.
    film = add(client, "FILM", "603")["id"]
    assert remaining("FILM") == {"total": 1, "titles": 1, "byYear": [{"year": 1999, "count": 1, "titles": 1}]}
    client.put(f"/api/media/titles/{film}/review", json={"person": ME, "archived": True})
    assert remaining("FILM")["total"] == 0
    client.put(f"/api/media/titles/{film}/review", json={"person": ME, "archived": False})
    client.put(f"/api/media/titles/{film}/status", json={"person": ME, "status": "VU"})
    assert remaining("FILM")["total"] == 0
    assert client.get("/api/media/remaining", params={"person": ME, "kind": "JEU"}).status_code == 422


def seasons_dates(first=1, **seasons):
    """Reponse TMDB "season/N" : seasons_dates(s1=["2020-01-10", ...]), numerotee a partir de `first`."""
    return {
        f"season/{name[1:]}": {
            "episodes": [{"episode_number": n, "air_date": d, "name": f"Nom {n}"} for n, d in enumerate(dates, first)]
        }
        for name, dates in seasons.items()
    }


def to_watch(client, person=ME, status="EN_COURS", **params):
    return client.get("/api/media/episodes", params={"person": person, "status": status, **params}).json()


def test_liste_des_episodes_a_voir(client, clock, tmdb_on):
    assert to_watch(client) == {"items": [], "total": 0, "page": 1, "pages": 1, "undated": 0}
    one = seasons_dates(s1=["2020-01-10", "2020-01-17", "2020-01-24"], s2=["2021-01-25", "2021-02-01"])
    TV_OVERRIDES[80] = {**returning(80, "Alpha", next_date="2027-02-21"), **one}
    alpha = add(client, "SERIE", "80")["id"]
    two = seasons_dates(s1=["2020-01-12", "2020-01-19", None], s2=["2021-01-26", "2021-02-02"])
    TV_OVERRIDES[81] = {**series(81, "Beta", 2020), **two}
    beta = add(client, "SERIE", "81")["id"]
    assert to_watch(client)["total"] == 0  # pas commencees : dans aucune des deux listes
    episodes(client, alpha, 1, 1, True)
    assert {e["series"] for e in to_watch(client)["items"]} == {"Alpha"}
    episodes(client, beta, 2, 2, True)

    data = to_watch(client)
    assert (data["total"], data["pages"], data["undated"]) == (8, 1, 1)
    assert to_watch(client, status="VU")["total"] == 0
    assert data["items"][0] == {
        "series": "Beta", "season": 1, "episode": 1, "date": "2020-01-12", "name": "Nom 1"
    }  # fmt: skip
    dates = [e["date"] for e in data["items"]]
    assert dates[:-1] == sorted(dates[:-1]) and dates[-1] is None  # sans date : a la fin
    assert {e["series"] for e in data["items"][:3]} == {"Alpha", "Beta"}  # series melangees

    page = to_watch(client, size=3, page=3)
    assert (page["page"], page["pages"], len(page["items"])) == (3, 3, 2)
    assert to_watch(client, size=3, page=9) == page  # page trop loin : la derniere
    assert to_watch(client, person=WIFE)["total"] == 0
    for wrong in ({"status": "EN_COURS", "page": 0}, {"status": "A_VOIR"}, {}):
        assert client.get("/api/media/episodes", params={"person": ME, **wrong}).status_code == 422

    client.put(f"/api/media/titles/{beta}/abandon", json={"person": ME, "abandoned": True})
    episodes(client, alpha, 1, None, True)
    episodes(client, alpha, 2, None, True)
    assert to_watch(client)["total"] == 0
    assert ids(client, "VU") == [alpha]
    # L'episode annonce est sorti, TMDB en panne : sa date annoncee sert, et la serie repasse "en cours".
    TV_OVERRIDES[80] = 500
    clock["now"] = datetime(2027, 2, 22, 6, 0, tzinfo=NOW.tzinfo)
    assert [(e["season"], e["episode"], e["date"]) for e in to_watch(client)["items"]] == [(3, 1, "2027-02-21")]
    assert to_watch(client, status="VU")["total"] == 0


def test_rafraichir_remplit_les_dates_series_en_cours_d_abord(client, tmdb_on):
    started = {}
    for external in (80, 81, 82):  # TMDB ne donne encore aucune date
        TV_OVERRIDES[external] = returning(external, f"Serie {external}")
        started[external] = add(client, "SERIE", str(external))["id"]
    episodes(client, started[82], 1, 1, True)  # la derniere ajoutee est la seule en cours
    assert to_watch(client)["undated"] == 4

    dates = seasons_dates(s1=["2020-01-10", "2020-01-17", "2020-01-24"], s2=["2021-01-25", "2021-02-01"])
    for external in (80, 82):
        TV_OVERRIDES[external] = {**returning(external, f"Serie {external}"), **dates}
    TV_OVERRIDES[81] = 500  # une fiche en panne n'arrete pas les autres
    stored = []
    real_store = library._store
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(library, "_store", lambda s, title, *a: stored.append(title.id) or real_store(s, title, *a))
        report = client.post("/api/media/refresh", params={"kind": "SERIE"}).json()
    assert (report["refreshed"], report["failed"]) == (2, 1)
    assert stored == [started[82], started[80], started[81]]
    data = to_watch(client)
    assert (data["total"], data["undated"], data["items"][0]["date"]) == (4, 0, "2020-01-17")


def test_numerotation_continue_d_une_saison_a_l_autre(client, tmdb_on):
    second = seasons_dates(first=4, s2=["2021-01-25", "2021-02-01"])  # saison 2 : episodes 4 et 5
    TV_OVERRIDES[80] = {**returning(80), **seasons_dates(s1=["2020-01-10"] * 3), **second}
    episodes(client, add(client, "SERIE", "80")["id"], 1, 1, True)
    last = to_watch(client)["items"][-1]
    assert (last["season"], last["episode"], last["date"], last["name"]) == (2, 2, "2021-02-01", "Nom 5")


def test_numerotation_continue_seuls_les_episodes_sortis_comptent(client, clock, tmdb_on):
    """Saison 2 numerotee 62 a 65, deux episodes sortis : TMDB annonce 4 episodes et le numero 64 pour le prochain."""
    second = seasons_dates(first=62, s2=["2026-01-25", "2026-02-01", "2027-02-21", "2027-02-28"])
    show = returning(80, next_date="2027-02-21", aired=((1, 3), (2, 4)), next_ep=(2, 64))
    show["last_episode_to_air"] = {"season_number": 2, "episode_number": 63}
    TV_OVERRIDES[80] = {**show, **seasons_dates(s1=["2020-01-10"] * 3), **second}
    title_id = add(client, "SERIE", "80")["id"]
    episodes(client, title_id, 1, None, True)

    def waiting():
        return [(e["season"], e["episode"], e["date"]) for e in to_watch(client)["items"]]

    assert waiting() == [(2, 1, "2026-01-25"), (2, 2, "2026-02-01")]
    # Le prochain sort, TMDB en panne : un seul episode de plus.
    TV_OVERRIDES[80] = 500
    clock["now"] = datetime(2027, 2, 22, 6, 0, tzinfo=NOW.tzinfo)
    assert waiting()[2:] == [(2, 3, "2027-02-21")]
    # Meme chose pour une saison annoncee qui n'est pas encore dans la fiche.
    TV_OVERRIDES[81] = returning(81, next_date="2027-03-01", next_ep=(3, 66))
    other = add(client, "SERIE", "81")["id"]
    for season in (1, 2):
        episodes(client, other, season, None, True)
    clock["now"] = datetime(2027, 3, 2, 6, 0, tzinfo=NOW.tzinfo)
    TV_OVERRIDES[81] = 500
    assert waiting()[-1] == (3, 1, "2027-03-01")


def test_episodes_relus_seulement_si_besoin(client, tmdb_on):
    def season_calls():
        return [
            c.request.url.params["append_to_response"]
            for c in tmdb_on.calls
            if c.request.url.path == "/3/tv/80" and "season/" in c.request.url.params["append_to_response"]
        ]

    TV_OVERRIDES[80] = returning(80)  # TMDB ne donne aucune date : la fiche reste utilisable
    fiche = add(client, "SERIE", "80")
    episodes(client, fiche["id"], 1, 1, True)
    assert (fiche["remaining"], to_watch(client)["undated"]) == (5, 4)
    dates = seasons_dates(s1=["2020-01-10", "2020-01-17", "2020-01-24"], s2=["2021-01-25", None])
    TV_OVERRIDES[80] = {**returning(80), **dates}
    for _ in range(2):
        client.post(f"/api/media/titles/{fiche['id']}/refresh", params={"person": ME})
    assert to_watch(client)["undated"] == 1
    # Saison 1 complete : plus relue ; saison 2 : une date manque encore.
    assert season_calls() == ["season/1,season/2", "season/1,season/2", "season/2"]


def test_etats_recalcules_au_demarrage(tmp_path, settings):
    """Base d'avant le modele a 5 etats : migree une fois, puis chaque serie recalculee au demarrage."""
    import json

    from app.main import create_app
    from app.models import PersonTitle

    path = tmp_path / "ancienne.db"
    settings.database_url = f"sqlite:///{path}"
    init_engine(settings.database_url).dispose()
    created = NOW.replace(tzinfo=None)
    seasons = [{"number": 1, "name": "Saison 1", "episodes": 2}]
    future = {"date": "2099-02-21", "season": 2, "episode": 1, "name": ""}
    rows = {  # nom : (donnees, statut, archivee, episodes vus)
        "Annoncee rangee en cours": ({"seasons": seasons, "nextEpisode": future}, "EN_COURS", False, 2),
        "Ancienne terminee": ({"seasons": seasons, "tmdbStatus": "Ended"}, "VU", True, 2),
        "Ancienne abandonnee": ({"seasons": seasons}, "EN_COURS", True, 1),
        "Vue sans suite": ({"seasons": seasons, "tmdbStatus": "Returning Series"}, "VU", False, 2),
        "Importee sans fiche": ({}, "VU", True, 0),
    }
    with new_session() as session:
        for name, (data, status, archived, seen) in rows.items():
            title = Title(kind="SERIE", source="tmdb", external_id=name, name=name, data=json.dumps(data),
                          created_at=created, fetched_at=created)  # fmt: skip
            session.add(title)
            session.flush()
            session.add(PersonTitle(person_id=ME, title_id=title.id, status=status, archived=archived,
                                    updated_at=created))  # fmt: skip
            for e in range(1, seen + 1):
                session.add(EpisodeView(person_id=ME, title_id=title.id, season=1, episode=e, seen_at=created))
        film = Title(kind="FILM", source="tmdb", external_id="603", name="Matrix", data="{}", created_at=created)
        session.add(film)
        session.flush()
        session.add(PersonTitle(person_id=ME, title_id=film.id, status="VU", archived=True, updated_at=created))
        session.commit()
    with sqlite3.connect(path) as conn:
        conn.execute("ALTER TABLE person_title DROP COLUMN abandoned")
    conn.close()

    create_app(settings, scheduler=False)
    with new_session() as session:
        got = {
            t.name: (pt.status, pt.archived, pt.abandoned)
            for t, pt in session.execute(select(Title, PersonTitle).join(PersonTitle)).all()
        }
    assert got == {
        "Annoncee rangee en cours": ("VU", False, False),
        "Ancienne terminee": ("TERMINE", False, False),
        "Ancienne abandonnee": ("EN_COURS", False, True),
        "Vue sans suite": ("TERMINE", False, False),
        "Importee sans fiche": ("TERMINE", False, False),
        "Matrix": ("VU", True, False),  # les films gardent leur archivage
    }
    create_app(settings, scheduler=False)  # deuxieme demarrage : l'abandon n'est pas redefait
    with new_session() as session:
        assert session.query(PersonTitle).filter_by(abandoned=True).count() == 1


# ----- Films : liste "a voir" depuis Decouvrir et depuis le brief -----


def test_film_a_voir_depuis_decouvrir(client, tmdb_on):
    step = discover_answer(client, "FILM", "603", False, later=True)
    assert step["item"]["externalId"] == "27205"  # le suivant, sans explorer la saga
    assert step["seen"] == 0
    assert [(t["name"], t["status"]) for t in listing(client, "FILM", "A_VOIR")] == [("Matrix", "A_VOIR")]
    assert listing(client, "FILM", "VU") == []
    # Les series aussi.
    discover_answer(client, "SERIE", "42", False, later=True)
    assert [t["name"] for t in listing(client, "SERIE", "A_VOIR")] == ["Serie 42"]


def test_film_a_voir_depuis_le_brief(client, session, tmdb_on):
    from app.sources.local import watch_section

    tmdb_on.get(f"{TMDB}/movie/550").respond(json=movie(550, "Fight Club", 1999))
    add(client, "FILM", "603", status="VU")
    section = watch_section(session, NOW.date())
    assert section.lines == ['Plutot un film ? "Fight Club" (proche de "Matrix", 1999).']
    assert section.to_dict()["actions"] == [
        {"line": 0, "type": "wish", "kind": "FILM", "externalId": "550", "name": "Fight Club"}
    ]

    def wish(external_id, person=ME):
        r = client.post("/api/media/wishlist", json={"person": person, "kind": "FILM", "externalId": external_id})
        assert r.status_code == 200, r.text
        return r.json()

    added = wish("550")
    assert (added["name"], added["status"], added["added"]) == ("Fight Club", "A_VOIR", True)
    assert [t["name"] for t in listing(client, "FILM", "A_VOIR")] == ["Fight Club"]
    assert wish("550")["added"] is False  # deja dans la liste
    assert (wish("603")["status"], wish("603")["added"]) == ("VU", False)  # un film vu ne redevient pas "a voir"
    assert wish("603", person=WIFE)["status"] == "A_VOIR"  # chacun sa liste

    # Le film est maintenant "a voir" : c'est lui que le brief propose, toujours avec son bouton.
    section = watch_section(session, NOW.date())
    assert section.lines[-1].startswith('Plutot un film ? "')
    assert section.actions[0]["externalId"] in ("550", "603")


def test_tache_du_matin(client, settings, monkeypatch, tmdb_on):
    from app import scheduler

    add(client, "SERIE", "42", status="EN_COURS")
    add(client, "FILM", "603", status="VU")  # fiche recente : pas relue
    calls = []
    monkeypatch.setattr(scheduler.library, "refresh_all", lambda *a, **k: calls.append(a) or {"refreshed": 1})
    scheduler.refresh_media(settings)
    assert len(calls) == 1
    job = scheduler.start_scheduler(settings)
    try:
        assert {j.id for j in job.get_jobs()} == {"media", "brief"}
    finally:
        job.shutdown(wait=False)


def test_famille_d_un_titre():
    assert discover.family_of({"name": "Grand Theft Auto: Vice City"}) == "grand theft auto"
    assert discover.family_of({"name": "Grand Theft Auto V"}) == "grand theft auto"
    assert discover.family_of({"name": "Grand Theft Auto IV - The Lost and Damned"}) == "grand theft auto"
    assert discover.family_of({"name": "The Witcher 3: Wild Hunt"}) == "the witcher"
    assert discover.family_of({"name": "Tetris"}) == "tetris"
    assert discover.same_family("assassins creed", "assassins creed odyssey")
    assert not discover.same_family("halo", "halloween")
    assert discover.family_of({"name": "Zelda", "family": "The Legend of Zelda"}) == "the legend of zelda"


def test_pas_trois_gta_a_la_suite(client, igdb_on):
    """Le nom envoye par l'ecran suffit a reconnaitre la licence, meme pour un jeu populaire."""
    discover_answer(client, "JEU", "5", True)  # Assassin's Creed II : 3, 20, 9 a suivre
    body = {"person": ME, "kind": "JEU", "externalId": "100", "seen": False, "name": "Assassin's Creed Odyssey"}
    step = client.post("/api/media/discover", json=body).json()
    assert step["item"]["externalId"] == "20"  # AC II puis AC Odyssey : pas un 3e Assassin's Creed
