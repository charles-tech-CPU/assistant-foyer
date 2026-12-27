"""Point d'entree de l'API de l'assistant (FastAPI)."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import gmail as gmail_sort
from app.config import Settings, get_settings
from app.db import init_engine, new_session
from app.media import library
from app.routers import (
    adventure,
    alexa,
    assassins,
    books,
    brief,
    calendar,
    chat,
    child_learning,
    gmail,
    homework,
    jobsearch,
    learning,
    media,
    pokemon,
    progress,
    surprise,
)
from app.scheduler import start_scheduler


def tidy_media(settings: Settings) -> None:
    """Au demarrage : fusionne les titres en double et range les series mal classees (sans appel reseau)."""
    with new_session() as session:
        library.merge_duplicates(session)
        library.reclassify_all(session, datetime.now(settings.zone))


def create_app(settings: Settings | None = None, scheduler: bool = True) -> FastAPI:
    """Fabrique de l'appli : uvicorn app.main:create_app --factory."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s : %(message)s")
    # Le retour OAuth de Google porte un code a usage unique dans l'adresse : jamais en clair dans les journaux.
    access_log = logging.getLogger("uvicorn.access")
    if not any(isinstance(f, gmail_sort.RedactOAuthQuery) for f in access_log.filters):
        access_log.addFilter(gmail_sort.RedactOAuthQuery())
    settings = settings or get_settings()
    init_engine(settings.database_url)
    tidy_media(settings)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        job = start_scheduler(settings) if scheduler else None
        try:
            yield
        finally:
            if job:
                job.shutdown(wait=False)

    app = FastAPI(title="assistant-foyer", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.split(settings.cors_allowed_origins),
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(brief.router)
    app.include_router(homework.router)
    app.include_router(media.router)
    app.include_router(chat.router)
    app.include_router(pokemon.router)
    app.include_router(adventure.router)
    app.include_router(learning.router)
    app.include_router(child_learning.router)
    app.include_router(books.router)
    app.include_router(surprise.router)
    app.include_router(progress.router)
    app.include_router(calendar.router)
    app.include_router(alexa.router)
    app.include_router(jobsearch.router)
    app.include_router(gmail.router)
    app.include_router(assassins.router)

    @app.get("/api/health")
    def health() -> dict:
        return {"status": "ok"}

    return app
