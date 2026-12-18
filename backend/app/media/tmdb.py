"""
Client TMDB (films et series) : recherche, fiche detaillee ramenee a ce que l'appli affiche, titres populaires
pour "Decouvrir". La disponibilite par plateforme vient de TMDB (donnees JustWatch) : souvent incomplete,
d'ou "non disponible".
"""

import logging
from datetime import date

import httpx

from app.config import Settings

LOG = logging.getLogger(__name__)

API = "https://api.themoviedb.org/3"
IMAGE = "https://image.tmdb.org/t/p/"
ANIMATION = 16
DOCUMENTARY = 99
SEASONS_PER_CALL = 20  # limite de TMDB pour append_to_response
SPIN_OFF_KEYWORDS = {"spin off", "spin-off", "spinoff"}
TV_TYPES = {"Miniseries": "Mini-série", "Documentary": "Série documentaire", "Reality": "Téléréalité"}
TV_STATUS = {
    "Returning Series": "En cours de diffusion",
    "Ended": "Terminée",
    "Canceled": "Annulée",
    "In Production": "En production",
    "Planned": "Annoncée",
}


class NotConfiguredError(Exception):
    """Cle API absente."""


def _get(client: httpx.Client, settings: Settings, path: str, **params) -> dict:
    key = settings.tmdb_api_key.strip()
    if not key:
        raise NotConfiguredError("TMDB")
    headers = {}
    if key.startswith("eyJ"):  # jeton de lecture v4
        headers["Authorization"] = f"Bearer {key}"
    else:
        params["api_key"] = key
    params.setdefault("language", settings.tmdb_language)
    response = client.get(f"{API}{path}", params=params, headers=headers)
    response.raise_for_status()
    return response.json()


def image(path: str | None, size: str = "w342") -> str | None:
    return f"{IMAGE}{size}{path}" if path else None


def _year(value: str | None) -> int | None:
    return int(value[:4]) if value and len(value) >= 4 else None


def film_label(genre_ids: list[int]) -> str:
    if ANIMATION in genre_ids:
        return "Film d'animation"
    return "Documentaire" if DOCUMENTARY in genre_ids else "Film"


def series_label(genre_ids: list[int]) -> str:
    return "Série d'animation" if ANIMATION in genre_ids else "Série"


def summary(item: dict, kind: str) -> dict:
    """Un resultat de recherche / recommandation, tel que le frontend l'affiche."""
    is_film = kind == "FILM"
    genre_ids = item.get("genre_ids") or [g["id"] for g in item.get("genres") or []]
    label = film_label(genre_ids) if is_film else series_label(genre_ids)
    return {
        "kind": kind,
        "source": "tmdb",
        "externalId": str(item["id"]),
        "name": item.get("title") if is_film else item.get("name"),
        "year": _year(item.get("release_date") if is_film else item.get("first_air_date")),
        "posterUrl": image(item.get("poster_path")),
        "typeLabel": label,
    }


def search(client: httpx.Client, settings: Settings, kind: str, query: str, year: int | None = None) -> list[dict]:
    path = "/search/movie" if kind == "FILM" else "/search/tv"
    params: dict = {"query": query, "include_adult": "false"}
    if year:
        params["year" if kind == "FILM" else "first_air_date_year"] = year
    return _get(client, settings, path, **params)["results"]


def popular(client: httpx.Client, settings: Settings, kind: str, page: int) -> list[dict]:
    if kind == "FILM":
        return _get(client, settings, "/movie/popular", page=page, region=settings.tmdb_region)["results"]
    return _get(client, settings, "/tv/popular", page=page)["results"]


def collection_parts(client: httpx.Client, settings: Settings, collection_id: int) -> list[dict]:
    parts = _get(client, settings, f"/collection/{collection_id}")["parts"]
    return sorted(parts, key=lambda p: p.get("release_date") or "9999")


def details(client: httpx.Client, settings: Settings, kind: str, tmdb_id: str, today: date) -> tuple[dict, dict]:
    """(champs de la fiche, donnees detaillees) : tout en un appel grace a append_to_response."""
    is_film = kind == "FILM"
    raw = _get(
        client,
        settings,
        f"/{'movie' if is_film else 'tv'}/{tmdb_id}",
        append_to_response="credits,keywords,videos,recommendations,watch/providers",
        include_video_language="fr,en,null",
    )
    base = summary(raw, kind)
    keywords = [k["name"] for k in (raw.get("keywords") or {}).get("keywords" if is_film else "results", [])]
    spin_off = any(k.lower() in SPIN_OFF_KEYWORDS for k in keywords)
    data = {
        "overview": raw.get("overview") or "",
        "genres": [g["name"] for g in raw.get("genres") or []],
        "themes": [k for k in keywords if k.lower() not in SPIN_OFF_KEYWORDS][:6],
        "typeLabel": base["typeLabel"],
        # Titre d'origine : sert a reconnaitre un doublon (fiche importee sous son nom anglais, par exemple).
        "originalName": raw.get("original_title") if is_film else raw.get("original_name"),
        "spinOff": spin_off,
        "cast": [
            {
                "id": c["id"],
                "name": c["name"],
                "character": c.get("character") or "",
                "photo": image(c.get("profile_path"), "w185"),
            }
            for c in (raw.get("credits") or {}).get("cast", [])[:10]
        ],
        "providers": _providers(raw, settings.tmdb_region),
        "trailer": _trailer(raw),
        "recommendations": [summary(r, kind) for r in (raw.get("recommendations") or {}).get("results", [])[:12]],
    }
    if is_film:
        data["runtime"] = raw.get("runtime")
        collection = raw.get("belongs_to_collection")
        data["collection"] = {"id": collection["id"], "name": collection["name"]} if collection else None
    else:
        data.update(_tv(raw, today))
        if not data["typeLabel"].startswith("Série d'animation"):
            data["typeLabel"] = TV_TYPES.get(raw.get("type"), data["typeLabel"])
    if spin_off:
        data["typeLabel"] += " (spin-off)"
    return base, data


def _season_episodes(season: dict, count: int) -> list[dict] | None:
    """
    [{"date", "name"}] des `count` premiers episodes d'une saison (reponse "season/N" de TMDB) ; None si vide.
    Certaines series continuent leur numerotation d'une saison a l'autre (saison 2 a partir de l'episode 62) :
    les episodes sont comptes depuis le premier de la saison, comme dans nos episodes coches.
    """
    found = {e["episode_number"]: e for e in season.get("episodes") or []}
    if not found:
        return None
    first = min(found)
    ordered = [found.get(first + n, {}) for n in range(count)]
    return [{"date": e.get("air_date") or None, "name": e.get("name") or ""} for e in ordered]


def episodes(
    client: httpx.Client, settings: Settings, tmdb_id: str, seasons: list[dict], known: dict[str, list]
) -> dict[str, list]:
    """
    Date de diffusion et nom des episodes deja sortis : {"1": [{"date": "2020-01-10", "name": "Pilote"}...]}, par
    saison et dans l'ordre (date None : inconnue de TMDB). Seules les saisons incompletes dans `known` sont
    relues ; si TMDB ne repond pas, on garde ce qu'on sait (la fiche, elle, reste valable).
    """
    result = {str(s["number"]): known.get(str(s["number"]), [])[: s["episodes"]] for s in seasons}

    def incomplete(season: dict) -> bool:
        have = result[str(season["number"])]
        return len(have) < season["episodes"] or any(e["date"] is None for e in have)

    missing = [s for s in seasons if incomplete(s)]
    for i in range(0, len(missing), SEASONS_PER_CALL):
        batch = missing[i : i + SEASONS_PER_CALL]
        names = ",".join(f"season/{s['number']}" for s in batch)
        try:
            raw = _get(client, settings, f"/tv/{tmdb_id}", append_to_response=names)
            for s in batch:
                found = _season_episodes(raw.get(f"season/{s['number']}") or {}, s["episodes"])
                if found:
                    result[str(s["number"])] = found
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as e:
            LOG.warning("Episodes de la serie %s non lus : %s", tmdb_id, e)
            break
    return result


def _tv(raw: dict, today: date) -> dict:
    seasons = [
        {
            "number": s["season_number"],
            "name": s.get("name") or f"Saison {s['season_number']}",
            "episodes": s["episode_count"],
        }
        for s in raw.get("seasons") or []
        if s.get("season_number", 0) > 0 and s.get("episode_count")
    ]
    # Une saison annoncee sans episode diffuse ne compte pas encore.
    last = raw.get("last_episode_to_air") or {}
    if last:
        seasons = [s for s in seasons if s["number"] <= last.get("season_number", 0)]
        for s in seasons:
            if s["number"] == last.get("season_number"):
                s["episodes"] = min(s["episodes"], last.get("episode_number") or s["episodes"])
    nxt = raw.get("next_episode_to_air")
    first, end = _year(raw.get("first_air_date")), _year(raw.get("last_air_date"))
    return {
        "seasons": seasons,
        "seasonCount": len(seasons),
        "episodeCount": sum(s["episodes"] for s in seasons),
        "years": f"{first}-{end}" if first and end and end != first else (str(first) if first else ""),
        "statusLabel": TV_STATUS.get(raw.get("status"), raw.get("status") or ""),
        # Statut brut TMDB : Ended / Canceled = plus aucun episode a venir (serie "terminee").
        "tmdbStatus": raw.get("status") or "",
        "nextEpisode": {
            "date": nxt.get("air_date"),
            "season": nxt.get("season_number"),
            "episode": nxt.get("episode_number"),
            "name": nxt.get("name") or "",
        }
        if nxt and (nxt.get("air_date") or "") >= today.isoformat()
        else None,
    }


def _providers(raw: dict, region: str) -> list[str]:
    offers = ((raw.get("watch/providers") or {}).get("results") or {}).get(region) or {}
    names: list[str] = []
    for kind in ("flatrate", "free", "ads"):
        for p in offers.get(kind) or []:
            if p["provider_name"] not in names:
                names.append(p["provider_name"])
    return names


def _trailer(raw: dict) -> str | None:
    videos = [
        v
        for v in (raw.get("videos") or {}).get("results", [])
        if v.get("site") == "YouTube" and v.get("type") in ("Trailer", "Teaser")
    ]
    videos.sort(key=lambda v: (v.get("iso_639_1") != "fr", v.get("type") != "Trailer"))
    return f"https://www.youtube.com/watch?v={videos[0]['key']}" if videos else None
