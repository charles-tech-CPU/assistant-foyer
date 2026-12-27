"""Assassin's Creed : fresque des jeux par epoque, checklists et cartes, progression commune au foyer."""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app import assassins
from app.db import get_session
from app.deps import get_now

router = APIRouter(prefix="/api/assassins", tags=["assassin's creed"])

SessionDep = Annotated[Session, Depends(get_session)]
NowDep = Annotated[datetime, Depends(get_now)]


class ProgressIn(BaseModel):
    key: str = Field(min_length=3, max_length=200)  # "<id du jeu>/<id de l'element>"
    done: bool


@router.get("")
def get_catalog(session: SessionDep) -> dict:
    """Les epoques dans l'ordre du recit, leurs jeux (checklist, carte) et ce qui est deja coche."""
    return assassins.view(session)


@router.put("/progress", responses={404: {"description": "Element inconnu"}})
def set_progress(body: ProgressIn, session: SessionDep, now: NowDep) -> dict:
    try:
        assassins.set_done(session, body.key, body.done, now)
    except KeyError as e:
        raise HTTPException(status_code=404, detail=f"Élément inconnu : {body.key}") from e
    return assassins.view(session)
