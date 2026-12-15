"""
"Surprise-moi" : une idee au hasard pour le week-end, parmi une recette de recettes-frigo (recettes perso
et favoris), un film ou une serie "a voir" de quelqu'un du foyer, ou une activite simple. Une idee
retenue ("C'est parti !") n'est plus proposee pendant RECENT_DAYS jours : recettes-frigo ne garde pas
l'historique de ce qui a ete cuisine.
"""

import logging
import random
from collections.abc import Callable
from datetime import datetime, timedelta

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.models import PersonTitle, SurprisePick, Title

LOG = logging.getLogger(__name__)
rng = random.Random()

RECENT_DAYS = 30
ACTIVITIES = [
    ("Balade en forêt avec un goûter dans le sac", "🌲"),
    ("Pique-nique au parc (ou sur un plaid dans le salon s'il pleut)", "🧺"),
    ("Après-midi jeux de société", "🎲"),
    ("Sortie à vélo en famille", "🚲"),
    ("Visite d'un musée ou d'une expo près de chez vous", "🖼️"),
    ("Atelier pâtisserie : un gâteau à faire ensemble", "🧁"),
    ("Soirée cinéma à la maison avec pop-corn", "🍿"),
    ("Marché du samedi matin, puis repas avec ce qu'on y a trouvé", "🥕"),
    ("Après-midi à la piscine", "🏊"),
    ("Médiathèque : chacun choisit un livre", "📚"),
    ("Chasse au trésor dans la maison ou le jardin", "🗺️"),
    ("Construire une cabane avec draps et coussins", "⛺"),
    ("Tournoi de quiz Pokémon en famille", "⚡"),
]


def _recent(session: Session, now: datetime) -> set[str]:
    since = now.replace(tzinfo=None) - timedelta(days=RECENT_DAYS)
    return set(session.scalars(select(SurprisePick.key).where(SurprisePick.picked_at >= since)))


def _recipes(client: httpx.Client, settings: Settings) -> list[dict]:
    """Recettes perso puis favoris (sans doublon) ; recettes-frigo en panne = pas de recette proposee."""
    try:
        mine = client.get(f"{settings.recipes_url}/api/my-recipes").json()
        favorites = client.get(f"{settings.recipes_url}/api/favorites").json()
    except (httpx.HTTPError, ValueError) as e:
        LOG.warning("recettes-frigo indisponible : %s", e)
        return []
    ideas: dict[str, dict] = {}
    for r in mine:
        details = ["Recette perso"]
        if r.get("totalTimeMinutes"):
            details.append(f"{r['totalTimeMinutes']} min")
        if r.get("thermomix"):
            details.append("Thermomix")
        ideas[f"recette:perso:{r['id']}"] = {
            "title": r["title"],
            "subtitle": " · ".join(details),
            "imageUrl": r.get("imageUrl"),
            "link": f"{settings.recipes_app_url}/mes-recettes/{r['id']}",
        }
    for f in favorites:
        key = f"recette:{f['recipeKey']}"
        ideas.setdefault(
            key,
            {
                "title": f["title"],
                "subtitle": "Recette favorite",
                "imageUrl": f.get("imageUrl"),
                "link": settings.recipes_app_url,
            },
        )
    return [
        {"key": k, "kind": "RECETTE", "label": "Une recette à cuisiner", "icon": "🍽️", "external": True, **v}
        for k, v in ideas.items()
    ]


def _to_watch(session: Session) -> list[dict]:
    rows = session.execute(
        select(Title, PersonTitle.person_id)
        .join(PersonTitle, PersonTitle.title_id == Title.id)
        .where(
            PersonTitle.status == "A_VOIR",
            PersonTitle.archived.is_(False),
            PersonTitle.abandoned.is_(False),
            Title.kind.in_(("FILM", "SERIE")),
        )
        .order_by(Title.id)
    ).all()
    ideas: dict[int, dict] = {}
    for title, person in rows:
        idea = ideas.setdefault(
            title.id,
            {
                "key": f"titre:{title.id}",
                "kind": title.kind,
                "label": "Un film à regarder" if title.kind == "FILM" else "Une série à commencer",
                "title": title.name,
                "subtitle": ("Film" if title.kind == "FILM" else "Série") + (f" · {title.year}" if title.year else ""),
                "icon": "🎬" if title.kind == "FILM" else "📺",
                "imageUrl": title.poster_url,
                "link": f"/a-regarder/{title.id}",
                "external": False,
                "personIds": [],
            },
        )
        idea["personIds"].append(person)
    return list(ideas.values())


def _activities() -> list[dict]:
    return [
        {
            "key": f"activite:{i}",
            "kind": "ACTIVITE",
            "label": "Une activité",
            "title": text,
            "subtitle": "Idée de sortie ou d'activité",
            "icon": icon,
            "imageUrl": None,
            "link": "/pokemon" if "Pokémon" in text else None,
            "external": False,
        }
        for i, (text, icon) in enumerate(ACTIVITIES)
    ]


def suggest(session: Session, client: httpx.Client, settings: Settings, now: datetime, exclude: str | None) -> dict:
    """
    Une idee : on tire d'abord la famille (recette, film/serie, activite) puis une idee dedans, pour ne pas
    toujours tomber sur la plus fournie. Ni l'idee precedente (exclude), ni une idee retenue recemment.
    """
    recent = _recent(session, now)
    sources: list[Callable[[], list[dict]]] = [
        lambda: _recipes(client, settings),
        lambda: _to_watch(session),
        _activities,
    ]
    rng.shuffle(sources)
    for source in sources:
        ideas = [i for i in source() if i["key"] != exclude and i["key"] not in recent]
        if ideas:
            return rng.choice(ideas)
    # Tout a ete retenu recemment : une activite quand meme, autre que la precedente si possible.
    ideas = [i for i in _activities() if i["key"] != exclude]
    return rng.choice(ideas)


def pick(session: Session, key: str, label: str, now: datetime) -> None:
    session.add(SurprisePick(key=key, label=label, picked_at=now.replace(tzinfo=None)))
    session.commit()
