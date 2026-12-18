"""
« L'aventure dont tu es le heros » : un moteur generique, pilote par des fichiers de contenu (un JSON par histoire).

Une histoire est faite de chapitres (noeuds) : un texte a lire, puis soit des choix, soit une suite, soit la fin.
Un choix peut demander un jet de de : de 1 a 6, plus les points de la caracteristique, compare a une difficulte.
Le jet ne change que la facon dont la scene se raconte et le chapitre suivant : il y a toujours une suite.
Un chapitre peut aussi demander de lire une phrase deja vue en classe (reading), comme dans la seance du jour.

Histoires : celles du dossier ADVENTURES_DIR (sinon `adventures` a cote de la base, /data en prod), gardees hors
du depot ; sans aucune histoire la-bas, l'histoire de demonstration d'app/learning/content/adventures. Format
decrit dans le README. Chaque fichier est verifie a la lecture : liens valides, fin toujours atteignable.
"""

import json
import logging
import random
from datetime import datetime
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.learning import child
from app.models import ChildAdventure

LOG = logging.getLogger(__name__)

BUILT_IN = Path(__file__).parent / "content" / "adventures"
DIE = 6
NAME = "{prenom}"  # remplace par CHILD_NAME dans les textes


class AdventureError(ValueError):
    """Demande refusee (422)."""


class AdventureNotFoundError(ValueError):
    """Histoire inconnue, ou pas commencee (404)."""


# ----- Format d'une histoire -----


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")  # une faute de frappe dans un fichier se voit tout de suite


class Stat(_Strict):
    key: str
    label: str
    icon: str = "⭐"


class Outcome(_Strict):
    text: list[str] = Field(min_length=1)
    goto: str


class Choice(_Strict):
    """Sans caracteristique : `goto` (et un texte facultatif). Avec : un jet, et deux facons de raconter la suite."""

    label: str
    goto: str | None = None
    text: list[str] = []
    stat: str | None = None
    difficulty: int = Field(default=5, ge=2, le=12)
    success: Outcome | None = None
    otherwise: Outcome | None = None

    @model_validator(mode="after")
    def _complete(self):
        if self.stat and not (self.success and self.otherwise and self.goto is None):
            raise ValueError(f"choix « {self.label} » : un jet demande success et otherwise (et pas de goto)")
        if not self.stat and (self.goto is None or self.success or self.otherwise):
            raise ValueError(f"choix « {self.label} » : sans jet, il faut goto (et ni success ni otherwise)")
        return self

    def targets(self) -> list[str]:
        return [self.success.goto, self.otherwise.goto] if self.stat else [self.goto]


class Node(_Strict):
    title: str
    text: list[str] = Field(min_length=1)
    reading: bool = False  # faire lire une phrase deja vue, puis raconter `after`
    after: list[str] = []
    choices: list[Choice] = []
    next: str | None = None
    end: bool = False

    @model_validator(mode="after")
    def _one_way_out(self):
        if bool(self.choices) + bool(self.next) + self.end != 1:
            raise ValueError(f"chapitre « {self.title} » : il faut soit choices, soit next, soit end")
        return self

    def targets(self) -> list[str]:
        return [self.next] if self.next else [t for c in self.choices for t in c.targets()]


class Story(_Strict):
    title: str
    intro: str = ""
    stats: list[Stat] = Field(min_length=1, max_length=4)
    points: int = Field(default=5, ge=0, le=20)  # a repartir entre les caracteristiques au debut
    start: str
    nodes: dict[str, Node]

    @model_validator(mode="after")
    def _playable(self):
        keys = [s.key for s in self.stats]
        if len(set(keys)) != len(keys):
            raise ValueError("deux caracteristiques ont la meme cle")
        if self.start not in self.nodes:
            raise ValueError(f"chapitre de depart inconnu : {self.start}")
        for key, node in self.nodes.items():
            for target in node.targets():
                if target not in self.nodes:
                    raise ValueError(f"chapitre {key} : suite inconnue ({target})")
            for choice in node.choices:
                if choice.stat and choice.stat not in keys:
                    raise ValueError(f"chapitre {key} : caracteristique inconnue ({choice.stat})")
        # En remontant depuis les fins : tout chapitre doit pouvoir y mener.
        safe = {k for k, n in self.nodes.items() if n.end}
        while True:
            more = {k for k, n in self.nodes.items() if k not in safe and any(t in safe for t in n.targets())}
            if not more:
                break
            safe |= more
        stuck = sorted(set(self.nodes) - safe)
        if stuck:
            raise ValueError(f"aucune fin possible depuis : {', '.join(stuck)}")
        return self


# ----- Lecture des fichiers -----


def folder(settings: Settings) -> Path:
    if settings.adventures_dir:
        return Path(settings.adventures_dir)
    return Path(settings.database_url.removeprefix("sqlite:///")).resolve().parent / "adventures"


def _load(directory: Path, name: str) -> tuple[dict[str, Story], list[str]]:
    """(histoires par nom de fichier, problemes rencontres). Un fichier mal ecrit n'empeche pas les autres."""
    found, problems = {}, []
    for path in sorted(directory.glob("*.json")):
        try:
            raw = path.read_text(encoding="utf-8-sig").replace(NAME, json.dumps(name, ensure_ascii=False)[1:-1])
            found[path.stem] = Story.model_validate_json(raw)
        except (OSError, UnicodeDecodeError, ValidationError) as e:
            detail = (
                "; ".join(f"{'.'.join(map(str, x['loc']))} {x['msg']}" for x in e.errors()[:3])
                if isinstance(e, ValidationError)
                else str(e)
            )
            LOG.warning("Aventure %s illisible : %s", path.name, detail)
            problems.append(f"{path.name} : {detail}")
    return found, problems


def stories(settings: Settings) -> tuple[dict[str, Story], list[str]]:
    name = settings.child_name.strip() or "Camille"
    found, problems = _load(folder(settings), name)
    return found or _load(BUILT_IN, name)[0], problems


def story_of(settings: Settings, key: str) -> Story:
    story = stories(settings)[0].get(key)
    if story is None:
        raise AdventureNotFoundError(f"Histoire inconnue : {key}")
    return story


# ----- Partie en cours -----


def roll_die() -> int:
    return random.randint(1, DIE)


def _saved(session: Session, key: str, story: Story) -> ChildAdventure | None:
    """La partie gardee, sauf si l'histoire a change et que son chapitre n'existe plus."""
    row = session.scalars(select(ChildAdventure).where(ChildAdventure.story == key)).first()
    return row if row and row.node in story.nodes else None


def _enter(session: Session, row: ChildAdventure, story: Story, node_key: str, last: dict | None, now: datetime):
    node = story.nodes[node_key]
    row.node = node_key
    row.last = json.dumps(last, ensure_ascii=False) if last else None
    row.reading = _sentence(session, now) if node.reading else None
    row.updated_at = now.replace(tzinfo=None)
    row.finished_at = row.updated_at if node.end else None
    session.commit()


def _sentence(session: Session, now: datetime) -> str | None:
    """Une phrase courte deja vue (a defaut un mot), avec le meme tirage que les exercices."""
    child.ensure_seed(session, now)
    pools = child._french_pools(child.sounds(session), child.to_review(session, child.FRENCH, now))
    return child._pick(random.Random(), pools["sentences"] or pools["words"], set())


def _node_view(row: ChildAdventure, story: Story) -> dict:
    node = story.nodes[row.node]
    reading = row.reading and {
        "subject": child.FRENCH,
        "kind": "phrase",
        "instruction": "Lis cette phrase à voix haute.",
        "show": row.reading,
        "say": row.reading,
        "input": "self",
        "data": {"text": row.reading},
    }
    return {
        "key": row.node,
        "title": node.title,
        "text": node.text,
        "reading": reading,
        "after": node.after,
        "choices": [{"label": c.label, "stat": c.stat} for c in node.choices],
        "end": node.end,
    }


def view(session: Session, settings: Settings, key: str) -> dict:
    """L'histoire et la partie en cours (null : pas commencee). last : ce que vient de donner le dernier choix."""
    story = story_of(settings, key)
    row = _saved(session, key, story)
    return {
        "key": key,
        "title": story.title,
        "intro": story.intro,
        "points": story.points,
        "stats": [s.model_dump() for s in story.stats],
        "game": row
        and {
            "stats": json.loads(row.stats),
            "last": json.loads(row.last) if row.last else None,
            "node": _node_view(row, story),
            "finished": row.finished_at is not None,
        },
    }


def overview(session: Session, settings: Settings) -> dict:
    found, problems = stories(settings)
    listing = []
    for key, story in found.items():
        row = _saved(session, key, story)
        listing.append(
            {
                "key": key,
                "title": story.title,
                "intro": story.intro,
                "chapter": story.nodes[row.node].title if row else None,
                "finished": bool(row and row.finished_at),
            }
        )
    return {"stories": listing, "problems": problems}


def start(session: Session, settings: Settings, key: str, stats: dict[str, int], now: datetime) -> dict:
    """(Re)commence l'histoire avec les points repartis par l'enfant ; remplace la partie en cours."""
    story = story_of(settings, key)
    if set(stats) != {s.key for s in story.stats} or any(v < 0 for v in stats.values()):
        raise AdventureError("Répartis tes points entre toutes les caractéristiques.")
    if sum(stats.values()) != story.points:
        raise AdventureError(f"Il faut répartir exactement {story.points} points.")
    row = session.scalars(select(ChildAdventure).where(ChildAdventure.story == key)).first()
    if row is None:
        row = ChildAdventure(story=key)
        session.add(row)
    row.stats = json.dumps(stats)
    _enter(session, row, story, story.start, None, now)
    return view(session, settings, key)


def reset(session: Session, settings: Settings, key: str) -> dict:
    """Efface la partie gardee : l'histoire repart de la repartition des points. Sans partie, rien ne change."""
    story_of(settings, key)
    row = session.scalars(select(ChildAdventure).where(ChildAdventure.story == key)).first()
    if row is not None:
        session.delete(row)
        session.commit()
    return view(session, settings, key)


def advance(session: Session, settings: Settings, key: str, node_key: str, choice: int | None, now: datetime) -> dict:
    """
    Suite de l'histoire depuis le chapitre `node_key` : le choix fait (avec son jet de de), ou « Continuer ».
    Demande envoyee deux fois (la partie est deja plus loin) : rien ne change, la partie est rendue telle quelle.
    """
    story = story_of(settings, key)
    row = _saved(session, key, story)
    if row is None:
        raise AdventureNotFoundError("Cette histoire n'est pas commencée.")
    node = story.nodes[row.node]
    if node_key != row.node or node.end:
        return view(session, settings, key)
    if node.next:
        _enter(session, row, story, node.next, None, now)
        return view(session, settings, key)
    if choice is None or not 0 <= choice < len(node.choices):
        raise AdventureError("Choix inconnu.")
    picked = node.choices[choice]
    if picked.stat:
        die, bonus = roll_die(), json.loads(row.stats).get(picked.stat, 0)
        success = die + bonus >= picked.difficulty
        outcome = picked.success if success else picked.otherwise
        roll = {"stat": picked.stat, "die": die, "bonus": bonus, "total": die + bonus, "success": success}
        _enter(session, row, story, outcome.goto, {"label": picked.label, "text": outcome.text, "roll": roll}, now)
    else:
        last = {"label": picked.label, "text": picked.text, "roll": None} if picked.text else None
        _enter(session, row, story, picked.goto, last, now)
    return view(session, settings, key)
