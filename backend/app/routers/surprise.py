"""Surprise-moi : une idee aleatoire pour le week-end (recette, film ou serie a voir, activite)."""

from datetime import datetime
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app import surprise
from app.config import Settings, get_settings
from app.db import get_session
from app.deps import get_http_client, get_now

router = APIRouter(prefix="/api/surprise", tags=["surprise-moi"])

SessionDep = Annotated[Session, Depends(get_session)]
NowDep = Annotated[datetime, Depends(get_now)]
ClientDep = Annotated[httpx.Client, Depends(get_http_client)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


class PickIn(BaseModel):
    key: str = Field(min_length=1, max_length=60)
    label: str = Field(min_length=1, max_length=300)


@router.get("")
def get_idea(
    session: SessionDep,
    client: ClientDep,
    settings: SettingsDep,
    now: NowDep,
    exclude: Annotated[str | None, Query(max_length=60, description="Idee precedente, a ne pas reproposer")] = None,
) -> dict:
    return surprise.suggest(session, client, settings, now, exclude)


@router.post("/picks", status_code=status.HTTP_204_NO_CONTENT)
def pick_idea(body: PickIn, session: SessionDep, now: NowDep) -> None:
    """Idee retenue : elle ne sera plus proposee pendant quelques semaines."""
    surprise.pick(session, body.key, body.label, now)
