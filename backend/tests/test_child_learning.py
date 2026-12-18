from datetime import timedelta

import pytest

from app.learning import child
from app.learning.numbers import in_words, spellings

BASE = "/api/learning/child"


@pytest.mark.parametrize(
    ("n", "words"),
    [
        (0, "zéro"),
        (16, "seize"),
        (17, "dix-sept"),
        (21, "vingt et un"),
        (45, "quarante-cinq"),
        (60, "soixante"),
        (70, "soixante-dix"),
        (71, "soixante et onze"),
        (77, "soixante-dix-sept"),
        (80, "quatre-vingts"),
        (81, "quatre-vingt-un"),
        (91, "quatre-vingt-onze"),
        (99, "quatre-vingt-dix-neuf"),
        (100, "cent"),
        (101, "cent un"),
        (180, "cent quatre-vingts"),
        (200, "deux cents"),
        (274, "deux cent soixante-quatorze"),
        (999, "neuf cent quatre-vingt-dix-neuf"),
    ],
)
def test_nombres_en_lettres(n, words):
    assert in_words(n) == words


def test_orthographe_rectifiee_acceptee():
    assert spellings(71) == ["soixante et onze", "soixante-et-onze"]
    assert spellings(80) == ["quatre-vingts"]
    with pytest.raises(ValueError):
        in_words(1000)


def test_sons_precharges_et_administration(client):
    data = client.get(BASE).json()
    assert data["name"] == "Lea"
    assert [s["grapheme"] for s in data["sounds"]] == ["f", "j", "r", "l", "ou", "eu"]
    eu = data["sounds"][-1]
    assert "fleur" in eu["words"] and "La fleur est jolie." in eu["sentences"]
    assert data["week"]["done"] == 0

    r = client.post(
        f"{BASE}/sounds",
        json={
            "grapheme": " CH ",
            "syllables": "cha, che chi\ncho",
            "words": "chat\nchou, chouette",
            "sentences": "Le chat joue.\n",
        },
    )
    assert r.status_code == 201
    ch = r.json()
    assert ch == {
        "id": ch["id"],
        "grapheme": "ch",
        "syllables": ["cha", "che", "chi", "cho"],
        "words": ["chat", "chou", "chouette"],
        "sentences": ["Le chat joue."],
    }
    assert client.post(f"{BASE}/sounds", json={"grapheme": "ch", "words": "x"}).status_code == 422
    assert client.post(f"{BASE}/sounds", json={"grapheme": "", "words": "x"}).status_code == 422
    assert client.post(f"{BASE}/sounds", json={"grapheme": "m"}).status_code == 422

    r = client.put(f"{BASE}/sounds/{ch['id']}", json={"grapheme": "ch", "syllables": "cha", "words": "chat"})
    assert r.json()["words"] == ["chat"]
    assert client.put(f"{BASE}/sounds/999", json={"grapheme": "zz", "words": "x"}).status_code == 404
    assert client.get(BASE).json()["sounds"][-1]["grapheme"] == "ch"  # ordre d'apprentissage garde

    assert client.delete(f"{BASE}/sounds/{ch['id']}").status_code == 204
    assert client.delete(f"{BASE}/sounds/{ch['id']}").status_code == 404
    assert len(client.get(BASE).json()["sounds"]) == 6


def test_serie_de_francais(client):
    series = client.get(f"{BASE}/exercises", params={"subject": "francais", "seed": 1}).json()
    assert len(series) == 10
    kinds = [e["kind"] for e in series]
    assert sorted(set(kinds)) == ["dictee", "ecoute", "ecriture", "lecture"]
    known = {v for s in client.get(BASE).json()["sounds"] for v in s["syllables"] + s["words"] + s["sentences"]}
    for e in series:
        assert e["data"]["text"] in known
        if e["kind"] == "ecoute":
            assert e["data"]["text"] in e["choices"] and len(e["choices"]) == 4
        if e["kind"] in ("dictee", "ecoute"):
            assert "show" not in e and e["say"] == e["data"]["text"]
    texts = [e["data"]["text"] for e in series]
    assert len(set(texts)) == len(texts)  # pas deux fois le meme element dans une serie


def test_correction_francais(client):
    def send(kind, text, answer="", **extra):
        body = {"subject": "francais", "kind": kind, "data": {"text": text}, "answer": answer, **extra}
        return client.post(f"{BASE}/answers", json=body).json()

    assert send("dictee", "fleur", "fleur") == {"correct": True, "expected": ["fleur"], "note": None}
    assert send("dictee", "fée", "Fee")["note"] == "Attention à l'écriture : « fée »."  # accent oublie
    assert send("ecriture", "Lili joue dans la rue.", "lili joue dans la rue")["note"] is None
    r = send("ecriture", "Lili joue dans la rue.", "Lili jou dans la rue.")
    assert r["correct"] and r["note"].startswith("Petite faute")
    assert send("dictee", "rue", "ru")["correct"] is False
    assert send("ecoute", "fa", "fo")["correct"] is False
    assert send("lecture", "joli", known=True)["correct"] is True
    assert send("lecture", "fleur", known=False)["correct"] is False

    bad = {"subject": "francais", "kind": "calcul", "data": {"text": "x"}}
    assert client.post(f"{BASE}/answers", json=bad).status_code == 422
    bad = {"subject": "francais", "kind": "dictee", "data": {}}
    assert client.post(f"{BASE}/answers", json=bad).status_code == 422


def test_serie_de_maths_centree_sur_les_nombres(client):
    counts = {"irregular": 0, "numbers": 0}
    for seed in range(20):
        series = client.get(f"{BASE}/exercises", params={"subject": "maths", "seed": seed}).json()
        assert len(series) == 10
        assert sum(e["kind"] == "calcul" for e in series) == 1  # le calcul en petite part
        for e in series:
            if e["kind"] == "calcul":
                a, b, op = e["data"]["a"], e["data"]["b"], e["data"]["op"]
                if op == "+":  # sans retenue
                    assert a % 10 + b % 10 < 10 and a + b < 100
                else:
                    assert a % 10 >= b % 10 and a >= b
                continue
            counts["numbers"] += 1
            counts["irregular"] += 70 <= e["data"]["n"] <= 99
            if e["kind"] == "lettres":
                assert e["show"] == str(e["data"]["n"])
            if e["kind"] == "dictee":
                assert e["say"] == in_words(e["data"]["n"]) and "show" not in e
    assert counts["irregular"] / counts["numbers"] > 0.45  # 70-99 tres represente


def test_correction_maths_et_suivi(client, clock):
    def send(kind, data, answer):
        body = {"subject": "maths", "kind": kind, "data": data, "answer": answer}
        return client.post(f"{BASE}/answers", json=body).json()

    assert send("lettres", {"n": 71}, "soixante-et-onze")["correct"] is True
    assert send("lettres", {"n": 71}, "soixante onze")["correct"] is False
    r = send("lettres", {"n": 80}, "quatre-vingt")  # le s oublie : tolere, signale
    assert r["correct"] and "quatre-vingts" in r["note"]
    assert send("lettres", {"n": 74}, "soixante quatorze")["note"] == "Attention à l'écriture : « soixante-quatorze »."
    assert send("chiffres", {"n": 92}, "92")["correct"] is True
    assert send("dictee", {"n": 76}, "66")["correct"] is False
    assert send("dizaines", {"n": 74, "ask": "dizaines"}, "7")["correct"] is True
    assert send("dizaines", {"n": 74, "ask": "unites"}, "4")["correct"] is True
    assert send("dizaines", {"n": 74, "ask": "nombre"}, "74")["correct"] is True
    assert send("calcul", {"a": 34, "b": 25, "op": "+"}, "59")["correct"] is True
    assert send("calcul", {"a": 58, "b": 23, "op": "−"}, "35")["correct"] is True
    for bad in ({"n": 101}, {"n": "7"}, {"n": True}):
        body = {"subject": "maths", "kind": "chiffres", "data": bad, "answer": "1"}
        assert client.post(f"{BASE}/answers", json=body).status_code == 422
    body = {"subject": "maths", "kind": "dizaines", "data": {"n": 7, "ask": "x"}}
    assert client.post(f"{BASE}/answers", json=body).status_code == 422
    body = {"subject": "maths", "kind": "calcul", "data": {"a": 1, "b": 2, "op": "*"}}
    assert client.post(f"{BASE}/answers", json=body).status_code == 422

    week = client.get(BASE).json()["week"]
    assert (week["done"], week["correct"]) == (11, 9)
    assert week["subjects"]["maths"] == {"done": 11, "correct": 9}
    assert week["toReview"] == ["71", "76"]  # 71 reussi puis rate : a revoir (80 et 74 justes, signales)

    # Le 76 rate revient plus souvent dans les series suivantes.
    clock["now"] += timedelta(hours=1)
    seen = [
        e["data"].get("n")
        for seed in range(15)
        for e in client.get(f"{BASE}/exercises", params={"subject": "maths", "seed": seed}).json()
    ]
    assert seen.count(76) >= 4 and seen.count(71) >= 4


def test_resume_hebdomadaire(client, session, clock):
    from app.progress import Week, child_learning

    for text, ok in (("fleur", "fleur"), ("joue", "jou"), ("fée", "fée")):
        body = {"subject": "francais", "kind": "dictee", "data": {"text": text}, "answer": ok}
        client.post(f"{BASE}/answers", json=body)
    client.post(f"{BASE}/answers", json={"subject": "maths", "kind": "lettres", "data": {"n": 90}, "answer": "x"})
    section = child_learning(session, 1, Week.of(clock["now"].date()), clock["now"].date())
    assert section["summary"] == "4 exercices, 50 % de réussite"
    assert section["lines"] == [
        "Français : 2 justes sur 3 (dictée 2/3)",
        "Maths : 0 juste sur 1 (nombres en lettres 0/1)",
        "À revoir : « joue », « 90 »",
    ]
    empty = child_learning(session, 1, Week.of(clock["now"].date() - timedelta(days=7)), clock["now"].date())
    assert (empty["summary"], empty["lines"]) == ("Pas d'exercice de lecture ou de nombres cette semaine.", [])


def test_ecoute_remplacee_si_trop_peu_de_syllabes(session, clock):
    child.ensure_seed(session, clock["now"])
    for s in child.sounds(session):
        session.delete(s)
    session.commit()
    assert child.series(session, "francais", clock["now"], 1) == []
    child.save_sound(session, {"grapheme": "f", "syllables": "fa", "words": "fil"}, clock["now"])
    kinds = {e["kind"] for e in child.series(session, "francais", clock["now"], 3)}
    assert "ecoute" not in kinds and "dictee" in kinds
    with pytest.raises(child.ChildError):
        child.series(session, "histoire", clock["now"])
