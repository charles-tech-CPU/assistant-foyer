"""
Chat avec le modele local. Tous les messages sont gardes en base ; l'ecran (et le modele) ne voient que
ceux du jour : le chat repart a zero chaque matin. Le brief du jour sert de contexte (agenda, devoirs,
resultats...) : le modele n'appelle pas lui-meme les autres applis.
"""

from datetime import datetime
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import brief as briefs
from app import llm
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

UNAVAILABLE = {503: {"description": "Modele de langage indisponible"}}


class QuestionIn(BaseModel):
    message: str = Field(min_length=1, max_length=2000)


class MessageOut(BaseModel):
    id: int
    role: str
    content: str
    createdAt: str

    @classmethod
    def of(cls, m: ChatMessage) -> "MessageOut":
        return cls(id=m.id, role=m.role, content=m.content, createdAt=m.created_at.isoformat(timespec="minutes"))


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
    brief = session.get(Brief, now.date()) or briefs.generate(session, client, settings, now)
    system = (
        f"{llm.CHAT_PROMPT}\n\nNous sommes le {briefs.day_label(now.date())}, il est {now:%H:%M}.\n\n"
        + briefs.as_text(brief)
    )
    past = [{"role": m.role, "content": m.content} for m in _today(session, now)[-MAX_HISTORY:]]
    question = body.message.strip()
    try:
        answer = llm.chat(
            client, settings, [{"role": "system", "content": system}, *past, {"role": "user", "content": question}]
        )
    except llm.LlmUnavailableError as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="L'assistant IA ne répond pas pour le moment.",
        ) from e
    asked = ChatMessage(day=now.date(), role="user", content=question, created_at=now.replace(tzinfo=None))
    replied = ChatMessage(day=now.date(), role="assistant", content=answer, created_at=now.replace(tzinfo=None))
    session.add_all([asked, replied])
    session.commit()
    return ExchangeOut(question=MessageOut.of(asked), reply=MessageOut.of(replied))
