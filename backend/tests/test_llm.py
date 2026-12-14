import json
from datetime import timedelta
from unittest.mock import patch

import httpx
import pytest
from sqlalchemy import create_engine, inspect, select, text

from app import llm
from app.db import init_engine, new_session
from app.models import ChatMessage
from app.sources import Section
from tests.conftest import CAL, CAM, FOOT, LOL, NOW, OLLAMA, TENNIS

CHAT_URL = f"{OLLAMA}/api/chat"


def answer(content: str) -> dict:
    return {"model": "gemma3:4b", "message": {"role": "assistant", "content": content}, "done": True}


def sources_down(mock_http):
    for base in (CAL, CAM, FOOT, LOL, TENNIS):
        mock_http.route(host=httpx.URL(base).host).respond(500)


def test_intro_redigee_a_part(client, settings, mock_http):
    settings.ollama_url = OLLAMA
    sources_down(mock_http)
    route = mock_http.post(CHAT_URL).respond(json=answer("  Bonne journee ! Pensez au sport a 18h30.  "))

    brief = client.get("/api/brief/today").json()
    assert brief["intro"] is None
    assert brief["aiEnabled"] is True
    assert not route.called  # le brief s'affiche sans attendre le modele

    brief = client.post("/api/brief/today/intro").json()
    assert brief["intro"] == "Bonne journee ! Pensez au sport a 18h30."
    assert client.get("/api/brief/today").json()["intro"] == brief["intro"]
    sent = json.loads(route.calls.last.request.content)
    assert sent["model"] == "gemma3:4b"
    assert sent["stream"] is False
    assert sent["messages"][0]["role"] == "system"
    user = sent["messages"][1]["content"]
    assert user.startswith("Brief du mardi 19 janvier 2027")
    assert "Sport :\n- " in user
    assert "Source indisponible" in user

    # Actualiser refait les sections : l'ancienne intro ne correspond plus, elle est effacee.
    assert client.post("/api/brief/regenerate").json()["intro"] is None


def test_intro_prepare_le_matin(settings, mock_http, client):
    from app.scheduler import prepare_brief

    settings.ollama_url = OLLAMA
    sources_down(mock_http)
    mock_http.post(CHAT_URL).respond(json=answer("Journee calme."))
    with patch("app.scheduler.datetime") as fake:
        fake.now.return_value = NOW
        prepare_brief(settings)
    assert client.get("/api/brief/today").json()["intro"] == "Journee calme."


@pytest.mark.parametrize(
    "ollama",
    [
        {"status_code": 500},
        {"json": {"oops": 1}},
        {"json": answer("   ")},
        {"side_effect": httpx.ReadTimeout("trop long")},
    ],
)
def test_brief_sans_intro_si_ollama_ne_repond_pas(client, settings, mock_http, ollama):
    settings.ollama_url = OLLAMA
    sources_down(mock_http)
    route = mock_http.post(CHAT_URL)
    if "side_effect" in ollama:
        route.mock(side_effect=ollama["side_effect"])
    else:
        route.respond(**ollama)

    r = client.post("/api/brief/today/intro")

    assert r.status_code == 200
    assert r.json()["intro"] is None
    assert len(r.json()["sections"]) == 6


def test_brief_sans_ia_configuree(client, mock_http):
    sources_down(mock_http)
    route = mock_http.post(CHAT_URL)

    assert client.get("/api/brief/today").json()["aiEnabled"] is False
    assert client.post("/api/brief/today/intro").json()["intro"] is None
    assert not route.called


def test_chat_historique_du_jour(client, settings, mock_http, clock):
    settings.ollama_url = OLLAMA
    sources_down(mock_http)
    route = mock_http.post(CHAT_URL).respond(json=answer("Rien de prevu ce soir."))

    r = client.post("/api/chat", json={"message": " Qu'est-ce qu'on fait ce soir ? "})
    assert r.status_code == 200
    assert r.json()["question"]["content"] == "Qu'est-ce qu'on fait ce soir ?"
    assert r.json()["reply"]["role"] == "assistant"
    assert r.json()["reply"]["content"] == "Rien de prevu ce soir."
    sent = json.loads(route.calls.last.request.content)["messages"]
    assert "Nous sommes le mardi 19 janvier 2027, il est 06:00." in sent[0]["content"]
    assert "Agenda du jour :" in sent[0]["content"]  # brief prepare a la volee s'il n'existait pas
    assert len(sent) == 2

    for i in range(8):
        client.post("/api/chat", json={"message": f"question {i}"})
    sent = json.loads(route.calls.last.request.content)["messages"]
    assert len(sent) == 1 + 12 + 1  # systeme + 12 derniers messages du jour + nouvelle question
    assert [m["role"] for m in client.get("/api/chat").json()][:2] == ["user", "assistant"]
    assert len(client.get("/api/chat").json()) == 18

    # Le lendemain : ecran vide, modele sans l'historique de la veille, mais tout reste en base.
    clock["now"] = NOW + timedelta(days=1)
    assert client.get("/api/chat").json() == []
    client.post("/api/chat", json={"message": "Et aujourd'hui ?"})
    assert len(json.loads(route.calls.last.request.content)["messages"]) == 2
    with new_session() as s:
        assert len(s.scalars(select(ChatMessage)).all()) == 20


def test_chat_ia_indisponible(client, settings, mock_http):
    sources_down(mock_http)
    msg = {"message": "Salut"}
    assert client.post("/api/chat", json=msg).status_code == 503

    settings.ollama_url = OLLAMA
    mock_http.post(CHAT_URL).mock(side_effect=httpx.ConnectError("refuse"))
    r = client.post("/api/chat", json=msg)
    assert r.status_code == 503
    assert r.json()["detail"] == "L'assistant IA ne répond pas pour le moment."
    assert client.get("/api/chat").json() == []  # rien d'enregistre


@pytest.mark.parametrize("body", [{}, {"message": ""}, {"message": "x" * 2001}])
def test_chat_question_invalide(client, body):
    assert client.post("/api/chat", json=body).status_code == 422


def test_brief_as_text_sections_vides():
    text_ = llm.brief_as_text([Section("watch", "A regarder", "📺", empty="Liste vide.")], "lundi 1 mars 2027")
    assert text_ == "Brief du lundi 1 mars 2027\n\nA regarder :\nListe vide."


def test_colonne_intro_ajoutee_a_une_base_existante(tmp_path):
    url = f"sqlite:///{tmp_path / 'old.db'}"
    old = create_engine(url)
    with old.begin() as conn:
        conn.execute(text("CREATE TABLE brief (day DATE PRIMARY KEY, generated_at DATETIME, content TEXT)"))
    old.dispose()

    engine = init_engine(url)

    assert "intro" in {c["name"] for c in inspect(engine).get_columns("brief")}
    init_engine(url)  # deuxieme demarrage : rien a faire, pas d'erreur
    engine.dispose()
