"""
Vitesse de lecture de l'enfant, d'apres les temps de la seance du jour : la semaine comparee aux deux d'avant.

Toujours encourageant : seuls les progres sont rendus. Sans progres net, ou sans assez de mesures, on ne dit
rien de la vitesse et on met en avant ce qui a ete lu ; une baisse n'est jamais signalee, nulle part.
"""

from datetime import datetime, timedelta
from statistics import median

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.learning.child import FRENCH, READING_STEPS
from app.models import ChildAttempt

WEEKS_BEFORE = 2
MIN_MEASURES = 5  # par periode et par etape, pour qu'une comparaison ait un sens
MIN_GAIN_PERCENT = 5
LABELS = {"lettre": "les lettres", "syllabe": "les syllabes", "mot": "les mots", "phrase": "les phrases"}


def _words(attempt: ChildAttempt) -> int:
    return len(attempt.item.split())


def _seconds(attempts: list[ChildAttempt], step: str) -> list[float]:
    """Temps par element lu (par mot pour une phrase, pour comparer des phrases de longueurs differentes)."""
    return [a.duration_ms / 1000 / _words(a) for a in attempts if a.kind == step and a.duration_ms]


def _gain(before: list[float], now: list[float]) -> dict | None:
    if len(before) < MIN_MEASURES or len(now) < MIN_MEASURES:
        return None
    old, new = median(before), median(now)
    percent = round(100 * (old - new) / old)
    if percent < MIN_GAIN_PERCENT:
        return None
    return {"percent": percent, "before": round(old, 1), "now": round(new, 1)}


def progress(session: Session, start: datetime) -> dict:
    """Semaine qui commence a `start` : {words: mots lus, faster: [{step, label, percent, before, now}]}."""
    end = start + timedelta(days=7)
    rows = session.scalars(
        select(ChildAttempt).where(
            ChildAttempt.subject == FRENCH,
            ChildAttempt.kind.in_(READING_STEPS),
            ChildAttempt.correct.is_(True),
            ChildAttempt.created_at >= start - timedelta(weeks=WEEKS_BEFORE),
            ChildAttempt.created_at < end,
        )
    ).all()
    week = [r for r in rows if r.created_at >= start]
    before = [r for r in rows if r.created_at < start]
    faster = []
    for step in READING_STEPS:
        gain = _gain(_seconds(before, step), _seconds(week, step))
        if gain:
            faster.append({"step": step, "label": LABELS[step], **gain})
    return {"words": sum(_words(r) for r in week if r.kind in ("mot", "phrase")), "faster": faster}
