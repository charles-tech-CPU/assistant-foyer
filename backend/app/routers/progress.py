"""Resume hebdomadaire des progres de l'enfant du foyer (devoirs, quiz Pokemon)."""

from datetime import date, datetime
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app import progress
from app.config import Settings, get_settings
from app.db import get_session
from app.deps import get_http_client, get_now
from app.textmatch import normalize

router = APIRouter(prefix="/api/progress", tags=["progres"])

SessionDep = Annotated[Session, Depends(get_session)]
NowDep = Annotated[datetime, Depends(get_now)]
ClientDep = Annotated[httpx.Client, Depends(get_http_client)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


def child_person(client: httpx.Client, settings: Settings) -> dict:
    """La personne de calendrier-foyer dont le prenom est CHILD_NAME."""
    if not settings.child_name:
        raise HTTPException(status_code=404, detail="Prénom de l'enfant non configuré (CHILD_NAME).")
    try:
        persons = client.get(f"{settings.calendar_url}/api/persons").json()
    except (httpx.HTTPError, ValueError) as e:
        raise HTTPException(status_code=503, detail="Impossible de lire les personnes du foyer.") from e
    wanted = normalize(settings.child_name)  # "Lea" retrouve "Léa"
    found = next((p for p in persons if normalize(p.get("firstName") or "") == wanted), None)
    if found is None:
        raise HTTPException(status_code=404, detail=f"{settings.child_name} introuvable dans le calendrier du foyer.")
    return {"id": found["id"], "firstName": found["firstName"]}


@router.get(
    "/weekly",
    responses={
        404: {"description": "Enfant non configure ou introuvable"},
        503: {"description": "Calendrier injoignable"},
    },
)
def weekly(
    session: SessionDep,
    client: ClientDep,
    settings: SettingsDep,
    now: NowDep,
    week: Annotated[date | None, Query(description="Un jour de la semaine voulue (par defaut : cette semaine)")] = None,
) -> dict:
    return progress.weekly(session, child_person(client, settings), week or now.date(), now.date())
