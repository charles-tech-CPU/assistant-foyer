"""Devoirs : saisie le soir, case "fait", liste a venir."""

from datetime import date, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_session
from app.deps import get_now
from app.models import Homework

NOT_FOUND = {404: {"description": "Devoir introuvable"}}

router = APIRouter(prefix="/api/homework", tags=["devoirs"])

SessionDep = Annotated[Session, Depends(get_session)]
NowDep = Annotated[datetime, Depends(get_now)]


class HomeworkIn(BaseModel):
    subject: str = Field(min_length=1, max_length=60)
    description: str = Field(min_length=1, max_length=2000)
    dueDate: date


class HomeworkPatch(BaseModel):
    done: bool


class HomeworkOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    subject: str
    description: str
    dueDate: date
    done: bool

    @classmethod
    def of(cls, h: Homework) -> "HomeworkOut":
        return cls(id=h.id, subject=h.subject, description=h.description, dueDate=h.due_date, done=h.done)


@router.get("")
def list_homework(
    session: SessionDep, now: NowDep, include_past: Annotated[bool, Query(alias="includePast")] = False
) -> list[HomeworkOut]:
    """A venir (et en retard non faits) ; includePast=true ajoute les anciens devoirs faits."""
    query = select(Homework).order_by(Homework.due_date, Homework.subject)
    if not include_past:
        query = query.where((Homework.due_date >= now.date()) | Homework.done.is_(False))
    return [HomeworkOut.of(h) for h in session.scalars(query).all()]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_homework(body: HomeworkIn, session: SessionDep, now: NowDep) -> HomeworkOut:
    h = Homework(
        subject=body.subject.strip(),
        description=body.description.strip(),
        due_date=body.dueDate,
        done=False,
        created_at=now.replace(tzinfo=None),
    )
    session.add(h)
    session.commit()
    return HomeworkOut.of(h)


@router.put("/{homework_id}", responses=NOT_FOUND)
def update_homework(homework_id: int, body: HomeworkIn, session: SessionDep) -> HomeworkOut:
    h = _find(session, homework_id)
    h.subject = body.subject.strip()
    h.description = body.description.strip()
    h.due_date = body.dueDate
    session.commit()
    return HomeworkOut.of(h)


@router.patch("/{homework_id}", responses=NOT_FOUND)
def mark_homework(homework_id: int, body: HomeworkPatch, session: SessionDep) -> HomeworkOut:
    h = _find(session, homework_id)
    h.done = body.done
    session.commit()
    return HomeworkOut.of(h)


@router.delete("/{homework_id}", status_code=status.HTTP_204_NO_CONTENT, responses=NOT_FOUND)
def delete_homework(homework_id: int, session: SessionDep) -> None:
    session.delete(_find(session, homework_id))
    session.commit()


def _find(session: Session, homework_id: int) -> Homework:
    h = session.get(Homework, homework_id)
    if h is None:
        raise HTTPException(status_code=404, detail=f"Devoir introuvable : {homework_id}")
    return h
