"""
Series, films et jeux video : listes par personne (a voir / en cours / vu), recherche TMDB/IGDB, fiche
detaillee, episodes, et "Decouvrir" (un titre a la fois, vu / pas vu) pour remplir les listes.
Series : l'etat (a voir, en cours, vue, terminee) est calcule, jamais choisi ; seul l'abandon est manuel.
"""

from datetime import date, datetime
from typing import Annotated, Literal

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db import get_session
from app.deps import get_http_client, get_now
from app.media import discover, igdb, library, tmdb
from app.models import PersonTitle, Title

router = APIRouter(prefix="/api/media", tags=["series, films et jeux"])

SessionDep = Annotated[Session, Depends(get_session)]
NowDep = Annotated[datetime, Depends(get_now)]
ClientDep = Annotated[httpx.Client, Depends(get_http_client)]
SettingsDep = Annotated[Settings, Depends(get_settings)]
PersonQuery = Annotated[int, Query(description="Personne du foyer (id de calendrier-foyer)")]

Kind = Literal["FILM", "SERIE", "JEU"]
Status = Literal["A_VOIR", "EN_COURS", "VU"]
# Onglets : les statuts, TERMINE (series), ARCHIVES (films et jeux ; series terminees par compatibilite)
# et ABANDONNEES (series).
Tab = Literal["A_VOIR", "EN_COURS", "VU", "TERMINE", "ARCHIVES", "ABANDONNEES"]

NOT_FOUND = {404: {"description": "Titre introuvable"}}
SOURCE_DOWN = {
    502: {"description": "TMDB/IGDB ne repond pas"},
    503: {"description": "Cle API TMDB/IGDB non configuree"},
}


class AddIn(BaseModel):
    person: int
    kind: Kind
    externalId: str = Field(min_length=1, max_length=20)
    status: Status


class StatusIn(BaseModel):
    person: int
    status: Status | None


class WishIn(BaseModel):
    person: int
    kind: Kind
    externalId: str = Field(min_length=1, max_length=20)


class AbandonIn(BaseModel):
    person: int
    abandoned: bool


class ReviewIn(BaseModel):
    person: int
    rating: int | None = Field(default=None, ge=1, le=10)
    note: str | None = Field(default=None, max_length=2000)
    archived: bool = False


class EpisodesIn(BaseModel):
    person: int
    season: int
    episode: int | None = None  # None = toute la saison
    seen: bool


class DiscoverIn(BaseModel):
    person: int
    kind: Kind
    externalId: str = Field(min_length=1, max_length=20)
    seen: bool  # vu / joue
    later: bool = False  # pas vu, mais a garder dans la liste "a voir" / "a jouer"
    name: str | None = Field(default=None, max_length=200)  # nom affiche : sert a varier les sagas proposees

    @model_validator(mode="after")
    def _later_not_seen(self):
        if self.seen and self.later:
            raise ValueError("Un titre vu ne peut pas être aussi « à voir plus tard ».")
        return self


def _source_call(call):
    try:
        return call()
    except tmdb.NotConfiguredError as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Recherche {e} non configurée (clé API manquante).",
        ) from e
    except library.SOURCE_ERRORS as e:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY, detail="Le service de fiches ne répond pas pour le moment."
        ) from e


def _find(session: Session, title_id: int) -> Title:
    title = session.get(Title, title_id)
    if title is None:
        raise HTTPException(status_code=404, detail=f"Titre introuvable : {title_id}")
    return title


def _card(title: Title, pt: PersonTitle | None, today: date, seen: set[tuple[int, int]]) -> dict:
    data = library.data_of(title)
    total = len(library.all_episodes(title, today)) if title.kind == "SERIE" else 0
    return {
        "id": title.id,
        "kind": title.kind,
        "name": title.name,
        "year": title.year,
        "years": data.get("years") or (str(title.year) if title.year else ""),
        "posterUrl": title.poster_url,
        "typeLabel": data.get("typeLabel") or {"FILM": "Film", "SERIE": "Série", "JEU": "Jeu vidéo"}[title.kind],
        "status": pt.status if pt else None,
        "archived": pt.archived if pt else False,
        "abandoned": pt.abandoned if pt else False,
        "rating": pt.rating if pt else None,
        "progress": {"seen": len(seen), "total": total} if total else None,
        # Serie : episodes deja diffuses qu'il reste a voir.
        "remaining": len(library.to_watch(title, seen, today)) if total else None,
        "franchise": (data.get("franchise") or {}).get("name"),
        "providers": data.get("providers", []),
        # Seulement s'il n'est pas encore sorti (sinon il compte deja dans les episodes diffuses).
        "nextEpisode": data.get("nextEpisode") if library.upcoming(title, today) else None,
    }


@router.get("/persons", responses={503: {"description": "calendrier-foyer injoignable"}})
def persons(client: ClientDep, settings: SettingsDep) -> list[dict]:
    """Les personnes du foyer, celles de calendrier-foyer."""
    try:
        rows = client.get(f"{settings.calendar_url}/api/persons").json()
        return [{"id": p["id"], "firstName": p["firstName"], "color": p.get("color")} for p in rows]
    except library.SOURCE_ERRORS as e:
        raise HTTPException(status_code=503, detail="Impossible de lire les personnes du foyer.") from e


@router.get("/titles")
def list_titles(
    session: SessionDep,
    now: NowDep,
    person: PersonQuery,
    kind: Kind,
    state: Annotated[Tab, Query(alias="status")],
) -> list[dict]:
    """
    Les titres d'une personne pour un onglet. Series : A_VOIR, EN_COURS, VU, TERMINE (etats calcules, recalcules
    ici : un episode annonce a pu sortir depuis) et ABANDONNEES ; films et jeux : les statuts et ARCHIVES.
    """
    query = (
        select(Title, PersonTitle)
        .join(PersonTitle, PersonTitle.title_id == Title.id)
        .where(PersonTitle.person_id == person, Title.kind == kind)
    )
    if kind == "SERIE":
        library.reclassify_all(session, now, person)
        if state == "ABANDONNEES":
            query = query.where(PersonTitle.abandoned.is_(True))
        else:
            wanted = "TERMINE" if state == "ARCHIVES" else state
            query = query.where(PersonTitle.status == wanted, PersonTitle.abandoned.is_(False))
    elif state == "ARCHIVES":
        query = query.where(PersonTitle.archived.is_(True))
    else:
        query = query.where(PersonTitle.status == state, PersonTitle.archived.is_(False))
    rows = session.execute(query.order_by(PersonTitle.updated_at.desc(), Title.name)).all()
    seen = library.seen_by_title(session, person)
    return [_card(t, pt, now.date(), seen.get(t.id, set())) for t, pt in rows]


@router.get("/remaining")
def remaining(session: SessionDep, now: NowDep, person: PersonQuery, kind: Literal["FILM", "SERIE"]) -> dict:
    """
    Ce qui reste a voir, en tout et par annee de sortie : episodes diffuses pas vus (series non abandonnees),
    chacun dans l'annee de sa diffusion,
    ou films "a voir" (hors archives). byYear : annees les plus recentes d'abord, annee inconnue (null) a la fin.
    """
    return library.remaining(session, person, kind, now.date())


@router.get("/episodes")
def episodes_to_watch(
    session: SessionDep,
    now: NowDep,
    person: PersonQuery,
    state: Annotated[Literal["EN_COURS", "VU"], Query(alias="status")],
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> dict:
    """
    Les episodes deja diffuses et pas vus des series d'un onglet (en cours ou vues, jamais abandonnees), par date de
    diffusion ; ceux sans date connue a la fin (undated : combien). Une page trop loin rend la derniere.
    Une serie "vue" est a jour par definition (library.series_state) : sa liste est donc vide, et des qu'un nouvel
    episode sort, la serie et l'episode passent dans "en cours".
    """
    library.reclassify_all(session, now, person)
    rows = library.all_to_watch(session, person, state, now.date())
    pages = max((len(rows) + size - 1) // size, 1)
    page = min(page, pages)
    return {
        "items": rows[(page - 1) * size : page * size],
        "total": len(rows),
        "page": page,
        "pages": pages,
        "undated": sum(r["date"] is None for r in rows),
    }


@router.get("/search", responses=SOURCE_DOWN)
def search(
    session: SessionDep,
    client: ClientDep,
    settings: SettingsDep,
    person: PersonQuery,
    kind: Kind,
    q: Annotated[str, Query(min_length=1, max_length=100)],
) -> list[dict]:
    """Recherche chez TMDB (films, series) ou IGDB (jeux) ; indique ceux deja dans la liste de la personne."""
    if kind == "JEU":
        results = [igdb.summary(r) for r in _source_call(lambda: igdb.search(client, settings, q))]
    else:
        results = [tmdb.summary(r, kind) for r in _source_call(lambda: tmdb.search(client, settings, kind, q))]
    known = library.statuses_by_ref(session, person, [(r["source"], r["externalId"]) for r in results])
    return [{**r, **known.get((r["source"], r["externalId"]), {"titleId": None, "status": None})} for r in results]


@router.post("/titles", status_code=status.HTTP_201_CREATED, responses=SOURCE_DOWN)
def add_title(body: AddIn, session: SessionDep, client: ClientDep, settings: SettingsDep, now: NowDep) -> dict:
    """
    Ajoute un resultat de recherche (ou une recommandation) a la liste de la personne. Serie : "VU" coche tous
    les episodes deja diffuses, l'etat est ensuite calcule.
    """
    source = discover.source_of(body.kind)
    title = _source_call(
        lambda: library.ensure_title(session, client, settings, body.kind, source, body.externalId, now)
    )
    library.set_status(session, body.person, title, body.status, now)
    return detail(title.id, session, client, settings, now, body.person)


@router.post("/wishlist", responses=SOURCE_DOWN)
def add_to_wishlist(body: WishIn, session: SessionDep, client: ClientDep, settings: SettingsDep, now: NowDep) -> dict:
    """
    Ajoute un titre propose (brief, Decouvrir...) a la liste "a voir" de la personne. Un titre deja dans sa
    liste n'est pas touche (un film deja vu ne redevient pas "a voir").
    """
    source = discover.source_of(body.kind)
    title = _source_call(
        lambda: library.ensure_title(session, client, settings, body.kind, source, body.externalId, now)
    )
    pt, added = library.wish(session, body.person, title, now)
    return {"titleId": title.id, "name": title.name, "status": pt.status, "added": added}


@router.post("/refresh", responses=SOURCE_DOWN)
def refresh_titles(
    session: SessionDep, client: ClientDep, settings: SettingsDep, now: NowDep, kind: Kind | None = None
) -> dict:
    """
    Relit tout de suite les fiches TMDB/IGDB des titres suivis (sinon fait chaque matin a MEDIA_REFRESH_TIME) :
    nouveaux episodes, series terminees ou qui reprennent.
    """
    return library.refresh_all(session, client, settings, now, kind)


@router.post("/titles/{title_id}/refresh", responses=NOT_FOUND)
def refresh_title(
    title_id: int, session: SessionDep, client: ClientDep, settings: SettingsDep, now: NowDep, person: PersonQuery
) -> dict:
    """Relit la fiche d'un titre tout de suite."""
    library.refresh(session, client, settings, _find(session, title_id), now, force=True)
    return detail(title_id, session, client, settings, now, person)


@router.get("/titles/{title_id}", responses=NOT_FOUND)
def detail(
    title_id: int, session: SessionDep, client: ClientDep, settings: SettingsDep, now: NowDep, person: PersonQuery
) -> dict:
    title = _find(session, title_id)
    library.refresh(session, client, settings, title, now)
    data = library.data_of(title)
    pt = library.link(session, person, title.id)
    seen = library.seen_episodes(session, person, title.id)
    shared = library.shared_cast(session, person, title)
    recos = data.get("recommendations", [])
    known = library.statuses_by_ref(session, person, [(r["source"], r["externalId"]) for r in recos])
    return {
        **_card(title, pt, now.date(), seen),
        "overview": data.get("overview", ""),
        "genres": data.get("genres", []),
        "themes": data.get("themes", []),
        "spinOff": data.get("spinOff", False),
        "runtime": data.get("runtime"),
        "releaseDate": data.get("releaseDate"),
        "seasonCount": data.get("seasonCount"),
        "episodeCount": len(library.all_episodes(title, now.date())) if title.kind == "SERIE" else None,
        "statusLabel": data.get("statusLabel"),
        "seasons": [
            {**s, "seen": sorted(e for (n, e) in seen if n == s["number"])}
            for s in library.aired_seasons(title, now.date())
        ],
        "cast": [{**c, "alsoIn": shared.get(c["id"], [])} for c in data.get("cast", [])],
        "trailer": data.get("trailer"),
        "platforms": data.get("platforms", []),
        "developers": data.get("developers", []),
        "recommendations": [
            {**r, **known.get((r["source"], r["externalId"]), {"titleId": None, "status": None})} for r in recos
        ],
        "imported": {k: v for k, v in (data.get("import") or {}).items() if v not in (None, "", [])},
        "note": pt.note if pt else None,
        # Serie : un episode futur est annonce (vue mais pas terminee).
        "upcoming": library.upcoming(title, now.date()),
        "fetchedAt": title.fetched_at.isoformat() if title.fetched_at else None,
        "source": title.source,
    }


@router.put("/titles/{title_id}/status", responses=NOT_FOUND)
def put_status(
    title_id: int, body: StatusIn, session: SessionDep, client: ClientDep, settings: SettingsDep, now: NowDep
) -> dict:
    """
    A voir / en cours / vu pour une personne ; null = retirer de sa liste. Serie : l'etat est calcule, seuls
    "A_VOIR" (ajouter a sa liste) et "VU" (cocher tous les episodes diffuses) sont acceptes.
    """
    title = _find(session, title_id)
    if title.kind == "SERIE" and body.status == "EN_COURS":
        raise HTTPException(
            status_code=422, detail="L'état d'une série se calcule à partir des épisodes vus : coche-les."
        )
    library.set_status(session, body.person, title, body.status, now)
    return detail(title_id, session, client, settings, now, body.person)


@router.put("/titles/{title_id}/review", responses={**NOT_FOUND, 409: {"description": "Titre hors de la liste"}})
def put_review(
    title_id: int, body: ReviewIn, session: SessionDep, client: ClientDep, settings: SettingsDep, now: NowDep
) -> dict:
    """
    Note personnelle, commentaire, archivage (films et jeux). Une serie n'est jamais archivee : elle est
    terminee automatiquement, ou abandonnee avec PUT .../abandon.
    """
    title = _find(session, title_id)
    pt = library.link(session, body.person, title_id)
    if pt is None:
        raise HTTPException(status_code=409, detail="Ajoute d'abord ce titre à ta liste.")
    pt.rating = body.rating
    pt.note = (body.note or "").strip() or None
    if title.kind != "SERIE":
        pt.archived = body.archived
    pt.updated_at = library.naive(now)
    session.commit()
    return detail(title_id, session, client, settings, now, body.person)


@router.put(
    "/titles/{title_id}/abandon",
    responses={**NOT_FOUND, 409: {"description": "Titre hors de la liste"}, 422: {"description": "Pas une serie"}},
)
def put_abandon(
    title_id: int, body: AbandonIn, session: SessionDep, client: ClientDep, settings: SettingsDep, now: NowDep
) -> dict:
    """Abandonner une serie (onglet Abandonnees, quel que soit son etat) ou la reprendre (etat recalcule)."""
    try:
        library.set_abandoned(session, body.person, _find(session, title_id), body.abandoned, now)
    except LookupError as e:
        raise HTTPException(status_code=409, detail="Ajoute d'abord cette série à ta liste.") from e
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    return detail(title_id, session, client, settings, now, body.person)


@router.put("/titles/{title_id}/episodes", responses={**NOT_FOUND, 422: {"description": "Episode inconnu"}})
def put_episodes(
    title_id: int, body: EpisodesIn, session: SessionDep, client: ClientDep, settings: SettingsDep, now: NowDep
) -> dict:
    """Coche ou decoche un episode, ou toute une saison."""
    title = _find(session, title_id)
    try:
        library.mark_episodes(session, body.person, title, body.season, body.episode, body.seen, now)
    except ValueError as e:
        raise HTTPException(status_code=422, detail="Épisode inconnu.") from e
    return detail(title_id, session, client, settings, now, body.person)


@router.get("/discover/next", responses=SOURCE_DOWN)
def discover_next(
    session: SessionDep, client: ClientDep, settings: SettingsDep, now: NowDep, person: PersonQuery, kind: Kind
) -> dict:
    """Le prochain titre a proposer (null quand il n'y en a plus) et le nombre de reponses deja donnees."""
    item = _source_call(lambda: discover.next_item(session, client, settings, person, kind, now.date()))
    return {"item": item, **discover.progress(session, person, kind)}


@router.post("/discover", responses=SOURCE_DOWN)
def discover_answer(
    body: DiscoverIn, session: SessionDep, client: ClientDep, settings: SettingsDep, now: NowDep
) -> dict:
    """Vu / pas vu (joue / pas joue / a jouer plus tard), puis le titre suivant."""
    _source_call(
        lambda: discover.answer(
            session, client, settings, body.person, body.kind, body.externalId, body.seen, now, body.later, body.name
        )
    )
    return discover_next(session, client, settings, now, body.person, body.kind)
