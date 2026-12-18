"""Seance du jour de l'enfant : blocs dans l'ordre, reprise, temps de reponse."""

import random
import re
from collections import Counter
from datetime import timedelta

import pytest
from sqlalchemy import create_engine, inspect, text

from app.db import init_engine
from app.learning import child, child_session
from app.models import ChildAttempt

BASE = "/api/learning/child"


def get(client):
    return client.get(f"{BASE}/session").json()


def send(client, seance, position, **extra):
    e = seance["exercises"][position]
    body = {
        "subject": e["subject"],
        "kind": e["kind"],
        "data": e["data"],
        "known": True,
        "sessionId": seance["id"],
        "position": position,
        **extra,
    }
    return client.post(f"{BASE}/answers", json=body)


def test_blocs_et_etapes_dans_l_ordre(client):
    seance = get(client)
    blocks = [e["block"] for e in seance["exercises"]]
    assert list(dict.fromkeys(blocks)) == ["lecture", "ecriture", "problemes", "nombres"]
    assert blocks == sorted(blocks, key=["lecture", "ecriture", "problemes", "nombres"].index)
    assert [b["count"] for b in seance["blocks"]] == [29, 10, 6, 12]
    assert seance["minutes"] == 30
    steps = [e["kind"] for e in seance["exercises"] if e["block"] == "lecture"]
    assert Counter(steps) == {"lettre": 8, "syllabe": 8, "mot": 8, "phrase": 5}
    assert steps == sorted(steps, key=["lettre", "syllabe", "mot", "phrase"].index)
    # Tout ce qui est lu a deja ete vu.
    sounds = client.get(BASE).json()["sounds"]
    known = {v for s in sounds for v in [s["grapheme"], *s["syllables"], *s["words"], *s["sentences"]]}
    read = [e["show"] for e in seance["exercises"] if e["block"] == "lecture"]
    assert set(read) <= known | set(child_session.VOWELS)


def test_trouver_la_lettre(client, session, clock):
    child.ensure_seed(session, clock["now"])
    child.save_sound(session, {"grapheme": "c", "syllables": "ca co"}, clock["now"])
    child.save_sound(session, {"grapheme": "ch", "syllables": "cha cho"}, clock["now"])
    sounds = child.sounds(session)
    for seed in range(30):
        one = child_session._find_letter("ch", sounds, random.Random(seed))
        assert one["say"] in ("cha", "cho") and "ch" in one["choices"]
        assert "c" not in one["choices"]  # serait juste aussi
        assert child_session._find_letter("eu", sounds, random.Random(seed))["say"] == "eu"


def test_choix_compare_tel_quel(client):
    body = {"subject": "francais", "kind": "son", "data": {"text": "é"}, "answer": "e"}
    assert client.post(f"{BASE}/answers", json=body).json()["correct"] is False
    assert client.post(f"{BASE}/answers", json={**body, "answer": "é"}).json()["correct"] is True


def test_operations_posees_sans_retenue():
    rng = random.Random(1)
    for _ in range(500):
        a, b, op = child_session._operation(rng)
        assert b >= 1
        if op == "+":
            assert a % 10 + b % 10 < 10 and a + b < 100
        else:
            assert a % 10 >= b % 10 and a >= b and a < 100
    block = child_session.problems({"34 + 25", "71", "58 − 23"}, rng)
    asked = {(e["data"]["a"], e["data"]["op"], e["data"]["b"]) for e in block}
    assert {(34, "+", 25), (58, "−", 23)} <= asked and len(asked) == 6  # les ratees reviennent


def test_nombres_jusqu_a_999_surtout_70_99():
    drawn = [e for seed in range(100) for e in child_session.numbers(set(), random.Random(seed))]
    values = [e["data"]["n"] for e in drawn]
    assert max(values) > 900 and min(values) >= 10
    assert 0.42 < sum(70 <= n <= 99 for n in values) / len(values) < 0.58
    assert sum(n % 100 >= 70 for n in values) / len(values) > 0.6
    for e in drawn:
        if e["kind"] == "nombre_ecoute":
            assert str(e["data"]["n"]) in e["choices"] and len(set(e["choices"])) == 4 and "show" not in e
    # Un nombre rate revient nettement plus souvent, meme parmi les centaines.
    again = [e["data"]["n"] for seed in range(100) for e in child_session.numbers({"431"}, random.Random(seed))]
    assert again.count(431) > 30 > values.count(431)


def test_reprendre_puis_finir_la_seance(client, session, clock):
    seance = get(client)
    total = len(seance["exercises"])
    assert send(client, seance, 1).status_code == 422  # pas encore la
    assert send(client, seance, 0, durationMs=1500).json()["correct"] is True
    assert send(client, seance, 0).status_code == 200  # renvoyee : pas comptee deux fois
    assert session.query(ChildAttempt).count() == 1
    again = get(client)
    assert (again["id"], again["position"], again["finished"]) == (seance["id"], 1, False)
    assert again["exercises"] == seance["exercises"]
    assert client.post(f"{BASE}/session").json()["id"] == seance["id"]  # pas finie : la meme

    for position in range(1, total):
        assert send(client, seance, position).status_code == 200
    assert get(client)["finished"] is True
    other = client.post(f"{BASE}/session").json()
    assert other["id"] != seance["id"] and other["position"] == 0

    clock["now"] += timedelta(days=1)
    assert get(client)["id"] not in (seance["id"], other["id"])  # une seance par jour
    assert send(client, {**seance, "id": 999}, 0).status_code == 404


@pytest.mark.parametrize(("sent", "kept"), [(1500, 1500), (50, None), (500_000, None), (None, None)])
def test_temps_de_reponse(client, session, sent, kept):
    assert send(client, get(client), 0, durationMs=sent).status_code == 200
    assert session.query(ChildAttempt).one().duration_ms == kept


def test_types_de_la_seance_dans_les_progres(client, session, clock):
    from app.progress import Week, child_learning

    seance = get(client)
    for position in range(len(seance["exercises"])):
        send(client, seance, position)
    today = clock["now"].date()
    lines = child_learning(session, 1, Week.of(today), today)["lines"]
    assert re.search(r"mots lus 8/8", lines[0]) and "opérations posées 0/6" in lines[1]


def test_ancienne_base_completee(tmp_path):
    url = f"sqlite:///{tmp_path / 'ancienne.db'}"
    old = create_engine(url)
    with old.begin() as conn:
        conn.execute(
            text(
                "CREATE TABLE child_attempt (id INTEGER PRIMARY KEY, subject VARCHAR(20), kind VARCHAR(30), "
                "item VARCHAR(300), given VARCHAR(300), correct BOOLEAN, created_at DATETIME)"
            )
        )
        conn.execute(text("INSERT INTO child_attempt VALUES (1, 'francais', 'lecture', 'fa', '', 1, '2026-12-01')"))
    old.dispose()
    engine = init_engine(url)
    assert {"session_id", "duration_ms"} <= {c["name"] for c in inspect(engine).get_columns("child_attempt")}
    with engine.connect() as conn:
        assert conn.execute(text("SELECT item, duration_ms FROM child_attempt")).all() == [("fa", None)]
    engine.dispose()
