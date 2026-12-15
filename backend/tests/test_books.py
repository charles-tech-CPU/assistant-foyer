import httpx

from app.models import Book
from tests.conftest import NOW

ME, WIFE = 1, 2
OL = "http://ol.test"
DOC = {
    "key": "/works/OL10263W",
    "title": "Le petit prince",
    "author_name": ["Antoine de Saint-Exupéry"],
    "first_publish_year": 1943,
    "cover_i": 10708272,
}
COVER = "https://covers.openlibrary.org/b/id/10708272-M.jpg"


def test_recherche_open_library(client, mock_http, settings):
    settings.openlibrary_url = OL
    route = mock_http.get(f"{OL}/search.json").respond(
        json={"docs": [DOC, {"key": "/works/X", "title": "Sans couverture"}, {"key": "/works/Y"}]}
    )

    results = client.get("/api/books/search", params={"q": "petit prince"}).json()

    assert results == [
        {
            "olKey": "/works/OL10263W",
            "title": "Le petit prince",
            "author": "Antoine de Saint-Exupéry",
            "year": 1943,
            "coverUrl": COVER,
        },
        {"olKey": "/works/X", "title": "Sans couverture", "author": None, "year": None, "coverUrl": None},
    ]
    request = route.calls.last.request
    assert request.url.params["q"] == "petit prince"
    assert request.headers["User-Agent"] == "assistant-foyer/1.0"

    route.mock(side_effect=httpx.ConnectError("refus"))
    r = client.get("/api/books/search", params={"q": "petit prince"})
    assert r.status_code == 502
    assert client.get("/api/books/search", params={"q": "p"}).status_code == 422


def test_ajout_avec_couverture_automatique_et_livre_partage(client, mock_http, settings, session):
    settings.openlibrary_url = OL
    route = mock_http.get(f"{OL}/search.json").respond(json={"docs": [{**DOC, "cover_i": None}, DOC]})

    r = client.post(
        "/api/books", json={"person": ME, "title": " Le petit prince ", "author": "Antoine de Saint-Exupéry"}
    )
    assert r.status_code == 201
    book = r.json()
    assert book["title"] == "Le petit prince"
    assert book["coverUrl"] == COVER  # premier resultat qui a une couverture
    assert (book["status"], book["rating"]) == ("A_LIRE", None)
    params = route.calls.last.request.url.params
    assert (params["title"], params["author"]) == ("Le petit prince", "Antoine de Saint-Exupéry")
    assert session.get(Book, book["id"]).ol_key == "/works/OL10263W"

    # Meme livre pour l'autre personne (meme titre et auteur, casse differente) : reutilise, pas de recherche.
    calls = route.call_count
    other = client.post(
        "/api/books",
        json={
            "person": WIFE,
            "title": "LE PETIT PRINCE",
            "author": "antoine de saint-exupéry",
            "status": "LU",
            "rating": 9,
        },
    ).json()
    assert other["id"] == book["id"]
    assert (other["status"], other["rating"]) == ("LU", 9)
    assert route.call_count == calls

    assert [b["title"] for b in client.get("/api/books", params={"person": ME}).json()] == ["Le petit prince"]
    assert client.get("/api/books", params={"person": WIFE, "status": "A_LIRE"}).json() == []
    assert client.get("/api/books", params={"person": WIFE, "status": "LU"}).json()[0]["rating"] == 9


def test_ajout_manuel_ou_open_library_en_panne(client, mock_http, settings):
    settings.openlibrary_url = OL
    route = mock_http.get(f"{OL}/search.json").mock(side_effect=httpx.ConnectError("refus"))

    r = client.post("/api/books", json={"person": ME, "title": "Carnet de famille"})
    assert r.status_code == 201
    assert r.json()["coverUrl"] is None
    assert r.json()["author"] is None

    calls = route.call_count
    r = client.post(
        "/api/books",
        json={
            "person": ME,
            "title": "Mon livre",
            "author": "",
            "coverUrl": "https://img.test/a.jpg",
            "olKey": "/works/OL1W",
        },
    )
    assert r.json()["coverUrl"] == "https://img.test/a.jpg"
    assert route.call_count == calls  # couverture donnee : pas de recherche
    # Meme oeuvre Open Library : reutilisee meme si le titre differe.
    again = client.post("/api/books", json={"person": WIFE, "title": "Autre titre", "olKey": "/works/OL1W"}).json()
    assert again["id"] == r.json()["id"]


def test_statut_note_correction_et_suppression(client, mock_http, settings, clock):
    settings.openlibrary_url = OL
    mock_http.get(f"{OL}/search.json").respond(json={"docs": []})
    book = client.post("/api/books", json={"person": ME, "title": "Dune", "author": "Frank Herbert"}).json()
    assert book["coverUrl"] is None

    r = client.put(f"/api/books/{book['id']}/status", json={"person": ME, "status": "EN_COURS"})
    assert r.json()["status"] == "EN_COURS"
    assert (
        client.put(f"/api/books/{book['id']}/status", json={"person": ME, "status": "LU", "rating": 11}).status_code
        == 422
    )
    assert client.put(f"/api/books/{book['id']}/status", json={"person": ME, "status": "FINI"}).status_code == 422
    r = client.put(f"/api/books/{book['id']}/status", json={"person": WIFE, "status": "LU", "rating": 8})
    assert r.json()["rating"] == 8  # ajoute a sa liste
    assert client.put("/api/books/999/status", json={"person": ME, "status": "LU"}).status_code == 404

    r = client.patch(
        f"/api/books/{book['id']}", json={"title": "Dune (tome 1)", "author": " ", "coverUrl": "https://img.test/d.jpg"}
    )
    assert r.json() == {
        "id": book["id"],
        "title": "Dune (tome 1)",
        "author": None,
        "coverUrl": "https://img.test/d.jpg",
    }
    assert client.patch("/api/books/999", json={"title": "x"}).status_code == 404

    # Retire de ma liste : le livre reste pour l'autre personne ; disparait quand plus personne ne l'a.
    assert client.delete(f"/api/books/{book['id']}", params={"person": ME}).status_code == 204
    assert client.get("/api/books", params={"person": ME}).json() == []
    assert client.get("/api/books", params={"person": WIFE}).json()[0]["title"] == "Dune (tome 1)"
    assert client.delete(f"/api/books/{book['id']}", params={"person": ME}).status_code == 404
    assert client.delete(f"/api/books/{book['id']}", params={"person": WIFE}).status_code == 204
    assert client.delete(f"/api/books/{book['id']}", params={"person": WIFE}).status_code == 404
    assert NOW  # horloge figee des tests
