"""« L'aventure dont tu es le heros » de l'enfant : histoires disponibles, partie en cours, choix et jets de de."""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db import get_session
from app.deps import get_now
from app.learning import adventure

router = APIRouter(prefix="/api/learning/adventures", tags=["apprentissage (aventure)"])

SessionDep = Annotated[Session, Depends(get_session)]
NowDep = Annotated[datetime, Depends(get_now)]
SettingsDep = Annotated[Settings, Depends(get_settings)]
NOT_FOUND = {404: {"description": "Histoire inconnue ou pas commencee"}}
REFUSED = {422: {"description": "Donnees refusees"}}


class StartIn(BaseModel):
    stats: dict[str, int] = Field(max_length=10)


class AdvanceIn(BaseModel):
    node: str = Field(max_length=100)  # chapitre affiche : evite d'avancer deux fois
    choice: int | None = None


def _call(action):
    try:
        return action()
    except adventure.AdventureNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except adventure.AdventureError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e


@router.get("")
def adventures(session: SessionDep, settings: SettingsDep) -> dict:
    """Les histoires, et les fichiers illisibles (problems) pour pouvoir les corriger."""
    return adventure.overview(session, settings)


@router.get("/{key}", responses=NOT_FOUND)
def one(key: str, session: SessionDep, settings: SettingsDep) -> dict:
    return _call(lambda: adventure.view(session, settings, key))


@router.post("/{key}/start", responses={**NOT_FOUND, **REFUSED})
def start(key: str, body: StartIn, session: SessionDep, settings: SettingsDep, now: NowDep) -> dict:
    """Commence (ou recommence) l'histoire avec les points repartis."""
    return _call(lambda: adventure.start(session, settings, key, body.stats, now))


@router.delete("/{key}/game", responses=NOT_FOUND)
def reset(key: str, session: SessionDep, settings: SettingsDep) -> dict:
    """Efface la partie en cours (ou finie) de cette histoire, et elle seule."""
    return _call(lambda: adventure.reset(session, settings, key))


@router.post("/{key}/advance", responses={**NOT_FOUND, **REFUSED})
def advance(key: str, body: AdvanceIn, session: SessionDep, settings: SettingsDep, now: NowDep) -> dict:
    """Fait un choix (jet de de compris) ou passe a la suite."""
    return _call(lambda: adventure.advance(session, settings, key, body.node, body.choice, now))
