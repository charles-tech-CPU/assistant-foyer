from datetime import date

import pytest

from app.dictation import parse

TODAY = date(2027, 1, 19)  # un mardi
PERSONS = [{"id": 1, "firstName": "Charles"}, {"id": 4, "firstName": "Caitlyn"}]


@pytest.mark.parametrize(
    ("text", "title", "day", "start", "end"),
    [
        ("Rendez-vous dentiste mardi 14h", "Rendez-vous dentiste", "2027-01-26", "14:00", "15:00"),
        ("Dîner chez Paul demain à 20h30", "Dîner chez Paul", "2027-01-20", "20:30", "21:30"),
        ("réunion le 12 mars de 9h à 10h30", "Réunion", "2027-03-12", "09:00", "10:30"),
        ("Piscine samedi", "Piscine", "2027-01-23", None, None),
        ("vaccin le 3 janvier", "Vaccin", "2028-01-03", None, None),  # date passee : l'an prochain
        ("Coiffeur après-demain à quatorze heures trente", "Coiffeur", "2027-01-21", "14:30", "15:30"),
        (
            "une réunion parents profs jeudi prochain à 18 h",
            "Une réunion parents profs",
            "2027-01-28",
            "18:00",
            "19:00",
        ),
        ("Appeler mamie à 3 heures de l'après-midi", "Appeler mamie", "2027-01-19", "15:00", "16:00"),
        ("garage le 25", "Garage", "2027-01-25", None, None),
        ("garage le 5", "Garage", "2027-02-05", None, None),  # le 5 est passe : le mois prochain
        ("Kiné dans 3 jours à midi", "Kiné", "2027-01-22", "12:00", "13:00"),
        ("Visite 02/03", "Visite", "2027-03-02", None, None),
        ("Fête vendredi 5 février 2027", "Fête", "2027-02-05", None, None),
        ("rien de précis", "Rien de précis", "2027-01-19", None, None),
        ("le 31 février", "31 février", "2027-01-19", None, None),
    ],
)
def test_rendez_vous_dicte(text, title, day, start, end):
    event = parse(text, TODAY, PERSONS)
    assert (event["title"], event["date"], event["startTime"], event["endTime"]) == (title, day, start, end)
    assert event["allDay"] is (start is None)


def test_personnes_citees():
    event = parse("Orthophoniste pour Caitlyn lundi à 17h", TODAY, PERSONS)
    assert event["personIds"] == [4]
    assert event["title"] == "Orthophoniste"
    assert parse("Cinéma avec Charles et Caitlyn", TODAY, PERSONS)["personIds"] == [1, 4]
    assert parse("Cinéma avec Charles", TODAY, PERSONS)["title"] == "Cinéma"
    assert parse("à demain", TODAY)["title"] == "Rendez-vous"  # rien d'autre que la date
    assert parse("Cinéma", TODAY)["dateFound"] is False


def test_ajout_au_calendrier_et_brief_a_jour(client, mock_http):
    import json as _json

    import httpx

    from tests.conftest import CAL
    from tests.test_brief import mock_sources, section

    mock_sources(mock_http)
    mock_http.get(f"{CAL}/api/persons").respond(json=[{"id": 4, "firstName": "Caitlyn"}])
    parsed = client.post("/api/calendar/parse", json={"text": "Dentiste pour Caitlyn à 17h"}).json()
    assert parsed["title"] == "Dentiste"
    assert (parsed["date"], parsed["startTime"], parsed["personIds"]) == ("2027-01-19", "17:00", [4])

    client.get("/api/brief/today")  # brief deja prepare ce matin
    events = []

    def created(request: httpx.Request) -> httpx.Response:
        events.append(_json.loads(request.content))
        return httpx.Response(200, json={"id": 99, **events[-1]})

    mock_http.post(f"{CAL}/api/events").mock(side_effect=created)
    mock_http.get(f"{CAL}/api/events").respond(  # l'agenda du jour, relu apres l'ajout
        json=[{"title": "Dentiste", "allDay": False, "startTime": "17:00:00", "endTime": "18:00:00", "personIds": [4]}]
    )
    body = {"title": "Dentiste", "date": "2027-01-19", "startTime": "17:00", "endTime": "18:00", "personIds": [4]}
    r = client.post("/api/calendar/events", json=body)
    assert r.status_code == 201
    assert events == [
        {
            "title": "Dentiste",
            "allDay": False,
            "startDate": "2027-01-19",
            "endDate": "2027-01-19",
            "startTime": "17:00:00",
            "endTime": "18:00:00",
            "personIds": [4],
        }
    ]
    agenda = section(client.get("/api/brief/today").json(), "agenda")["lines"]
    assert agenda[0] == "17h00 - 18h00 : Dentiste - Caitlyn"

    # Toute la journee ; heures incoherentes refusees ; calendrier en panne.
    r = client.post("/api/calendar/events", json={"title": "Piscine", "date": "2027-01-23"})
    assert (r.status_code, events[-1]["allDay"], events[-1]["startTime"]) == (201, True, None)
    assert client.post("/api/calendar/events", json={**body, "endTime": "16:00"}).status_code == 422
    assert client.post("/api/calendar/events", json={**body, "startTime": None}).status_code == 422
    mock_http.post(f"{CAL}/api/events").respond(500)
    assert client.post("/api/calendar/events", json=body).status_code == 502
    mock_http.get(f"{CAL}/api/persons").respond(500)
    assert client.post("/api/calendar/parse", json={"text": "Dentiste pour Caitlyn"}).json()["personIds"] == []


def test_ajout_sans_brief_prepare(client, mock_http):
    from tests.conftest import CAL

    mock_http.post(f"{CAL}/api/events").respond(json={"id": 1})
    body = {"title": "Dentiste", "date": "2027-01-19"}
    assert client.post("/api/calendar/events", json=body).status_code == 201
