"""Activite detectee la veille, depuis camera-foyer (la journee est assemblee a 00:15)."""

from datetime import datetime, timedelta

import httpx

from app.sources import Section, hhmm

NIGHT_START, NIGHT_END = "22:00", "06:00"


def camera_section(client: httpx.Client, base_url: str, now: datetime) -> Section:
    section = Section("camera", "Camera (hier)", "📷", empty="Aucun mouvement detecte hier.")
    yesterday = (now.date() - timedelta(days=1)).isoformat()
    timeline = client.get(f"{base_url}/api/videos/{yesterday}/timeline").json()
    if not timeline.get("available"):
        section.empty = "Pas de video pour hier."
        return section
    events = timeline.get("events") or []
    if not events:
        return section
    count = len(events)
    section.lines.append(
        f"{count} mouvement{'s' if count > 1 else ''}, de {hhmm(events[0]['start'])} a {hhmm(events[-1]['end'])}."
    )
    longest = max(events, key=lambda e: e.get("duration") or 0)
    section.lines.append(f"Le plus long a {hhmm(longest['start'])} ({_duration(longest.get('duration') or 0)}).")
    night = [e for e in events if e["start"][:5] >= NIGHT_START or e["start"][:5] < NIGHT_END]
    if night:
        times = ", ".join(hhmm(e["start"]) for e in night[:5])
        section.lines.append(f"Mouvement la nuit : {times}.")
    return section


def _duration(seconds: float) -> str:
    seconds = round(seconds)
    if seconds < 60:
        return f"{seconds} s"
    minutes, rest = divmod(seconds, 60)
    return f"{minutes} min {rest:02d}" if rest else f"{minutes} min"
