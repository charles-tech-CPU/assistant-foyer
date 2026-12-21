"""
"Qu'est-ce que je peux faire ?" demande par l'enfant a Alexa : ses devoirs (en retard, du jour et du lendemain), sa
seance d'exercices du jour, puis des idees pour s'amuser. Phrases courtes, tutoiement, jamais de reproche.
"""

from datetime import date, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.learning import adventure, child_session, engine
from app.models import Homework, Pokemon

HOMEWORK_MAX = 5  # au-dela, une enfant ne retient plus : on dit seulement combien il en reste
SESSION = {
    "new": "ta séance de lecture et de calcul t'attend sur la page Apprendre",
    "started": "tu peux finir ta séance de lecture et de calcul, déjà commencée",
}


def _join(items: list[str], last: str) -> str:
    return f" {last} ".join([", ".join(items[:-1]), items[-1]] if len(items) > 1 else items)


def _homework(session: Session, today: date) -> list[str]:
    tomorrow = today + timedelta(days=1)
    rows = session.scalars(
        select(Homework)
        .where(Homework.done.is_(False), Homework.due_date <= tomorrow)
        .order_by(Homework.due_date, Homework.subject)
    ).all()
    if not rows:
        return []
    sentences = [f"Tu as {len(rows)} devoir{'s' if len(rows) > 1 else ''} à faire."]
    for h in rows[:HOMEWORK_MAX]:
        when = {today: "Pour aujourd'hui", tomorrow: "Pour demain"}.get(h.due_date, "À rattraper")
        sentences.append(f"{when}, {h.subject} : {h.description.strip().rstrip('.')}.")
    if len(rows) > HOMEWORK_MAX:
        sentences.append("La suite est sur la page Devoirs.")
    return sentences


def _ideas(session: Session, settings: Settings, person: int | None) -> list[str]:
    """Ce qui est disponible sans etre a faire : histoire, lecon de fon pas encore reussie, quiz Pokemon."""
    ideas = []
    stories = [s for s in adventure.overview(session, settings)["stories"] if not s["finished"]]
    if stories:
        story = min(stories, key=lambda s: s["chapter"] is None)  # celle deja commencee d'abord
        ideas.append(f"{'continuer' if story['chapter'] else 'commencer'} l'histoire {story['title']}")
    if person is not None:
        subjects = [s for group in engine.subjects(session, person) for s in group["subjects"]]
        if any(s["key"] == "fon" and s["passed"] < s["total"] for s in subjects):
            ideas.append("apprendre des mots en fon")
    if session.scalar(select(func.count()).select_from(Pokemon)):
        ideas.append("jouer au quiz Pokémon")
    return ideas


def summary(session: Session, settings: Settings, person: int | None, now: datetime) -> str:
    """person : id de l'enfant dans calendrier-foyer, None s'il est inconnu (pas de lecon proposee)."""
    name = settings.child_name.strip()
    sentences = [f"Coucou {name} !" if name else "Coucou !"]
    homework = _homework(session, now.date())
    sentences += homework
    exercises = SESSION.get(child_session.state(session, now))
    if exercises:
        sentences.append(("Ensuite, " if homework else "Aujourd'hui, ") + exercises + ".")
    planned = len(sentences) > 1
    if not planned:
        sentences.append("Tu n'as rien de prévu aujourd'hui, profites-en !")
    ideas = _ideas(session, settings, person)
    if ideas:
        sentences.append(f"{'Et pour' if planned else 'Pour'} t'amuser, tu peux {_join(ideas, 'ou')}.")
    if homework:
        sentences.append("Bon courage, tu vas y arriver !")
    return " ".join(sentences)
