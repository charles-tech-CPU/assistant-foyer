"""
Recherche d'emploi (onglet /emploi) : offres recopiees des deux Google Sheets (QSE, autre secteur), statut et notes
locaux, CV. Non configure (ni Drive, ni JOBSEARCH_SHEET_URL) : tout repond proprement ({"configured": false},
liste vide).
"""

import mimetypes
from datetime import datetime
from typing import Annotated, Literal

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app import jobsearch
from app.config import Settings, get_settings
from app.db import get_session
from app.deps import get_http_client, get_now
from app.models import JobOffer

router = APIRouter(prefix="/api/jobsearch", tags=["recherche d'emploi"])

SessionDep = Annotated[Session, Depends(get_session)]
NowDep = Annotated[datetime, Depends(get_now)]
ClientDep = Annotated[httpx.Client, Depends(get_http_client)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


class LocalIn(BaseModel):
    # Champs absents = inchanges ; "" ou null = vider.
    localStatus: Literal[(*jobsearch.LOCAL_STATUSES, "")] | None = None  # "" ou null : a postuler (par defaut)
    localNotes: str | None = Field(default=None, max_length=5000)


@router.get("/status")
def get_status(session: SessionDep, settings: SettingsDep) -> dict:
    """Configure ou non, derniere synchro, nombre d'offres."""
    return jobsearch.status(session, settings)


@router.post("/sync")
def sync_now(session: SessionDep, client: ClientDep, settings: SettingsDep, now: NowDep) -> dict:
    """Relit les Sheets tout de suite (l'ecran le demande a l'ouverture ; sinon toutes les N heures)."""
    return jobsearch.sync(session, client, settings, now)


@router.get("/offers")
def list_offers(session: SessionDep, settings: SettingsDep) -> list[dict]:
    """Les offres, la recherche la plus recente d'abord ; vide si la fonctionnalite n'est pas configuree."""
    if not jobsearch.configured(settings):
        return []
    return [jobsearch.to_dict(o) for o in jobsearch.offers(session)]


@router.patch("/offers/{offer_id}", responses={404: {"description": "Offre introuvable"}})
def patch_offer(offer_id: int, body: LocalIn, session: SessionDep) -> dict:
    """Statut local (a postuler, candidate, entretien...) et notes locales : jamais ecrases, jamais ecrits ailleurs."""
    offer = session.get(JobOffer, offer_id)
    if offer is None:
        raise HTTPException(status_code=404, detail=f"Offre introuvable : {offer_id}")
    fields = body.model_fields_set
    if "localStatus" in fields:
        offer.local_status = body.localStatus or None
    if "localNotes" in fields:
        offer.local_notes = (body.localNotes or "").strip() or None
    session.commit()
    return jobsearch.to_dict(offer)


@router.post("/cv", status_code=status.HTTP_201_CREATED, responses={422: {"description": "Fichier refuse"}})
async def upload_cv(
    request: Request,
    settings: SettingsDep,
    now: NowDep,
    filename: Annotated[str, Query(min_length=1, max_length=200)],
) -> dict:
    """Envoie le CV (corps de la requete = le fichier) ; remplace l'ancien."""
    content = await request.body()
    try:
        return jobsearch.save_cv(settings, filename, content, now)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e


@router.get("/cv/info")
def cv_info(settings: SettingsDep) -> dict:
    """Le CV actuel (nom, date d'envoi), ou {"available": false}."""
    found = jobsearch.current_cv(settings)
    return {"available": True, **found[1]} if found else {"available": False}


@router.get("/cv", responses={404: {"description": "Pas de CV"}})
def download_cv(settings: SettingsDep) -> FileResponse:
    found = jobsearch.current_cv(settings)
    if found is None:
        raise HTTPException(status_code=404, detail="Aucun CV pour le moment.")
    path, info = found
    media = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    return FileResponse(path, media_type=media, filename=info.get("filename") or path.name)
