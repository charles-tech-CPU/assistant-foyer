"""
Tri des mails Gmail : connexion OAuth, etat, tri a la demande, file des mails a valider.
Sans GMAIL_CLIENT_ID / GMAIL_CLIENT_SECRET / GMAIL_REDIRECT_URI : {"configured": false} et rien d'autre.
"""

from datetime import datetime
from typing import Annotated, Literal
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app import gmail
from app.config import Settings, get_settings
from app.db import get_session
from app.deps import get_http_client, get_now
from app.models import GmailMail

router = APIRouter(prefix="/api/gmail", tags=["gmail"])

SessionDep = Annotated[Session, Depends(get_session)]
NowDep = Annotated[datetime, Depends(get_now)]
ClientDep = Annotated[httpx.Client, Depends(get_http_client)]
SettingsDep = Annotated[Settings, Depends(get_settings)]

NOT_CONFIGURED = "Gmail n'est pas configure sur le serveur (GMAIL_CLIENT_ID, GMAIL_CLIENT_SECRET, GMAIL_REDIRECT_URI)."


class DecisionIn(BaseModel):
    # label : etiquette existante ou nouvelle ; leave : laisser le mail tel quel dans la boite de reception.
    action: Literal["label", "leave"]
    label: str | None = Field(default=None, max_length=200)


def _require_configured(settings: Settings) -> None:
    if not gmail.configured(settings):
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=NOT_CONFIGURED)


def _return_page(settings: Settings, return_to: str | None) -> str:
    """Page du frontend ou revenir : seulement une origine autorisee (CORS), sinon la page Mails de la premiere."""
    origins = settings.split(settings.cors_allowed_origins)
    if return_to and any(return_to == o or return_to.startswith(f"{o}/") for o in origins):
        return return_to
    return f"{origins[0]}/mails" if origins else "/"


def _with_result(url: str, result: str) -> str:
    return f"{url}{'&' if '?' in url else '?'}{urlencode({'gmail': result})}"


@router.get("/status")
def get_status(session: SessionDep, settings: SettingsDep) -> dict:
    """Configure, connecte (adresse), erreur d'autorisation, nombre de mails a valider, dernier tri."""
    return gmail.status(session, settings)


@router.get("/oauth/start", responses={503: {"description": "Non configure"}})
def oauth_start(settings: SettingsDep, return_to: Annotated[str | None, Query(alias="returnTo")] = None):
    """Redirige vers l'ecran de consentement Google (acces hors ligne, consentement redemande)."""
    _require_configured(settings)
    return RedirectResponse(gmail.authorization_url(settings, _return_page(settings, return_to)), status_code=302)


@router.get("/oauth/callback", responses={400: {"description": "Lien expire ou invalide"}})
def oauth_callback(
    session: SessionDep,
    client: ClientDep,
    settings: SettingsDep,
    now: NowDep,
    state: str | None = None,
    code: str | None = None,
    error: str | None = None,
):
    """Retour de Google : echange du code, refresh token garde en base, puis retour a la page Mails."""
    _require_configured(settings)
    page = gmail.take_state(state)
    if page is None:
        raise HTTPException(status_code=400, detail="Lien de connexion expire ou invalide : recommencer.")
    if error or not code:
        return RedirectResponse(_with_result(page, "refuse"), status_code=302)
    try:
        gmail.finish_authorization(session, client, settings, code, now)
    except (gmail.GmailError, httpx.HTTPError, ValueError, KeyError) as e:
        gmail.LOG.warning("Connexion Gmail echouee : %s", e if isinstance(e, gmail.GmailError) else type(e).__name__)
        return RedirectResponse(_with_result(page, "erreur"), status_code=302)
    return RedirectResponse(_with_result(page, "connecte"), status_code=302)


@router.delete("/connection", status_code=status.HTTP_204_NO_CONTENT)
def disconnect(session: SessionDep, client: ClientDep) -> None:
    """Deconnecte Gmail (autorisation retiree chez Google)."""
    gmail.disconnect(session, client)


@router.post("/sort", responses={409: {"description": "Tri deja en cours"}, 503: {"description": "Non configure"}})
def sort_now(session: SessionDep, client: ClientDep, settings: SettingsDep, now: NowDep) -> dict:
    """Trie les nouveaux mails tout de suite (sinon chaque matin a GMAIL_SORT_TIME) : plusieurs minutes possibles."""
    _require_configured(settings)
    try:
        return gmail.sort_mails(session, client, settings, now)
    except gmail.AlreadyRunningError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e


@router.get(
    "/labels", responses={409: {"description": "Gmail non connecte"}, 502: {"description": "Gmail injoignable"}}
)
def labels(session: SessionDep, client: ClientDep, settings: SettingsDep) -> list[str]:
    """Noms des etiquettes creees dans Gmail (pour le choix manuel)."""
    _require_configured(settings)
    try:
        return [lb["name"] for lb in gmail.user_labels(session, client, settings)]
    except gmail.NotConnectedError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    except (gmail.GmailError, httpx.HTTPError) as e:
        raise HTTPException(status_code=502, detail="Gmail ne repond pas pour le moment.") from e


@router.get("/pending")
def pending(session: SessionDep) -> list[dict]:
    """Mails a valider, les plus recents d'abord, avec les suggestions de l'IA."""
    return [gmail.mail_to_dict(m) for m in gmail.pending_mails(session)]


@router.get("/history")
def history(
    session: SessionDep,
    q: Annotated[str | None, Query(max_length=200)] = None,
    limit: Annotated[int, Query(ge=1, le=gmail.HISTORY_MAX_PAGE)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict:
    """Historique des mails traites (expediteur, objet, etiquette, date), les plus recents d'abord ; q : recherche."""
    return gmail.history(session, q, limit, offset)


@router.post(
    "/pending/{mail_id}",
    responses={
        404: {"description": "Mail inconnu"},
        409: {"description": "Deja traite ou Gmail non connecte"},
        422: {"description": "Etiquette invalide"},
        502: {"description": "Gmail injoignable"},
    },
)
def decide(
    mail_id: int, body: DecisionIn, session: SessionDep, client: ClientDep, settings: SettingsDep, now: NowDep
) -> dict:
    """Range le mail dans l'etiquette choisie (creee si besoin), ou le laisse tel quel."""
    mail = session.get(GmailMail, mail_id)
    if mail is None:
        raise HTTPException(status_code=404, detail=f"Mail inconnu : {mail_id}")
    if mail.status != gmail.PENDING:
        raise HTTPException(status_code=409, detail="Ce mail n'est plus en attente.")
    if body.action == "leave":
        return gmail.mail_to_dict(gmail.leave(session, mail))
    _require_configured(settings)
    try:
        return gmail.mail_to_dict(gmail.validate(session, client, settings, mail, body.label or "", now))
    except gmail.NotConnectedError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 404:
            gmail.leave(session, mail)  # supprime dans Gmail : plus rien a ranger
            raise HTTPException(status_code=409, detail="Ce mail n'existe plus dans Gmail.") from e
        raise HTTPException(status_code=502, detail="Gmail a refuse le classement.") from e
    except (gmail.GmailError, httpx.HTTPError) as e:
        raise HTTPException(status_code=502, detail="Gmail ne repond pas pour le moment.") from e
