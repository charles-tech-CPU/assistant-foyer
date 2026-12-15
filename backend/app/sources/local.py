"""Sections tirees de la base de l'assistant : devoirs de l'enfant, suggestion a regarder."""

from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.media import library
from app.models import Homework, PersonTitle, Title
from app.sources import Section

WEEK_DAYS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]


def homework_section(session: Session, today: date, child: str) -> Section:
    """Devoirs non faits : en retard, a rendre aujourd'hui, a rendre demain, puis le reste de la semaine."""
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
    later = session.scalars(
        select(Homework)
        .where(Homework.done.is_(False), Homework.due_date > tomorrow, Homework.due_date <= today + timedelta(days=7))
        .order_by(Homework.due_date, Homework.subject)
    ).all()
    if later:
        items = ", ".join(f"{h.subject} ({WEEK_DAYS[h.due_date.weekday()]} {h.due_date.day})" for h in later)
        section.lines.append(f"Cette semaine : {items}")
    return section


def _rotate(items: list, today: date, salt: int = 0):
    """Le meme element toute la journee, un autre le lendemain."""
    return items[(today.toordinal() + salt) % len(items)] if items else None


def _where(data: dict) -> str:
    providers = data.get("providers") or []
    return f"sur {', '.join(providers[:2])}" if providers else ""


def _short(text: str, size: int = 160) -> str:
    text = " ".join((text or "").split())
    return text if len(text) <= size else text[: size - 1].rsplit(" ", 1)[0] + "…"


def _continue_line(session: Session, today: date, persons: dict[int, str]) -> str | None:
    """Une serie deja commencee (en cours), de preference avec un episode a voir tout de suite."""
    rows = session.execute(
        select(Title, PersonTitle)
        .join(PersonTitle, PersonTitle.title_id == Title.id)
        .where(Title.kind == "SERIE", PersonTitle.status == "EN_COURS", PersonTitle.abandoned.is_(False))
        .order_by(PersonTitle.updated_at.desc(), Title.id)
    ).all()
    ready, waiting = [], []
    for title, pt in rows:
        seen = library.seen_episodes(session, pt.person_id, title.id)
        episodes = library.all_episodes(title, today)
        left = [e for e in episodes if e not in seen]
        (ready if left or not episodes else waiting).append((title, pt, left))
    if not ready and not waiting:
        return None
    title, pt, left = _rotate(ready, today) if ready else _rotate(waiting, today)
    data = library.data_of(title)
    details = []
    who = persons.get(pt.person_id)
    if left:
        season, episode = left[0]
        details.append(f"{who + ' : ' if who else ''}saison {season}, episode {episode}, {len(left)} restant(s)")
    elif data.get("nextEpisode"):
        details.append(f"nouvel episode le {data['nextEpisode']['date']}")
    if _where(data):
        details.append(_where(data))
    suffix = f" ({' ; '.join(details)})" if details else ""
    return f'Pour continuer : la serie "{title.name}"{suffix}.'


def _discover_line(session: Session, today: date) -> str | None:
    """
    Une serie que personne n'a commencee : d'abord celles "a voir", sinon une recommandation TMDB d'une serie
    deja vue ou en cours (qui n'est encore dans aucune liste).
    """
    started = select(PersonTitle.title_id).where(PersonTitle.status.in_(("EN_COURS", *library.SEEN)))
    wished = session.scalars(
        select(Title)
        .join(PersonTitle, PersonTitle.title_id == Title.id)
        .where(
            Title.kind == "SERIE",
            PersonTitle.status == "A_VOIR",
            PersonTitle.abandoned.is_(False),
            Title.id.not_in(started),
        )
        .distinct()
        .order_by(Title.id)
    ).all()
    title = _rotate(list(wished), today, salt=1)
    if title is not None:
        data = library.data_of(title)
        details = [", ".join(data.get("genres", [])[:2]), _where(data)]
        details = [d for d in details if d]
        line = f'A decouvrir : la serie "{title.name}"' + (f" ({' ; '.join(details)})" if details else "") + "."
        overview = _short(data.get("overview", ""))
        return f"{line} {overview}" if overview else line
    known = {(t.source, t.external_id) for t in session.scalars(select(Title)).all()}
    liked = session.scalars(
        select(Title)
        .join(PersonTitle, PersonTitle.title_id == Title.id)
        .where(Title.kind == "SERIE", PersonTitle.status.in_(("EN_COURS", *library.SEEN)))
        .distinct()
        .order_by(Title.id)
    ).all()
    recos = [
        (reco, seen.name)
        for seen in liked
        for reco in library.data_of(seen).get("recommendations", [])
        if (reco.get("source"), reco.get("externalId")) not in known
    ]
    picked = _rotate(recos, today)
    if picked is None:
        return None
    reco, because = picked
    return f'A decouvrir : la serie "{reco["name"]}" (proche de "{because}", pas encore dans vos listes).'


def _film_idea(session: Session, today: date) -> tuple[str, dict | None] | None:
    """
    Un film pour ce soir : d'abord un film "a voir" de quelqu'un, sinon une recommandation TMDB d'un film deja
    vu (qui n'est encore dans aucune liste). (ligne, bouton "a voir" ou None).
    """
    film = _rotate(
        list(
            session.scalars(
                select(Title)
                .join(PersonTitle, PersonTitle.title_id == Title.id)
                .where(Title.kind == "FILM", PersonTitle.status == "A_VOIR", PersonTitle.archived.is_(False))
                .distinct()
                .order_by(Title.id)
            ).all()
        ),
        today,
    )
    if film is not None:
        where = _where(library.data_of(film))
        line = f'Plutot un film ? "{film.name}"' + (f" ({where})" if where else "") + "."
        wish = {"kind": "FILM", "externalId": film.external_id, "name": film.name} if film.source == "tmdb" else None
        return line, wish
    known = {(t.source, t.external_id) for t in session.scalars(select(Title).where(Title.kind == "FILM")).all()}
    seen = session.scalars(
        select(Title)
        .join(PersonTitle, PersonTitle.title_id == Title.id)
        .where(Title.kind == "FILM", PersonTitle.status == "VU")
        .distinct()
        .order_by(Title.id)
    ).all()
    recos = [
        (reco, liked.name)
        for liked in seen
        for reco in library.data_of(liked).get("recommendations", [])
        if (reco.get("source"), reco.get("externalId")) not in known
    ]
    picked = _rotate(recos, today, salt=2)
    if picked is None:
        return None
    reco, because = picked
    year = f", {reco['year']}" if reco.get("year") else ""
    line = f'Plutot un film ? "{reco["name"]}" (proche de "{because}"{year}).'
    return line, {"kind": "FILM", "externalId": reco["externalId"], "name": reco["name"]}


def watch_section(session: Session, today: date, persons: dict[int, str] | None = None) -> Section:
    """
    Pour ce soir : une serie deja commencee (le prochain episode a voir), une serie a decouvrir, et un film
    pour qui prefere un film, avec un bouton pour l'ajouter a sa liste "a voir".
    """
    section = Section("watch", "A regarder ce soir", "🎬", empty="La liste a regarder est vide.")
    lines = [_continue_line(session, today, persons or {}), _discover_line(session, today)]
    section.lines.extend(line for line in lines if line)
    film = _film_idea(session, today)
    if film is not None:
        line, wish = film
        section.lines.append(line)
        if wish is not None:
            section.actions.append({"line": len(section.lines) - 1, "type": "wish", **wish})
    return section
