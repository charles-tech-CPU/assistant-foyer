"""
Anniversaires des personnes du foyer (calendrier-foyer, champ birthDate) : celui du jour, et ceux des
WINDOW_DAYS prochains jours en rappel. Rien a signaler = pas de section du tout dans le brief.
"""

from datetime import date

import httpx

from app.sources import Section

WINDOW_DAYS = 7


def next_birthday(birth: date, today: date) -> date:
    """Prochain anniversaire (aujourd'hui compris) ; un 29 fevrier se fete le 28 les annees non bissextiles."""

    def in_year(year: int) -> date:
        try:
            return birth.replace(year=year)
        except ValueError:  # 29 fevrier
            return date(year, 2, 28)

    day = in_year(today.year)
    return day if day >= today else in_year(today.year + 1)


def birthday_lines(persons: list[dict], today: date) -> list[str]:
    upcoming: list[tuple[int, str, str]] = []
    for p in persons:
        if not p.get("birthDate"):
            continue
        birth = date.fromisoformat(p["birthDate"])
        day = next_birthday(birth, today)
        days = (day - today).days
        name, age = p["firstName"], day.year - birth.year
        if days == 0:
            upcoming.append((days, name, f"C'est l'anniversaire de {name} aujourd'hui : {age} ans !"))
        elif days <= WINDOW_DAYS:
            when = "demain" if days == 1 else f"dans {days} jours"
            upcoming.append((days, name, f"L'anniversaire de {name} approche ({when}, {age} ans)."))
    return [line for _, _, line in sorted(upcoming)]


def birthday_section(client: httpx.Client, base_url: str, today: date) -> Section | None:
    """La section, ou None s'il n'y a aucun anniversaire aujourd'hui ni dans les WINDOW_DAYS jours."""
    lines = birthday_lines(client.get(f"{base_url}/api/persons").json(), today)
    return Section("birthdays", "Anniversaires", "🎂", lines=lines) if lines else None
