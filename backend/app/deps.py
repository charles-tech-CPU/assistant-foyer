"""Dependances partagees des routes (remplacees dans les tests)."""

from collections.abc import Iterator
from datetime import datetime

import httpx

from app.config import Settings, get_settings


def get_now() -> datetime:
    """Heure locale du foyer."""
    return datetime.now(get_settings().zone)


def get_http_client() -> Iterator[httpx.Client]:
    settings: Settings = get_settings()
    with httpx.Client(timeout=settings.http_timeout_seconds) as client:
        yield client
