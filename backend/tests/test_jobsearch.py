from datetime import timedelta

import pytest

from app import jobsearch, scheduler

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
    assert (acme["sheetStatus"], acme["sheetNotes"], acme["contactPhone"]) == ("En attente", "Relancer", "0102030405")
    assert offers[1]["link"] is None

    r = client.patch(f"/api/jobsearch/offers/{acme['id']}", json={"localStatus": "candidature envoyée"})
    assert r.json()["localStatus"] == "candidature envoyée"
    r = client.patch(f"/api/jobsearch/offers/{acme['id']}", json={"localNotes": "  Entretien mardi  "})
    assert (r.json()["localStatus"], r.json()["localNotes"]) == ("candidature envoyée", "Entretien mardi")
    assert client.patch(f"/api/jobsearch/offers/{acme['id']}", json={"localStatus": "bof"}).status_code == 422
    assert client.patch("/api/jobsearch/offers/999", json={"localNotes": "x"}).status_code == 404

    # Le Sheet change : statut mis a jour, suivi local garde, pas de doublon.
    sheet.respond(content=CSV.replace("En attente", "Refus").encode("utf-8"))
    client.post("/api/jobsearch/sync")
    offers = client.get("/api/jobsearch/offers").json()
    assert len(offers) == 3
    assert (offers[2]["sheetStatus"], offers[2]["localStatus"], offers[2]["localNotes"]) == (
        "Refus",
        "candidature envoyée",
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
