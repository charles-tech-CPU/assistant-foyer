"""Sections tirees de la base de l'assistant : devoirs de l'enfant, suggestion a regarder."""

from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Homework, PersonTitle, Title
from app.sources import Section


def homework_section(session: Session, today: date, child: str) -> Section:
    """Devoirs non faits : en retard, a rendre aujourd'hui, a rendre demain."""
    title = f"Devoirs de {child}" if child else "Devoirs"
    section = Section("homework", title, "📚", empty="Rien a rendre aujourd'hui ni demain.")
    tomorrow = today + timedelta(days=1)
    rows = session.scalars(
        select(Homework)
        .where(Homework.done.is_(False), Homework.due_date <= tomorrow)
        .order_by(Homework.due_date, Homework.subject)
    ).all()
    for h in rows:
        if h.due_date < today:
            when = "En retard"
        elif h.due_date == today:
            when = "Aujourd'hui"
        else:
            when = "Demain"
        section.lines.append(f"{when} - {h.subject} : {h.description}")
    return section


def watch_suggestion(session: Session, today: date) -> Title | None:
    """
    Suggestion du jour parmi les films et series "a voir" de quelqu'un du foyer : la meme toute la
    journee, elle tourne d'un jour a l'autre.
    """
    items = session.scalars(
        select(Title)
        .join(PersonTitle, PersonTitle.title_id == Title.id)
        .where(Title.kind.in_(("FILM", "SERIE")), PersonTitle.status == "A_VOIR", PersonTitle.archived.is_(False))
        .distinct()
        .order_by(Title.id)
    ).all()
    if not items:
        return None
    return items[today.toordinal() % len(items)]


def watch_section(session: Session, today: date) -> Section:
    section = Section("watch", "A regarder ce soir", "🎬", empty="La liste a regarder est vide.")
    item = watch_suggestion(session, today)
    if item:
        kind = "la serie" if item.kind == "SERIE" else "le film"
        section.lines.append(f'Pourquoi pas {kind} "{item.name}" ?')
    return section
