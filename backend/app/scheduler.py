"""Preparation automatique du brief chaque matin (APScheduler, dans le processus du backend)."""

import logging
from datetime import datetime

import httpx
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from app import brief as briefs
from app.config import Settings
from app.db import new_session

LOG = logging.getLogger(__name__)


def prepare_brief(settings: Settings) -> None:
    now = datetime.now(settings.zone)
    with new_session() as session, httpx.Client(timeout=settings.http_timeout_seconds) as client:
        brief = briefs.generate(session, client, settings, now)
        # Ici on peut attendre le modele : a 6h le brief est pret, intro comprise.
        briefs.add_intro(session, client, settings, brief)
    LOG.info("Brief du %s prepare", now.date())


def start_scheduler(settings: Settings) -> BackgroundScheduler:
    hours, minutes = (int(x) for x in settings.brief_time.split(":"))
    scheduler = BackgroundScheduler(timezone=settings.zone)
    scheduler.add_job(
        prepare_brief,
        CronTrigger(hour=hours, minute=minutes, timezone=settings.zone),
        args=[settings],
        id="brief",
        misfire_grace_time=3600,
    )
    scheduler.start()
    return scheduler
