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

from app.models import AcProgress

CATALOG = Path(__file__).with_name("catalog.json")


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


def view(session: Session) -> dict:
    """Le catalogue, chaque element marque fait ou non, avec les totaux par jeu et par epoque."""
    done = set(session.scalars(select(AcProgress.key)).all())
    eras = []
    for era in catalog()["eras"]:
        games = []
        for game in era["games"]:
            checklist = [
                {**section, "items": [{**item, "done": _key(game, item) in done} for item in section["items"]]}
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
    return {"eras": eras, "fresque": catalog()["fresque"]}


def set_done(session: Session, key: str, done: bool, now: datetime) -> None:
    if key not in keys():
        raise KeyError(key)
    row = session.get(AcProgress, key)
    if done and row is None:
        session.add(AcProgress(key=key, done_at=now.replace(tzinfo=None)))
    elif not done and row is not None:
        session.delete(row)
    session.commit()
