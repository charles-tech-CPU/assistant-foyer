from datetime import datetime

from tests.conftest import PARIS


def test_devoirs_saisie_case_fait_et_suppression(client, clock):
    created = client.post(
        "/api/homework", json={"subject": " Maths ", "description": "Exercices p. 42", "dueDate": "2027-01-20"}
    )
    assert created.status_code == 201
    hw = created.json()
    assert hw["subject"] == "Maths"
    assert hw["done"] is False

    client.post("/api/homework", json={"subject": "Anglais", "description": "Vocabulaire", "dueDate": "2027-01-10"})
    assert [h["subject"] for h in client.get("/api/homework").json()] == ["Anglais", "Maths"]

    assert client.patch(f"/api/homework/{hw['id']}", json={"done": True}).json()["done"] is True
    updated = client.put(
        f"/api/homework/{hw['id']}", json={"subject": "Maths", "description": "p. 43", "dueDate": "2027-01-21"}
    )
    assert updated.json()["description"] == "p. 43"

    # Un devoir passe et fait disparait de la liste par defaut.
    clock["now"] = datetime(2027, 1, 25, 6, 0, tzinfo=PARIS)
    assert [h["subject"] for h in client.get("/api/homework").json()] == ["Anglais"]
    assert len(client.get("/api/homework", params={"includePast": "true"}).json()) == 2

    assert client.delete(f"/api/homework/{hw['id']}").status_code == 204
    assert client.delete(f"/api/homework/{hw['id']}").status_code == 404
    assert client.patch("/api/homework/999", json={"done": True}).status_code == 404


def test_devoir_invalide(client):
    response = client.post("/api/homework", json={"subject": "", "description": "x", "dueDate": "2027-01-20"})
    assert response.status_code == 422


def test_liste_a_regarder_et_suggestion_du_jour(client):
    for title, kind in (("Arcane", "SERIE"), ("Dune", "FILM"), ("Severance", "SERIE")):
        assert client.post("/api/watchlist", json={"title": title, "kind": kind}).status_code == 201
    items = client.get("/api/watchlist").json()
    assert [i["title"] for i in items] == ["Arcane", "Dune", "Severance"]
    assert sum(i["suggested"] for i in items) == 1

    arcane = items[0]
    assert client.patch(f"/api/watchlist/{arcane['id']}", json={"watched": True}).json()["watched"] is True
    items = client.get("/api/watchlist").json()
    assert items[-1]["title"] == "Arcane"
    assert not items[-1]["suggested"]

    assert client.delete(f"/api/watchlist/{arcane['id']}").status_code == 204
    assert client.patch(f"/api/watchlist/{arcane['id']}", json={"watched": True}).status_code == 404
    assert client.post("/api/watchlist", json={"title": "X", "kind": "LIVRE"}).status_code == 422


def test_sante(client):
    assert client.get("/api/health").json() == {"status": "ok"}
