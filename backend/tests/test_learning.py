from datetime import timedelta

import pytest

from app.learning import engine
from app.learning.catalog import CHOICE, TEXT, Question, written
from app.learning.content import SUBJECTS
from tests.conftest import NOW

ME, WIFE = 1, 2


def good_answers(subject: str, lesson: str) -> list[str]:
    return [q.answers[0] for q in SUBJECTS[subject].lesson(lesson)[1].questions]


def submit(client, subject, lesson, answers, person=ME):
    r = client.post(
        f"/api/learning/subjects/{subject}/lessons/{lesson}/answers", json={"person": person, "answers": answers}
    )
    assert r.status_code == 200, r.text
    return r.json()


def pass_level(client, subject, level_index, person=ME):
    for lesson in SUBJECTS[subject].levels[level_index].lessons:
        assert submit(client, subject, lesson.key, good_answers(subject, lesson.key), person)["passed"]


# ----- Contenu -----


def all_lessons():
    return [(s, lv, ls) for s in SUBJECTS.values() for lv in s.levels for ls in lv.lessons]


def test_contenu_coherent():
    keys = [ls.key for _, _, ls in all_lessons()]
    assert len(keys) == len(set(keys)), "cles de lecon en double"
    for subject, level, lesson in all_lessons():
        where = f"{subject.key}/{level.key}/{lesson.key}"
        assert lesson.questions, where
        for q in lesson.questions:
            assert q.answers and all(a.strip() for a in q.answers), (where, q.prompt)
            if q.kind == CHOICE:
                assert len(q.choices) >= 2, (where, q.prompt)
                assert len(set(q.choices)) == len(q.choices), (where, q.prompt, "propositions en double")
                assert q.answers[0] in q.choices, (where, q.prompt)
            else:
                assert q.kind == TEXT and not q.choices


def test_niveaux_attendus():
    for key in ("anglais", "espagnol", "fon"):
        assert [lv.label for lv in SUBJECTS[key].levels] == ["Débutant", "Intermédiaire", "Avancé"]
    for key in ("word", "excel", "powerpoint"):
        subject = SUBJECTS[key]
        assert [lv.label for lv in subject.levels] == ["Débutant", "Intermédiaire", "Avancé", "Expert"]
        # Bureautique : quiz uniquement (pas de contenu de lecon, que des choix multiples).
        assert all(not ls.items for lv in subject.levels for ls in lv.lessons)
        assert all(q.kind == CHOICE for lv in subject.levels for ls in lv.lessons for q in ls.questions)
    for key in ("anglais", "espagnol"):
        assert all(lv.lessons for lv in SUBJECTS[key].levels)


def test_fon_contenu_fourni_a_verifier():
    fon = SUBJECTS["fon"]
    assert "à vérifier" in fon.to_verify
    lesson = fon.levels[0].lessons[0]
    assert [(i.fr, i.variants) for i in lesson.items] == [
        ("Bonjour / Bonsoir", ["A dji gangdji ?"]),
        ("Réponse : oui, j'ai bien dormi", ["Eee, n dji gangdji"]),
        ("Comment vas-tu ?", ["Nyon a ?", "A do gangdji ?"]),
        ("Je vais bien", ["Un do gangdji"]),
        ("Bienvenue", ["Kabo"]),
        ("Au revoir", ["Odabo", "Ayi dji gangdji"]),
        ("Merci", ["Awadjidji", "Koutou"]),
        ("Merci beaucoup", ["Tanti koutou"]),
        ("S'il te plaît", ["Kènklèn"]),
        ("Combien ça coûte ?", ["Nabi wè ?"]),
    ]
    assert lesson.items[0].note == "Littéralement : « As-tu bien dormi ? »."
    # Orthographe pas sure : jamais de reponse a ecrire.
    assert all(q.kind == CHOICE for q in lesson.questions)
    assert not fon.levels[1].lessons and not fon.levels[2].lessons


def test_exercice_stable_d_une_fois_sur_l_autre():
    from app.learning.content import english

    first = english.SUBJECT.levels[0].lessons[0].questions
    again = engine.subject_of("anglais").levels[0].lessons[0].questions
    assert first == again


# ----- Correction -----


@pytest.mark.parametrize(
    ("given", "ok", "note"),
    [
        ("¿Cómo estás?", True, None),
        ("como estas", True, None),
        ("COMO ESTAS !", True, None),
        ("como esta", True, "Petite faute : on écrit « ¿Cómo estás? »."),
        ("como", False, None),
        ("", False, None),
    ],
)
def test_correction_texte(given, ok, note):
    question = Question(TEXT, "Traduis", ("¿Cómo estás?",))
    assert engine.check(question, given) == (ok, note)


def test_correction_variantes_et_mots_courts():
    question = written("Traduis : « Je suis »", "I am / I'm")
    assert engine.check(question, "I'm")[0]
    assert engine.check(question, "Im")[0]
    assert engine.check(question, "i am")[0]
    assert not engine.check(question, "I an")[0]  # 4 lettres : pas de faute toleree
    choice = Question(CHOICE, "?", ("Ctrl+Z",), ("Ctrl+Z", "Ctrl+Y"))
    assert engine.check(choice, "Ctrl+Z") == (True, None)
    assert engine.check(choice, "ctrl+z") == (False, None)  # choix : la proposition exacte


# ----- API -----


def test_liste_des_matieres(client):
    groups = client.get("/api/learning/subjects", params={"person": ME}).json()
    assert [g["label"] for g in groups] == ["Langues", "Bureautique"]
    langues = {s["key"]: s for s in groups[0]["subjects"]}
    assert list(langues) == ["anglais", "espagnol", "fon"]
    assert [s["key"] for s in groups[1]["subjects"]] == ["word", "excel", "powerpoint"]
    assert langues["fon"]["toVerify"].startswith("Contenu issu d'une recherche web")
    assert langues["anglais"]["toVerify"] is None
    assert langues["anglais"]["speech"] == "en-GB"
    assert (langues["anglais"]["passed"], langues["anglais"]["percent"]) == (0, 0)
    assert langues["anglais"]["currentLevel"] == "Débutant"


def test_lecon_sans_les_reponses(client):
    lesson = client.get("/api/learning/subjects/anglais/lessons/en-salutations", params={"person": ME}).json()
    assert lesson["title"] == "Salutations"
    assert lesson["level"] == {"key": "debutant", "label": "Débutant"}
    assert lesson["items"][0] == {
        "key": "en-salutations:bonjour",
        "fr": "Bonjour",
        "target": ["Hello", "Hi"],
        "note": None,
        "corrected": False,
        "correctedAt": None,
        "hasAudio": False,
    }
    assert lesson["questions"][0] == {
        "index": 0,
        "kind": "text",
        "prompt": "Traduis en anglais : « Bonjour »",
        "choices": [],
    }
    assert "answers" not in str(lesson["questions"])
    assert lesson["bestScore"] is None
    assert lesson["passPercent"] == 70


def test_exercice_corrige_et_progression(client, clock):
    answers = good_answers("anglais", "en-salutations")
    total = len(answers)
    wrong = ["?"] * total

    result = submit(client, "anglais", "en-salutations", wrong)
    assert (result["score"], result["correct"], result["passed"]) == (0, 0, False)
    first = result["results"][0]
    assert first["correct"] is False
    assert first["expected"] == ["Hello", "Hi"]
    assert first["explanation"] == "« Bonjour » se dit « Hello » ou « Hi »."

    clock["now"] = NOW + timedelta(minutes=5)
    result = submit(client, "anglais", "en-salutations", answers[:-1])  # derniere question sans reponse
    assert result["correct"] == total - 1
    assert result["passed"] and result["bestScore"] == result["score"]
    assert result["newLevel"] is None  # il reste des lecons du niveau Debutant

    # Un moins bon essai ne fait pas baisser le meilleur score ni perdre la reussite.
    result = submit(client, "anglais", "en-salutations", wrong)
    assert result["bestScore"] > 70
    detail = client.get("/api/learning/subjects/anglais", params={"person": ME}).json()
    lesson = detail["levels"][0]["lessons"][0]
    assert (lesson["passed"], lesson["attempts"]) == (True, 3)
    assert detail["passed"] == 1


def test_niveaux_ouverts_un_par_un_et_par_personne(client):
    detail = client.get("/api/learning/subjects/excel", params={"person": ME}).json()
    assert [lv["unlocked"] for lv in detail["levels"]] == [True, False, False, False]

    locked = SUBJECTS["excel"].levels[1].lessons[0].key
    r = client.get(f"/api/learning/subjects/excel/lessons/{locked}", params={"person": ME})
    assert r.status_code == 409
    assert r.json()["detail"] == "Niveau Intermédiaire pas encore ouvert : termine d'abord le niveau Débutant."
    r = client.post(f"/api/learning/subjects/excel/lessons/{locked}/answers", json={"person": ME, "answers": []})
    assert r.status_code == 409

    first, second = SUBJECTS["excel"].levels[0].lessons
    assert submit(client, "excel", first.key, good_answers("excel", first.key))["newLevel"] is None
    result = submit(client, "excel", second.key, good_answers("excel", second.key))
    assert result["newLevel"] == "Intermédiaire"
    assert [lv["unlocked"] for lv in result["subject"]["levels"]] == [True, True, False, False]
    assert result["subject"]["levels"][0]["done"] is True
    assert client.get(f"/api/learning/subjects/excel/lessons/{locked}", params={"person": ME}).status_code == 200

    # Chacun sa progression.
    wife = client.get("/api/learning/subjects/excel", params={"person": WIFE}).json()
    assert [lv["unlocked"] for lv in wife["levels"]] == [True, False, False, False]
    groups = client.get("/api/learning/subjects", params={"person": ME}).json()
    excel = next(s for s in groups[1]["subjects"] if s["key"] == "excel")
    assert (excel["passed"], excel["total"], excel["percent"]) == (2, 8, 25)
    assert excel["currentLevel"] == "Intermédiaire"


def test_fon_niveaux_a_venir(client):
    pass_level(client, "fon", 0)
    detail = client.get("/api/learning/subjects/fon", params={"person": ME}).json()
    assert [lv["comingSoon"] for lv in detail["levels"]] == [False, True, True]
    assert detail["levels"][0]["done"] is True
    groups = client.get("/api/learning/subjects", params={"person": ME}).json()
    fon = next(s for s in groups[0]["subjects"] if s["key"] == "fon")
    assert (fon["percent"], fon["currentLevel"]) == (100, None)


def test_matiere_ou_lecon_inconnue(client):
    assert client.get("/api/learning/subjects/latin", params={"person": ME}).status_code == 404
    r = client.get("/api/learning/subjects/anglais/lessons/inconnue", params={"person": ME})
    assert r.status_code == 404
    assert client.get("/api/learning/subjects", params={}).status_code == 422  # personne obligatoire


def test_migration_table_creee(tmp_path, settings):
    from sqlalchemy import inspect

    from app.db import init_engine

    engine_ = init_engine(f"sqlite:///{tmp_path / 'a.db'}")
    assert "learning_progress" in inspect(engine_).get_table_names()


# ----- Corrections du fon par une locutrice native -----

FON_LESSON = "/api/learning/subjects/fon/lessons/fon-salutations"
MERCI = "fon-salutations:merci"


def fon_lesson(client):
    r = client.get(FON_LESSON, params={"person": ME})
    assert r.status_code == 200, r.text
    return r.json()


def correct(client, phrase, audio=b"", content_type="audio/webm;codecs=opus", **texts):
    return client.post(
        f"{FON_LESSON}/phrases/{phrase}/correction",
        params={"person": ME, **texts},
        content=audio,
        headers={"Content-Type": content_type},
    )


def test_correction_d_une_phrase_de_fon(client, settings, tmp_path):
    settings.fon_audio_dir = str(tmp_path)
    lesson = fon_lesson(client)
    assert lesson["subject"]["correctable"] is True
    merci = next(i for i in lesson["items"] if i["fr"] == "Merci")
    assert (merci["key"], merci["corrected"], merci["hasAudio"]) == (MERCI, False, False)
    assert client.get(f"/api/learning/phrases/{MERCI}/audio").status_code == 404

    # La premiere fois, l'enregistrement est obligatoire.
    assert correct(client, MERCI, target="Awa dio").status_code == 422
    assert correct(client, MERCI, b"son", content_type="text/plain").status_code == 422
    assert correct(client, "fon-salutations:inconnue", b"son").status_code == 404
    r = client.post(
        "/api/learning/subjects/anglais/lessons/en-salutations/phrases/en-salutations:bonjour/correction",
        params={"person": ME},
        content=b"son",
        headers={"Content-Type": "audio/webm"},
    )
    assert r.status_code == 422  # l'anglais ne se corrige pas

    r = correct(client, MERCI, b"voix-1", target="Awa dio")
    assert r.status_code == 201, r.text
    merci = next(i for i in r.json()["items"] if i["key"] == MERCI)
    assert (merci["fr"], merci["target"], merci["corrected"], merci["hasAudio"]) == ("Merci", ["Awa dio"], True, True)
    assert merci["correctedAt"] == "2027-01-19T06:00"
    audio = client.get(f"/api/learning/phrases/{MERCI}/audio")
    assert (audio.status_code, audio.content, audio.headers["content-type"]) == (200, b"voix-1", "audio/webm")
    first_file = next((tmp_path / "fon-audio").iterdir())
    assert first_file.suffix == ".webm"

    # Les autres phrases restent "a verifier".
    others = [i for i in r.json()["items"] if i["key"] != MERCI]
    assert not any(i["corrected"] for i in others)

    # Texte corrige sans reenregistrer : l'audio est garde ; un nouvel audio remplace l'ancien fichier.
    r = correct(client, MERCI, fr="Merci (à quelqu'un)")
    merci = next(i for i in r.json()["items"] if i["key"] == MERCI)
    assert (merci["fr"], merci["target"], merci["hasAudio"]) == ("Merci (à quelqu'un)", ["Awa dio"], True)
    correct(client, MERCI, b"voix-2", content_type="audio/mp4")
    files = list((tmp_path / "fon-audio").iterdir())
    assert len(files) == 1 and files[0].suffix == ".m4a" and files[0] != first_file
    assert client.get(f"/api/learning/phrases/{MERCI}/audio").content == b"voix-2"


def test_exercice_de_fon_avec_le_texte_corrige(client, settings, tmp_path):
    settings.fon_audio_dir = str(tmp_path)
    before = fon_lesson(client)["questions"]
    correct(client, MERCI, b"voix", target="Awa dio", fr="Merci bien")
    after = fon_lesson(client)["questions"]
    texts = [" ".join([q["prompt"], *q["choices"]]) for q in after]
    # Plus aucune trace de l'ancien texte (ni en question, ni en proposition) : le texte corrige le remplace.
    assert not any("Awadjidji" in t for t in texts)
    assert any("Awa dio" in t for t in texts)
    assert any("Merci bien" in t for t in texts)
    assert sum("Awadjidji" in " ".join([q["prompt"], *q["choices"]]) for q in before) > 0
    # Meme tirage : seuls les textes changent.
    assert [q["kind"] for q in after] == [q["kind"] for q in before]
    assert len(after) == len(before)

    # La correction attend les textes corriges : toutes les bonnes reponses donnent 100 %.
    from app.db import new_session
    from app.learning import corrections

    with new_session() as s:
        lesson = corrections.corrected_lesson(s, SUBJECTS["fon"].lesson("fon-salutations")[1])
    answers = [q.answers[0] for q in lesson.questions]
    assert any(a in ("Awa dio", "Merci bien") for a in answers)
    result = submit(client, "fon", "fon-salutations", answers)
    assert (result["score"], result["passed"]) == (100, True)
    # L'ancienne reponse n'est plus la bonne.
    explanations = " ".join(r["explanation"] or "" for r in result["results"])
    assert "« Merci bien » se dit « Awa dio » »" not in explanations
    assert "« Merci bien » se dit « Awa dio »." in explanations
