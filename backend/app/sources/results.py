"""
Resultats a checker : foot (foot-results), LoL (lol-results) pour les equipes suivies, et tennis
(tennis-results) pour les joueurs favoris des tournois en cours.
"""

from dataclasses import dataclass
from datetime import date, timedelta

import httpx

from app.sources import Section, hhmm
from app.sources.teams import find_team

COMPLETED = "COMPLETED"


@dataclass(frozen=True)
class TeamSport:
    """Une appli de resultats par equipes : comment lire ses matchs."""

    label: str
    base_url: str
    # Nom a afficher pour une equipe d'un match (ex: "team1Name", ou le code court en LoL).
    team_field: str
    competition_field: str


def team_lines(client: httpx.Client, sport: TeamSport, followed: list[str], today: date) -> list[str]:
    """Dernier resultat (hier ou avant-hier) et prochain match (aujourd'hui ou demain) de chaque equipe."""
    teams = client.get(f"{sport.base_url}/api/teams").json()
    lines: list[str] = []
    seen: set[int] = set()
    for name in followed:
        # Nom tolerant : "Paris Saint Germain", "Paris SG" ou "PSG" retrouvent la meme equipe.
        team = find_team(name, teams)
        if team is None:
            lines.append(f'{sport.label} : equipe introuvable "{name}".')
            continue
        matches = client.get(f"{sport.base_url}/api/matches", params={"teamId": team["id"]}).json()
        for m in _recent(matches, today) + _upcoming(matches, today):
            if m["id"] not in seen:
                seen.add(m["id"])
                lines.append(f"{sport.label} : {_describe(m, sport, today)}")
    return lines


def _dated(matches: list[dict]) -> list[dict]:
    """Ecarte les matchs sans date (pas encore programmes : foot-results renvoie alors date=null)."""
    return [m for m in matches if m.get("date")]


def _recent(matches: list[dict], today: date) -> list[dict]:
    since = (today - timedelta(days=2)).isoformat()
    played = [m for m in _dated(matches) if m.get("status") == COMPLETED and since <= m["date"] < today.isoformat()]
    return sorted(played, key=lambda m: (m["date"], m.get("time") or ""))[-1:]


def _upcoming(matches: list[dict], today: date) -> list[dict]:
    until = (today + timedelta(days=1)).isoformat()
    coming = [m for m in _dated(matches) if m.get("status") != COMPLETED and today.isoformat() <= m["date"] <= until]
    return sorted(coming, key=lambda m: (m["date"], m.get("time") or ""))[:1]


def _describe(m: dict, sport: TeamSport, today: date) -> str:
    t1 = m.get(sport.team_field) or "?"
    t2 = m.get(sport.team_field.replace("1", "2")) or "?"
    competition = m.get(sport.competition_field) or ""
    if m.get("status") == COMPLETED:
        text = f"{t1} {m.get('score1')}-{m.get('score2')} {t2}"
    else:
        day = "aujourd'hui" if m["date"] == today.isoformat() else "demain"
        clock = f" a {hhmm(m['time'])}" if m.get("time") else ""
        text = f"{t1} - {t2}, {day}{clock}"
    return f"{text} ({competition})" if competition else text


def tennis_lines(client: httpx.Client, base_url: str) -> list[str]:
    """Pour chaque favori engage dans un tournoi en cours : son dernier resultat et son prochain match."""
    favorites = {p["id"] for p in client.get(f"{base_url}/api/players").json() if p.get("favorite")}
    if not favorites:
        return []
    lines: list[str] = []
    for t in client.get(f"{base_url}/api/tournaments").json():
        if t.get("status") != "IN_PROGRESS":
            continue
        matches = client.get(f"{base_url}/api/tournaments/{t['id']}/matches").json()
        for player_id in sorted(favorites):
            lines.extend(_player_lines(player_id, matches, t["name"]))
    return lines


def _player_lines(player_id: int, matches: list[dict], tournament: str) -> list[str]:
    mine = [m for m in matches if player_id in (_pid(m.get("entry1")), _pid(m.get("entry2")))]
    played = sorted((m for m in mine if m.get("winnerEntryId")), key=lambda m: m.get("roundOrder") or 0)
    pending = [m for m in mine if not m.get("winnerEntryId") and m.get("entry1") and m.get("entry2")]
    lines = []
    if played:
        m = played[-1]
        me, other = _sides(m, player_id)
        verb = "bat" if m["winnerEntryId"] == me.get("id") else "battu par"
        lines.append(
            f"Tennis : {_name(me)} {verb} {_name(other)} {m.get('score') or ''}".rstrip()
            + f" ({tournament}, {m.get('roundLabel')})"
        )
    if pending:
        m = min(pending, key=lambda x: x.get("roundOrder") or 0)
        me, other = _sides(m, player_id)
        lines.append(f"Tennis : a venir {_name(me)} - {_name(other)} ({tournament}, {m.get('roundLabel')})")
    return lines


def _pid(entry: dict | None) -> int | None:
    return entry.get("playerId") if entry else None


def _sides(m: dict, player_id: int) -> tuple[dict, dict]:
    if _pid(m.get("entry1")) == player_id:
        return m["entry1"], m.get("entry2") or {}
    return m["entry2"], m.get("entry1") or {}


def _name(entry: dict) -> str:
    last = entry.get("playerLastName") or "?"
    first = entry.get("playerFirstName")
    return f"{first[0]}. {last}" if first else last


def results_section(lines: list[str]) -> Section:
    section = Section("results", "Resultats a checker", "🏆", empty="Pas de match des equipes suivies.")
    section.lines.extend(lines)
    return section
