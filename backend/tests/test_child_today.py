"""Alexa : "Qu'est-ce que je peux faire ?", pour l'enfant du foyer."""

from datetime import timedelta

import pytest

from app import child_today
from app.learning import adventure
from app.models import ChildSession, Homework, LearningProgress
from tests.conftest import CAL, NOW
from tests.test_alexa import amazon, ask, signed, speech  # noqa: F401  (fixtures)
from tests.test_pokemon import mon

LEA = 2
STAMP = NOW.replace(tzinfo=None)


@pytest.fixture(autouse=True)
def stories(monkeypatch):
    found = [{"title": "La forêt", "chapter": None, "finished": False}]
    monkeypatch.setattr(adventure, "overview", lambda *_: {"stories": found})
    return found


def add_homework(session, *rows):
    for days, subject, text, done in rows:
        due = NOW.date() + timedelta(days=days)
        session.add(Homework(subject=subject, description=text, due_date=due, done=done, created_at=STAMP))
    session.commit()


def add_session(session, position=0, finished=False):
    row = ChildSession(day=NOW.date(), content="[]", position=position, created_at=STAMP)
    row.finished_at = STAMP if finished else None
    session.add(row)
    session.commit()


def test_devoirs_puis_seance_puis_idees(session, settings):
    add_homework(
        session,
        (1, "Maths", "table de 3", False),
        (0, "Français", "lire la page 12.", False),
        (-1, "Anglais", "les couleurs", False),
        (0, "Sport", "sac", True),  # deja fait
        (3, "Histoire", "frise", False),  # pas avant demain
    )
    assert child_today.summary(session, settings, LEA, NOW) == (
        "Coucou Lea ! Tu as 3 devoirs à faire. À rattraper, Anglais : les couleurs. "
        "Pour aujourd'hui, Français : lire la page 12. Pour demain, Maths : table de 3. "
        "Ensuite, ta séance de lecture et de calcul t'attend sur la page Apprendre. "
        "Et pour t'amuser, tu peux commencer l'histoire La forêt ou apprendre des mots en fon. "
        "Bon courage, tu vas y arriver !"
    )


def test_beaucoup_de_devoirs(session, settings):
    add_homework(session, *[(0, f"M{i}", "x", False) for i in range(7)])
    text = child_today.summary(session, settings, None, NOW)
    assert "7 devoirs" in text and "M4 :" in text and "M5 :" not in text
    assert "La suite est sur la page Devoirs." in text


@pytest.mark.parametrize(("position", "said"), [(0, "t'attend sur la page"), (4, "déjà commencée")])
def test_seance_du_jour(session, settings, position, said):
    add_session(session, position)
    text = child_today.summary(session, settings, None, NOW)
    assert text.startswith("Coucou Lea ! Aujourd'hui, ") and said in text


def test_rien_de_prevu(session, settings, stories):
    add_session(session, 40, finished=True)
    stories[0]["chapter"] = "Chapitre 1"
    session.add(mon(25, "Pikachu", "Pikachu", 1, "electric"))
    session.commit()
    assert child_today.summary(session, settings, None, NOW) == (
        "Coucou Lea ! Tu n'as rien de prévu aujourd'hui, profites-en ! "
        "Pour t'amuser, tu peux continuer l'histoire La forêt ou jouer au quiz Pokémon."
    )
    stories[0]["finished"] = True
    session.query(type(mon(1, "A", "A", 1, "fire"))).delete()
    settings.child_name = ""
    text = child_today.summary(session, settings, None, NOW)
    assert text == "Coucou ! Tu n'as rien de prévu aujourd'hui, profites-en !"


def test_lecon_de_fon_reussie_plus_proposee(session, settings):
    done = {"subject": "fon", "lesson": "fon-salutations", "best_score": 100, "passed_at": STAMP, "updated_at": STAMP}
    session.add(LearningProgress(person_id=LEA, **done))
    session.commit()
    assert "fon" not in child_today.summary(session, settings, LEA, NOW)


def test_intent(ask, mock_http):  # noqa: F811
    persons = mock_http.get(f"{CAL}/api/persons").respond(json=[{"id": LEA, "firstName": "Léa"}])
    text = speech(ask("QueFaireIntent"))
    assert "Coucou Lea !" in text and "en fon" in text
    persons.respond(503)  # calendrier en panne : pas de lecon, mais une reponse quand meme
    text = speech(ask("QueFaireIntent"))
    assert "Coucou Lea !" in text and "en fon" not in text
