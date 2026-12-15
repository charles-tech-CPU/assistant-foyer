"""Client RAWG (jeux video) : recherche, fiche detaillee et licence (Assassin's Creed, Zelda...)."""

import httpx

from app.config import Settings
from app.media.tmdb import NotConfiguredError

API = "https://api.rawg.io/api"


def _get(client: httpx.Client, settings: Settings, path: str, **params) -> dict:
    key = settings.rawg_api_key.strip()
    if not key:
        raise NotConfiguredError("RAWG")
    response = client.get(f"{API}{path}", params={**params, "key": key})
    response.raise_for_status()
    return response.json()


def summary(item: dict) -> dict:
    released = item.get("released") or ""
    return {
        "kind": "JEU",
        "source": "rawg",
        "externalId": str(item["id"]),
        "name": item["name"],
        "year": int(released[:4]) if len(released) >= 4 else None,
        "posterUrl": item.get("background_image"),
        "typeLabel": "Jeu vidéo",
    }


def search(client: httpx.Client, settings: Settings, query: str) -> list[dict]:
    return _get(client, settings, "/games", search=query, page_size=12)["results"]


def details(client: httpx.Client, settings: Settings, game_id: str) -> tuple[dict, dict]:
    raw = _get(client, settings, f"/games/{game_id}")
    series = _get(client, settings, f"/games/{game_id}/game-series", page_size=40)["results"]
    base = summary(raw)
    data = {
        "overview": raw.get("description_raw") or "",
        "genres": [g["name"] for g in raw.get("genres") or []],
        "themes": [t["name"] for t in raw.get("tags") or [] if t.get("language") == "eng"][:6],
        "typeLabel": "Jeu vidéo",
        "platforms": [p["platform"]["name"] for p in raw.get("platforms") or []],
        "developers": [d["name"] for d in raw.get("developers") or []],
        "franchise": franchise(raw, series),
        "recommendations": [summary(g) for g in series[:12]],
        "trailer": None,
        "cast": [],
        "providers": [],
    }
    return base, data


def franchise(game: dict, series: list[dict]) -> dict | None:
    """
    Licence du jeu : RAWG donne les autres jeux de la serie, pas son nom. La cle (plus petit identifiant
    de la serie) est la meme pour tous les jeux de la licence ; le nom est le debut commun des titres.
    """
    if not series:
        return None
    games = [game, *series]
    words = [g["name"].replace(":", " ").split() for g in games]
    common: list[str] = []
    for column in zip(*words, strict=False):
        if len({w.lower() for w in column}) != 1:
            break
        common.append(column[0])
    if common:
        name = " ".join(common)
    else:
        oldest = min(games, key=lambda g: g.get("released") or "9999")
        name = oldest["name"]
    return {"key": str(min(g["id"] for g in games)), "name": name}
