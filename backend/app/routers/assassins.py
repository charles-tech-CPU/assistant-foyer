"""Assassin's Creed : fresque des jeux par epoque, checklists et cartes, progression commune au foyer."""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app import assassins
from app.config import Settings, get_settings
from app.db import get_session
from app.deps import get_now

router = APIRouter(prefix="/api/assassins", tags=["assassin's creed"])

SessionDep = Annotated[Session, Depends(get_session)]
NowDep = Annotated[datetime, Depends(get_now)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


class CounterIn(BaseModel):
    key: str = Field(min_length=7, max_length=200)  # "<jeu>/<section>/<compteur>/<zone>"
    count: int | None = Field(default=None, ge=0, le=9999)
    total: int | None = Field(default=None, ge=0, le=9999)
    clear_total: bool = False  # effacer le total saisi (redevient inconnu)


class ProgressIn(BaseModel):
    key: str = Field(min_length=3, max_length=200)  # "<id du jeu>/<id de l'element>"
    done: bool


@router.get("")
def get_catalog(session: SessionDep) -> dict:
    """Les epoques dans l'ordre du recit, leurs jeux (checklist, carte) et ce qui est deja coche."""
    return assassins.view(session)


@router.put("/counter", responses={404: {"description": "Compteur inconnu"}})
def set_counter(body: CounterIn, session: SessionDep, now: NowDep) -> dict:
    """Un compteur par type et par province (collectibles, contrats...) : nombre trouve et total saisi."""
    try:
        assassins.set_counter(session, body.key, now, body.count, body.total, body.clear_total)
    except KeyError as e:
        raise HTTPException(status_code=404, detail=f"Compteur inconnu : {body.key}") from e
    return assassins.view(session)


@router.get(
    "/fresque",
    responses={404: {"description": "Fresque pas encore deposee"}, 500: {"description": "Fichier mal forme"}},
)
def get_fresque(settings: SettingsDep) -> dict:
    """La fresque chronologique personnelle : epoques, fil rouge, lignees, frise, resumes, tableaux, sources."""
    try:
        data = assassins.fresque(settings)
    except ValueError as e:
        raise HTTPException(status_code=500, detail=f"Fresque illisible : {e}") from e
    if data is None:
        raise HTTPException(status_code=404, detail="La fresque n'est pas encore déposée sur le serveur.")
    return data


@router.put("/progress", responses={404: {"description": "Element inconnu"}})
def set_progress(body: ProgressIn, session: SessionDep, now: NowDep) -> dict:
    try:
        assassins.set_done(session, body.key, body.done, now)
    except KeyError as e:
        raise HTTPException(status_code=404, detail=f"Élément inconnu : {body.key}") from e
    return assassins.view(session)
