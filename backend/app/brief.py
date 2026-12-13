"""
Preparation du brief : chaque source donne une section ; une source en panne n'empeche pas les
autres. Le brief du jour est enregistre (le matin a l'heure prevue, ou a la demande).
"""

import json
import logging
from collections.abc import Callable
from datetime import datetime

import httpx
from sqlalchemy.orm import Session

from app.config import Settings
from app.models import Brief
from app.sources import Section
from app.sources.calendar import agenda_section
from app.sources.camera import camera_section
from app.sources.local import homework_section, watch_section
from app.sources.results import TeamSport, results_section, team_lines, tennis_lines
from app.sources.sport import sport_section

LOG = logging.getLogger(__name__)


def safe(key: str, title: str, icon: str, build: Callable[[], Section]) -> Section:
    """Construit une section ; si la source ne repond pas, la section le dit au lieu de tout bloquer."""
    try:
        return build()
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as e:
        LOG.warning("Source %s indisponible : %s", key, e)
        return Section(key, title, icon, error="Source indisponible pour le moment.")


def build_sections(session: Session, client: httpx.Client, settings: Settings, now: datetime) -> list[Section]:
    today = now.date()
    football = TeamSport("Foot", settings.football_url, "team1Name", "competitionName")
    lol = TeamSport("LoL", settings.lol_url, "team1Name", "competitionCode")

    def results() -> Section:
        lines: list[str] = []
        for label, build in (
            ("foot", lambda: team_lines(client, football, settings.split(settings.football_teams), today)),
            ("lol", lambda: team_lines(client, lol, settings.split(settings.lol_teams), today)),
            ("tennis", lambda: tennis_lines(client, settings.tennis_url)),
        ):
            try:
                lines.extend(build())
            except (httpx.HTTPError, ValueError, KeyError, TypeError) as e:
                LOG.warning("Resultats %s indisponibles : %s", label, e)
                lines.append(f"Resultats {label} indisponibles pour le moment.")
        return results_section(lines)

    return [
        safe("agenda", "Agenda du jour", "📅", lambda: agenda_section(client, settings.calendar_url, now)),
        sport_section(now, settings.sport_weekday_time, settings.sport_weekend_label),
        homework_section(session, today, settings.child_name),
        safe("results", "Resultats a checker", "🏆", results),
        safe("camera", "Camera (hier)", "📷", lambda: camera_section(client, settings.camera_url, now)),
        watch_section(session, today),
    ]


def generate(session: Session, client: httpx.Client, settings: Settings, now: datetime) -> Brief:
    """Prepare le brief du jour et le remplace s'il existait deja."""
    sections = build_sections(session, client, settings, now)
    brief = session.get(Brief, now.date()) or Brief(day=now.date())
    brief.generated_at = now.replace(tzinfo=None)
    brief.content = json.dumps([s.to_dict() for s in sections], ensure_ascii=False)
    session.add(brief)
    session.commit()
    return brief


def to_dto(brief: Brief) -> dict:
    return {
        "day": brief.day.isoformat(),
        "generatedAt": brief.generated_at.isoformat(timespec="minutes"),
        "sections": json.loads(brief.content),
    }
