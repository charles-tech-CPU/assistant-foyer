"""
Client IGDB (jeux video) : recherche, fiche detaillee, licence (Zelda, Assassin's Creed...), jeux similaires et
jeux les plus connus pour "Decouvrir". IGDB s'authentifie chez Twitch (OAuth2 client credentials) : le jeton,
valable environ deux mois, est garde en memoire et redemande quand il expire ou qu'IGDB le refuse.
"""

import threading
import time
from datetime import UTC, datetime

import httpx

from app.config import Settings
from app.media.tmdb import NotConfiguredError

API = "https://api.igdb.com/v4"
TOKEN_URL = "https://id.twitch.tv/oauth2/token"
IMAGE = "https://images.igdb.com/igdb/image/upload/"
# Types de jeu gardes : jeu principal, extension autonome, remake, remaster, jeu etendu (pas les DLC, mods...).
GAME_TYPES = "(0,4,8,9,10)"
SUMMARY_FIELDS = "name,cover.image_id,first_release_date"
DETAIL_FIELDS = ",".join(
    (
        SUMMARY_FIELDS,
        "summary,genres.name,themes.name,platforms.name",
        "involved_companies.developer,involved_companies.company.name",
        "franchises.name,collections.name,videos.video_id",
        "similar_games.name,similar_games.cover.image_id,similar_games.first_release_date",
    )
)
# Le jeton est redemande un peu avant son expiration annoncee.
TOKEN_MARGIN_SECONDS = 300

_token: dict = {"value": None, "client_id": None, "expires": 0.0}
_lock = threading.Lock()


def configured(settings: Settings) -> bool:
    return bool(settings.igdb_client_id.strip() and settings.igdb_client_secret.strip())


def _access_token(client: httpx.Client, settings: Settings, renew: bool) -> str:
    client_id = settings.igdb_client_id.strip()
    with _lock:
        fresh = _token["value"] and _token["client_id"] == client_id and time.monotonic() < _token["expires"]
        if renew or not fresh:
            response = client.post(
                TOKEN_URL,
                params={
                    "client_id": client_id,
                    "client_secret": settings.igdb_client_secret.strip(),
                    "grant_type": "client_credentials",
                },
            )
            response.raise_for_status()
            body = response.json()
            _token.update(
                value=body["access_token"],
                client_id=client_id,
                expires=time.monotonic() + int(body.get("expires_in", 0)) - TOKEN_MARGIN_SECONDS,
            )
        return _token["value"]


def forget_token() -> None:
    with _lock:
        _token.update(value=None, client_id=None, expires=0.0)


def _query(client: httpx.Client, settings: Settings, body: str) -> list[dict]:
    """Requete IGDB (langage Apicalypse) sur /games ; un jeton refuse est redemande une fois."""
    if not configured(settings):
        raise NotConfiguredError("IGDB")
    for renew in (False, True):
        token = _access_token(client, settings, renew)
        response = client.post(
            f"{API}/games",
            content=body,
            headers={"Client-ID": settings.igdb_client_id.strip(), "Authorization": f"Bearer {token}"},
        )
        if response.status_code != 401 or renew:
            response.raise_for_status()
            return response.json()
    raise AssertionError("inatteignable")  # pragma: no cover


def _id(value: str) -> int:
    if not str(value).isdigit():
        raise ValueError(f"Identifiant IGDB invalide : {value}")
    return int(value)


def _release(game: dict) -> str | None:
    stamp = game.get("first_release_date")
    return datetime.fromtimestamp(stamp, UTC).date().isoformat() if stamp is not None else None


def image(cover: dict | None, size: str = "t_cover_big") -> str | None:
    return f"{IMAGE}{size}/{cover['image_id']}.jpg" if cover and cover.get("image_id") else None


def summary(game: dict) -> dict:
    """Un resultat de recherche / recommandation, tel que le frontend l'affiche."""
    released = _release(game)
    return {
        "kind": "JEU",
        "source": "igdb",
        "externalId": str(game["id"]),
        "name": game["name"],
        "year": int(released[:4]) if released else None,
        "posterUrl": image(game.get("cover")),
        "typeLabel": "Jeu vidéo",
    }


def search(client: httpx.Client, settings: Settings, query: str) -> list[dict]:
    text = query.replace("\\", " ").replace('"', " ").strip()
    return _query(
        client, settings, f'search "{text}"; fields {SUMMARY_FIELDS}; where game_type = {GAME_TYPES}; limit 12;'
    )


def popular(client: httpx.Client, settings: Settings, page: int, size: int = 50) -> list[dict]:
    """Les jeux les plus notes (donc les plus connus), par pages."""
    return _query(
        client,
        settings,
        f"fields {SUMMARY_FIELDS}; where game_type = {GAME_TYPES} & total_rating_count > 0 & cover != null; "
        f"sort total_rating_count desc; limit {size}; offset {(page - 1) * size};",
    )


def saga(client: httpx.Client, settings: Settings, game: dict) -> list[dict]:
    """Les autres jeux de la licence ou de la serie du jeu, du plus ancien au plus recent."""
    clauses = [
        f"{field} = ({','.join(str(x['id']) for x in game.get(field) or [])})"
        for field in ("franchises", "collections")
        if game.get(field)
    ]
    if not clauses:
        return []
    return _query(
        client,
        settings,
        f"fields {SUMMARY_FIELDS}; where ({' | '.join(clauses)}) & game_type = {GAME_TYPES} & id != {game['id']}; "
        "sort first_release_date asc; limit 30;",
    )


def details(client: httpx.Client, settings: Settings, game_id: str) -> tuple[dict, dict]:
    """(champs de la fiche, donnees detaillees)."""
    found = _query(client, settings, f"fields {DETAIL_FIELDS}; where id = {_id(game_id)};")
    if not found:
        raise KeyError(f"Jeu IGDB introuvable : {game_id}")
    raw = found[0]
    same = [summary(g) for g in saga(client, settings, raw)]
    similar = [summary(g) for g in raw.get("similar_games") or []]
    videos = raw.get("videos") or []
    recommendations: dict[str, dict] = {}
    for game in [*same, *similar]:
        recommendations.setdefault(game["externalId"], game)
    data = {
        "overview": raw.get("summary") or "",
        "genres": [g["name"] for g in raw.get("genres") or []],
        "themes": [t["name"] for t in raw.get("themes") or []][:6],
        "typeLabel": "Jeu vidéo",
        "releaseDate": _release(raw),
        "platforms": [p["name"] for p in raw.get("platforms") or []],
        "developers": [
            c["company"]["name"] for c in raw.get("involved_companies") or [] if c.get("developer") and c.get("company")
        ],
        "franchise": franchise(raw),
        "saga": same,
        "recommendations": list(recommendations.values())[:12],
        "trailer": f"https://www.youtube.com/watch?v={videos[0]['video_id']}" if videos else None,
        "cast": [],
        "providers": [],
    }
    return summary(raw), data


def franchise(game: dict) -> dict | None:
    """Licence du jeu (franchise IGDB), sinon sa serie (collection IGDB)."""
    for field, prefix in (("franchises", "f"), ("collections", "c")):
        items = game.get(field) or []
        if items:
            return {"key": f"{prefix}{items[0]['id']}", "name": items[0]["name"]}
    return None
