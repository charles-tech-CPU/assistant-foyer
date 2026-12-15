import httpx
import pytest
from sqlalchemy import create_engine, inspect, text

from app import music
from app.db import init_engine
from app.music import MusicRequest, parse

SEARCH = "https://api.spotify.com/v1/search"
TOKEN = "https://accounts.spotify.com/api/token"


@pytest.fixture(autouse=True)
def no_token():
    music.forget_token()


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("mets de la musique de Stromae", MusicRequest("Stromae", "artist")),
        ("Mets du Stromae", MusicRequest("Stromae", "artist")),
        ("écoute des chansons d'Angèle stp", MusicRequest("Angèle", "artist")),
        ("mets l'artiste Orelsan sur Spotify", MusicRequest("Orelsan", "artist")),
        ("trouve-moi l'album Racine carrée de Stromae", MusicRequest("Racine carrée", "album", "Stromae")),
        ("Tu peux me trouver l'album Multitude ?", MusicRequest("Multitude", "album")),
        ("mets son album Racine carrée", MusicRequest("Racine carrée", "album")),
        ("joue la chanson Formidable", MusicRequest("Formidable", "track")),
        ("passe-moi le morceau Bal de Paris de Blankass", MusicRequest("Bal de Paris", "track", "Blankass")),
        ("joue Formidable", MusicRequest("Formidable")),
        ("cherche Alors on danse sur spotify", MusicRequest("Alors on danse")),
        # Pas de la musique : la question part au modele.
        ("trouve-moi une recette de crêpes", None),
        ("Qu'est-ce qu'on fait ce soir ?", None),
        ("mets un minuteur de 10 minutes", None),
        ("lance la machine", None),
        ("passe le bonjour à mamie", None),
        ("joue avec moi", None),
        ("écoute, j'ai une question", None),
        ("c'est quoi le meilleur album de Stromae ?", None),
        ("mets", None),
    ],
)
def test_reconnaissance_de_la_demande(message, expected):
    assert parse(message) == expected


def artist(spotify_id, name, followers=0, **extra):
    return {
        "id": spotify_id,
        "name": name,
        "genres": ["chanson francaise"],
        "images": [
            {"url": f"https://i.scdn.co/{spotify_id}-640", "width": 640},
            {"url": f"https://i.scdn.co/{spotify_id}-320", "width": 320},
            {"url": f"https://i.scdn.co/{spotify_id}-160", "width": 160},
            {"url": f"https://i.scdn.co/{spotify_id}-64", "width": 64},
        ],
        "external_urls": {"spotify": f"https://open.spotify.com/artist/{spotify_id}"},
        "followers": {"total": followers},
        **extra,
    }


STROMAE = artist("stromae", "Stromae")
RACINE = {
    "id": "racine",
    "name": "Racine Carrée",
    "release_date": "2013-08-16",
    "artists": [{"name": "Stromae"}],
    "images": [{"url": "https://i.scdn.co/racine", "width": 300}],
    "external_urls": {"spotify": "https://open.spotify.com/album/racine"},
}
FORMIDABLE = {
    "id": "formidable",
    "name": "Formidable",
    "artists": [{"name": "Stromae"}],
    "album": {"name": "Racine Carrée", "images": [{"url": "https://i.scdn.co/racine", "width": 300}]},
    "external_urls": {"spotify": "https://open.spotify.com/track/formidable"},
}


def found(**by_type):
    return {kind: {"items": items} for kind, items in by_type.items()}


@pytest.fixture
def spotify(settings, mock_http):
    settings.spotify_client_id = "client-spotify"
    settings.spotify_client_secret = "secret-spotify"
    mock_http.post(TOKEN).respond(json={"access_token": "jeton-1", "token_type": "Bearer", "expires_in": 3600})
    return mock_http


def ask(client, message):
    r = client.post("/api/chat", json={"message": message})
    assert r.status_code == 200, r.text
    return r.json()


def test_un_artiste_trouve(client, spotify):
    route = spotify.get(SEARCH).respond(json=found(artists=[STROMAE, artist("autre", "Stromae Tribute")]))
    reply = ask(client, "mets de la musique de Stromae")["reply"]
    assert reply["content"] == "Voici l'artiste « Stromae » sur Spotify."
    assert reply["music"] == [
        {
            "kind": "artist",
            "name": "Stromae",
            "details": "Artiste · chanson francaise",
            "imageUrl": "https://i.scdn.co/stromae-160",  # la plus petite d'au moins 160 px
            "url": "https://open.spotify.com/artist/stromae",
        }
    ]
    request = route.calls.last.request
    assert request.url.params["q"] == "Stromae"
    assert request.url.params["type"] == "artist"
    assert request.url.params["market"] == "FR"
    assert request.headers["Authorization"] == "Bearer jeton-1"
    token = spotify.calls[0].request
    assert token.url == TOKEN
    assert token.headers["Authorization"].startswith("Basic ")  # client credentials
    assert token.content == b"grant_type=client_credentials"

    # Gardee dans le chat du jour, avec ses resultats ; le modele n'a pas ete appele.
    history = client.get("/api/chat").json()
    assert [m["role"] for m in history] == ["user", "assistant"]
    assert history[1]["music"][0]["name"] == "Stromae"
    assert history[0]["music"] is None


def test_plusieurs_artistes_du_meme_nom(client, spotify):
    names = [artist(f"a{i}", "Angel") for i in range(4)] + [artist("x", "Angèle")]
    spotify.get(SEARCH).respond(json=found(artists=names))
    reply = ask(client, "mets l'artiste Angel")["reply"]
    assert reply["content"] == "J'ai trouvé plusieurs résultats pour « Angel » sur Spotify : lequel veux-tu ?"
    assert [r["url"] for r in reply["music"]] == [f"https://open.spotify.com/artist/a{i}" for i in range(3)]


def test_album_avec_artiste_et_repli_sans_filtre(client, spotify):
    def search(request: httpx.Request) -> httpx.Response:
        if "artist:" in request.url.params["q"]:
            return httpx.Response(200, json=found(albums=[]))  # "de Stromae" mal compris : rien
        assert request.url.params["q"] == "Racine carrée Stromae"
        return httpx.Response(200, json=found(albums=[RACINE]))

    spotify.get(SEARCH).mock(side_effect=search)
    reply = ask(client, "trouve-moi l'album Racine carrée de Stromae")["reply"]
    assert reply["content"] == "Voici l'album « Racine Carrée » sur Spotify."
    assert reply["music"][0]["details"] == "Album · Stromae · 2013"
    assert [c.request.url.params["q"] for c in spotify.calls if c.request.url.host == "api.spotify.com"] == [
        "Racine carrée artist:Stromae",
        "Racine carrée Stromae",
    ]


def test_demande_vague_le_meilleur_de_chaque_type(client, spotify):
    route = spotify.get(SEARCH).respond(
        json=found(artists=[artist("f", "Formidable Band")], tracks=[FORMIDABLE], albums=[RACINE])
    )
    reply = ask(client, "joue Formidable")["reply"]
    assert route.calls.last.request.url.params["type"] == "artist,track,album"
    # Le titre porte exactement le nom demande : c'est lui.
    assert [(r["kind"], r["name"], r["details"]) for r in reply["music"]] == [
        ("track", "Formidable", "Titre · Stromae · Racine Carrée")
    ]
    assert reply["content"] == "Voici le titre « Formidable » sur Spotify."

    route.respond(json=found(artists=[artist("f", "Formidable Band")], tracks=[], albums=[RACINE]))
    reply = ask(client, "joue Formid")["reply"]  # rien d'exact : un de chaque type pour choisir
    assert [r["kind"] for r in reply["music"]] == ["artist", "album"]


def test_rien_trouve(client, spotify):
    spotify.get(SEARCH).respond(json=found(tracks=[]))
    reply = ask(client, "joue la chanson Zzzz")["reply"]
    assert reply["content"] == "Je n'ai rien trouvé sur Spotify pour « Zzzz »."
    assert reply["music"] is None


def test_jeton_expire_redemande(client, spotify):
    tokens = iter(["jeton-0", "jeton-1", "jeton-2"])
    spotify.post(TOKEN).mock(
        side_effect=lambda r: httpx.Response(200, json={"access_token": next(tokens), "expires_in": 3600})
    )

    def search(request: httpx.Request) -> httpx.Response:
        if request.headers["Authorization"] == "Bearer jeton-0":
            return httpx.Response(401)
        return httpx.Response(200, json=found(artists=[STROMAE]))

    spotify.get(SEARCH).mock(side_effect=search)
    assert ask(client, "mets du Stromae")["reply"]["music"][0]["name"] == "Stromae"
    # Le jeton valide est reutilise.
    ask(client, "mets du Stromae")
    assert len([c for c in spotify.calls if c.request.url.host == "accounts.spotify.com"]) == 2


def test_spotify_non_configure_ou_en_panne(client, settings, mock_http):
    r = client.post("/api/chat", json={"message": "mets du Stromae"})
    assert r.status_code == 503
    assert "SPOTIFY_CLIENT_ID" in r.json()["detail"]

    settings.spotify_client_id, settings.spotify_client_secret = "id", "secret"
    mock_http.post(TOKEN).respond(json={"access_token": "t", "expires_in": 3600})
    mock_http.get(SEARCH).respond(500)
    r = client.post("/api/chat", json={"message": "mets du Stromae"})
    assert r.status_code == 502
    assert r.json()["detail"] == "Spotify ne répond pas pour le moment."
    mock_http.get(SEARCH).respond(401)  # refus persistant : pas de boucle
    assert client.post("/api/chat", json={"message": "mets du Stromae"}).status_code == 502
    assert client.get("/api/chat").json() == []  # rien d'enregistre


def test_resultat_sans_image_ni_lien():
    item = {"id": "x", "name": "Inconnu", "images": [{"url": "https://i.scdn.co/petit", "width": 64}]}
    assert music.result("artist", item)["imageUrl"] == "https://i.scdn.co/petit"
    assert music.result("artist", {"id": "x", "name": "Inconnu"}) == {
        "kind": "artist",
        "name": "Inconnu",
        "details": "Artiste",
        "imageUrl": None,
        "url": "https://open.spotify.com/artist/x",
    }


def test_colonne_data_ajoutee_au_chat_existant(tmp_path):
    url = f"sqlite:///{tmp_path / 'old.db'}"
    old = create_engine(url)
    with old.begin() as conn:
        conn.execute(
            text(
                "CREATE TABLE chat_message (id INTEGER PRIMARY KEY, day DATE, role VARCHAR(10), content TEXT, "
                "created_at DATETIME)"
            )
        )
    old.dispose()
    engine = init_engine(url)
    assert "data" in {c["name"] for c in inspect(engine).get_columns("chat_message")}
    engine.dispose()
