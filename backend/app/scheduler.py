"""
Taches du matin (APScheduler, dans le processus du backend) : relecture des fiches TMDB/IGDB suivies
(MEDIA_REFRESH_TIME, 05:00), tri des mails Gmail s'il est configure (GMAIL_SORT_TIME, 05:15), puis preparation
du brief (BRIEF_TIME, 05:45), qui resume le tri.
"""

import logging
from datetime import datetime

import httpx
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from app import brief as briefs
from app import gmail, jobsearch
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


def sync_jobsearch(settings: Settings) -> None:
    now = datetime.now(settings.zone)
    with new_session() as session, httpx.Client(timeout=settings.http_timeout_seconds) as client:
        LOG.info("Recherche d'emploi : %s", jobsearch.sync(session, client, settings, now))


def sort_mails(settings: Settings) -> None:
    now = datetime.now(settings.zone)
    with new_session() as session, httpx.Client(timeout=settings.http_timeout_seconds) as client:
        try:
            LOG.info("Tri Gmail : %s", gmail.sort_mails(session, client, settings, now))
        except gmail.AlreadyRunningError:
            LOG.info("Tri Gmail deja en cours")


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
    if gmail.configured(settings):
        mail_hours, mail_minutes = (int(x) for x in settings.gmail_sort_time.split(":"))
        scheduler.add_job(
            sort_mails,
            CronTrigger(hour=mail_hours, minute=mail_minutes, timezone=settings.zone),
            args=[settings],
            id="gmail",
            misfire_grace_time=3600,
        )
    scheduler.add_job(
        prepare_brief,
        CronTrigger(hour=hours, minute=minutes, timezone=settings.zone),
        args=[settings],
        id="brief",
        misfire_grace_time=3600,
    )
    if jobsearch.configured(settings):
        # Premiere lecture tout de suite, puis toutes les N heures.
        scheduler.add_job(
            sync_jobsearch,
            IntervalTrigger(hours=settings.jobsearch_refresh_hours, timezone=settings.zone),
            args=[settings],
            id="jobsearch",
            next_run_time=datetime.now(settings.zone),
        )
    scheduler.start()
    return scheduler
