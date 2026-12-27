"""
Quiz Pokemon : modes, parties (question, reponses, indices, abandon) et scores par personne du foyer (id de
calendrier-foyer) et par mode. Le Pokedex vient de la base locale (import ponctuel depuis PokeAPI).
"""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.db import get_session
from app.deps import get_now
from app.models import QuizRound
from app.pokemon import pokedex, quiz
from app.pokemon.grid import CELLS

router = APIRouter(prefix="/api/pokemon", tags=["quiz pokemon"])

SessionDep = Annotated[Session, Depends(get_session)]
NowDep = Annotated[datetime, Depends(get_now)]

NOT_FOUND = {404: {"description": "Partie introuvable"}}
REFUSED = {409: {"description": "Partie terminee, indice indisponible ou deja pris"}}


class StartIn(BaseModel):
    person: int
    mode: str = Field(min_length=1, max_length=20)
    generation: int | None = Field(default=None, ge=1, le=20)
    type: str | None = Field(default=None, max_length=20)  # "Tout un type" : type choisi (sinon au hasard)
    # "Toute une generation" : plusieurs generations cochees, reunies dans une seule grille
    generations: list[Annotated[int, Field(ge=1, le=20)]] | None = Field(default=None, max_length=20)


class AnswerIn(BaseModel):
    answer: str = Field(max_length=100)
    cell: int | None = Field(default=None, ge=0, lt=CELLS)  # Pokemorpion : case visee, ligne par ligne


class HintIn(BaseModel):
    kind: str = Field(min_length=1, max_length=20)


def _round(session: Session, round_id: int) -> QuizRound:
    round_ = session.get(QuizRound, round_id)
    if round_ is None:
        raise HTTPException(status_code=404, detail=f"Partie introuvable : {round_id}")
    return round_


@router.get("/status")
def pokedex_status(session: SessionDep) -> dict:
    """Pokemon importes, generations disponibles, types (pour les menus)."""
    return quiz.status(session)


@router.get("/pokedex")
def pokedex_table(session: SessionDep) -> dict:
    """Le tableau de tous les Pokemon : stade, evolutions, statistiques, statut."""
    return pokedex.table(session)


@router.get("/modes")
def list_modes() -> list[dict]:
    return quiz.modes()


@router.get("/scores")
def list_scores(session: SessionDep, person: Annotated[int, Query()]) -> list[dict]:
    """Points cumules, parties jouees et meilleure partie de la personne, par mode."""
    return quiz.scores(session, person)


@router.get("/leaderboard", responses={422: {"description": "Mode inconnu"}})
def leaderboard(session: SessionDep, mode: str | None = None) -> list[dict]:
    """Classement par points de toutes les personnes du foyer, pour un mode ou tous modes confondus."""
    try:
        return quiz.leaderboard(session, mode)
    except quiz.QuizError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e


@router.post("/rounds", status_code=status.HTTP_201_CREATED, responses={422: {"description": "Partie impossible"}})
def start_round(body: StartIn, session: SessionDep, now: NowDep) -> dict:
    try:
        round_ = quiz.start(session, body.person, body.mode, now, body.generation, body.type, body.generations)
    except quiz.QuizError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    return quiz.view(session, round_)


@router.get("/rounds/{round_id}", responses=NOT_FOUND)
def get_round(round_id: int, session: SessionDep, now: NowDep) -> dict:
    round_ = _round(session, round_id)
    quiz.check_time(session, round_, now)
    return quiz.view(session, round_)


@router.post("/rounds/{round_id}/answer", responses={**NOT_FOUND, **REFUSED})
def answer_round(round_id: int, body: AnswerIn, session: SessionDep, now: NowDep) -> dict:
    round_ = _round(session, round_id)
    try:
        quiz.answer(session, round_, body.answer, now, body.cell)
    except quiz.QuizError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    return quiz.view(session, round_)


@router.post("/rounds/{round_id}/hint", responses={**NOT_FOUND, **REFUSED})
def hint_round(round_id: int, body: HintIn, session: SessionDep, now: NowDep) -> dict:
    round_ = _round(session, round_id)
    quiz.check_time(session, round_, now)
    try:
        quiz.hint(session, round_, body.kind)
    except quiz.QuizError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    return quiz.view(session, round_)


@router.post("/rounds/{round_id}/finish", responses=NOT_FOUND)
def finish_round(round_id: int, session: SessionDep, now: NowDep) -> dict:
    """Abandon, ou "j'ai fini" dans un mode liste : la reponse est devoilee."""
    round_ = _round(session, round_id)
    quiz.check_time(session, round_, now)
    quiz.give_up(session, round_, now)
    return quiz.view(session, round_)
