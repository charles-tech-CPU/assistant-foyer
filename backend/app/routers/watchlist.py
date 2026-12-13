"""Series et films a regarder : liste maintenue a la main, une suggestion par jour dans le brief."""

from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_session
from app.deps import get_now
from app.models import WatchItem
from app.sources.local import watch_suggestion

NOT_FOUND = {404: {"description": "Element introuvable"}}

router = APIRouter(prefix="/api/watchlist", tags=["a regarder"])

SessionDep = Annotated[Session, Depends(get_session)]
NowDep = Annotated[datetime, Depends(get_now)]


class WatchIn(BaseModel):
    title: str = Field(min_length=1, max_length=150)
    kind: Literal["SERIE", "FILM"]


class WatchPatch(BaseModel):
    watched: bool


class WatchOut(BaseModel):
    id: int
    title: str
    kind: str
    watched: bool
    suggested: bool = False

    @classmethod
    def of(cls, w: WatchItem, suggested: bool = False) -> "WatchOut":
        return cls(id=w.id, title=w.title, kind=w.kind, watched=w.watched, suggested=suggested)


@router.get("")
def list_watch(session: SessionDep, now: NowDep) -> list[WatchOut]:
    """Pas encore vus d'abord, puis deja vus ; la suggestion du jour est signalee."""
    suggestion = watch_suggestion(session, now.date())
    items = session.scalars(select(WatchItem).order_by(WatchItem.watched, WatchItem.title)).all()
    return [WatchOut.of(w, suggestion is not None and w.id == suggestion.id) for w in items]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_watch(body: WatchIn, session: SessionDep, now: NowDep) -> WatchOut:
    w = WatchItem(title=body.title.strip(), kind=body.kind, watched=False, created_at=now.replace(tzinfo=None))
    session.add(w)
    session.commit()
    return WatchOut.of(w)


@router.patch("/{item_id}", responses=NOT_FOUND)
def mark_watch(item_id: int, body: WatchPatch, session: SessionDep) -> WatchOut:
    w = _find(session, item_id)
    w.watched = body.watched
    session.commit()
    return WatchOut.of(w)


@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT, responses=NOT_FOUND)
def delete_watch(item_id: int, session: SessionDep) -> None:
    session.delete(_find(session, item_id))
    session.commit()


def _find(session: Session, item_id: int) -> WatchItem:
    w = session.get(WatchItem, item_id)
    if w is None:
        raise HTTPException(status_code=404, detail=f"Element introuvable : {item_id}")
    return w
