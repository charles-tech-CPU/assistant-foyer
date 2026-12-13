"""Seance de sport du jour : regle fixe (soir en semaine, matin le week-end)."""

from datetime import datetime

from app.sources import Section, hhmm


def sport_section(now: datetime, weekday_time: str, weekend_label: str) -> Section:
    section = Section("sport", "Sport", "🏃")
    if now.weekday() >= 5:
        section.lines.append(f"Seance prevue {weekend_label}.")
    else:
        section.lines.append(f"Seance prevue a {hhmm(weekday_time)}.")
    return section
