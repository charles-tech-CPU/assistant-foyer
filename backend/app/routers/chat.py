"""
Chat avec le modele local. Tous les messages sont gardes en base ; l'ecran (et le modele) ne voient que
ceux du jour : le chat repart a zero chaque matin. Le brief du jour sert de contexte (agenda, devoirs,
resultats...) : le modele n'appelle pas lui-meme les autres applis. Une demande de musique ("mets du Stromae")
est reconnue avant le modele et repond tout de suite avec les resultats Spotify (app/music.py).
"""

import json
from datetime import datetime
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import brief as briefs
from app import llm, music
from app.config import Settings, get_settings
from app.db import get_session
from app.deps import get_http_client, get_now
from app.models import Brief, ChatMessage

router = APIRouter(prefix="/api/chat", tags=["chat"])

SessionDep = Annotated[Session, Depends(get_session)]
NowDep = Annotated[datetime, Depends(get_now)]
ClientDep = Annotated[httpx.Client, Depends(get_http_client)]
SettingsDep = Annotated[Settings, Depends(get_settings)]

# Un petit modele perd le fil sur un long historique : seuls les derniers messages du jour lui sont envoyes.
MAX_HISTORY = 12

UNAVAILABLE = {
    502: {"description": "Spotify ne repond pas (demande de musique)"},
    503: {"description": "Modele de langage indisponible, ou Spotify non configure"},
}


class QuestionIn(BaseModel):
    message: str = Field(min_length=1, max_length=2000)


class MessageOut(BaseModel):
    id: int
    role: str
    content: str
    createdAt: str
    # Resultats Spotify d'une demande de musique : nom, details, image, lien open.spotify.com.
    music: list[dict] | None = None

    @classmethod
    def of(cls, m: ChatMessage) -> "MessageOut":
        data = json.loads(m.data) if m.data else {}
        return cls(
            id=m.id,
            role=m.role,
            content=m.content,
            createdAt=m.created_at.isoformat(timespec="minutes"),
            music=data.get("music"),
        )


class ExchangeOut(BaseModel):
    question: MessageOut
    reply: MessageOut


def _today(session: Session, now: datetime) -> list[ChatMessage]:
    query = select(ChatMessage).where(ChatMessage.day == now.date()).order_by(ChatMessage.id)
    return list(session.scalars(query).all())


@router.get("")
def history(session: SessionDep, now: NowDep) -> list[MessageOut]:
    """Messages du jour seulement : ceux des jours precedents restent en base mais ne s'affichent plus."""
    return [MessageOut.of(m) for m in _today(session, now)]


@router.post("", responses=UNAVAILABLE)
def ask(body: QuestionIn, session: SessionDep, client: ClientDep, settings: SettingsDep, now: NowDep) -> ExchangeOut:
    """Pose une question (reponse en ~1 minute) ; rien n'est enregistre si le modele ne repond pas."""
    question = body.message.strip()
    request = music.parse(question)
    if request:
        return _music(session, client, settings, now, question, request)
    brief = session.get(Brief, now.date()) or briefs.generate(session, client, settings, now)
    system = (
        f"{llm.CHAT_PROMPT}\n\nNous sommes le {briefs.day_label(now.date())}, il est {now:%H:%M}.\n\n"
        + briefs.as_text(brief)
    )
    past = [{"role": m.role, "content": m.content} for m in _today(session, now)[-MAX_HISTORY:]]
    try:
        answer = llm.chat(
            client, settings, [{"role": "system", "content": system}, *past, {"role": "user", "content": question}]
        )
    except llm.LlmUnavailableError as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="L'assistant IA ne répond pas pour le moment.",
        ) from e
    return _save(session, now, question, answer)


def _save(session: Session, now: datetime, question: str, answer: str, data: dict | None = None) -> ExchangeOut:
    stamp = now.replace(tzinfo=None)
    asked = ChatMessage(day=now.date(), role="user", content=question, created_at=stamp)
    replied = ChatMessage(
        day=now.date(),
        role="assistant",
        content=answer,
        data=json.dumps(data, ensure_ascii=False) if data else None,
        created_at=stamp,
    )
    session.add_all([asked, replied])
    session.commit()
    return ExchangeOut(question=MessageOut.of(asked), reply=MessageOut.of(replied))


def _music(
    session: Session,
    client: httpx.Client,
    settings: Settings,
    now: datetime,
    question: str,
    request: music.MusicRequest,
) -> ExchangeOut:
    """Recherche Spotify ; rien n'est enregistre si Spotify n'est pas configure ou ne repond pas."""
    try:
        results = music.search(client, settings, request)
    except music.NotConfiguredError as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="La recherche Spotify n'est pas configurée (SPOTIFY_CLIENT_ID / SPOTIFY_CLIENT_SECRET).",
        ) from e
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as e:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY, detail="Spotify ne répond pas pour le moment."
        ) from e
    return _save(session, now, question, music.reply_text(request, results), {"music": results} if results else None)
