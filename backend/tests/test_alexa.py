"""Skill Alexa : requetes signees par un faux certificat Amazon, reponses vocales, ajout dans calendrier-foyer."""

import base64
import json
import posixpath
import re
from datetime import UTC, date, datetime, time, timedelta
from types import SimpleNamespace

import httpx
import pytest
from ask_sdk_webservice_support import verifier as sdk
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from sqlalchemy import select

from app import alexa
from app.dictation import default_end
from app.models import PersonTitle, Title
from app.routers.alexa import get_signature_verifier
from tests.conftest import CAL, FOOT, TENNIS

CERT_URL = "https://s3.amazonaws.com/echo.api/echo-api-cert-test.pem"


def _cert(name, key, issuer, issuer_key, ca: bool, domain: str = "") -> x509.Certificate:
    def dn(value):
        return x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, value)])

    now = datetime.now(UTC)
    usage = dict.fromkeys(
        ("content_commitment", "key_encipherment", "data_encipherment", "key_agreement", "encipher_only"), False
    )
    builder = (
        x509.CertificateBuilder()
        .subject_name(dn(name))
        .issuer_name(dn(issuer))
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(days=1))
        .not_valid_after(now + timedelta(days=1))
        .add_extension(x509.BasicConstraints(ca=ca, path_length=None), critical=True)
        .add_extension(
            x509.KeyUsage(digital_signature=True, key_cert_sign=ca, crl_sign=ca, decipher_only=False, **usage),
            critical=True,
        )
    )
    issuer_id = x509.AuthorityKeyIdentifier.from_issuer_public_key(issuer_key.public_key())
    subject_id = x509.SubjectKeyIdentifier.from_public_key(key.public_key())
    builder = builder.add_extension(issuer_id, critical=False).add_extension(subject_id, critical=False)
    if domain:
        builder = builder.add_extension(x509.SubjectAlternativeName([x509.DNSName(domain)]), critical=False)
    return builder.sign(issuer_key, hashes.SHA256())


@pytest.fixture(scope="module")
def amazon() -> SimpleNamespace:
    ca_key, key = (rsa.generate_private_key(public_exponent=65537, key_size=2048) for _ in range(2))
    ca = _cert("CA de test", ca_key, "CA de test", ca_key, ca=True)
    leaf = _cert("echo-api", key, "CA de test", ca_key, ca=False, domain="echo-api.amazon.com")
    return SimpleNamespace(key=key, ca=ca, leaf=leaf)


@pytest.fixture
def signed(client, amazon, monkeypatch):
    """Le vrai verificateur, avec un certificat deja en cache et (sauf trusted=False) notre CA de confiance."""
    pem = b"".join(c.public_bytes(serialization.Encoding.PEM) for c in (amazon.leaf, amazon.ca))
    # Le SDK controle le chemin de l'URL avec les separateurs du systeme : ceux de Linux, comme en production.
    monkeypatch.setattr(sdk, "os", SimpleNamespace(path=posixpath))
    monkeypatch.setattr(sdk, "CERT_CHAIN_URL_STARTPATH", "/echo.api/")

    def post(payload: dict, trusted=True, sent: dict | None = None, **headers):
        verifier = alexa.SignatureVerifier([amazon.ca]) if trusted else alexa.signature_verifier
        monkeypatch.setitem(verifier._cert_cache, CERT_URL, pem)
        client.app.dependency_overrides[get_signature_verifier] = lambda: verifier
        signature = amazon.key.sign(json.dumps(payload).encode(), padding.PKCS1v15(), hashes.SHA256())
        base = {"SignatureCertChainUrl": CERT_URL, "Signature-256": base64.b64encode(signature).decode()}
        body = json.dumps(sent or payload)
        return client.post("/api/alexa", content=body, headers={**base, **headers})

    return post


@pytest.fixture
def ask(signed):
    def run(*args, **kwargs) -> dict:
        r = signed(envelope(*args, **kwargs))
        assert r.status_code == 200
        return r.json()["response"]

    return run


def envelope(intent=None, request_type="IntentRequest", skill_id=None, at=None, **slots) -> dict:
    skill_id = skill_id or "amzn1.ask.skill.f9a94c3d-df80-4cd1-ae7a-55758f5e61de"
    request = {
        "type": request_type,
        "requestId": "r1",
        "locale": "fr-FR",
        "timestamp": (at or datetime.now(UTC)).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    if intent:
        named = {k: {"name": k, "confirmationStatus": "NONE", **({"value": v} if v else {})} for k, v in slots.items()}
        request["intent"] = {"name": intent, "confirmationStatus": "NONE", "slots": named}
    return {
        "version": "1.0",
        "context": {"System": {"application": {"applicationId": skill_id}, "user": {"userId": "u"}}},
        "request": request,
    }


def event(**slots) -> dict:
    return envelope("AjouterEvenementIntent", **{"titre": "dentiste", "date": "2027-01-22", "heure": "14:30", **slots})


@pytest.fixture
def created(mock_http) -> list[dict]:
    events: list[dict] = []

    def add(request: httpx.Request) -> httpx.Response:
        events.append(json.loads(request.content))
        return httpx.Response(200, json={"id": 1})

    mock_http.post(f"{CAL}/api/events").mock(side_effect=add)
    return events


def speech(response: dict) -> str:
    return response["outputSpeech"]["ssml"]


def test_evenement_ajoute(signed, created):
    response = signed(event()).json()["response"]
    assert speech(response) == "<speak>J'ai ajouté Dentiste le vendredi 22 janvier à 14 heures 30.</speak>"
    assert response["shouldEndSession"] is True
    assert created == [
        {
            "title": "Dentiste",
            "allDay": False,
            "startDate": "2027-01-22",
            "endDate": "2027-01-22",
            "startTime": "14:30:00",
            "endTime": "15:30:00",
            "personIds": [],
        }
    ]


def test_moment_vague_et_titre_avec_caracteres_speciaux(signed, created):
    response = signed(event(titre="courses & <ménage>", heure="EV", date="2027-01-20")).json()["response"]
    assert "Courses &amp; &lt;ménage&gt; demain à 19 heures." in speech(response)
    assert created[0]["title"] == "Courses & <ménage>"
    assert created[0]["startTime"] == "19:00:00"


@pytest.mark.parametrize("hour", ["MO", None, "?"])
@pytest.mark.parametrize("title", ["anniversaire de Paul", "ANNIVERSAIRE", "fête d'annivérsaire"])
def test_anniversaire_tous_les_ans_en_journee_entiere(signed, created, title, hour):
    response = signed(event(titre=title, date="2027-12-25", heure=hour)).json()["response"]
    assert speech(response).endswith(" le 25 décembre, tous les ans.</speak>")
    assert (created[0]["recurrenceFrequency"], created[0]["startDate"]) == ("YEARLY", "2027-12-25")
    assert (created[0]["allDay"], created[0]["startTime"], created[0]["endTime"]) == (True, None, None)


def test_sans_heure_journee_entiere(signed, created):
    response = signed(event(heure=None)).json()["response"]
    assert speech(response) == "<speak>J'ai ajouté Dentiste le vendredi 22 janvier, toute la journée.</speak>"
    assert (created[0]["allDay"], created[0]["startTime"], created[0]["endTime"]) == (True, None, None)
    assert "recurrenceFrequency" not in created[0]


@pytest.mark.parametrize(
    ("slots", "missing"),
    [
        ({"titre": None}, "le titre"),
        ({"titre": "?"}, "le titre"),
        ({"date": "2027-W03"}, "le jour"),
        ({"date": None}, "le jour"),
        ({"heure": "?"}, "l'heure"),
    ],
)
def test_demande_de_reformuler(signed, created, slots, missing):
    response = signed(event(**slots)).json()["response"]
    assert f"Je n'ai pas compris {missing}" in speech(response)
    assert response["shouldEndSession"] is False
    assert created == []


def test_calendrier_en_panne(signed, mock_http):
    mock_http.post(f"{CAL}/api/events").respond(500)
    assert "Le calendrier ne répond pas" in speech(signed(event()).json()["response"])


INTENTS = {
    "joueur": ("DernierMatchJoueurIntent", "ProchainMatchJoueurIntent"),
    "equipe": ("DernierMatchEquipeIntent", "ProchainMatchEquipeIntent"),
}


@pytest.fixture
def results(mock_http):
    """tennis-results suit Jannik Sinner et foot-results suit Lyon, sans aucun match."""
    players = [{"id": 1, "lastName": "SINNER", "firstName": "JANNIK"}]
    profile = {"player": {"id": 1}, "tournaments": []}
    teams = [{"id": 1, "name": "LYON", "country": "France"}]
    mock_http.get(f"{TENNIS}/api/players/1/profile").respond(json=profile)
    mock_http.get(f"{FOOT}/api/matches").respond(json=[])
    return {
        "tennis": mock_http.get(f"{TENNIS}/api/players").respond(json=players),
        "foot": mock_http.get(f"{FOOT}/api/teams").respond(json=teams),
    }


@pytest.mark.parametrize("slot", ["joueur", "equipe"])
def test_question_tennis_ou_foot(ask, results, slot):
    """Le nom est trouve quel que soit le sport de l'intent choisi par Alexa, avec la bonne question."""
    last, coming = INTENTS[slot]
    assert "aucun match joué enregistré pour Jannik Sinner" in speech(ask(last, **{slot: "sinner"}))
    assert "Je ne connais pas encore le prochain match de Jannik Sinner" in speech(ask(coming, **{slot: "sinner"}))
    assert "aucun match joué enregistré pour Lyon" in speech(ask(last, **{slot: "l'OL"}))
    assert "Je ne connais pas encore de prochain match pour Lyon" in speech(ask(coming, **{slot: "l'OL"}))
    unknown = speech(ask(last, **{slot: "Zidane & co"}))
    assert "Zidane &amp; co ne fait pas partie des joueurs ni des équipes que je suis." in unknown
    response = ask(last, **{slot: None})
    assert "Je n'ai pas compris le nom" in speech(response)
    assert response["shouldEndSession"] is False


@pytest.mark.parametrize(("slot", "said", "other"), [("joueur", "Sinner", "foot"), ("equipe", "Lyon", "tennis")])
def test_autre_sport_seulement_si_nom_inconnu(ask, results, slot, said, other):
    ask(INTENTS[slot][0], **{slot: said})
    assert not results[other].called


def test_appli_de_resultats_en_panne(ask, results):
    last = INTENTS["joueur"][0]
    results["foot"].respond(503)
    assert "Jannik Sinner" in speech(ask(last, joueur="sinner"))
    assert "Les résultats de foot ne répondent pas" in speech(ask(last, joueur="Lyon"))  # et non "je ne le suis pas"
    results["tennis"].respond(503)
    assert "Les résultats de tennis et de foot ne répondent pas" in speech(ask(last, joueur="Lyon"))


# ----- Depenses (budget-foyer) -----

BUDGET = "http://budget.test"


@pytest.fixture
def budget(mock_http, settings):
    settings.budget_url = BUDGET
    names = [
        "Alimentation",
        "Loisirs",
        "Electricite / Gaz",
        "Logement (credit/loyer)",
        "Eau",
        "Divers",
        "Transport / Carburant",
    ]
    categories = [{"id": i, "name": name, "type": "DEPENSE"} for i, name in enumerate(names, start=1)]
    categories.append({"id": 9, "name": "Salaire", "type": "REVENU"})
    return SimpleNamespace(
        categories=mock_http.get(f"{BUDGET}/api/categories").respond(json=categories),
        lines=mock_http.post(f"{BUDGET}/api/transactions").respond(json={"id": 1}),
    )


def expense(ask, **slots) -> dict:
    return ask("AjouterDepenseIntent", **{"montant": "20", "categorie": "loisirs", "source": "amazon", **slots})


def test_depense_enregistree(ask, budget, clock):
    assert "J'ai ajouté une dépense de 20 euros pour Loisirs, sur Amazon." in speech(expense(ask))
    today = clock["now"]
    assert json.loads(budget.lines.calls.last.request.content) == {
        "year": today.year,
        "month": today.month,
        "day": today.day,
        "categoryId": 2,
        "label": "Amazon",
        "amount": "20",
    }
    assert "de 1 euro pour" in speech(expense(ask, montant="1"))


@pytest.mark.parametrize(
    ("said", "name"),
    [
        ("les loisirs", "Loisirs"),
        ("l'eau", "Eau"),
        ("alimentations", "Alimentation"),
        ("gaz", "Electricite et Gaz"),
        ("électricité", "Electricite et Gaz"),
        ("loyer", "Logement"),
        ("divers", "Divers"),
        ("cadeau", "Loisirs"),
        ("cadeaux", "Loisirs"),
        ("les courses", "Alimentation"),
        ("essence", "Transport et Carburant"),
    ],
)
def test_categorie_de_depense_reconnue(ask, budget, said, name):
    assert f"pour {name}, sur Amazon" in speech(expense(ask, categorie=said))


def test_vraie_categorie_avant_le_synonyme(ask, budget):
    names = ["Loisirs", "Cadeaux"]
    budget.categories.respond(json=[{"id": i, "name": n, "type": "DEPENSE"} for i, n in enumerate(names)])
    assert "pour Cadeaux, sur Amazon" in speech(expense(ask, categorie="cadeaux"))


def test_categorie_par_synonyme_de_la_console(signed, budget):
    payload = envelope("AjouterDepenseIntent", montant="20", categorie="jeux de société", source="Amazon")
    values = [{"value": {"name": "Loisirs", "id": "1"}}]
    authority = {"authority": "a", "status": {"code": "ER_SUCCESS_MATCH"}, "values": values}
    payload["request"]["intent"]["slots"]["categorie"]["resolutions"] = {"resolutionsPerAuthority": [authority]}
    assert "pour Loisirs, sur Amazon" in speech(signed(payload).json()["response"])


@pytest.mark.parametrize("said", ["chaussures", "salaire"])
def test_categorie_inconnue_rien_d_enregistre(ask, budget, said):
    response = expense(ask, categorie=said)
    assert f"Je ne connais pas la catégorie {said}. Il y a : Alimentation, Loisirs," in speech(response)
    assert response["shouldEndSession"] is False
    assert not budget.lines.called


@pytest.mark.parametrize(
    ("slots", "missing"),
    [
        ({"montant": "?"}, "le montant"),
        ({"montant": "0"}, "le montant"),
        ({"categorie": None}, "la catégorie"),
        ({"source": None}, "où la dépense a été faite"),
    ],
)
def test_depense_a_reformuler(ask, budget, slots, missing):
    response = expense(ask, **slots)
    assert f"Je n'ai pas compris {missing}" in speech(response)
    assert response["shouldEndSession"] is False
    assert not budget.lines.called


def test_budget_en_panne(ask, budget):
    budget.lines.mock(side_effect=httpx.ReadTimeout("trop long"))
    assert "Vérifiez si elle y est avant de recommencer" in speech(expense(ask))
    budget.categories.respond(503)
    assert "je n'ai pas enregistré la dépense" in speech(expense(ask))


# ----- Films et series (TMDB) -----

SEARCH = "https://api.themoviedb.org/3/search"
ME, WIFE = 1, 3


@pytest.fixture
def tmdb(mock_http, settings):
    """Recherche TMDB : tout renvoie `found` ; les fiches reprennent le resultat."""
    settings.tmdb_api_key, settings.alexa_person_id = "cle", ME

    def setup(kind: str, *found: dict):
        word = "movie" if kind == "FILM" else "tv"
        name = "title" if kind == "FILM" else "name"
        rows = [{name: n, "id": i, "vote_count": votes} for i, (n, votes) in enumerate(found, start=1)]
        for row in rows:
            mock_http.get(f"https://api.themoviedb.org/3/{word}/{row['id']}").respond(json=row)
        return mock_http.get(f"{SEARCH}/{word}").respond(json={"results": rows})

    return setup


def status(session, name: str, person: int = ME) -> str | None:
    query = select(PersonTitle.status).join(Title, Title.id == PersonTitle.title_id)
    return session.scalars(query.where(Title.name == name, PersonTitle.person_id == person)).first()


def test_film_vu_puis_a_voir(ask, session, tmdb):
    tmdb("FILM", ("Deadpool", 900), ("Deadpool 2", 500))
    assert "J'ai marqué Deadpool 2 comme vu." in speech(ask("MarquerFilmVuIntent", titreMedia="deadpool deux"))
    assert (status(session, "Deadpool 2"), status(session, "Deadpool 2", WIFE)) == ("VU", None)
    assert "Deadpool 2 est déjà marqué comme vu." in speech(ask("MarquerFilmVuIntent", titreMedia="deadpool 2"))
    assert "je l'ai remis à voir" in speech(ask("AjouterFilmAVoirIntent", titreMedia="deadpool 2"))
    assert "est déjà dans les films à voir" in speech(ask("AjouterFilmAVoirIntent", titreMedia="deadpool 2"))
    session.expire_all()
    assert status(session, "Deadpool 2") == "A_VOIR"


def test_serie_a_voir(ask, session, tmdb):
    tmdb("SERIE", ("Dark Shadows", 900), ("Dark", 500), ("Dark", 20))
    assert "J'ai ajouté la série Dark à voir plus tard." in speech(ask("AjouterSerieAVoirIntent", titreMedia="dark"))
    assert status(session, "Dark") == "A_VOIR"
    again = speech(ask("AjouterSerieAVoirIntent", titreMedia="dark"))
    assert "La série Dark est déjà dans les séries à voir, je n'ai rien changé." in again
    session.scalars(select(PersonTitle)).one().abandoned = True
    session.commit()
    assert "dans les séries abandonnées" in speech(ask("AjouterSerieAVoirIntent", titreMedia="dark"))


@pytest.mark.parametrize(
    ("said", "found", "chosen"),
    [
        ("dune", [("Dune : Troisième partie", 5), ("Dune", 900), ("Dune", 50)], "Dune"),  # nom exact d'abord
        ("intouchable", [("L'intouchable", 5), ("Intouchables", 900)], "Intouchables"),  # le plus connu
        ("interstelare", [("Autre", 999), ("Interstellar", 1)], "Interstellar"),  # petite faute
        ("harry potter 3", [("Le Prisonnier", 800), ("La Coupe", 900)], "Le Prisonnier"),  # ordre de TMDB
        ("la reine des neiges 2", [("Snow Queen", 9), ("La Reine II", 900)], "La Reine II"),  # bien plus connu
    ],
)
def test_choix_du_titre(ask, session, tmdb, said, found, chosen):
    tmdb("FILM", *found)
    assert f"J'ai ajouté le film {chosen} à voir plus tard." in speech(ask("AjouterFilmAVoirIntent", titreMedia=said))


def test_titre_du_catalogue_ou_introuvable(ask, session, tmdb):
    tmdb("SERIE", ("Game of Thrones", 900))
    ask("AjouterSerieAVoirIntent", titreMedia="game of thrones")
    tmdb("SERIE")  # TMDB ne trouve rien avec une faute : le catalogue du foyer, lui, connait le titre
    assert "La série Game of Thrones est déjà" in speech(ask("AjouterSerieAVoirIntent", titreMedia="games of thrones"))
    tmdb("FILM")
    for intent in ("MarquerFilmVuIntent", "AjouterFilmAVoirIntent"):
        assert "aucun film qui s'appelle blablabla" in speech(ask(intent, titreMedia="blablabla"))
    tmdb("FILM", ("Deadpool 2", 9))
    ask("MarquerFilmVuIntent", titreMedia="deadpool 2")
    tmdb("FILM")
    assert "Je n'ai trouvé aucun film" in speech(ask("MarquerFilmVuIntent", titreMedia="deadpool 3"))


def test_titre_incompris_ou_tmdb_en_panne(ask, tmdb, mock_http, settings):
    response = ask("MarquerFilmVuIntent", titreMedia=None)
    assert "Je n'ai pas compris le titre" in speech(response)
    assert response["shouldEndSession"] is False
    mock_http.get(f"{SEARCH}/movie").mock(side_effect=httpx.ReadTimeout("trop long"))
    assert "ne répond pas" in speech(ask("MarquerFilmVuIntent", titreMedia="dune"))
    settings.tmdb_api_key = ""
    assert "ne répond pas" in speech(ask("MarquerFilmVuIntent", titreMedia="dune"))


def test_intents_standards(ask):
    for request in ({"intent": "AMAZON.HelpIntent"}, {"request_type": "LaunchRequest"}):
        assert "Je peux ajouter un évènement" in speech(ask(**request))
    for intent in ("AMAZON.StopIntent", "AMAZON.CancelIntent"):
        assert ask(intent)["shouldEndSession"] is True
    assert "outputSpeech" not in ask(request_type="SessionEndedRequest")
    assert "il y a eu un problème" in speech(ask("IntentInconnu"))


def test_requetes_refusees(signed, client, created):
    refused = [
        signed(event(), trusted=False),  # chaine de certificats inconnue du systeme
        signed(event(), sent=event(titre="pirate")),  # corps modifie apres signature
        signed({**event(), **envelope(skill_id="amzn1.ask.skill.autre")}),
        signed(envelope("AMAZON.HelpIntent", at=datetime.now(UTC) - timedelta(minutes=10))),  # rejouee
        signed(event(), SignatureCertChainUrl="https://pirate.test/echo.api/cert.pem"),
        client.post("/api/alexa", json=event()),  # sans signature
        client.post("/api/alexa", content=b"\xff"),
    ]
    assert [r.status_code for r in refused] == [400] * len(refused)
    assert created == []


def test_lecture_des_dates_et_heures():
    assert alexa.parse_date("2026-12-25") == date(2026, 12, 25)
    assert [alexa.parse_date(v) for v in ("2026-02-30", "2026-12", "2026-W52-WE", "")] == [None] * 4
    assert alexa.parse_time("08") == time(8)
    assert [alexa.parse_time(v) for v in ("25:00", "XX", "")] == [None] * 3
    today = date(2026, 12, 21)
    assert alexa.spoken_day(today, today) == "aujourd'hui"
    assert alexa.spoken_day(date(2027, 1, 1), today) == "le vendredi premier janvier 2027"
    assert alexa.spoken_yearly_day(date(2027, 1, 1)) == "le premier janvier"
    assert [alexa.spoken_time(time(h)) for h in (0, 1, 12)] == ["minuit", "1 heure", "midi"]
    assert (default_end(time(23, 30)), default_end(time(23, 59))) == (time(23, 59), None)


def test_version_openssl_a_deux_chiffres():
    version = "OpenSSL 3.5.10 30 Sep 2026"
    assert re.search(alexa._OSCRYPTO_VERSION, version) is None
    with alexa.openssl_version_fix():
        assert re.search(alexa._OSCRYPTO_VERSION, version)[1] == "3.5.10"
    assert re.search(alexa._OSCRYPTO_VERSION, version) is None
