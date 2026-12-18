"""Vitesse de lecture : seuls les progres se voient."""

from datetime import datetime, timedelta

from app.learning import child_speed
from app.models import ChildAttempt

MONDAY = datetime(2027, 1, 18)


def read(session, kind, item, ms, weeks_ago=0, times=5, correct=True):
    for n in range(times):
        session.add(
            ChildAttempt(
                subject="francais",
                kind=kind,
                item=item,
                given="",
                correct=correct,
                duration_ms=ms,
                created_at=MONDAY - timedelta(weeks=weeks_ago) + timedelta(hours=n),
            )
        )
    session.commit()


def test_progres_de_vitesse(session):
    read(session, "mot", "fleur", 4000, weeks_ago=2)
    read(session, "mot", "joue", 4000, weeks_ago=1)
    read(session, "mot", "rue", 3000)
    read(session, "mot", "rue", 60_000, correct=False)  # pas su lire : ne compte pas
    result = child_speed.progress(session, MONDAY)
    assert result["faster"] == [{"step": "mot", "label": "les mots", "percent": 25, "before": 4.0, "now": 3.0}]
    assert result["words"] == 5


def test_une_baisse_n_est_jamais_montree(client, session):
    from app.progress import Week, child_learning

    read(session, "mot", "fleur", 2000, weeks_ago=1)
    read(session, "mot", "rue", 5000)
    read(session, "syllabe", "fa", 2000, weeks_ago=1)
    read(session, "syllabe", "fa", 1950)  # trop peu pour etre annonce
    assert client.get("/api/learning/child").json()["reading"] == {"words": 5, "faster": []}
    lines = child_learning(session, 1, Week.of(MONDAY.date()), MONDAY.date())["lines"]
    assert "Lecture : 5 mots lus pendant les séances" in lines
    assert not any("vite" in line or "lent" in line for line in lines)


def test_pas_assez_de_mesures_ou_trop_anciennes(session):
    read(session, "mot", "fleur", 6000, weeks_ago=1, times=4)
    read(session, "mot", "fleur", 6000, weeks_ago=3)
    read(session, "mot", "rue", 2000)
    assert child_speed.progress(session, MONDAY)["faster"] == []


def test_phrases_comparees_par_mot(session):
    from app.progress import Week, child_learning

    read(session, "phrase", "Lili a lu.", 6000, weeks_ago=1)  # 2 s par mot
    read(session, "phrase", "La fleur est bien jolie.", 7500)  # 1,5 s par mot
    assert child_speed.progress(session, MONDAY)["faster"][0]["percent"] == 25
    lines = child_learning(session, 1, Week.of(MONDAY.date()), MONDAY.date())["lines"]
    assert "🚀 Lit les phrases 25 % plus vite que les 2 semaines d'avant (2,0 s → 1,5 s par mot)" in lines
