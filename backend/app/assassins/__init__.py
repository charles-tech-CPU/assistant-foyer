"""
Assassin's Creed : la fresque des jeux par epoque du recit (catalog.json), une checklist et une carte par jeu,
et la progression commune au foyer (table ac_progress : un element coche = une ligne). Le catalogue se remplit
jeu par jeu ; seule la progression vit en base.
"""

import json
from datetime import datetime
from functools import cache
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.models import AcCounter, AcProgress

CATALOG = Path(__file__).with_name("catalog.json")
FRESQUE_BLOCKS = {
    "p",
    "note",
    "warn",
    "h3",
    "threads",
    "chain",
    "callout",
    "timeline",
    "groups",
    "table",
    "quote",
    "list",
    "links",
}


def fresque_path(settings: Settings) -> Path:
    if settings.ac_fresque_file:
        return Path(settings.ac_fresque_file)
    return Path(settings.database_url.removeprefix("sqlite:///")).resolve().parent / "fresque" / "fresque.json"


@cache
def _read_fresque(path: str, mtime: float) -> dict:
    data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict) or not isinstance(data.get("sections"), list):
        raise ValueError("pas de liste « sections »")
    for section in data["sections"]:
        unknown = {b.get("t") for b in section.get("blocks", [])} - FRESQUE_BLOCKS
        if unknown:
            raise ValueError(f"bloc inconnu dans « {section.get('title')} » : {', '.join(map(str, unknown))}")
    return data


def fresque(settings: Settings) -> dict | None:
    """La fresque chronologique (fichier JSON deposé sur le serveur, jamais dans le depot), ou None si absente.
    Relue seulement quand le fichier change. Un fichier mal forme leve ValueError."""
    path = fresque_path(settings)
    if not path.is_file():
        return None
    try:
        return _read_fresque(str(path), path.stat().st_mtime)
    except (OSError, json.JSONDecodeError) as e:
        raise ValueError(str(e)) from e


@cache
def catalog() -> dict:
    return json.loads(CATALOG.read_text(encoding="utf-8"))


def _key(game: dict, item: dict) -> str:
    return f"{game['id']}/{item['id']}"


def keys() -> set[str]:
    """Toutes les cles cochables : "<id du jeu>/<id de l'element>"."""
    return {
        _key(game, item)
        for era in catalog()["eras"]
        for game in era["games"]
        for section in game["checklist"]
        for item in section["items"]
    }


def counter_keys() -> set[str]:
    """Toutes les cles de compteur : "<jeu>/<section>/<compteur>/<zone de la carte>"."""
    return {
        f"{game['id']}/{section['id']}/{counter['id']}/{zone['id']}"
        for era in catalog()["eras"]
        for game in era["games"]
        for section in game["checklist"]
        for counter in section.get("counters", [])
        for zone in game["map"]["zones"]
    }


def _with_counts(game: dict, section: dict, counts: dict[str, AcCounter]) -> dict:
    """Une section "compteurs" : pour chaque compteur, ses valeurs par zone (province) et le total."""
    if not section.get("counters"):
        return section
    counters = []
    for counter in section["counters"]:
        by_zone = {}
        for zone in game["map"]["zones"]:
            row = counts.get(f"{game['id']}/{section['id']}/{counter['id']}/{zone['id']}")
            by_zone[zone["id"]] = {"count": row.count if row else 0, "total": row.total if row else None}
        totals = [v["total"] for v in by_zone.values()]
        counters.append(
            {
                **counter,
                "zones": by_zone,
                "count": sum(v["count"] for v in by_zone.values()),
                "total": sum(totals) if all(t is not None for t in totals) else None,
            }
        )
    return {**section, "counters": counters}


def view(session: Session) -> dict:
    """Le catalogue, chaque element marque fait ou non, avec les totaux par jeu et par epoque."""
    done = set(session.scalars(select(AcProgress.key)).all())
    counts = {row.key: row for row in session.scalars(select(AcCounter)).all()}
    eras = []
    for era in catalog()["eras"]:
        games = []
        for game in era["games"]:
            checklist = [
                _with_counts(
                    game,
                    {**section, "items": [{**item, "done": _key(game, item) in done} for item in section["items"]]},
                    counts,
                )
                for section in game["checklist"]
            ]
            items = [item for section in checklist for item in section["items"]]
            games.append({**game, "checklist": checklist, "done": sum(i["done"] for i in items), "total": len(items)})
        eras.append(
            {
                **era,
                "games": games,
                "done": sum(g["done"] for g in games),
                "total": sum(g["total"] for g in games),
            }
        )
    return {"eras": eras}


def set_counter(
    session: Session,
    key: str,
    now: datetime,
    count: int | None = None,
    total: int | None = None,
    clear_total: bool = False,
) -> None:
    if key not in counter_keys():
        raise KeyError(key)
    row = session.get(AcCounter, key) or AcCounter(key=key, count=0, total=None)
    if count is not None:
        row.count = count
    if total is not None:
        row.total = total
    if clear_total:
        row.total = None
    row.updated_at = now.replace(tzinfo=None)
    session.add(row)
    session.commit()


def set_done(session: Session, key: str, done: bool, now: datetime) -> None:
    if key not in keys():
        raise KeyError(key)
    row = session.get(AcProgress, key)
    if done and row is None:
        session.add(AcProgress(key=key, done_at=now.replace(tzinfo=None)))
    elif not done and row is not None:
        session.delete(row)
    session.commit()
