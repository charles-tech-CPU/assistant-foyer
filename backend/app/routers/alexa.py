"""
Requetes du skill Alexa "assistant maison". Seule route exposee sur Internet (Tailscale Funnel) : elle n'accepte
que les requetes signees par Amazon pour ce skill.
"""

import logging
from datetime import date, datetime, time
from functools import partial
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app import alexa, budget, child_today, foot, tennis
from app.config import Settings, get_settings
from app.db import get_session
from app.deps import get_http_client, get_now
from app.dictation import default_end
from app.media import voice
from app.routers import calendar
from app.routers.progress import child_person

log = logging.getLogger(__name__)
router = APIRouter(tags=["alexa"])

# Alexa abandonne au bout de 8 s : mieux vaut annoncer avant que l'appli interrogee ne repond pas.
APP_TIMEOUT_SECONDS = 3.0


async def raw_body(request: Request) -> bytes:
    """Corps exact de la requete : la signature porte sur ces octets."""
    return await request.body()


def get_signature_verifier() -> alexa.AbstractVerifier:
    return alexa.signature_verifier


@router.post("/api/alexa", responses={400: {"description": "Requete qui ne vient pas d'Alexa pour ce skill"}})
def receive(
    request: Request,
    body: Annotated[bytes, Depends(raw_body)],
    signature: Annotated[alexa.AbstractVerifier, Depends(get_signature_verifier)],
    session: Annotated[Session, Depends(get_session)],
    client: Annotated[httpx.Client, Depends(get_http_client)],
    settings: Annotated[Settings, Depends(get_settings)],
    now: Annotated[datetime, Depends(get_now)],
) -> dict:
    client.timeout = APP_TIMEOUT_SECONDS

    def add_event(title: str, day: date, start: time | None, yearly: bool) -> bool:
        # Sans personne : evenement de toute la famille.
        event = calendar.EventIn(
            title=title, date=day, startTime=start, endTime=default_end(start) if start else None, yearly=yearly
        )
        try:
            calendar.add_event(event, session, client, settings, now)
        except HTTPException:
            return False
        return True

    add_expense = partial(budget.add_expense, client, settings.budget_url, now.date())
    tennis_last = ("tennis", partial(tennis.last_match, client, settings.tennis_url))
    tennis_next = ("tennis", partial(tennis.next_match, client, settings.tennis_url))
    foot_last = ("foot", partial(foot.last_match, client, settings.football_url, now.date()))
    foot_next = ("foot", partial(foot.next_match, client, settings.football_url, now.date()))
    player_answers = {
        "DernierMatchJoueurIntent": [tennis_last, foot_last],
        "ProchainMatchJoueurIntent": [tennis_next, foot_next],
    }
    team_answers = {
        "DernierMatchEquipeIntent": [foot_last, tennis_last],
        "ProchainMatchEquipeIntent": [foot_next, tennis_next],
    }

    def child_summary() -> str:
        try:
            person = child_person(client, settings)["id"]
        except HTTPException:  # calendrier en panne ou enfant non configure : le reste se dit quand meme
            person = None
        return child_today.summary(session, settings, person, now)

    me = (session, client, settings, settings.alexa_person_id, now)
    others = [
        alexa.ChildTodayHandler(child_summary),
        alexa.TitleHandler(
            {
                "MarquerFilmVuIntent": partial(voice.mark_film_seen, *me),
                "AjouterFilmAVoirIntent": partial(voice.add_to_watch, *me, "FILM"),
                "AjouterSerieAVoirIntent": partial(voice.add_to_watch, *me, "SERIE"),
            }
        ),
        alexa.QuestionHandler("joueur", alexa.TENNIS_EXAMPLE, player_answers),
        alexa.QuestionHandler("equipe", alexa.FOOT_EXAMPLE, team_answers),
    ]
    handler = alexa.build_handler(settings.alexa_skill_id, signature, add_event, add_expense, others, now)
    try:
        return handler.verify_request_and_dispatch(dict(request.headers), body.decode("utf-8"))
    except Exception as e:
        # Les erreurs de nos reponses sont deja traitees par ErrorHandler : ici, la requete est illisible ou refusee
        # (le SDK ne leve pas toujours sa propre exception : base64 invalide, certificat introuvable...).
        log.warning("Alexa : requete refusee (%s : %s)", type(e).__name__, e)
        raise HTTPException(status_code=400, detail="Requête Alexa refusée.") from e
