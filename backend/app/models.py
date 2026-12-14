"""Tables de l'assistant : devoirs, liste a regarder, briefs prepares, historique du chat."""

from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class Homework(Base):
    """Un devoir saisi le soir : matiere, consigne, date de rendu, fait ou non."""

    __tablename__ = "homework"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    subject: Mapped[str] = mapped_column(String(60))
    description: Mapped[str] = mapped_column(Text)
    due_date: Mapped[date] = mapped_column(Date, index=True)
    done: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime)


class WatchItem(Base):
    """Une serie ou un film a regarder ; vu = plus propose dans le brief."""

    __tablename__ = "watch_item"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(150))
    kind: Mapped[str] = mapped_column(String(10))  # SERIE ou FILM
    watched: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime)


class Brief(Base):
    """Brief d'un jour, tel qu'il a ete prepare (sections en JSON)."""

    __tablename__ = "brief"

    day: Mapped[date] = mapped_column(Date, primary_key=True)
    generated_at: Mapped[datetime] = mapped_column(DateTime)
    content: Mapped[str] = mapped_column(Text)
    # Introduction redigee par le modele local ; vide si Ollama n'a pas repondu.
    # (Mapped[str] + nullable : SQLAlchemy 2.0.36 ne lit pas "str | None" sous Python 3.14.)
    intro: Mapped[str] = mapped_column(Text, nullable=True)


class ChatMessage(Base):
    """Un message du chat : tout est garde en base, l'ecran n'affiche que ceux du jour."""

    __tablename__ = "chat_message"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    day: Mapped[date] = mapped_column(Date, index=True)
    role: Mapped[str] = mapped_column(String(10))  # user ou assistant
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime)
