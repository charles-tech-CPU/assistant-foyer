"""Brief du jour : celui prepare le matin, ou un nouveau a la demande."""

from datetime import datetime
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app import brief as briefs
from app.config import Settings, get_settings
from app.db import get_session
from app.deps import get_http_client, get_now
from app.models import Brief

router = APIRouter(prefix="/api/brief", tags=["brief"])

SessionDep = Annotated[Session, Depends(get_session)]
NowDep = Annotated[datetime, Depends(get_now)]
ClientDep = Annotated[httpx.Client, Depends(get_http_client)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


@router.get("/today")
def today(session: SessionDep, client: ClientDep, settings: SettingsDep, now: NowDep) -> dict:
    """Le brief du jour ; s'il n'a pas encore ete prepare (appli demarree apres l'heure), il l'est maintenant."""
    brief = session.get(Brief, now.date()) or briefs.generate(session, client, settings, now)
    return briefs.to_dto(brief, settings)


@router.post("/regenerate")
def regenerate(session: SessionDep, client: ClientDep, settings: SettingsDep, now: NowDep) -> dict:
    """Refait le brief avec les donnees du moment (ex: rendez-vous restants en cours de journee)."""
    return briefs.to_dto(briefs.generate(session, client, settings, now), settings)


@router.post("/today/intro")
def intro(session: SessionDep, client: ClientDep, settings: SettingsDep, now: NowDep) -> dict:
    """Redige l'intro du brief du jour avec le modele local (environ 1 minute) ; intro vide s'il ne repond pas."""
    brief = session.get(Brief, now.date()) or briefs.generate(session, client, settings, now)
    return briefs.to_dto(briefs.add_intro(session, client, settings, brief), settings)
