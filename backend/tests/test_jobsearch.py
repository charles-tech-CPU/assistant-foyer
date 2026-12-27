from datetime import timedelta

import httpx
import pytest

from app import gmail, jobsearch, scheduler
from app.models import GmailAccount, JobOffer
from tests.conftest import NOW

SHEET = "https://sheet.test/pub?output=csv"
REDIRECTED = "https://sheet-cdn.test/data.csv"
# Colonnes dans un autre ordre que prevu, plus une colonne inconnue : lues par leur nom.
CSV = (
    "Entreprise,Intitulé du poste,Date de la recherche,Lien vers l'offre,Lieu / Accessibilité,Type de contrat,"
    "Statut de réponse,Notes,Colonne en plus,Plateforme,Mission principale,Adresse postale,"
    "Adresse mail de contact,Téléphone de contact,Date de candidature\n"
    'Acme,Assistante RH,02/12/2026,https://jobs.test/1,"Lyon, tram T1",CDI,En attente,Relancer,x,Indeed,'
    "Recrutement,1 rue A,rh@acme.test,0102030405,03/12/2026\n"
    "Bêta,Chargée de communication,14/12/2026,https://jobs.test/2,Paris,CDD,,,,LinkedIn,,,,,\n"
    "Gamma,Sans lien,10/12/2026,,Lille,Stage,,,,,,,,,\n"
    ",,,,,,,,,,,,,,\n"
)


@pytest.fixture
def sheet(settings, mock_http, tmp_path):
    settings.jobsearch_sheet_url = SHEET
    settings.jobsearch_dir = str(tmp_path)
    jobsearch._last.update(at=None, error=None, rows=None)
    mock_http.get(SHEET).respond(302, headers={"Location": REDIRECTED})
    route = mock_http.get(REDIRECTED).respond(content=("﻿" + CSV).encode("utf-8"))
    return route


def test_non_configure(client, settings, tmp_path):
    settings.jobsearch_dir = str(tmp_path)
    st = client.get("/api/jobsearch/status").json()
    assert (st["configured"], st["personName"]) == (False, None)
    settings.jobsearch_person_name = " Léa "
    assert client.get("/api/jobsearch/status").json()["personName"] == "Léa"
    assert client.get("/api/jobsearch/offers").json() == []
    assert client.post("/api/jobsearch/sync").json() == {"configured": False}
    assert client.get("/api/jobsearch/cv/info").json() == {"available": False}
    assert client.get("/api/jobsearch/cv").status_code == 404


def test_synchro_et_suivi_local(client, sheet):
    st = client.post("/api/jobsearch/sync").json()
    assert (st["configured"], st["offers"], st["error"]) == (True, 3, None)
    assert st["lastSync"] == "2027-01-19T06:00"

    offers = client.get("/api/jobsearch/offers").json()
    assert [o["company"] for o in offers] == ["Bêta", "Gamma", "Acme"]  # recherche la plus recente d'abord
    acme = offers[2]
    assert acme["jobTitle"] == "Assistante RH"
    assert acme["location"] == "Lyon, tram T1"
    assert acme["link"] == "https://jobs.test/1"
    assert (acme["origin"], acme["extra"]) == ("qse", {"Colonne en plus": "x"})  # rien n'est perdu
    assert (acme["sheetStatus"], acme["sheetNotes"], acme["contactPhone"]) == ("En attente", "Relancer", "0102030405")
    assert offers[1]["link"] is None

    r = client.patch(f"/api/jobsearch/offers/{acme['id']}", json={"localStatus": "candidaté"})
    assert r.json()["localStatus"] == "candidaté"
    r = client.patch(f"/api/jobsearch/offers/{acme['id']}", json={"localNotes": "  Entretien mardi  "})
    assert (r.json()["localStatus"], r.json()["localNotes"]) == ("candidaté", "Entretien mardi")
    assert client.patch(f"/api/jobsearch/offers/{acme['id']}", json={"localStatus": "bof"}).status_code == 422
    assert client.patch("/api/jobsearch/offers/999", json={"localNotes": "x"}).status_code == 404

    # Le Sheet change : statut mis a jour, suivi local garde, pas de doublon.
    sheet.respond(content=CSV.replace("En attente", "Refus").encode("utf-8"))
    client.post("/api/jobsearch/sync")
    offers = client.get("/api/jobsearch/offers").json()
    assert len(offers) == 3
    assert (offers[2]["sheetStatus"], offers[2]["localStatus"], offers[2]["localNotes"]) == (
        "Refus",
        "candidaté",
        "Entretien mardi",
    )
    r = client.patch(f"/api/jobsearch/offers/{acme['id']}", json={"localStatus": "", "localNotes": None})
    assert (r.json()["localStatus"], r.json()["localNotes"]) == (None, None)

    # Sheet en panne : les offres connues restent, l'erreur est signalee.
    sheet.respond(500)
    st = client.post("/api/jobsearch/sync").json()
    assert (st["offers"], st["error"]) == (3, "Le tableau ne répond pas pour le moment.")


def test_cv(client, sheet, tmp_path):
    r = client.post("/api/jobsearch/cv", params={"filename": "CV Léa.pdf"}, content=b"%PDF-1")
    assert r.status_code == 201
    assert client.get("/api/jobsearch/cv/info").json() == {
        "available": True,
        "filename": "CV Léa.pdf",
        "uploadedAt": "2027-01-19T06:00",
    }
    r = client.get("/api/jobsearch/cv")
    assert (r.content, r.headers["content-type"]) == (b"%PDF-1", "application/pdf")

    # Remplace l'ancien (un seul fichier a la fois).
    client.post("/api/jobsearch/cv", params={"filename": "cv.docx"}, content=b"word")
    assert sorted(p.name for p in (tmp_path / "jobsearch").iterdir()) == ["cv.docx", "cv.json"]
    assert client.get("/api/jobsearch/cv").content == b"word"

    assert client.post("/api/jobsearch/cv", params={"filename": "x.exe"}, content=b"x").status_code == 422
    assert client.post("/api/jobsearch/cv", params={"filename": "x.pdf"}, content=b"").status_code == 422
    big = b"0" * (jobsearch.CV_MAX_BYTES + 1)
    assert client.post("/api/jobsearch/cv", params={"filename": "x.pdf"}, content=big).status_code == 422


def test_synchro_planifiee(client, settings, sheet):
    scheduler.sync_jobsearch(settings)
    assert client.get("/api/jobsearch/status").json()["offers"] == 3
    job = scheduler.start_scheduler(settings)
    try:
        trigger = job.get_job("jobsearch").trigger
        assert trigger.interval == timedelta(hours=6)
    finally:
        job.shutdown(wait=False)
    settings.jobsearch_sheet_url = ""
    job = scheduler.start_scheduler(settings)
    try:
        assert job.get_job("jobsearch") is None
    finally:
        job.shutdown(wait=False)


def test_lecture_csv_colonnes_manquantes():
    rows = jobsearch.parse_csv("Date de la recherche,Entreprise\nbientot,A\n2026-12-20,B\n")
    assert [r["company"] for r in rows] == ["A", "B"]
    assert rows[0]["link"] is None
    assert rows[0]["extra"] == {}


# ----- Les deux recherches, lues sur Google Drive -----

FILES = jobsearch.FILES_URL
QSE_CSV = (
    "Date de la recherche,Intitulé du poste,Entreprise,Plateforme,Lien vers l'offre,Lieu / Accessibilité,Salaire,"
    "Horaires,Type de contrat,Adresse postale,Adresse mail de contact\n"
    "20/12/2026,Animatrice QSE,Delta,Indeed,https://jobs.test/qse-1,Lyon,2 000 € brut,9h-17h,CDI,2 rue B,qse@d.test\n"
    "20/12/2026,Technicienne HSE,Epsilon,HelloWork,https://jobs.test/commune/,Villeurbanne,,,CDD,,\n"
)
# L'autre recherche n'a pas les memes colonnes ; une offre y figure aussi (meme lien, sans le "/" final).
OTHER_CSV = (
    "Date,Intitulé du poste,Entreprise,Lien vers l'offre,Lieu,Horaires,Contact,Type de contrat\n"
    "21/12/2026,Agente d'accueil,Zeta,https://jobs.test/accueil,Bron,8h-12h,M. Martin,CDD\n"
    "21/12/2026,Technicienne HSE,Epsilon,https://jobs.test/commune,Villeurbanne,,,CDD\n"
)


@pytest.fixture
def drive(settings, mock_http, session, tmp_path):
    """Gmail connecte avec Drive autorise ; deux Sheets par titre (le plus recent d'abord), plus une archive."""
    settings.gmail_client_id, settings.gmail_client_secret, settings.gmail_redirect_uri = "id", "secret", "https://r"
    settings.jobsearch_dir = str(tmp_path)
    gmail.reset_memory()
    jobsearch._last.update(at=None, error=None, rows=None, sheets={})
    session.add(
        GmailAccount(
            id=1, refresh_token="r", connected_at=NOW.replace(tzinfo=None), scopes=f"{gmail.SCOPE} {gmail.DRIVE_SCOPE}"
        )
    )
    session.commit()
    mock_http.post(gmail.TOKEN_URL).respond(json={"access_token": "acc", "expires_in": 3600})
    found = {
        "Recherche emploi": [
            {"id": "q2", "name": "Recherche emploi", "modifiedTime": "2026-12-20T08:00:00Z"},
            {"id": "q1", "name": "Recherche emploi", "modifiedTime": "2026-12-01T08:00:00Z"},
        ],
        "Recherche emploi - autre secteur": [
            {"id": "o1", "name": "Recherche emploi - autre secteur", "modifiedTime": "2026-12-21T08:00:00Z"},
        ],
    }

    def files(request):
        query = request.url.params["q"]
        title = next(t for t in found if f"name = '{t}'" in query)
        return httpx.Response(200, json={"files": found[title]})

    routes = {
        "files": mock_http.get(FILES).mock(side_effect=files),
        "q2": mock_http.get(f"{FILES}/q2/export").respond(content=QSE_CSV.encode()),
        "o1": mock_http.get(f"{FILES}/o1/export").respond(content=OTHER_CSV.encode()),
    }
    return routes


def test_deux_recherches_lues_sur_drive(client, drive):
    st = client.post("/api/jobsearch/sync").json()
    assert (st["configured"], st["driveGranted"], st["error"], st["offers"]) == (True, True, None, 3)
    assert st["sheets"] == {
        "qse": "Recherche emploi (modifié le 2026-12-20)",
        "autre": "Recherche emploi - autre secteur (modifié le 2026-12-21)",
    }
    assert st["statuses"][0] == "à postuler" and len(st["statuses"]) == 8
    assert st["statuses"][1] == "à vérifier manuellement"
    # Le Sheet le plus recent seulement, exporte en CSV ; la requete vise le titre exact.
    assert drive["q2"].called and drive["files"].calls[0].request.url.params["orderBy"] == "modifiedTime desc"
    assert drive["files"].calls[0].request.headers["Authorization"] == "Bearer acc"

    offers = {o["jobTitle"]: o for o in client.get("/api/jobsearch/offers").json()}
    assert sorted(offers) == ["Agente d'accueil", "Animatrice QSE", "Technicienne HSE"]
    qse = offers["Animatrice QSE"]
    assert (qse["origin"], qse["salary"], qse["schedule"], qse["contactEmail"]) == (
        "qse", "2 000 € brut", "9h-17h", "qse@d.test"
    )  # fmt: skip
    accueil = offers["Agente d'accueil"]
    assert (accueil["origin"], accueil["location"], accueil["schedule"]) == ("autre", "Bron", "8h-12h")
    assert accueil["searchDate"] == "21/12/2026"
    assert accueil["extra"] == {"Contact": "M. Martin"}  # colonne propre a ce Sheet, gardee telle quelle
    # Vue dans les deux Sheets : une seule offre, d'origine QSE (lue en premier).
    assert offers["Technicienne HSE"]["origin"] == "qse"


def test_une_offre_revue_n_est_jamais_dupliquee(client, drive, session):
    client.post("/api/jobsearch/sync")
    offer = next(o for o in client.get("/api/jobsearch/offers").json() if o["jobTitle"] == "Animatrice QSE")
    client.patch(f"/api/jobsearch/offers/{offer['id']}", json={"localStatus": "entretien obtenu"})
    # Nouvelle version du Sheet : la meme offre, a une autre date, avec un salaire change.
    drive["q2"].respond(content=QSE_CSV.replace("20/12/2026", "27/12/2026").replace("2 000", "2 100").encode())
    client.post("/api/jobsearch/sync")
    offers = client.get("/api/jobsearch/offers").json()
    assert len(offers) == 3
    again = next(o for o in offers if o["jobTitle"] == "Animatrice QSE")
    assert (again["id"], again["localStatus"], again["salary"]) == (offer["id"], "entretien obtenu", "2 100 € brut")
    assert again["searchDate"] == "20/12/2026"  # la premiere recherche qui l'a trouvee
    # Rien n'est jamais ecrit sur Drive : seulement des lectures.
    assert {call.request.method for call in drive["files"].calls} == {"GET"}


def test_doublons_d_avant_fusionnes(client, drive, session):
    stamp = NOW.replace(tzinfo=None)
    session.add_all(
        [
            JobOffer(source_key="https://jobs.test/qse-1", search_date="01/12/2026", synced_at=stamp, origin="qse"),
            JobOffer(
                source_key="https://jobs.test/qse-1/",
                search_date="05/12/2026",
                synced_at=stamp,
                local_status="candidaté",
                local_notes="Relancée",
            ),
        ]
    )
    session.commit()
    client.post("/api/jobsearch/sync")
    same = [o for o in client.get("/api/jobsearch/offers").json() if o["link"] == "https://jobs.test/qse-1"]
    assert len(same) == 1
    assert (same[0]["searchDate"], same[0]["localStatus"], same[0]["localNotes"]) == (
        "01/12/2026", "candidaté", "Relancée"
    )  # fmt: skip


def test_drive_pas_encore_autorise(client, drive, session, settings, mock_http):
    session.get(GmailAccount, 1).scopes = gmail.SCOPE  # connecte avant l'ajout de Drive
    session.commit()
    st = client.post("/api/jobsearch/sync").json()
    assert (st["configured"], st["driveGranted"], st["offers"]) == (True, False, 0)
    assert "reconnecte Gmail" in st["error"]
    assert not drive["files"].called
    # Le renouvellement du jeton redit les autorisations : Drive accorde entre-temps est vu.
    mock_http.post(gmail.TOKEN_URL).respond(
        json={"access_token": "acc", "expires_in": 3600, "scope": f"{gmail.SCOPE} {gmail.DRIVE_SCOPE}"}
    )
    gmail._access_token(session, httpx.Client(), settings)
    assert gmail.drive_granted(session)


def test_un_sheet_introuvable_ou_en_panne(client, drive):
    drive["o1"].respond(500)
    st = client.post("/api/jobsearch/sync").json()
    assert st["offers"] == 2  # l'autre recherche est lue quand meme
    assert st["error"] == "Le tableau « Recherche emploi - autre secteur » ne répond pas pour le moment."
    drive["files"].mock(side_effect=lambda r: httpx.Response(200, json={"files": []}))
    st = client.post("/api/jobsearch/sync").json()
    assert st["offers"] == 2
    assert "Aucun Google Sheet intitulé « Recherche emploi » sur Drive." in st["error"]


def test_statuts(client, drive):
    client.post("/api/jobsearch/sync")
    offer = client.get("/api/jobsearch/offers").json()[0]
    for value in jobsearch.LOCAL_STATUSES:
        assert client.patch(f"/api/jobsearch/offers/{offer['id']}", json={"localStatus": value}).status_code == 200
    assert client.patch(f"/api/jobsearch/offers/{offer['id']}", json={"localStatus": "bof"}).status_code == 422
