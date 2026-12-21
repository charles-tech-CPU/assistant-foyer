"""
Rendez-vous dictes a la voix (ou tapes) : lecture de la phrase, puis ajout dans calendrier-foyer. Le brief du
jour est mis a jour tout de suite (section Agenda) pour que le rendez-vous y apparaisse.
"""

from datetime import date, datetime, time
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.orm import Session

from app import brief as briefs
from app import dictation
from app.config import Settings, get_settings
from app.db import get_session
from app.deps import get_http_client, get_now

router = APIRouter(prefix="/api/calendar", tags=["calendrier"])

SessionDep = Annotated[Session, Depends(get_session)]
NowDep = Annotated[datetime, Depends(get_now)]
ClientDep = Annotated[httpx.Client, Depends(get_http_client)]
SettingsDep = Annotated[Settings, Depends(get_settings)]
CALENDAR_DOWN = {502: {"description": "calendrier-foyer ne repond pas"}}


class DictationIn(BaseModel):
    text: str = Field(min_length=1, max_length=500)


class EventIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    date: date
    startTime: time | None = None
    endTime: time | None = None
    personIds: list[int] = []
    yearly: bool = False

    @model_validator(mode="after")
    def _end_after_start(self):
        if self.endTime and not self.startTime:
            raise ValueError("Une heure de fin demande une heure de début.")
        if self.startTime and self.endTime and self.endTime <= self.startTime:
            raise ValueError("L'heure de fin doit être après l'heure de début.")
        return self


def _persons(client: httpx.Client, settings: Settings) -> list[dict]:
    try:
        return client.get(f"{settings.calendar_url}/api/persons").json()
    except (httpx.HTTPError, ValueError):
        return []


@router.post("/parse")
def parse(body: DictationIn, client: ClientDep, settings: SettingsDep, now: NowDep) -> dict:
    """Ce qui a ete compris de la phrase dictee (a verifier avant d'ajouter) : titre, date, heures, personnes."""
    return dictation.parse(body.text, now.date(), _persons(client, settings))


@router.post("/events", status_code=status.HTTP_201_CREATED, responses=CALENDAR_DOWN)
def add_event(body: EventIn, session: SessionDep, client: ClientDep, settings: SettingsDep, now: NowDep) -> dict:
    """Ajoute le rendez-vous dans calendrier-foyer, puis remet a jour l'agenda du brief du jour."""
    payload = {
        "title": body.title.strip(),
        "allDay": body.startTime is None,
        "startDate": body.date.isoformat(),
        "endDate": body.date.isoformat(),
        "startTime": body.startTime.strftime("%H:%M:%S") if body.startTime else None,
        "endTime": body.endTime.strftime("%H:%M:%S") if body.endTime else None,
        "personIds": body.personIds,
    }
    if body.yearly:
        payload["recurrenceFrequency"] = "YEARLY"
    try:
        response = client.post(f"{settings.calendar_url}/api/events", json=payload)
        response.raise_for_status()
        created = response.json()
    except (httpx.HTTPError, ValueError) as e:
        raise HTTPException(status_code=502, detail="Le calendrier ne répond pas, rendez-vous non ajouté.") from e
    briefs.refresh_agenda(session, client, settings, now)
    return created
