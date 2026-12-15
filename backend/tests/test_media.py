import re
import sqlite3
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import inspect, select

from app.db import init_engine, new_session
from app.media import discover, igdb, importer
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
    assert fiche["finished"] is False  # un film n'est jamais une serie "terminee"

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
    # Entierement vue et finie chez TMDB (Ended) : terminee tout de suite, sans rien demander.
    assert fiche["status"] == "VU"
    assert fiche["finished"] is True
    assert fiche["archived"] is True
    assert listing(client, "SERIE", "VU") == []
    assert [t["id"] for t in listing(client, "SERIE", "ARCHIVES")] == [title_id]

    # Pour une serie vue, "archived" ne se decide pas a la main : c'est TMDB qui dit si elle est finie.
    r = client.put(
        f"/api/media/titles/{title_id}/review", json={"person": ME, "rating": 8, "note": " Top ", "archived": False}
    )
    assert r.json()["rating"] == 8
    assert r.json()["note"] == "Top"
    assert r.json()["archived"] is True

    fiche = episodes(1, 2, False).json()
    assert (fiche["status"], fiche["archived"]) == ("EN_COURS", False)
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
    assert (fiche["status"], fiche["archived"], fiche["finished"]) == ("VU", False, False)  # la suite arrive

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
    assert [t["name"] for t in listing(client, "SERIE", "ARCHIVES")] == ["Serie 42"]  # vue et finie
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
    add(client, "FILM", "603", status="VU")  # deja vu : pas propose
    assert watch_section(session, NOW.date()).lines == [
        'A decouvrir : la serie "Serie 42" (Science-Fiction & Fantastique ; sur Netflix). '
        "Une histoire de voyage dans le temps."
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
    assert archived[0]["status"] == "EN_COURS"  # abandonnee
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
    assert [t["id"] for t in listing(client, "SERIE", "EN_COURS")] == [manual.id]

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


def test_series_mal_classees_corrigees(client, session, tmdb_on):
    from app.media import library

    # Vue et "archivee" alors que la suite est annoncee : ce n'est pas une serie terminee.
    nxt = {"air_date": "2027-03-01", "season_number": 3, "episode_number": 1}
    TV_OVERRIDES[70] = series(70, "Suite annoncee", 2020, status="Returning Series", next_episode_to_air=nxt)
    TV_OVERRIDES[71] = series(71, "A jour", 2020, status="Returning Series")
    TV_OVERRIDES[72] = series(72, "Finie", 2020)
    ids = {n: add(client, "SERIE", str(n), status="VU")["id"] for n in (70, 71, 72)}
    abandoned = _manual_title(session, "Lachee", status="EN_COURS", archived=True)
    from app.models import PersonTitle

    for pt in session.query(PersonTitle).all():
        pt.archived = True
    pt = session.query(PersonTitle).filter_by(title_id=ids[72]).one()
    pt.archived = False
    session.commit()

    assert library.reclassify_all(session, NOW) == 3
    assert [t["id"] for t in listing(client, "SERIE", "EN_COURS")] == [ids[70]]
    assert [t["id"] for t in listing(client, "SERIE", "VU")] == [ids[71]]
    assert [t["id"] for t in listing(client, "SERIE", "ARCHIVES")] == [ids[72]]
    assert [t["id"] for t in listing(client, "SERIE", "ABANDONNEES")] == [abandoned.id]


def test_nouvelle_saison_au_rafraichissement(client, clock, tmdb_on):
    title_id = add(client, "SERIE", "42", status="VU")["id"]
    assert [t["id"] for t in listing(client, "SERIE", "ARCHIVES")] == [title_id]

    # Le lendemain, TMDB annonce une saison 3 : la serie terminee repasse en cours, sans attendre 7 jours.
    nxt = {"air_date": "2027-02-01", "season_number": 3, "episode_number": 1}
    TV_OVERRIDES[42] = series(42, "Serie 42", 2020, status="Returning Series", next_episode_to_air=nxt)
    clock["now"] = NOW + timedelta(days=1)
    report = client.post("/api/media/refresh", params={"kind": "SERIE"}).json()
    assert report == {"refreshed": 1, "failed": 0, "reclassified": 0}
    fiche = client.get(f"/api/media/titles/{title_id}", params={"person": ME}).json()
    assert (fiche["status"], fiche["archived"]) == ("EN_COURS", False)

    # Episodes deja diffuses en plus (saison 3 sortie) : en cours aussi.
    TV_OVERRIDES[42] = series(
        42, "Serie 42", 2020,
        seasons=[{"season_number": 1, "episode_count": 3}, {"season_number": 2, "episode_count": 2},
                 {"season_number": 3, "episode_count": 1}],
        last_episode_to_air={"season_number": 3, "episode_number": 1},
    )  # fmt: skip
    client.put(f"/api/media/titles/{title_id}/episodes", json={"person": ME, "season": 2, "seen": True})
    fiche = client.post(f"/api/media/titles/{title_id}/refresh", params={"person": ME}).json()
    assert fiche["status"] == "EN_COURS"
    assert fiche["progress"] == {"seen": 5, "total": 6}

    # Source en panne : compte comme echec, la fiche est gardee.
    TV_OVERRIDES[42] = 500
    assert client.post("/api/media/refresh").json()["failed"] == 1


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
