"""
Resume hebdomadaire des progres de l'enfant (CHILD_NAME, retrouve dans les personnes de calendrier-foyer) :
devoirs de la semaine, quiz Pokemon et parcours personnalise d'Apprendre. Chaque rubrique est une fonction
de SOURCES : pour en ajouter une, il suffit d'y ajouter une fonction.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.brief import DAYS, MONTHS
from app.learning import child, child_speed
from app.models import Homework, QuizRound
from app.pokemon.quiz import MODES


@dataclass(frozen=True)
class Week:
    start: date  # lundi
    end: date  # dimanche

    @classmethod
    def of(cls, day: date) -> "Week":
        start = day - timedelta(days=day.weekday())
        return cls(start, start + timedelta(days=6))

    @property
    def label(self) -> str:
        if self.start.month == self.end.month:
            return f"Semaine du {self.start.day} au {self.end.day} {MONTHS[self.end.month - 1]} {self.end.year}"
        return (
            f"Semaine du {self.start.day} {MONTHS[self.start.month - 1]} "
            f"au {self.end.day} {MONTHS[self.end.month - 1]} {self.end.year}"
        )

    def bounds(self) -> tuple[datetime, datetime]:
        """De lundi 00:00 (inclus) a lundi suivant 00:00 (exclu)."""
        return datetime.combine(self.start, time()), datetime.combine(self.end + timedelta(days=1), time())

    def previous(self) -> "Week":
        return Week.of(self.start - timedelta(days=7))


def _plural(count: int, word: str) -> str:
    """'1 partie', '3 parties' (le pluriel se fait avec un s pour les mots utilises ici)."""
    return f"{count} {word}{'s' if count > 1 else ''}"


def _day(d: date) -> str:
    return f"{DAYS[d.weekday()]} {d.day}"


def homework(session: Session, person: int, week: Week, today: date) -> dict:
    """Devoirs a rendre dans la semaine : faits, pas faits (en retard si la date est passee)."""
    rows = session.scalars(
        select(Homework)
        .where(Homework.due_date >= week.start, Homework.due_date <= week.end)
        .order_by(Homework.due_date, Homework.id)
    ).all()
    done = [h for h in rows if h.done]
    lines = []
    for h in rows:
        if h.done:
            state = "✓"
        elif h.due_date < today:
            state = "✗ pas fait —"
        else:
            state = "… à faire —"
        lines.append(f"{state} {h.subject} : {h.description} ({_day(h.due_date)})")
    summary = f"{len(done)} devoir{'s' if len(done) > 1 else ''} fait{'s' if len(done) > 1 else ''} sur {len(rows)}"
    return {
        "key": "homework",
        "title": "Devoirs",
        "icon": "📚",
        "summary": summary if rows else "Aucun devoir à rendre cette semaine.",
        "stats": {"done": len(done), "total": len(rows)},
        "lines": lines,
    }


def _rounds(session: Session, person: int, week: Week) -> list[QuizRound]:
    start, end = week.bounds()
    return list(
        session.scalars(
            select(QuizRound).where(
                QuizRound.person_id == person,
                QuizRound.finished.is_(True),
                QuizRound.finished_at >= start,
                QuizRound.finished_at < end,
            )
        ).all()
    )


def pokemon(session: Session, person: int, week: Week, today: date) -> dict:
    """Parties de quiz Pokemon terminees dans la semaine : points par mode, record, comparaison."""
    rounds = _rounds(session, person, week)
    points = sum(r.points for r in rounds)
    previous = sum(r.points for r in _rounds(session, person, week.previous()))
    lines = [_mode_line(mode["label"], [r for r in rounds if r.mode == key]) for key, mode in MODES.items()]
    return {
        "key": "pokemon",
        "title": "Quiz Pokémon",
        "icon": "⚡",
        "summary": _pokemon_summary(len(rounds), points, previous),
        "stats": {"played": len(rounds), "points": points, "previousPoints": previous},
        "lines": [line for line in lines if line],
    }


def _mode_line(label: str, played: list[QuizRound]) -> str | None:
    if not played:
        return None
    total = sum(r.points for r in played)
    best = max(r.points for r in played)
    return f"{label} : {_plural(len(played), 'partie')}, {_plural(total, 'point')} (meilleure partie : {best})"


def _pokemon_summary(played: int, points: int, previous: int) -> str:
    if not played:
        return "Pas de quiz Pokémon cette semaine."
    summary = f"{_plural(played, 'partie')}, {_plural(points, 'point')}"
    if previous or points:
        diff = points - previous
        summary += f" ({'+' if diff >= 0 else ''}{diff} par rapport à la semaine d'avant)"
    return summary


KIND_LABELS = {
    ("francais", "lecture"): "lecture",
    ("francais", "ecoute"): "écoute",
    ("francais", "dictee"): "dictée",
    ("francais", "ecriture"): "écriture",
    ("maths", "lettres"): "nombres en lettres",
    ("maths", "chiffres"): "nombres en chiffres",
    ("maths", "dictee"): "nombres dictés",
    ("maths", "dizaines"): "dizaines et unités",
    ("maths", "calcul"): "calcul",
    ("francais", "lettre"): "lettres lues",
    ("francais", "syllabe"): "syllabes lues",
    ("francais", "mot"): "mots lus",
    ("francais", "phrase"): "phrases lues",
    ("francais", "son"): "sons reconnus",
    ("maths", "pose"): "opérations posées",
    ("maths", "nombre_lu"): "nombres lus",
    ("maths", "nombre_ecoute"): "nombres entendus",
}


def child_learning(session: Session, person: int, week: Week, today: date) -> dict:
    """Parcours personnalise d'Apprendre (francais par les sons, nombres) : reussite par matiere et a revoir."""
    data = child.stats(session, *week.bounds())
    lines = []
    for subject, label in (("francais", "Français"), ("maths", "Maths")):
        kinds = [k for k in data["kinds"] if k["subject"] == subject]
        if kinds:
            detail = ", ".join(f"{KIND_LABELS[(subject, k['kind'])]} {k['correct']}/{k['done']}" for k in kinds)
            s = data["subjects"][subject]
            lines.append(f"{label} : {s['correct']} juste{'s' if s['correct'] > 1 else ''} sur {s['done']} ({detail})")
    speed = child_speed.progress(session, week.bounds()[0])
    if speed["words"]:
        lines.append(
            f"Lecture : {_plural(speed['words'], 'mot')} lu{'s' if speed['words'] > 1 else ''} pendant les séances"
        )
    for s in speed["faster"]:
        seconds = f"{s['before']} s → {s['now']} s".replace(".", ",")
        unit = " par mot" if s["step"] == "phrase" else ""
        lines.append(f"🚀 Lit {s['label']} {s['percent']} % plus vite que les 2 semaines d'avant ({seconds}{unit})")
    if data["toReview"]:
        lines.append("À revoir : " + ", ".join(f"« {item} »" for item in data["toReview"][:8]))
    done = data["done"]
    summary = (
        f"{_plural(done, 'exercice')}, {round(100 * data['correct'] / done)} % de réussite"
        if done
        else "Pas d'exercice de lecture ou de nombres cette semaine."
    )
    return {
        "key": "child-learning",
        "title": "Apprendre : lecture et nombres",
        "icon": "🎓",
        "summary": summary,
        "stats": {"done": done, "correct": data["correct"], "subjects": data["subjects"]},
        "lines": lines,
    }


# Rubriques du resume, dans l'ordre d'affichage : (session, personne, semaine, aujourd'hui) -> rubrique.
SOURCES: list[Callable[[Session, int, Week, date], dict]] = [homework, pokemon, child_learning]


def weekly(session: Session, person: dict, day: date, today: date) -> dict:
    week = Week.of(day)
    return {
        "person": person,
        "weekStart": week.start.isoformat(),
        "weekEnd": week.end.isoformat(),
        "label": week.label,
        "current": week == Week.of(today),
        "sections": [source(session, person["id"], week, today) for source in SOURCES],
    }
