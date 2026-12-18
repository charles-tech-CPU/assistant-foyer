"""
Parcours personnalise de l'enfant (CHILD_NAME) dans Apprendre : sons etudies (modifiables depuis la page),
seance du jour en blocs, series d'entrainement libre, correction et suivi.
"""

from datetime import datetime, time, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db import get_session
from app.deps import get_now
from app.learning import child, child_session, child_speed

router = APIRouter(prefix="/api/learning/child", tags=["apprentissage (parcours de l'enfant)"])

SessionDep = Annotated[Session, Depends(get_session)]
NowDep = Annotated[datetime, Depends(get_now)]
SettingsDep = Annotated[Settings, Depends(get_settings)]
NOT_FOUND = {404: {"description": "Son ou seance introuvable"}}
REFUSED = {422: {"description": "Donnees refusees"}}


class SoundIn(BaseModel):
    grapheme: str = Field(max_length=20)
    syllables: str = Field(default="", max_length=2000)
    words: str = Field(default="", max_length=4000)
    sentences: str = Field(default="", max_length=4000)


class AnswerIn(BaseModel):
    subject: Literal["francais", "maths"]
    kind: str = Field(max_length=30)
    data: dict
    answer: str = Field(default="", max_length=300)
    known: bool | None = None  # lecture : auto-evaluation ("je sais lire" / "pas encore")
    durationMs: int | None = Field(default=None, ge=0)  # temps de reponse ; vide si la mesure n'est pas valable
    sessionId: int | None = None  # exercice de la seance du jour, et sa place dans la seance
    position: int | None = None


def _call(action):
    try:
        return action()
    except child.NotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except child.ChildError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e


@router.get("")
def overview(session: SessionDep, settings: SettingsDep, now: NowDep) -> dict:
    """Prenom (CHILD_NAME), sons vus, exercices de la semaine et de la semaine passee."""
    child.ensure_seed(session, now)
    monday = datetime.combine(now.date() - timedelta(days=now.weekday()), time())
    return {
        "name": settings.child_name.strip() or None,
        "sounds": [child.sound_dict(s) for s in child.sounds(session)],
        "toolWords": list(child.TOOL_WORDS),
        "week": child.stats(session, monday, monday + timedelta(days=7)),
        # Lecture : mots lus et progres de vitesse (jamais une baisse).
        "reading": child_speed.progress(session, monday),
    }


@router.post("/sounds", status_code=status.HTTP_201_CREATED, responses=REFUSED)
def add_sound(body: SoundIn, session: SessionDep, now: NowDep) -> dict:
    """Nouveau son vu a l'ecole : il entre aussitot dans les exercices (et revient plus souvent au debut)."""
    child.ensure_seed(session, now)
    return _call(lambda: child.save_sound(session, body.model_dump(), now))


@router.put("/sounds/{sound_id}", responses={**NOT_FOUND, **REFUSED})
def update_sound(sound_id: int, body: SoundIn, session: SessionDep, now: NowDep) -> dict:
    return _call(lambda: child.save_sound(session, body.model_dump(), now, sound_id))


@router.delete("/sounds/{sound_id}", status_code=status.HTTP_204_NO_CONTENT, responses=NOT_FOUND)
def remove_sound(sound_id: int, session: SessionDep) -> None:
    _call(lambda: child.delete_sound(session, sound_id))


@router.get("/exercises", responses=REFUSED)
def exercises(
    session: SessionDep,
    now: NowDep,
    subject: Annotated[Literal["francais", "maths"], Query()],
    seed: Annotated[int | None, Query()] = None,
) -> list[dict]:
    """Une serie de 10 exercices, tiree du contenu vu, en insistant sur ce qui a ete rate recemment."""
    child.ensure_seed(session, now)
    return _call(lambda: child.series(session, subject, now, seed))


@router.get("/session")
def current_session(session: SessionDep, now: NowDep) -> dict:
    """La seance du jour (preparee au premier appel) : 4 blocs dans l'ordre, et ou elle en est."""
    child.ensure_seed(session, now)
    return child_session.current(session, now)


@router.post("/session", status_code=status.HTTP_201_CREATED)
def another_session(session: SessionDep, now: NowDep) -> dict:
    """Une autre seance dans la journee, une fois la precedente finie (sinon : celle en cours)."""
    child.ensure_seed(session, now)
    return child_session.another(session, now)


@router.post("/answers", responses={**NOT_FOUND, **REFUSED})
def answer(body: AnswerIn, session: SessionDep, now: NowDep) -> dict:
    """Corrige une reponse et la garde pour le suivi (page Progres)."""
    return _call(lambda: child.answer(session, body.model_dump(), now))
