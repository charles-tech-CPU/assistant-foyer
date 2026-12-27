import base64
import json
import logging
from datetime import datetime, timedelta
from urllib.parse import parse_qs, urlparse

import httpx
import pytest

from app import gmail, scheduler
from app.models import Brief, GmailAccount, GmailMail
from tests.conftest import CAL, CAM, FOOT, LOL, NOW, OLLAMA, TENNIS

API = gmail.API_URL
CHAT_URL = f"{OLLAMA}/api/chat"
FRONT = "https://serveur-foyer.tail0af124.ts.net:8289"
REDIRECT = "https://serveur-foyer.tail0af124.ts.net:8389/api/gmail/oauth/callback"
REFRESH = "refresh-token-tres-secret"


def b64(text: str) -> str:
    return base64.urlsafe_b64encode(text.encode()).decode().rstrip("=")


def message(mid: str, sender: str, subject: str, body: str, html: bool = False) -> dict:
    part = {"mimeType": "text/html" if html else "text/plain", "body": {"data": b64(body)}}
    return {
        "id": mid,
        "threadId": f"t{mid}",
        "snippet": body[:50].replace("'", "&#39;"),
        "internalDate": str(int(NOW.timestamp() * 1000)),
        "payload": {
            "mimeType": "multipart/alternative",
            "headers": [{"name": "From", "value": sender}, {"name": "Subject", "value": subject}],
            "parts": [part],
        },
    }


MAILS = {
    "m1": message("m1", "Banque Exemple <info@banque.test>", "Votre releve de compte", "Votre releve est dispo."),
    "m2": message("m2", "Air Test <resa@air.test>", "Confirmation de vol", "<p>Votre vol Paris-Rome</p>", html=True),
    "m3": message("m3", "Paul <paul@ami.test>", "Coucou", "On se voit samedi ?"),
}
# Reponse du modele selon l'objet du mail.
ANSWERS = {
    "Votre releve de compte": {"etiquette": "banque", "nouvelle": False, "confiance": 92, "autres": []},
    "Confirmation de vol": {"etiquette": "Voyages", "nouvelle": True, "confiance": 95, "autres": ["Factures"]},
    "Coucou": {"etiquette": "Amis", "nouvelle": True, "confiance": 40, "autres": ["Banque"]},
}


def ollama_answer(request: httpx.Request) -> httpx.Response:
    sent = json.loads(request.content)
    user = sent["messages"][1]["content"]
    subject = next(line[len("Objet : ") :] for line in user.splitlines() if line.startswith("Objet : "))
    content = json.dumps(ANSWERS[subject])
    return httpx.Response(200, json={"message": {"role": "assistant", "content": content}, "done": True})


@pytest.fixture(autouse=True)
def sources_down(mock_http):
    """Les autres sources du brief ne repondent pas : seule la section Mails compte ici."""
    for base in (CAL, CAM, FOOT, LOL, TENNIS):
        mock_http.route(host=httpx.URL(base).host).respond(500)


@pytest.fixture
def google(settings, mock_http):
    """Gmail configure, IA active, API Google simulee (une etiquette existante : Banque)."""
    settings.gmail_client_id = "client-id"
    settings.gmail_client_secret = "client-secret"
    settings.gmail_redirect_uri = REDIRECT
    settings.ollama_url = OLLAMA
    gmail.reset_memory()
    labels = [
        {"id": "INBOX", "name": "INBOX", "type": "system"},
        {"id": "L1", "name": "Banque", "type": "user"},
    ]
    routes = {
        "token": mock_http.post(gmail.TOKEN_URL).respond(
            json={"access_token": "acc", "expires_in": 3600, "refresh_token": REFRESH, "scope": gmail.SCOPE}
        ),
        "profile": mock_http.get(f"{API}/profile").respond(json={"emailAddress": "moi@gmail.test"}),
        "labels": mock_http.get(f"{API}/labels").mock(
            side_effect=lambda r: httpx.Response(200, json={"labels": labels})
        ),
        "list": mock_http.get(f"{API}/messages").respond(json={"messages": [{"id": k} for k in MAILS]}),
        "revoke": mock_http.post(gmail.REVOKE_URL).respond(200),
        "ollama": mock_http.post(CHAT_URL).mock(side_effect=ollama_answer),
    }

    def create_label(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        label = {"id": f"L{len(labels)}", "name": body["name"], "type": "user"}
        labels.append(label)
        return httpx.Response(200, json=label)

    routes["create"] = mock_http.post(f"{API}/labels").mock(side_effect=create_label)
    for mid, raw in MAILS.items():
        routes[mid] = mock_http.get(f"{API}/messages/{mid}").respond(json=raw)
        routes[f"modify-{mid}"] = mock_http.post(f"{API}/messages/{mid}/modify").respond(json={"id": mid})
    yield routes
    gmail.reset_memory()


def connect(client) -> httpx.Response:
    start = client.get("/api/gmail/oauth/start", params={"returnTo": f"{FRONT}/mails"}, follow_redirects=False)
    state = parse_qs(urlparse(start.headers["location"]).query)["state"][0]
    return client.get("/api/gmail/oauth/callback", params={"state": state, "code": "4/abc"}, follow_redirects=False)


def modify_body(google, mid: str) -> dict:
    return json.loads(google[f"modify-{mid}"].calls.last.request.content)


def test_non_configure(client):
    st = client.get("/api/gmail/status").json()
    assert (st["configured"], st["connected"], st["pending"]) == (False, False, 0)
    assert client.get("/api/gmail/oauth/start", follow_redirects=False).status_code == 503
    assert client.post("/api/gmail/sort").status_code == 503
    assert client.get("/api/gmail/pending").json() == []
    keys = [s["key"] for s in client.get("/api/brief/today").json()["sections"]]
    assert "mails" not in keys


def test_connexion_oauth(client, google, session, caplog):
    caplog.set_level(logging.DEBUG)
    start = client.get("/api/gmail/oauth/start", params={"returnTo": f"{FRONT}/mails"}, follow_redirects=False)
    assert start.status_code == 302
    url = urlparse(start.headers["location"])
    params = {k: v[0] for k, v in parse_qs(url.query).items()}
    assert f"{url.scheme}://{url.netloc}{url.path}" == gmail.AUTH_URL
    # Gmail et, pour la recherche d'emploi, la lecture de Drive (facultative).
    assert (
        params["scope"] == "https://www.googleapis.com/auth/gmail.modify https://www.googleapis.com/auth/drive.readonly"
    )
    assert (params["access_type"], params["prompt"]) == ("offline", "consent")
    assert (params["redirect_uri"], params["client_id"], params["response_type"]) == (REDIRECT, "client-id", "code")

    # state inconnu : refuse ; le bon state ne sert qu'une fois.
    assert client.get("/api/gmail/oauth/callback", params={"state": "x", "code": "c"}).status_code == 400
    back = client.get(
        "/api/gmail/oauth/callback", params={"state": params["state"], "code": "4/abc"}, follow_redirects=False
    )
    assert back.headers["location"] == f"{FRONT}/mails?gmail=connecte"
    sent = parse_qs(google["token"].calls.last.request.content.decode())
    assert (sent["grant_type"], sent["code"], sent["redirect_uri"]) == (["authorization_code"], ["4/abc"], [REDIRECT])
    again = client.get("/api/gmail/oauth/callback", params={"state": params["state"], "code": "4/abc"})
    assert again.status_code == 400

    acc = session.get(GmailAccount, 1)
    assert (acc.refresh_token, acc.email) == (REFRESH, "moi@gmail.test")
    st = client.get("/api/gmail/status").json()
    assert (st["connected"], st["email"], st["error"]) == (True, "moi@gmail.test", None)
    assert REFRESH not in caplog.text
    assert "client-secret" not in caplog.text


def test_connexion_refusee_ou_incomplete(client, google, session):
    # Page de retour hors des origines autorisees : la page Mails de la premiere origine.
    start = client.get("/api/gmail/oauth/start", params={"returnTo": "https://ailleurs.test/x"}, follow_redirects=False)
    state = parse_qs(urlparse(start.headers["location"]).query)["state"][0]
    back = client.get(
        "/api/gmail/oauth/callback", params={"state": state, "error": "access_denied"}, follow_redirects=False
    )
    assert back.headers["location"] == "http://localhost:5181/mails?gmail=refuse"

    # Sans refresh token, ou sans l'autorisation gmail.modify : pas de compte.
    google["token"].respond(json={"access_token": "acc", "expires_in": 3600, "scope": gmail.SCOPE})
    assert connect(client).headers["location"].endswith("gmail=erreur")
    google["token"].respond(json={"access_token": "a", "refresh_token": REFRESH, "scope": "openid"})
    assert connect(client).headers["location"].endswith("gmail=erreur")
    google["token"].respond(400, json={"error": "invalid_grant"})
    assert connect(client).headers["location"].endswith("gmail=erreur")
    assert session.get(GmailAccount, 1) is None


def test_tri_du_matin(client, google, session):
    connect(client)
    report = client.post("/api/gmail/sort").json()
    details = report.pop("mails")
    assert report == {"seen": 3, "classified": 2, "pending": 1, "createdLabels": ["Voyages"], "error": None}
    # Detail de CE tri : expediteur, objet, etiquette (ou a valider), dans l'ordre de traitement.
    assert [(m["senderName"], m["subject"], m["status"], m["label"], m["labelCreated"]) for m in details] == [
        ("Banque Exemple", "Votre releve de compte", "AUTO", "Banque", False),
        ("Air Test", "Confirmation de vol", "AUTO", "Voyages", True),
        ("Paul", "Coucou", "ATTENTE", None, False),
    ]
    assert details[0]["classifiedAt"] == "2027-01-19T06:00"

    q = google["list"].calls.last.request.url.params["q"]
    midnight = int(NOW.replace(hour=0, minute=0).timestamp())
    assert q == f"in:inbox (is:unread OR is:important OR after:{midnight})"

    # Etiquette existante (trouvee malgre la casse) : appliquee, mail archive et lu.
    assert modify_body(google, "m1") == {"addLabelIds": ["L1"], "removeLabelIds": ["INBOX", "UNREAD"]}
    # Nouvelle etiquette creee puis appliquee.
    assert json.loads(google["create"].calls.last.request.content)["name"] == "Voyages"
    assert modify_body(google, "m2")["addLabelIds"] == ["L2"]
    # Confiance basse : rien n'est touche dans Gmail.
    assert not google["modify-m3"].called

    # Le prompt contient les etiquettes existantes, l'expediteur, l'objet et l'extrait (HTML sans balises).
    prompts = [json.loads(c.request.content) for c in google["ollama"].calls]
    assert all(p["format"] == "json" and p["options"]["temperature"] == 0.0 for p in prompts)
    vol = next(p["messages"][1]["content"] for p in prompts if "Confirmation de vol" in p["messages"][1]["content"])
    assert "Etiquettes existantes : Banque" in vol
    assert "Expediteur : Air Test <resa@air.test>" in vol
    assert "Extrait : Votre vol Paris-Rome" in vol

    rows = {m.message_id: m for m in session.query(GmailMail)}
    assert (rows["m1"].status, rows["m1"].label, rows["m1"].label_created) == ("AUTO", "Banque", False)
    assert (rows["m2"].status, rows["m2"].label, rows["m2"].label_created) == ("AUTO", "Voyages", True)
    assert (rows["m3"].status, rows["m3"].label) == ("ATTENTE", None)

    # Deuxieme tri : les memes mails ne sont jamais relus ni reclasses.
    calls = google["ollama"].call_count
    assert client.post("/api/gmail/sort").json()["seen"] == 0
    assert google["ollama"].call_count == calls
    assert google["m1"].call_count == 1

    st = client.get("/api/gmail/status").json()
    assert (st["pending"], st["lastRun"], st["lastReport"]["seen"]) == (1, "2027-01-19T06:00", 0)
    assert st["lastReport"]["mails"] == []

    section = next(s for s in client.post("/api/brief/regenerate").json()["sections"] if s["key"] == "mails")
    assert section["lines"] == [
        "2 mails rangés :",
        "- Banque Exemple : Votre releve de compte → Banque",
        "- Air Test : Confirmation de vol → Voyages",
        "Nouvelles étiquettes : Voyages",
        "1 mail à valider (page Mails)",
    ]


def test_validation_manuelle(client, google, session):
    connect(client)
    client.post("/api/gmail/sort")
    pending = client.get("/api/gmail/pending").json()
    assert len(pending) == 1
    mail = pending[0]
    assert (mail["senderName"], mail["subject"], mail["snippet"]) == ("Paul", "Coucou", "On se voit samedi ?")
    assert mail["suggestions"] == ["Amis", "Banque"]
    assert mail["confidence"] == 40
    assert "40 %" in mail["reason"]
    assert client.get("/api/gmail/labels").json() == ["Banque", "Voyages"]

    url = f"/api/gmail/pending/{mail['id']}"
    assert client.post(url, json={"action": "label", "label": "  "}).status_code == 422
    assert client.post(url, json={"action": "label", "label": "INBOX"}).status_code == 422
    done = client.post(url, json={"action": "label", "label": "Amis proches"}).json()
    assert (done["status"], done["label"]) == ("VALIDE", "Amis proches")
    assert modify_body(google, "m3") == {"addLabelIds": ["L3"], "removeLabelIds": ["INBOX", "UNREAD"]}
    assert client.post(url, json={"action": "leave"}).status_code == 409
    assert client.post("/api/gmail/pending/999", json={"action": "leave"}).status_code == 404
    assert client.get("/api/gmail/pending").json() == []

    section = next(s for s in client.post("/api/brief/regenerate").json()["sections"] if s["key"] == "mails")
    assert "- Paul : Coucou → Amis proches" in section["lines"]
    assert "Nouvelles étiquettes : Voyages, Amis proches" in section["lines"]


def test_valider_une_suggestion(client, google, session):
    """Bouton "Valider" d'une suggestion : etiquette existante appliquee, mail range "a la main", file videe."""
    connect(client)
    client.post("/api/gmail/sort")
    mail = client.get("/api/gmail/pending").json()[0]
    assert mail["suggestions"] == ["Amis", "Banque"]
    creations = google["create"].call_count

    done = client.post(f"/api/gmail/pending/{mail['id']}", json={"action": "label", "label": "Banque"}).json()
    assert (done["status"], done["label"], done["labelCreated"]) == ("VALIDE", "Banque", False)
    assert done["classifiedAt"] == "2027-01-19T06:00"
    # Etiquette deja dans Gmail : appliquee (archive, lu), rien de cree.
    assert modify_body(google, "m3") == {"addLabelIds": ["L1"], "removeLabelIds": ["INBOX", "UNREAD"]}
    assert google["create"].call_count == creations

    # Plus dans la file (ni ses autres suggestions), dans l'historique comme range a la main.
    assert client.get("/api/gmail/pending").json() == []
    assert client.get("/api/gmail/status").json()["pending"] == 0
    item = client.get("/api/gmail/history", params={"q": "paul"}).json()["items"][0]
    assert (item["status"], item["label"]) == ("VALIDE", "Banque")


def test_choix_manuel_retenu_pour_l_expediteur(client, google, mock_http, monkeypatch):
    connect(client)
    client.post("/api/gmail/sort")
    mail = client.get("/api/gmail/pending").json()[0]
    client.post(f"/api/gmail/pending/{mail['id']}", json={"action": "label", "label": "Amis"})

    # Nouveau mail de Paul : l'IA est sure d'elle mais contredit le choix manuel -> a valider quand meme.
    raw = message("m4", "Paul <paul@ami.test>", "Facture resto", "Je te dois 20 euros")
    monkeypatch.setitem(ANSWERS, "Facture resto", {"etiquette": "Banque", "nouvelle": False, "confiance": 95})
    google["list"].respond(json={"messages": [{"id": "m3"}, {"id": "m4"}]})
    mock_http.get(f"{API}/messages/m4").respond(json=raw)
    modify = mock_http.post(f"{API}/messages/m4/modify").respond(json={})
    assert client.post("/api/gmail/sort").json()["pending"] == 1
    assert not modify.called
    prompt = json.loads(google["ollama"].calls.last.request.content)["messages"][1]["content"]
    assert "Mails precedents de cet expediteur ranges dans : Amis" in prompt
    pending = client.get("/api/gmail/pending").json()[0]
    assert pending["suggestions"] == ["Banque", "Amis"]
    assert "« Amis »" in pending["reason"]


def test_laisser_tel_quel(client, google):
    connect(client)
    client.post("/api/gmail/sort")
    mail = client.get("/api/gmail/pending").json()[0]
    left = client.post(f"/api/gmail/pending/{mail['id']}", json={"action": "leave"}).json()
    assert left["status"] == "LAISSE"
    assert not google["modify-m3"].called
    assert client.get("/api/gmail/pending").json() == []
    # Laisse = deja vu : jamais repropose.
    assert client.post("/api/gmail/sort").json()["seen"] == 0


def test_modele_indisponible(client, google, session):
    connect(client)
    google["ollama"].mock(side_effect=httpx.ConnectError("arrete"))
    report = client.post("/api/gmail/sort").json()
    assert (report["classified"], report["pending"]) == (0, 0)
    assert "plus tard" in report["error"]
    assert session.query(GmailMail).count() == 0  # repris au prochain tri


def test_autorisation_expiree(client, google, session):
    connect(client)
    gmail.reset_memory()  # plus de jeton d'acces en memoire : il faut le renouveler
    google["token"].respond(400, json={"error": "invalid_grant", "error_description": "Token has been expired"})
    report = client.post("/api/gmail/sort").json()
    assert "reconnecter" in report["error"]
    st = client.get("/api/gmail/status").json()
    assert (st["connected"], st["error"]) == (False, "Autorisation Gmail expiree ou retiree : reconnecter Gmail.")
    section = next(s for s in client.post("/api/brief/regenerate").json()["sections"] if s["key"] == "mails")
    assert section["lines"] == ["Autorisation Gmail expiree ou retiree : reconnecter Gmail."]
    assert client.get("/api/gmail/labels").status_code == 409

    # Reconnexion : l'erreur disparait.
    google["token"].respond(
        json={"access_token": "acc", "expires_in": 3600, "refresh_token": REFRESH, "scope": gmail.SCOPE}
    )
    connect(client)
    assert client.get("/api/gmail/status").json()["connected"] is True


def test_deconnexion_et_tri_deja_en_cours(client, google, session):
    connect(client)
    assert gmail._run_lock.acquire(blocking=False)
    try:
        assert client.post("/api/gmail/sort").status_code == 409
    finally:
        gmail._run_lock.release()
    assert client.delete("/api/gmail/connection").status_code == 204
    assert parse_qs(google["revoke"].calls.last.request.content.decode())["token"] == [REFRESH]
    assert session.get(GmailAccount, 1) is None
    assert client.get("/api/gmail/status").json()["connected"] is False
    keys = [s["key"] for s in client.post("/api/brief/regenerate").json()["sections"]]
    assert "mails" not in keys


def test_brief_sans_rien_a_signaler(client, google):
    connect(client)
    section = next(s for s in client.get("/api/brief/today").json()["sections"] if s["key"] == "mails")
    assert (section["lines"], section["empty"]) == ([], "Aucun mail rangé depuis le dernier brief, rien à valider.")


def test_tache_planifiee(client, settings, google):
    connect(client)
    scheduler.sort_mails(settings)  # heure reelle : seuls les mails non vus comptent, peu importe le jour
    assert client.get("/api/gmail/status").json()["pending"] == 1
    job = scheduler.start_scheduler(settings)
    try:
        assert str(job.get_job("gmail").trigger.fields[5]) == "5"  # heure
        assert str(job.get_job("gmail").trigger.fields[6]) == "15"  # minute
    finally:
        job.shutdown(wait=False)
    settings.gmail_client_id = ""
    job = scheduler.start_scheduler(settings)
    try:
        assert job.get_job("gmail") is None
    finally:
        job.shutdown(wait=False)


# --- Decision (seuil de confiance) -------------------------------------------------------------------------------

LABELS = [{"id": "L1", "name": "Banque"}, {"id": "L2", "name": "École"}]


def proposal(label, confidence, others=()):
    return gmail.Proposal(label=label, confidence=confidence, others=list(others))


def test_decision_seuils(settings):
    d = gmail.decide(proposal("banque", 80), LABELS, None, settings)
    assert (d.auto, d.label, d.new_label) == (True, "Banque", False)
    d = gmail.decide(proposal("ecole", 79), LABELS, None, settings)
    assert (d.auto, d.label, d.suggestions) == (False, "École", ["École"])
    assert "79 %" in d.reason and "80 %" in d.reason
    # Nouvelle etiquette : seuil plus haut.
    assert gmail.decide(proposal("Voyages", 89), LABELS, None, settings).auto is False
    d = gmail.decide(proposal("Voyages", 90), LABELS, None, settings)
    assert (d.auto, d.new_label) == (True, True)
    # Seuils reglables.
    settings.gmail_auto_confidence = 95
    assert gmail.decide(proposal("Banque", 90), LABELS, None, settings).auto is False


def test_decision_choix_manuel_et_suggestions(settings):
    # Contredit le choix manuel pour cet expediteur : a valider, avec le choix manuel en suggestion.
    d = gmail.decide(proposal("Banque", 99, ["Factures", "banque"]), LABELS, "École", settings)
    assert d.auto is False
    assert d.suggestions == ["Banque", "Factures", "École"]
    assert "École" in d.reason
    assert gmail.decide(proposal("ecole", 85), LABELS, "École", settings).auto is True
    # Aucune etiquette utilisable : a valider sans suggestion.
    d = gmail.decide(proposal(None, 99), LABELS, None, settings)
    assert (d.auto, d.suggestions) == (False, [])


def test_lecture_reponse_du_modele():
    p = gmail.parse_proposal('{"etiquette": " Factures ", "nouvelle": true, "confiance": "87.6", "autres": ["Banque"]}')
    assert (p.label, p.confidence, p.others) == ("Factures", 88, ["Banque"])
    p = gmail.parse_proposal('Voici : {"etiquette": "Banque", "confiance": 150} voila')
    assert (p.label, p.confidence) == ("Banque", 100)
    assert gmail.parse_proposal("pas du json").label is None
    assert gmail.parse_proposal('["liste"]').confidence == 0
    assert gmail.parse_proposal('{"etiquette": "INBOX", "confiance": 99}').label is None
    assert gmail.parse_proposal('{"etiquette": "CATEGORY_PROMOTIONS", "confiance": "?"}').confidence == 0
    assert gmail.parse_proposal('{"etiquette": "' + "x" * 41 + '"}').label is None


def test_lecture_du_mail(settings):
    raw = message("m9", "news@shop.test", "Promo", "<style>p{}</style><p>-50&nbsp;% &amp; plus</p>", html=True)
    mail = gmail.parse_message(raw, settings)
    assert (mail.sender_email, mail.body) == ("news@shop.test", "-50 % & plus")
    assert gmail.sender_name(mail.sender) == "news@shop.test"
    assert gmail.parse_message({"id": "x", "payload": {}}, settings).subject == "(sans objet)"


def test_journaux_masquent_le_code():
    record = logging.LogRecord(
        "uvicorn.access",
        logging.INFO,
        "",
        0,
        '%s - "%s %s HTTP/%s" %d',
        ("127.0.0.1", "GET", "/api/gmail/oauth/callback?state=abc&code=4/secret&scope=x", "1.1", 302),
        None,
    )
    gmail.RedactOAuthQuery().filter(record)
    expected = '127.0.0.1 - "GET /api/gmail/oauth/callback?state=***&code=***&scope=x HTTP/1.1" 302'
    assert record.getMessage() == expected


def test_cas_limites_gmail(client, google, mock_http, session):
    connect(client)
    # Jeton d'acces refuse (401) : renouvele une fois, puis l'appel repasse.
    google["labels"].mock(
        side_effect=[
            httpx.Response(401),
            httpx.Response(200, json={"labels": [{"id": "L1", "name": "Banque", "type": "user"}]}),
        ]
    )
    assert client.get("/api/gmail/labels").json() == ["Banque"]
    google["labels"].mock(side_effect=None).respond(json={"labels": [{"id": "L1", "name": "Banque", "type": "user"}]})

    # Gmail en panne pendant le tri : erreur lisible, rien d'enregistre.
    google["list"].respond(503)
    assert client.post("/api/gmail/sort").json()["error"] == "Gmail ne repond pas pour le moment."
    assert session.query(GmailMail).count() == 0

    # Un mail illisible est saute (repris plus tard), les autres sont tries.
    google["list"].respond(json={"messages": [{"id": "m3"}, {"id": "m1"}]})
    google["m1"].respond(500)
    assert client.post("/api/gmail/sort").json()["seen"] == 1
    mail = client.get("/api/gmail/pending").json()[0]

    # Etiquette creee entre-temps dans Gmail (409) : relue et utilisee.
    google["create"].mock(side_effect=None).respond(409)
    google["labels"].mock(
        side_effect=[
            httpx.Response(200, json={"labels": []}),
            httpx.Response(200, json={"labels": [{"id": "L7", "name": "Amis", "type": "user"}]}),
        ]
    )
    google["modify-m3"].respond(404)
    # ... mais le mail a ete supprime dans Gmail : il sort de la file.
    r = client.post(f"/api/gmail/pending/{mail['id']}", json={"action": "label", "label": "Amis"})
    assert (r.status_code, r.json()["detail"]) == (409, "Ce mail n'existe plus dans Gmail.")
    assert client.get("/api/gmail/pending").json() == []


def test_historique(client, google):
    connect(client)
    assert client.get("/api/gmail/history").json() == {"total": 0, "items": []}
    client.post("/api/gmail/sort")
    mail = client.get("/api/gmail/pending").json()[0]

    # Le mail a valider n'est pas encore dans l'historique.
    page = client.get("/api/gmail/history").json()
    assert page["total"] == 2
    assert {(m["senderName"], m["subject"], m["label"]) for m in page["items"]} == {
        ("Banque Exemple", "Votre releve de compte", "Banque"),
        ("Air Test", "Confirmation de vol", "Voyages"),
    }

    # Laisse tel quel : dans l'historique (sans etiquette).
    client.post(f"/api/gmail/pending/{mail['id']}", json={"action": "leave"})
    assert client.get("/api/gmail/history").json()["total"] == 3

    # Recherche dans l'expediteur, l'objet ou l'etiquette (sans tenir compte de la casse) ; pagination.
    assert [m["subject"] for m in client.get("/api/gmail/history", params={"q": "voyag"}).json()["items"]] == [
        "Confirmation de vol"
    ]
    assert client.get("/api/gmail/history", params={"q": "paul"}).json()["items"][0]["status"] == "LAISSE"
    assert client.get("/api/gmail/history", params={"q": "introuvable"}).json() == {"total": 0, "items": []}
    second = client.get("/api/gmail/history", params={"limit": 2, "offset": 2}).json()
    assert (second["total"], len(second["items"])) == (3, 1)
    assert client.get("/api/gmail/history", params={"limit": 0}).status_code == 422
    assert client.get("/api/gmail/history", params={"limit": 500}).status_code == 422


def test_brief_depuis_le_brief_precedent(client, google, session):
    connect(client)
    client.post("/api/gmail/sort")
    # Brief d'hier prepare a 6 h 30 : un mail range hier a 21 h figure dans le brief du jour, pas un de 5 h hier.
    naive = NOW.replace(tzinfo=None)
    session.add(
        Brief(day=(NOW - timedelta(days=1)).date(), generated_at=naive - timedelta(hours=23, minutes=30), content="[]")
    )
    rows = {m.message_id: m for m in session.query(GmailMail)}
    rows["m1"].classified_at = naive - timedelta(hours=9)
    rows["m2"].classified_at = naive - timedelta(hours=25)
    session.commit()
    section = next(s for s in client.post("/api/brief/regenerate").json()["sections"] if s["key"] == "mails")
    assert "- Banque Exemple : Votre releve de compte → Banque" in section["lines"]
    assert not any("Confirmation de vol" in line for line in section["lines"])

    # Dernier brief il y a un mois : on ne remonte que 7 jours.
    session.query(Brief).filter(Brief.day < NOW.date()).delete()
    session.add(Brief(day=(NOW - timedelta(days=30)).date(), generated_at=naive - timedelta(days=30), content="[]"))
    rows["m2"].classified_at = naive - timedelta(days=10)
    session.commit()
    assert gmail.brief_window_start(session, NOW) == datetime(2027, 1, 12)
    section = next(s for s in client.post("/api/brief/regenerate").json()["sections"] if s["key"] == "mails")
    assert not any("Confirmation de vol" in line for line in section["lines"])


def test_brief_long_renvoie_a_l_historique(client, google, session, monkeypatch):
    connect(client)
    client.post("/api/gmail/sort")
    monkeypatch.setattr(gmail, "BRIEF_MAX_LINES", 1)
    section = next(s for s in client.post("/api/brief/regenerate").json()["sections"] if s["key"] == "mails")
    assert "- … et 1 autres (historique complet : page Mails)" in section["lines"]
