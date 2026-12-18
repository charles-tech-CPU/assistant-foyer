"""
Apprentissage (langues, bureautique) : matieres, lecons et exercices corriges, progression par personne
du foyer (id de calendrier-foyer). Le contenu est dans le code (app/learning/content).
"""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db import get_session
from app.deps import get_now
from app.learning import corrections, engine

router = APIRouter(prefix="/api/learning", tags=["apprentissage"])

SessionDep = Annotated[Session, Depends(get_session)]
NowDep = Annotated[datetime, Depends(get_now)]
PersonDep = Annotated[int, Query()]
SettingsDep = Annotated[Settings, Depends(get_settings)]
TextQuery = Annotated[str | None, Query(max_length=corrections.TEXT_MAX_LENGTH)]

NOT_FOUND = {404: {"description": "Matiere ou lecon inconnue"}}
LOCKED = {409: {"description": "Niveau pas encore ouvert pour cette personne"}}


class AnswersIn(BaseModel):
    person: int
    answers: list[Annotated[str, Field(max_length=200)]] = Field(max_length=100)


def _call(action):
    try:
        return action()
    except engine.LearningError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except engine.LockedError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e


@router.get("/subjects")
def list_subjects(session: SessionDep, person: PersonDep) -> list[dict]:
    """Matieres par categorie (Langues, Bureautique) avec la progression de la personne."""
    return engine.subjects(session, person)


@router.get("/subjects/{subject}", responses=NOT_FOUND)
def get_subject(subject: str, session: SessionDep, person: PersonDep) -> dict:
    """Niveaux et lecons, ouverts ou non, avec les scores de la personne."""
    return _call(lambda: engine.subject_detail(session, subject, person))


@router.get("/subjects/{subject}/lessons/{lesson}", responses={**NOT_FOUND, **LOCKED})
def get_lesson(subject: str, lesson: str, session: SessionDep, person: PersonDep) -> dict:
    """La lecon et son exercice (sans les reponses)."""
    return _call(lambda: engine.lesson_view(session, subject, lesson, person))


@router.post("/subjects/{subject}/lessons/{lesson}/answers", responses={**NOT_FOUND, **LOCKED})
def answer_lesson(subject: str, lesson: str, body: AnswersIn, session: SessionDep, now: NowDep) -> dict:
    """Corrige l'exercice (une reponse par question, dans l'ordre) et enregistre la progression."""
    return _call(lambda: engine.submit(session, subject, lesson, body.person, body.answers, now))


@router.post(
    "/subjects/{subject}/lessons/{lesson}/phrases/{phrase}/correction",
    status_code=status.HTTP_201_CREATED,
    responses={**NOT_FOUND, **LOCKED, 422: {"description": "Correction refusee (audio manquant, format...)"}},
)
async def correct_phrase(
    subject: str,
    lesson: str,
    phrase: str,
    request: Request,
    session: SessionDep,
    settings: SettingsDep,
    now: NowDep,
    person: PersonDep,
    fr: TextQuery = None,
    target: TextQuery = None,
) -> dict:
    """
    Correction d'une phrase par une locutrice native : corps de la requete = l'enregistrement audio (type dans
    Content-Type, obligatoire la premiere fois), fr / target = textes corriges (facultatifs). Renvoie la lecon.
    """
    content = await request.body()

    def save():
        found = engine.subject_of(subject)
        try:
            corrections.save(
                session,
                settings,
                found,
                engine.lesson_of(found, lesson),
                phrase,
                fr,
                target,
                content,
                request.headers.get("content-type", ""),
                now,
            )
        except LookupError as e:
            raise engine.LearningError(str(e)) from e
        return engine.lesson_view(session, subject, lesson, person)

    try:
        return _call(save)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e


@router.get("/phrases/{phrase}/audio", responses={404: {"description": "Pas d'enregistrement"}})
def phrase_audio(phrase: str, session: SessionDep, settings: SettingsDep) -> FileResponse:
    """L'enregistrement de la phrase corrigee."""
    row = corrections.by_key(session, [phrase]).get(phrase)
    path = corrections.audio_file(settings, row)
    if path is None:
        raise HTTPException(status_code=404, detail="Pas d'enregistrement pour cette phrase.")
    return FileResponse(path, media_type=row.audio_type or "application/octet-stream")
