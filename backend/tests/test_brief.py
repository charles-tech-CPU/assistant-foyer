from datetime import date, datetime
from unittest.mock import patch

import httpx
import pytest

from app.config import Settings
from app.db import new_session
from app.models import Brief, PersonTitle, Title
from app.scheduler import prepare_brief, start_scheduler
from app.sources.birthdays import birthday_lines, name_in_title, next_birthday
from app.sources.camera import _duration
from app.sources.sport import sport_section
from tests.conftest import CAL, CAM, FOOT, LOL, NOW, PARIS, TENNIS

TOMORROW_EVENTS = [
    {"title": "Piscine", "allDay": False, "startTime": "10:00:00", "done": False},
    {"title": "Courses", "allDay": False, "startTime": "08:00:00", "done": False},
]


def mock_sources(mock_http):
    mock_http.get(f"{CAL}/api/events", params={"from": "2027-01-20", "to": "2027-01-20"}).respond(json=TOMORROW_EVENTS)
    mock_http.get(f"{CAL}/api/events").respond(
        json=[
            {"title": "Reunion", "allDay": False, "startTime": "05:00:00", "endTime": "05:30:00", "done": False},
            {
                "title": "Dentiste",
                "allDay": False,
                "startTime": "17:00:00",
                "endTime": "17:30:00",
                "location": "Cabinet",
                "personIds": [2],
                "done": False,
            },
            {"title": "Anniversaire de Mamie", "allDay": True, "personIds": [], "done": False},
            {"title": "Courses", "allDay": False, "startTime": "09:00:00", "done": True},
            {"title": "Appel", "allDay": False, "startTime": "12:00:00", "endTime": None, "done": False},
        ]
    )
    mock_http.get(f"{CAL}/api/persons").respond(json=[{"id": 2, "firstName": "Lea"}])
    mock_http.get(f"{CAM}/api/videos/2027-01-18/timeline").respond(
        json={
            "available": True,
            "events": [
                {"start": "02:40:00", "end": "02:41:00", "duration": 45},
                {"start": "14:05:00", "end": "14:08:00", "duration": 180},
                {"start": "18:00:00", "end": "18:01:30", "duration": 90},
            ],
        }
    )
    mock_http.get(f"{FOOT}/api/teams").respond(
        json=[{"id": 1, "name": "Lyon"}, {"id": 2, "name": "Paris Saint-Germain"}]
    )
    mock_http.get(f"{FOOT}/api/matches", params={"teamId": "1"}).respond(
        json=[
            {
                "id": 10,
                "date": "2027-01-18",
                "time": "21:00:00",
                "status": "COMPLETED",
                "team1Name": "Lyon",
                "team2Name": "Lens",
                "score1": 2,
                "score2": 1,
                "competitionName": "Ligue 1",
            },
            {
                "id": 9,
                "date": "2027-01-10",
                "status": "COMPLETED",
                "team1Name": "Lyon",
                "team2Name": "Nice",
                "score1": 0,
                "score2": 0,
                "competitionName": "Ligue 1",
            },
            {
                "id": 11,
                "date": "2027-01-20",
                "time": "18:45:00",
                "status": "SCHEDULED",
                "team1Name": "Rennes",
                "team2Name": "Lyon",
                "competitionName": "Ligue 1",
            },
            # Match pas encore programme : foot-results renvoie date=null.
            {"id": 12, "date": None, "time": None, "status": "SCHEDULED", "team1Name": "Lyon", "team2Name": "Metz"},
        ]
    )
    mock_http.get(f"{FOOT}/api/matches", params={"teamId": "2"}).respond(
        json=[
            {
                "id": 20,
                "date": "2027-01-19",
                "time": None,
                "status": "SCHEDULED",
                "team1Name": "Paris Saint-Germain",
                "team2Name": "Lyon B",
                "competitionName": "",
            }
        ]
    )
    mock_http.get(f"{LOL}/api/teams").respond(json=[{"id": 27, "name": "Karmine Corp"}])
    mock_http.get(f"{LOL}/api/matches", params={"teamId": "27"}).respond(
        json=[
            {
                "id": 30,
                "date": "2027-01-18",
                "status": "COMPLETED",
                "team1Name": "Karmine Corp",
                "team2Name": "G2 Esports",
                "score1": 2,
                "score2": 0,
                "competitionCode": "LEC",
            }
        ]
    )
    mock_http.get(f"{TENNIS}/api/players").respond(
        json=[{"id": 1, "favorite": True}, {"id": 2, "favorite": False}, {"id": 3, "favorite": True}]
    )
    mock_http.get(f"{TENNIS}/api/tournaments").respond(
        json=[
            {"id": 5, "name": "Open d'Australie", "status": "IN_PROGRESS"},
            {"id": 6, "name": "Old", "status": "COMPLETED"},
        ]
    )
    sinner = {"id": 101, "playerId": 1, "playerLastName": "Sinner", "playerFirstName": "Jannik"}
    other = {"id": 102, "playerId": 2, "playerLastName": "Rune", "playerFirstName": "Holger"}
    fils = {"id": 103, "playerId": 3, "playerLastName": "Fils", "playerFirstName": None}
    next_one = {"id": 104, "playerId": 4, "playerLastName": "Paul", "playerFirstName": "Tommy"}
    mock_http.get(f"{TENNIS}/api/tournaments/5/matches").respond(
        json=[
            {
                "roundOrder": 1,
                "roundLabel": "1er tour",
                "entry1": sinner,
                "entry2": other,
                "score": "6-3 6-4",
                "winnerEntryId": 101,
            },
            {
                "roundOrder": 2,
                "roundLabel": "2e tour",
                "entry1": sinner,
                "entry2": next_one,
                "score": None,
                "winnerEntryId": None,
            },
            {
                "roundOrder": 1,
                "roundLabel": "1er tour",
                "entry1": other,
                "entry2": fils,
                "score": "7-6",
                "winnerEntryId": 102,
            },
        ]
    )


def section(brief: dict, key: str) -> dict:
    return next(s for s in brief["sections"] if s["key"] == key)


def test_brief_complet(client, mock_http, session):
    mock_sources(mock_http)
    client.post("/api/homework", json={"subject": "Maths", "description": "Fiche 3", "dueDate": "2027-01-19"})
    client.post("/api/homework", json={"subject": "Histoire", "description": "Lecon", "dueDate": "2027-01-20"})
    client.post("/api/homework", json={"subject": "Anglais", "description": "Mots", "dueDate": "2027-01-18"})
    client.post("/api/homework", json={"subject": "SVT", "description": "Plus tard", "dueDate": "2027-01-25"})
    arcane = Title(kind="SERIE", source="manual", name="Arcane", data="{}", created_at=NOW.replace(tzinfo=None))
    session.add(arcane)
    session.flush()
    session.add(PersonTitle(person_id=1, title_id=arcane.id, status="A_VOIR", updated_at=NOW.replace(tzinfo=None)))
    session.commit()

    brief = client.get("/api/brief/today").json()

    assert brief["day"] == "2027-01-19"
    assert section(brief, "agenda")["lines"] == [
        "Toute la journee : Anniversaire de Mamie",
        "12h00 : Appel",
        "17h00 - 17h30 : Dentiste (Cabinet) - Lea",
        "Demain : 8h00 : Courses (+1 autre)",
    ]
    sport = section(brief, "sport")["lines"]
    assert sport[:2] == ["Seance prevue a 18h30.", "Au programme : Cardio : footing (35 min)."]  # un mardi
    assert sport[2].startswith("- ")
    assert section(brief, "homework")["title"] == "Devoirs de Lea"
    assert section(brief, "homework")["lines"] == [
        "En retard - Anglais : Mots",
        "Aujourd'hui - Maths : Fiche 3",
        "Demain - Histoire : Lecon",
        "Cette semaine : SVT (lundi 25)",
    ]
    assert section(brief, "results")["lines"] == [
        "Foot : Lyon 2-1 Lens (Ligue 1)",
        "Foot : Rennes - Lyon, demain a 18h45 (Ligue 1)",
        "Foot : Paris Saint-Germain - Lyon B, aujourd'hui",
        "LoL : Karmine Corp 2-0 G2 Esports (LEC)",
        "Tennis : J. Sinner bat H. Rune 6-3 6-4 (Open d'Australie, 1er tour)",
        "Tennis : a venir J. Sinner - T. Paul (Open d'Australie, 2e tour)",
        "Tennis : Fils battu par H. Rune 7-6 (Open d'Australie, 1er tour)",
    ]
    assert section(brief, "camera")["lines"] == [
        "3 mouvements, de 2h40 a 18h01.",
        "Le plus long a 14h05 (3 min).",
        "Mouvement la nuit : 2h40.",
    ]
    assert section(brief, "watch")["lines"] == ['A decouvrir : la serie "Arcane".']

    # Deja prepare : renvoye tel quel, sans rappeler les sources.
    calls = mock_http.calls.call_count
    assert client.get("/api/brief/today").json() == brief
    assert mock_http.calls.call_count == calls


def test_sources_en_panne_et_listes_vides(client, mock_http):
    mock_http.get(f"{CAL}/api/events").mock(side_effect=httpx.ConnectError("refus"))
    mock_http.get(f"{CAL}/api/persons").mock(side_effect=httpx.ConnectError("refus"))
    mock_http.get(f"{CAM}/api/videos/2027-01-18/timeline").respond(json={"available": False, "events": []})
    mock_http.get(f"{FOOT}/api/teams").respond(status_code=500)
    mock_http.get(f"{LOL}/api/teams").respond(json=[])
    mock_http.get(f"{TENNIS}/api/players").respond(json=[])

    brief = client.post("/api/brief/regenerate").json()

    agenda = section(brief, "agenda")
    assert agenda["error"] == "Source indisponible pour le moment."
    assert agenda["lines"] == []
    assert section(brief, "results")["lines"] == [
        "Resultats foot indisponibles pour le moment.",
        'LoL : equipe introuvable "Karmine Corp".',
    ]
    assert section(brief, "camera")["empty"] == "Pas de video pour hier."
    assert section(brief, "homework")["lines"] == []
    assert section(brief, "watch")["lines"] == []
    assert "birthdays" not in [s["key"] for s in brief["sections"]]


def test_camera_sans_mouvement(client, mock_http):
    mock_http.get(f"{CAM}/api/videos/2027-01-18/timeline").respond(json={"available": True, "events": []})
    mock_http.route().respond(status_code=503)  # toutes les autres applis en panne
    brief = client.post("/api/brief/regenerate").json()
    assert section(brief, "camera")["lines"] == []
    assert section(brief, "camera")["empty"] == "Aucun mouvement detecte hier."
    assert _duration(30) == "30 s"
    assert _duration(125) == "2 min 05"


def test_sport_le_week_end():
    saturday = datetime(2027, 1, 23, 6, 0, tzinfo=PARIS)
    lines = sport_section(saturday, "18:30", "le matin").lines
    assert lines[:2] == ["Seance prevue le matin.", "Au programme : Sortie longue (45 min a 1 h)."]
    assert all(line.startswith("- ") for line in lines[2:])


def test_preparation_planifiee(client, settings, mock_http):
    mock_sources(mock_http)
    with patch("app.scheduler.datetime") as fake:
        fake.now.return_value = NOW
        prepare_brief(settings)
    with new_session() as s:
        assert s.get(Brief, NOW.date()) is not None

    scheduler = start_scheduler(Settings(brief_time="05:45", _env_file=None))
    try:
        job = scheduler.get_job("brief")
        assert str(job.trigger.fields[5]) == "5"
        assert str(job.trigger.fields[6]) == "45"
    finally:
        scheduler.shutdown(wait=False)


# ----- Anniversaires -----


def test_anniversaires_aujourdhui_bientot_et_hors_fenetre():
    today = NOW.date()  # mardi 19 janvier 2027
    persons = [
        {"id": 1, "firstName": "Caitlyn", "birthDate": "2015-01-19"},  # aujourd'hui
        {"id": 2, "firstName": "Selome", "birthDate": "1990-01-24"},  # dans 5 jours
        {"id": 3, "firstName": "Lea", "birthDate": "2012-01-20"},  # demain
        {"id": 4, "firstName": "Charles", "birthDate": "1985-01-26"},  # dans 7 jours : dernier jour de la fenetre
        {"id": 5, "firstName": "Mamie", "birthDate": "1950-01-27"},  # dans 8 jours : hors fenetre
        {"id": 6, "firstName": "Papi", "birthDate": "1948-01-18"},  # hier : dans un an
        {"id": 7, "firstName": "Sans date"},
    ]
    assert birthday_lines(persons, today) == [
        "C'est l'anniversaire de Caitlyn aujourd'hui : 12 ans !",
        "L'anniversaire de Lea approche (demain, 15 ans).",
        "L'anniversaire de Selome approche (dans 5 jours, 37 ans).",
        "L'anniversaire de Charles approche (dans 7 jours, 42 ans).",
    ]
    # Rien dans les 7 jours : toujours le prochain a venir, meme lointain.
    assert birthday_lines(persons[4:], today) == [
        "Prochain anniversaire : Mamie, le 27 janvier, dans 8 jours (77 ans)."
    ]
    assert birthday_lines(persons[5:], today) == [
        "Prochain anniversaire : Papi, le 18 janvier, dans 364 jours (80 ans)."
    ]
    assert birthday_lines(persons[6:], today) == []


def test_anniversaire_29_fevrier():
    birth = date(2016, 2, 29)
    assert next_birthday(birth, date(2027, 2, 20)) == date(2027, 2, 28)
    assert next_birthday(birth, date(2028, 2, 20)) == date(2028, 2, 29)
    assert next_birthday(birth, date(2027, 3, 1)) == date(2028, 2, 29)


def test_section_anniversaires_dans_le_brief(client, mock_http):
    mock_sources(mock_http)
    keys = [s["key"] for s in client.get("/api/brief/today").json()["sections"]]
    assert "birthdays" not in keys  # personne sans anniversaire proche : pas de section

    mock_http.get(f"{CAL}/api/persons").respond(
        json=[{"id": 2, "firstName": "Lea", "birthDate": "2012-01-19"}, {"id": 3, "firstName": "Selome"}]
    )
    brief = client.post("/api/brief/regenerate").json()
    assert [s["key"] for s in brief["sections"]][:2] == ["agenda", "birthdays"]
    assert section(brief, "birthdays")["lines"] == ["C'est l'anniversaire de Lea aujourd'hui : 15 ans !"]

    # Calendrier en panne : l'agenda le signale, pas de section anniversaires en erreur.
    mock_http.get(f"{CAL}/api/persons").respond(500)
    brief = client.post("/api/brief/regenerate").json()
    assert "birthdays" not in [s["key"] for s in brief["sections"]]
    assert section(brief, "agenda")["error"]


def occurrence(event_id, title, day, **extra):
    return {"eventId": event_id, "title": title, "date": day, "allDay": True, "recurring": True, **extra}


def test_anniversaires_du_calendrier():
    today = NOW.date()  # mardi 19 janvier 2027
    persons = [
        {"id": 1, "firstName": "Sèlomè", "birthDate": "1990-01-24"},
        {"id": 2, "firstName": "Lea", "birthDate": "2012-06-01"},
    ]
    events = [
        occurrence(10, "Anniversaire Michel", "2027-01-19"),
        occurrence(11, "anniversaire de Mamie (80 ans)", "2027-01-22"),
        occurrence(12, "ANNIVERSAIRE d'Anne", "2027-01-20"),
        occurrence(13, "Anniversaire de mariage", "2027-01-21"),  # pas de nom propre : le titre tel quel
        occurrence(14, "Fête d'anniversaire", "2027-01-23"),  # mot-cle au milieu : le titre tel quel
        occurrence(15, "Rendez-vous dentiste", "2027-01-20"),  # pas un anniversaire
        # Genere par calendrier-foyer pour une personne du foyer (sans eventId) : deja annonce avec l'age.
        occurrence(None, "Anniversaire de Sèlomè (37 ans)", "2027-01-24"),
        # Saisi a la main pour une personne du foyer : pas de doublon (accents et casse ignores).
        occurrence(16, "Anniversaire selome", "2027-01-24"),
        occurrence(17, "Anniversaire Lea", "2027-01-25"),  # foyer, meme a une autre date
        # Sur deux jours, ou saisi deux fois : une seule ligne, a la premiere date.
        occurrence(18, "Anniversaire Paul", "2027-01-25"),
        occurrence(18, "Anniversaire Paul", "2027-01-26"),
        occurrence(19, "anniversaire paul", "2027-01-26"),
        occurrence(20, "Anniversaire Hors fenetre", "2027-01-27"),  # dans 8 jours
    ]
    assert birthday_lines(persons, today, events) == [
        "C'est l'anniversaire de Michel aujourd'hui !",
        "L'anniversaire d'Anne approche (demain).",
        "« Anniversaire de mariage » approche (dans 2 jours).",
        "L'anniversaire de Mamie approche (dans 3 jours).",
        "« Fête d'anniversaire » approche (dans 4 jours).",
        "L'anniversaire de Sèlomè approche (dans 5 jours, 37 ans).",
        "L'anniversaire de Paul approche (dans 6 jours).",
    ]
    assert name_in_title("Anniversaire Jean-Pierre !") == "Jean-Pierre"
    assert name_in_title("anniversaire de jean-pierre") == "Jean-Pierre"
    assert name_in_title("Anniversaire de la boîte") is None
    assert name_in_title("Anniversaire de l'association des parents") is None
    assert name_in_title("Anniversaire") is None
    assert birthday_lines([], today, [occurrence(30, "Anniversaire", "2027-01-19")]) == ["Aujourd'hui : Anniversaire."]


def test_anniversaires_du_calendrier_dans_le_brief(client, mock_http):
    mock_sources(mock_http)

    def events(request: httpx.Request) -> httpx.Response:
        params = request.url.params
        if params["from"] == params["to"]:  # agenda du jour
            return httpx.Response(200, json=[])
        assert (params["from"], params["to"]) == ("2027-01-19", "2028-01-20")  # toute l'annee a venir
        return httpx.Response(
            200,
            json=[
                occurrence(10, "Anniversaire Michel", "2027-01-22"),
                occurrence(11, "Anniversaire Anne", "2027-05-02"),  # plus loin : deja un rappel proche
            ],
        )

    mock_http.get(f"{CAL}/api/events").mock(side_effect=events)
    brief = client.post("/api/brief/regenerate").json()
    assert section(brief, "birthdays")["lines"] == ["L'anniversaire de Michel approche (dans 3 jours)."]

    # Rien dans la semaine : le prochain, meme dans plusieurs mois.
    mock_http.get(f"{CAL}/api/events").mock(
        side_effect=lambda r: httpx.Response(
            200,
            json=[]
            if r.url.params["from"] == r.url.params["to"]
            else [occurrence(11, "Anniversaire Anne", "2027-05-02")],
        )
    )
    brief = client.post("/api/brief/regenerate").json()
    assert section(brief, "birthdays")["lines"] == ["Prochain anniversaire : Anne, le 2 mai, dans 103 jours."]

    # Evenements en panne : les anniversaires du foyer restent annonces.
    mock_http.get(f"{CAL}/api/persons").respond(json=[{"id": 2, "firstName": "Lea", "birthDate": "2012-01-19"}])
    mock_http.get(f"{CAL}/api/events").respond(500)
    brief = client.post("/api/brief/regenerate").json()
    assert section(brief, "birthdays")["lines"] == ["C'est l'anniversaire de Lea aujourd'hui : 15 ans !"]


BUDGET = "http://budget.test"


def test_budget_objectifs_et_alertes(client, mock_http, settings):
    settings.budget_url = BUDGET
    mock_http.get(f"{BUDGET}/api/brief").respond(
        json={
            "goals": [
                {
                    "destination": "Japon",
                    "remaining": 2800,
                    "message": "Voyage Japon : il te reste 2 800 € à économiser (400 € par mois d'ici le 01/07/2027).",
                }
            ],
            "alerts": [
                {
                    "kind": "CATEGORY_OVER",
                    "subject": "Alimentation",
                    "message": "Alimentation : 560 € dépensés ce mois-ci pour un budget de 500 € (+60 €).",
                }
            ],
        }
    )
    mock_http.get(f"{BUDGET}/api/summary/month/2027/1").respond(json={"totalDepenses": 560})
    mock_http.route().respond(503)  # les autres applis en panne

    brief = client.post("/api/brief/regenerate").json()

    budget = section(brief, "budget")
    assert (budget["title"], budget["icon"]) == ("Budget", "💶")
    assert budget["lines"] == [
        "Voyage Japon : il te reste 2 800 € à économiser (400 € par mois d'ici le 01/07/2027).",
        "Alerte : Alimentation : 560 € dépensés ce mois-ci pour un budget de 500 € (+60 €).",
    ]
    keys = [s["key"] for s in brief["sections"]]
    assert keys.index("homework") < keys.index("budget") < keys.index("results")


@pytest.mark.parametrize(
    ("spent", "cap", "expected"),
    [
        (
            3500.54,
            3000,
            ["Alerte : Toutes catégories : 3 500,54 € dépensés ce mois-ci pour un budget de 3 000 € (+500,54 €)."],
        ),
        (3000, 3000, []),  # atteint, pas depasse
        (3500.54, 0, []),  # pas de plafond
        (None, 3000, ["Le plafond global du mois n'a pas pu être vérifié."]),
    ],
)
def test_plafond_global_du_mois(client, mock_http, settings, spent, cap, expected):
    settings.budget_url, settings.budget_monthly_cap = BUDGET, cap
    alert = "Loisirs : 310 € dépensés ce mois-ci pour un budget de 300 € (+10 €)."
    mock_http.get(f"{BUDGET}/api/brief").respond(json={"goals": [], "alerts": [{"message": alert}]})
    mock_http.get(f"{BUDGET}/api/summary/month/2027/1").respond(json={"totalDepenses": spent})
    mock_http.route().respond(503)  # les autres applis en panne
    brief = client.post("/api/brief/regenerate").json()
    assert section(brief, "budget")["lines"] == [*expected, f"Alerte : {alert}"]


def test_budget_rien_a_signaler_ou_en_panne(client, mock_http, settings):
    route = mock_http.get(f"{BUDGET}/api/brief")
    route.respond(json={"goals": [], "alerts": []})
    mock_http.get(f"{BUDGET}/api/summary/month/2027/1").respond(json={"totalDepenses": 560})
    mock_http.route().respond(503)  # les autres applis en panne
    # Pas configure : pas de section, budget-foyer n'est pas appele.
    brief = client.post("/api/brief/regenerate").json()
    assert "budget" not in [s["key"] for s in brief["sections"]]
    assert not route.called

    settings.budget_url = BUDGET
    brief = client.post("/api/brief/regenerate").json()
    assert "budget" not in [s["key"] for s in brief["sections"]]

    route.mock(side_effect=httpx.ConnectError("refus"))
    brief = client.post("/api/brief/regenerate").json()
    assert section(brief, "budget")["error"] == "Source indisponible pour le moment."
