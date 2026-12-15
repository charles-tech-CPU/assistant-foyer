"""
Livres : liste de lecture par personne du foyer (a lire / en cours / lu, note sur 10). Le livre est
partage ; sa couverture est cherchee sur Open Library a l'ajout si elle n'est pas donnee.
"""

import logging
from datetime import datetime
from typing import Annotated, Literal

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import books
from app.config import Settings, get_settings
from app.db import get_session
from app.deps import get_http_client, get_now
from app.models import Book, PersonBook

LOG = logging.getLogger(__name__)
router = APIRouter(prefix="/api/books", tags=["livres"])

SessionDep = Annotated[Session, Depends(get_session)]
NowDep = Annotated[datetime, Depends(get_now)]
ClientDep = Annotated[httpx.Client, Depends(get_http_client)]
SettingsDep = Annotated[Settings, Depends(get_settings)]
PersonQuery = Annotated[int, Query(description="Personne du foyer (id de calendrier-foyer)")]

Status = Literal["A_LIRE", "EN_COURS", "LU"]
NOT_FOUND = {404: {"description": "Livre introuvable"}}


class AddIn(BaseModel):
    person: int
    title: str = Field(min_length=1, max_length=300)
    author: str | None = Field(default=None, max_length=200)
    status: Status = "A_LIRE"
    rating: int | None = Field(default=None, ge=0, le=10)
    coverUrl: str | None = Field(default=None, max_length=500)
    olKey: str | None = Field(default=None, max_length=40)


class StatusIn(BaseModel):
    person: int
    status: Status
    rating: int | None = Field(default=None, ge=0, le=10)


class EditIn(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    author: str | None = Field(default=None, max_length=200)
    coverUrl: str | None = Field(default=None, max_length=500)


def _card(book: Book, pb: PersonBook) -> dict:
    return {
        "id": book.id,
        "title": book.title,
        "author": book.author,
        "coverUrl": book.cover_url,
        "status": pb.status,
        "rating": pb.rating,
        "updatedAt": pb.updated_at.isoformat(timespec="minutes"),
    }


def _clean(text: str | None) -> str | None:
    text = (text or "").strip()
    return text or None


def _find(session: Session, book_id: int) -> Book:
    book = session.get(Book, book_id)
    if book is None:
        raise HTTPException(status_code=404, detail=f"Livre introuvable : {book_id}")
    return book


def _entry(session: Session, person: int, book_id: int) -> PersonBook | None:
    return session.scalar(select(PersonBook).where(PersonBook.person_id == person, PersonBook.book_id == book_id))


@router.get("")
def list_books(
    session: SessionDep, person: PersonQuery, state: Annotated[Status | None, Query(alias="status")] = None
) -> list[dict]:
    """Les livres d'une personne (d'un statut, ou tous), les plus recemment modifies d'abord."""
    query = (
        select(Book, PersonBook).join(PersonBook, PersonBook.book_id == Book.id).where(PersonBook.person_id == person)
    )
    if state:
        query = query.where(PersonBook.status == state)
    rows = session.execute(query.order_by(PersonBook.updated_at.desc(), Book.title)).all()
    return [_card(b, pb) for b, pb in rows]


@router.get("/search", responses={502: {"description": "Open Library ne repond pas"}})
def search_books(
    q: Annotated[str, Query(min_length=2, max_length=200)], client: ClientDep, settings: SettingsDep
) -> list[dict]:
    """Recherche Open Library : titre, auteur, annee et couverture, pour pre-remplir l'ajout."""
    try:
        return books.search(client, settings.openlibrary_url, q)
    except (httpx.HTTPError, ValueError) as e:
        raise HTTPException(status_code=502, detail="Open Library ne répond pas, ajoute le livre à la main.") from e


@router.get("/recommendations", responses={502: {"description": "Open Library ne repond pas"}})
def recommendations(
    session: SessionDep, client: ClientDep, settings: SettingsDep, now: NowDep, person: PersonQuery
) -> dict:
    """
    Livres a decouvrir pour cette personne, d'apres ses livres lus / en cours et ses notes (sujets et
    auteurs aimes sur Open Library). Les gouts de chacun restent separes.
    """
    rows = session.execute(
        select(Book, PersonBook).join(PersonBook, PersonBook.book_id == Book.id).where(PersonBook.person_id == person)
    ).all()
    read = [
        {"title": b.title, "author": b.author, "rating": pb.rating, "status": pb.status, "olKey": b.ol_key}
        for b, pb in rows
    ]
    try:
        return books.recommend(client, settings.openlibrary_url, person, read, now.date())
    except (httpx.HTTPError, ValueError) as e:
        raise HTTPException(status_code=502, detail="Open Library ne répond pas, réessaie plus tard.") from e


@router.post("", status_code=status.HTTP_201_CREATED)
def add_book(body: AddIn, session: SessionDep, client: ClientDep, settings: SettingsDep, now: NowDep) -> dict:
    """
    Ajoute un livre a la liste d'une personne. Livre deja connu (meme oeuvre Open Library, ou meme titre et
    auteur) : il est reutilise. Sans couverture donnee, elle est cherchee sur Open Library (si possible).
    """
    title, author = body.title.strip(), _clean(body.author)
    book = _existing(session, body.olKey, title, author)
    if book is None:
        cover, key = _clean(body.coverUrl), body.olKey
        if not cover:
            try:
                found = books.find_cover(client, settings.openlibrary_url, title, author)
            except (httpx.HTTPError, ValueError) as e:
                LOG.warning("Couverture Open Library indisponible : %s", e)
                found = None
            if found:
                cover, key = found["coverUrl"], key or found["olKey"]
        book = Book(title=title, author=author, cover_url=cover, ol_key=key, created_at=now.replace(tzinfo=None))
        session.add(book)
        session.flush()
    entry = _entry(session, body.person, book.id) or PersonBook(person_id=body.person, book_id=book.id)
    entry.status, entry.rating, entry.updated_at = body.status, body.rating, now.replace(tzinfo=None)
    session.add(entry)
    session.commit()
    return _card(book, entry)


def _existing(session: Session, ol_key: str | None, title: str, author: str | None) -> Book | None:
    if ol_key:
        book = session.scalar(select(Book).where(Book.ol_key == ol_key))
        if book:
            return book
    query = select(Book).where(func.lower(Book.title) == title.lower())
    query = query.where(func.lower(Book.author) == author.lower()) if author else query.where(Book.author.is_(None))
    return session.scalars(query).first()


@router.put("/{book_id}/status", responses=NOT_FOUND)
def put_status(book_id: int, body: StatusIn, session: SessionDep, now: NowDep) -> dict:
    """Statut et note de la personne (le livre est ajoute a sa liste s'il n'y etait pas)."""
    book = _find(session, book_id)
    entry = _entry(session, body.person, book_id) or PersonBook(person_id=body.person, book_id=book_id)
    entry.status, entry.rating, entry.updated_at = body.status, body.rating, now.replace(tzinfo=None)
    session.add(entry)
    session.commit()
    return _card(book, entry)


@router.patch("/{book_id}", responses=NOT_FOUND)
def edit_book(book_id: int, body: EditIn, session: SessionDep) -> dict:
    """Corrige le titre, l'auteur ou la couverture (adresse d'une image), pour tout le foyer."""
    book = _find(session, book_id)
    book.title, book.author, book.cover_url = body.title.strip(), _clean(body.author), _clean(body.coverUrl)
    session.commit()
    return {"id": book.id, "title": book.title, "author": book.author, "coverUrl": book.cover_url}


@router.delete("/{book_id}", status_code=status.HTTP_204_NO_CONTENT, responses=NOT_FOUND)
def remove_book(book_id: int, session: SessionDep, person: PersonQuery) -> None:
    """Retire le livre de la liste de la personne ; le livre disparait quand plus personne ne l'a."""
    book = _find(session, book_id)
    entry = _entry(session, person, book_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="Ce livre n'est pas dans ta liste.")
    session.delete(entry)
    session.flush()
    if not session.scalar(select(func.count()).select_from(PersonBook).where(PersonBook.book_id == book_id)):
        session.delete(book)
    session.commit()
