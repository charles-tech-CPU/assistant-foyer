import re
from datetime import timedelta

import httpx
import pytest

from app.media import importer, onboarding, rawg
from app.models import EpisodeView, Title
from tests.conftest import CAL, NOW

TMDB = "https://api.themoviedb.org/3"
RAWG = "https://api.rawg.io/api"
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
    onboarding._popular.clear()


@pytest.fixture
def tmdb_on(settings, mock_http):
    settings.tmdb_api_key = "cle-v3"
    settings.rawg_api_key = "cle-rawg"
    TV_OVERRIDES.clear()
    mock_http.get(f"{TMDB}/movie/603").respond(json=MATRIX)
    mock_http.get(f"{TMDB}/collection/2344").respond(json={"parts": PARTS})
    mock_http.get(f"{TMDB}/movie/popular", params={"page": "1"}).respond(json={"results": POPULAR})
    mock_http.get(f"{TMDB}/movie/popular", params={"page": "2"}).respond(json={"results": []})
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
    assert fiche["suggestArchive"] is False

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
    assert fiche["status"] == "VU"
    assert fiche["suggestArchive"] is True

    r = client.put(
        f"/api/media/titles/{title_id}/review", json={"person": ME, "rating": 8, "note": " Top ", "archived": True}
    )
    assert r.json()["rating"] == 8
    assert r.json()["note"] == "Top"
    assert r.json()["suggestArchive"] is False
    assert listing(client, "SERIE", "VU") == []
    assert [t["id"] for t in listing(client, "SERIE", "ARCHIVES")] == [title_id]

    assert episodes(1, 2, False).json()["status"] == "EN_COURS"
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
    client.put(f"/api/media/titles/{title_id}/status", json={"person": ME, "status": "VU"})
    assert client.get(f"/api/media/titles/{title_id}", params={"person": ME}).json()["suggestArchive"] is False

    # TMDB en panne : on garde la fiche connue.
    TV_OVERRIDES[42] = 500
    clock["now"] = NOW + timedelta(days=20)
    assert client.get(f"/api/media/titles/{title_id}", params={"person": ME}).json()["statusLabel"] == (
        "En cours de diffusion"
    )


def test_defilement_des_films(client, tmdb_on):
    def answer(tmdb_id, seen):
        r = client.post("/api/media/onboarding", json={"person": ME, "tmdbId": tmdb_id, "seen": seen})
        assert r.status_code == 200, r.text
        return r.json()

    start = client.get("/api/media/onboarding/next", params={"person": ME}).json()
    assert start["answered"] == 0
    assert start["film"]["externalId"] == "603"  # le plus populaire
    assert start["film"]["reason"] is None

    # Vu -> on enchaine sur la saga, dans l'ordre de sortie, puis les recommandations TMDB.
    step = answer("603", True)
    assert step["film"]["externalId"] == "604"
    assert step["film"]["reason"] == "Même saga que « Matrix »"
    assert answer("604", False)["film"]["externalId"] == "605"
    step = answer("605", False)
    assert step["film"]["externalId"] == "550"
    assert step["film"]["reason"] == "Proche de « Matrix »"
    step = answer("550", False)
    assert step["film"]["externalId"] == "27205"  # retour a la popularite, Matrix deja repondu
    assert step["film"]["reason"] is None
    assert step["answered"] == 4
    assert step["seen"] == 1
    assert [t["name"] for t in listing(client, "FILM", "VU")] == ["Matrix"]

    answer("27205", False)
    answer("862", False)
    assert client.get("/api/media/onboarding/next", params={"person": ME}).json()["film"] is None
    # Chacun son defilement.
    assert client.get("/api/media/onboarding/next", params={"person": WIFE}).json()["film"]["externalId"] == "603"


def test_films_deja_dans_la_liste_pas_reproposes(client, tmdb_on):
    add(client, "FILM", "603", status="A_VOIR")
    tmdb_on.get(f"{TMDB}/collection/2344").respond(500)
    assert client.get("/api/media/onboarding/next", params={"person": ME}).json()["film"]["externalId"] == "27205"
    # Saga illisible : on se rabat sur les recommandations.
    step = client.post("/api/media/onboarding", json={"person": ME, "tmdbId": "603", "seen": True}).json()
    assert step["film"]["externalId"] == "550"


def test_sans_cle_ou_source_en_panne(client, settings, mock_http):
    params = {"person": ME, "kind": "FILM", "q": "x"}
    r = client.get("/api/media/search", params=params)
    assert r.status_code == 503
    assert r.json()["detail"] == "Recherche TMDB non configurée (clé API manquante)."
    assert client.get("/api/media/search", params={**params, "kind": "JEU"}).status_code == 503
    assert client.get("/api/media/onboarding/next", params={"person": ME}).status_code == 503

    settings.tmdb_api_key = "k"
    mock_http.get(f"{TMDB}/search/movie").respond(500)
    assert client.get("/api/media/search", params=params).status_code == 502
    mock_http.get(f"{TMDB}/movie/1").mock(side_effect=httpx.ConnectTimeout("lent"))
    r = client.post("/api/media/titles", json={"person": ME, "kind": "FILM", "externalId": "1", "status": "VU"})
    assert r.status_code == 502
    assert listing(client, "FILM", "VU") == []


def test_jeux_et_licences(client, tmdb_on):
    tmdb_on.get(f"{RAWG}/games", params={"search": "assassin"}).respond(
        json={"results": [{"id": 5, "name": "Assassin's Creed II", "released": "2009-11-17", "background_image": "i"}]}
    )
    tmdb_on.get(f"{RAWG}/games/5").respond(
        json={
            "id": 5,
            "name": "Assassin's Creed II",
            "released": "2009-11-17",
            "background_image": "i",
            "description_raw": "Ezio",
            "genres": [{"name": "Action"}],
            "tags": [{"name": "Open World", "language": "eng"}, {"name": "Открытый мир", "language": "rus"}],
            "platforms": [{"platform": {"name": "PC"}}],
            "developers": [{"name": "Ubisoft Montreal"}],
        }
    )
    tmdb_on.get(f"{RAWG}/games/5/game-series").respond(
        json={
            "results": [
                {"id": 3, "name": "Assassin's Creed", "released": "2007-11-13"},
                {"id": 9, "name": "Assassin's Creed: Unity", "released": "2014-11-11"},
            ]
        }
    )
    found = client.get("/api/media/search", params={"person": ME, "kind": "JEU", "q": "assassin"}).json()
    assert found[0]["typeLabel"] == "Jeu vidéo"
    assert found[0]["externalId"] == "5"
    fiche = add(client, "JEU", "5", status="EN_COURS")
    assert fiche["franchise"] == "Assassin's Creed"
    assert fiche["platforms"] == ["PC"]
    assert fiche["themes"] == ["Open World"]
    assert [r["name"] for r in fiche["recommendations"]] == ["Assassin's Creed", "Assassin's Creed: Unity"]
    assert listing(client, "JEU", "EN_COURS")[0]["franchise"] == "Assassin's Creed"


def test_nom_de_licence():
    zelda = {"id": 2, "name": "Zelda II", "released": "1987-01-14"}
    botw = {"id": 8, "name": "The Legend of Zelda: Breath of the Wild", "released": "2017-03-03"}
    first = {"id": 1, "name": "The Legend of Zelda", "released": "1986-02-21"}
    assert rawg.franchise(botw, [zelda, first]) == {"key": "1", "name": "The Legend of Zelda"}
    assert rawg.franchise(botw, []) is None


def test_personnes_du_foyer(client, mock_http):
    route = mock_http.get(f"{CAL}/api/persons")
    route.respond(json=[{"id": 1, "firstName": "Charles", "color": "#2f6fdb", "lastName": "X"}])
    assert client.get("/api/media/persons").json() == [{"id": 1, "firstName": "Charles", "color": "#2f6fdb"}]
    route.respond(500)
    assert client.get("/api/media/persons").status_code == 503


def test_suggestion_du_brief(client, tmdb_on, session):
    from app.sources.local import watch_section

    assert watch_section(session, NOW.date()).lines == []
    add(client, "SERIE", "42", person=WIFE)  # "a voir" pour ma femme : propose au foyer
    add(client, "FILM", "603", status="VU")  # deja vu : pas propose
    assert watch_section(session, NOW.date()).lines == ['Pourquoi pas la serie "Serie 42" ?']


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
    vu = {t["name"]: t for t in listing(client, "SERIE", "VU")}
    assert set(vu) == {"Serie " + str(1000 + sum(map(ord, "Dark")) % 9000), "Inconnue"}
    dark = next(t for t in vu.values() if t["name"] != "Inconnue")
    assert dark["progress"] == {"seen": 5, "total": 5}  # vue = tous les episodes coches
    assert dark["rating"] == 7  # 14.75/20
    assert vu["Inconnue"]["rating"] is None
    en_cours = listing(client, "SERIE", "EN_COURS")
    assert len(en_cours) == 1
    assert en_cours[0]["progress"] == {"seen": 3, "total": 5}  # 2 episodes restants
    assert en_cours[0]["rating"] == 1
    archived = listing(client, "SERIE", "ARCHIVES")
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


def test_annee_et_pays():
    assert importer.first_year("2022-2023") == 2022
    assert importer.first_year(None) is None
    assert importer.countries("UK / Etats-Unis") == {"GB", "US"}
    assert importer.countries(["France"]) == {"FR"}
    assert importer.countries("KOR") == {"KR"}
    assert importer.rating({"Note /20": "abc"}) is None
    assert importer.remaining({"Épisodes restants": None}) is None
    assert re.match(r"^\d{4}$", str(importer.first_year(2024)))
