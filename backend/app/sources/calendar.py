"""Rendez-vous restants de la journee, puis un apercu du lendemain, depuis calendrier-foyer."""

from datetime import datetime, timedelta

import httpx

from app.sources import Section, hhmm


def agenda_section(client: httpx.Client, base_url: str, now: datetime) -> Section:
    section = Section("agenda", "Agenda du jour", "📅", empty="Aucun rendez-vous aujourd'hui.")
    day = now.date().isoformat()
    events = client.get(f"{base_url}/api/events", params={"from": day, "to": day}).json()
    persons = {p["id"]: p["firstName"] for p in client.get(f"{base_url}/api/persons").json()}
    clock = now.strftime("%H:%M")
    remaining = [e for e in events if not e.get("done") and _not_over(e, clock)]
    remaining.sort(key=lambda e: (not e.get("allDay"), e.get("startTime") or ""))
    for e in remaining:
        section.lines.append(_line(e, persons))
    tomorrow = (now.date() + timedelta(days=1)).isoformat()
    upcoming = client.get(f"{base_url}/api/events", params={"from": tomorrow, "to": tomorrow}).json()
    upcoming = sorted(
        (e for e in upcoming if not e.get("done")), key=lambda e: (not e.get("allDay"), e.get("startTime") or "")
    )
    if upcoming:
        first = _line(upcoming[0], persons)
        more = f" (+{len(upcoming) - 1} autre{'s' if len(upcoming) > 2 else ''})" if len(upcoming) > 1 else ""
        section.lines.append(f"Demain : {first}{more}")
    return section


def _not_over(event: dict, clock: str) -> bool:
    if event.get("allDay"):
        return True
    end = event.get("endTime") or event.get("startTime")
    return end is None or end[:5] >= clock


def _line(event: dict, persons: dict[int, str]) -> str:
    if event.get("allDay"):
        when = "Toute la journee"
    elif event.get("endTime"):
        when = f"{hhmm(event['startTime'])} - {hhmm(event['endTime'])}"
    else:
        when = hhmm(event.get("startTime"))
    text = f"{when} : {event['title']}"
    if event.get("location"):
        text += f" ({event['location']})"
    who = [persons[i] for i in event.get("personIds") or [] if i in persons]
    if who:
        text += " - " + ", ".join(who)
    return text
