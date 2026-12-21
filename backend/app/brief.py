"""
Preparation du brief : chaque source donne une section ; une source en panne n'empeche pas les
autres. Le brief du jour est enregistre (le matin a l'heure prevue, ou a la demande).
"""

import json
import logging
from collections.abc import Callable
from datetime import date, datetime

import httpx
from sqlalchemy.orm import Session

from app import gmail, llm
from app.config import Settings
from app.models import Brief
from app.sources import MONTHS, Section
from app.sources.birthdays import birthday_section
from app.sources.budget import budget_section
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

    def birthdays() -> list[Section]:
        """Section absente s'il n'y a rien a signaler ; calendrier en panne : l'agenda le signale deja."""
        try:
            section = birthday_section(client, settings.calendar_url, today)
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as e:
            LOG.warning("Anniversaires indisponibles : %s", e)
            return []
        return [section] if section else []

    def budget() -> list[Section]:
        """Section absente si budget-foyer n'est pas configure ou s'il n'y a rien a signaler."""
        if not settings.budget_url:
            return []
        cap = settings.budget_monthly_cap
        section = safe("budget", "Budget", "💶", lambda: budget_section(client, settings.budget_url, today, cap))
        return [section] if section else []

    def watch() -> Section:
        """Prenoms pour "saison 2, episode 3 pour Charles" ; sans le calendrier, sans prenom."""
        try:
            persons = {p["id"]: p["firstName"] for p in client.get(f"{settings.calendar_url}/api/persons").json()}
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            persons = {}
        return watch_section(session, today, persons)

    def mails() -> list[Section]:
        """Resume du tri du matin (base locale) ; absent si Gmail n'est pas configure et connecte."""
        section = gmail.mail_section(session, settings, now)
        return [section] if section else []

    return [
        safe("agenda", "Agenda du jour", "📅", lambda: agenda_section(client, settings.calendar_url, now)),
        *birthdays(),
        sport_section(now, settings.sport_weekday_time, settings.sport_weekend_label),
        homework_section(session, today, settings.child_name),
        *budget(),
        *mails(),
        safe("results", "Resultats a checker", "🏆", results),
        safe("camera", "Camera (hier)", "📷", lambda: camera_section(client, settings.camera_url, now)),
        watch(),
    ]


def generate(session: Session, client: httpx.Client, settings: Settings, now: datetime) -> Brief:
    """Prepare le brief du jour et le remplace s'il existait deja."""
    sections = build_sections(session, client, settings, now)
    brief = session.get(Brief, now.date()) or Brief(day=now.date())
    brief.generated_at = now.replace(tzinfo=None)
    brief.content = json.dumps([s.to_dict() for s in sections], ensure_ascii=False)
    # L'intro (~1 min sur le CPU du serveur) est redigee a part : le brief s'affiche sans l'attendre.
    brief.intro = None
    session.add(brief)
    session.commit()
    return brief


def refresh_agenda(session: Session, client: httpx.Client, settings: Settings, now: datetime) -> None:
    """Refait seulement l'agenda du brief du jour deja prepare (apres un rendez-vous ajoute)."""
    brief = session.get(Brief, now.date())
    if brief is None:
        return  # le brief sera prepare avec le rendez-vous a sa premiere ouverture
    fresh = safe("agenda", "Agenda du jour", "📅", lambda: agenda_section(client, settings.calendar_url, now))
    sections = [fresh.to_dict() if s["key"] == "agenda" else s for s in json.loads(brief.content)]
    brief.content = json.dumps(sections, ensure_ascii=False)
    session.commit()


def add_intro(session: Session, client: httpx.Client, settings: Settings, brief: Brief) -> Brief:
    """Fait rediger l'intro par le modele local ; sans reponse, le brief reste tel quel (intro vide)."""
    brief.intro = llm.write_intro(client, settings, as_text(brief))
    session.commit()
    return brief


def as_text(brief: Brief) -> str:
    return llm.brief_as_text(json.loads(brief.content), day_label(brief.day))


def to_dto(brief: Brief, settings: Settings) -> dict:
    return {
        "day": brief.day.isoformat(),
        "generatedAt": brief.generated_at.isoformat(timespec="minutes"),
        "intro": brief.intro,
        # Le frontend demande l'intro (POST /api/brief/today/intro) si elle manque et que l'IA est configuree.
        "aiEnabled": llm.enabled(settings),
        "sections": json.loads(brief.content),
    }


DAYS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]


def day_label(day: date) -> str:
    """'mardi 19 janvier 2027' (sans dependre de la locale du serveur)."""
    return f"{DAYS[day.weekday()]} {day.day} {MONTHS[day.month - 1]} {day.year}"
