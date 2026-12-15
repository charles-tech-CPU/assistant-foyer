"""
Taches du matin (APScheduler, dans le processus du backend) : relecture des fiches TMDB/IGDB suivies
(MEDIA_REFRESH_TIME, 05:00), puis preparation du brief (BRIEF_TIME, 05:45).
"""

import logging
from datetime import datetime

import httpx
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from app import brief as briefs
from app.config import Settings
from app.db import new_session
from app.media import library

LOG = logging.getLogger(__name__)


def prepare_brief(settings: Settings) -> None:
    now = datetime.now(settings.zone)
    with new_session() as session, httpx.Client(timeout=settings.http_timeout_seconds) as client:
        brief = briefs.generate(session, client, settings, now)
        # Ici on peut attendre le modele : a 6h le brief est pret, intro comprise.
        briefs.add_intro(session, client, settings, brief)
    LOG.info("Brief du %s prepare", now.date())


def refresh_media(settings: Settings) -> None:
    now = datetime.now(settings.zone)
    with new_session() as session, httpx.Client(timeout=settings.http_timeout_seconds) as client:
        report = library.refresh_all(session, client, settings, now)
    LOG.info("Fiches relues : %s", report)


def start_scheduler(settings: Settings) -> BackgroundScheduler:
    hours, minutes = (int(x) for x in settings.brief_time.split(":"))
    scheduler = BackgroundScheduler(timezone=settings.zone)
    media_hours, media_minutes = (int(x) for x in settings.media_refresh_time.split(":"))
    scheduler.add_job(
        refresh_media,
        CronTrigger(hour=media_hours, minute=media_minutes, timezone=settings.zone),
        args=[settings],
        id="media",
        misfire_grace_time=3600,
    )
    scheduler.add_job(
        prepare_brief,
        CronTrigger(hour=hours, minute=minutes, timezone=settings.zone),
        args=[settings],
        id="brief",
        misfire_grace_time=3600,
    )
    scheduler.start()
    return scheduler
