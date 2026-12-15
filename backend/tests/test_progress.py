from datetime import date, timedelta

import httpx

from app.models import QuizRound
from app.progress import Week
from tests.conftest import CAL, NOW

LEA = 2


def persons(mock_http):
    mock_http.get(f"{CAL}/api/persons").respond(
        json=[{"id": 1, "firstName": "Charles"}, {"id": LEA, "firstName": "Léa"}]
    )


def round_(session, person, mode, points, when):
    session.add(
        QuizRound(
            person_id=person,
            mode=mode,
            state="{}",
            points=points,
            finished=True,
            started_at=when.replace(tzinfo=None),
            finished_at=when.replace(tzinfo=None),
        )
    )


def test_resume_de_la_semaine(client, mock_http, session):
    persons(mock_http)
    # NOW = mardi 19 janvier 2027 : semaine du lundi 18 au dimanche 24.
    ids = {}
    for subject, due in (
        ("Maths", "2027-01-18"),
        ("Anglais", "2027-01-18"),
        ("Histoire", "2027-01-19"),
        ("SVT", "2027-01-22"),
        ("Avant", "2027-01-17"),
    ):
        ids[subject] = client.post(
            "/api/homework", json={"subject": subject, "description": "Fiche", "dueDate": due}
        ).json()["id"]
    client.patch(f"/api/homework/{ids['Maths']}", json={"done": True})
    client.patch(f"/api/homework/{ids['Avant']}", json={"done": True})

    round_(session, LEA, "qui", 5, NOW - timedelta(hours=10))  # lundi
    round_(session, LEA, "qui", 3, NOW)
    round_(session, LEA, "compare", 1, NOW)
    round_(session, LEA, "qui", 4, NOW - timedelta(days=7))  # semaine d'avant
    round_(session, 1, "qui", 5, NOW)  # quelqu'un d'autre
    session.add(
        QuizRound(person_id=LEA, mode="qui", state="{}", points=0, finished=False, started_at=NOW.replace(tzinfo=None))
    )
    session.commit()

    summary = client.get("/api/progress/weekly").json()

    assert summary["person"] == {"id": LEA, "firstName": "Léa"}
    assert (summary["weekStart"], summary["weekEnd"]) == ("2027-01-18", "2027-01-24")
    assert summary["label"] == "Semaine du 18 au 24 janvier 2027"
    assert summary["current"] is True
    homework, pokemon, _ = summary["sections"]
    assert homework["summary"] == "1 devoir fait sur 4"
    assert homework["stats"] == {"done": 1, "total": 4}
    assert homework["lines"] == [
        "✓ Maths : Fiche (lundi 18)",
        "✗ pas fait — Anglais : Fiche (lundi 18)",
        "… à faire — Histoire : Fiche (mardi 19)",
        "… à faire — SVT : Fiche (vendredi 22)",
    ]
    assert pokemon["summary"] == "3 parties, 9 points (+5 par rapport à la semaine d'avant)"
    assert pokemon["stats"] == {"played": 3, "points": 9, "previousPoints": 4}
    assert pokemon["lines"] == [
        "Qui est-ce ? : 2 parties, 8 points (meilleure partie : 5)",
        "Duel de stats : 1 partie, 1 point (meilleure partie : 1)",
    ]

    before = client.get("/api/progress/weekly", params={"week": "2027-01-13"}).json()
    assert before["label"] == "Semaine du 11 au 17 janvier 2027"
    assert before["current"] is False
    assert before["sections"][0]["lines"] == ["✓ Avant : Fiche (dimanche 17)"]
    assert before["sections"][1]["summary"] == "1 partie, 4 points (+4 par rapport à la semaine d'avant)"


def test_semaine_vide(client, mock_http):
    persons(mock_http)
    summary = client.get("/api/progress/weekly", params={"week": "2027-03-31"}).json()
    assert summary["label"] == "Semaine du 29 mars au 4 avril 2027"
    homework, pokemon, _ = summary["sections"]
    assert (homework["summary"], homework["lines"]) == ("Aucun devoir à rendre cette semaine.", [])
    assert pokemon["summary"] == "Pas de quiz Pokémon cette semaine."


def test_enfant_introuvable_ou_calendrier_en_panne(client, mock_http, settings):
    route = mock_http.get(f"{CAL}/api/persons")
    route.respond(json=[{"id": 1, "firstName": "Charles"}])
    r = client.get("/api/progress/weekly")
    assert (r.status_code, r.json()["detail"]) == (404, "Lea introuvable dans le calendrier du foyer.")

    route.mock(side_effect=httpx.ConnectError("refus"))
    assert client.get("/api/progress/weekly").status_code == 503

    settings.child_name = ""
    r = client.get("/api/progress/weekly")
    assert (r.status_code, r.json()["detail"]) == (404, "Prénom de l'enfant non configuré (CHILD_NAME).")


def test_semaine_debut_lundi():
    week = Week.of(date(2027, 1, 24))  # dimanche
    assert (week.start, week.end) == (date(2027, 1, 18), date(2027, 1, 24))
    assert week.previous().start == date(2027, 1, 11)
