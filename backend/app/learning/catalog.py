"""
Catalogue des matieres, ecrit dans le code (app/learning/content) : versionne, relu, sans base a remplir.

- Langues : chaque lecon liste du vocabulaire (francais -> langue) ; l'exercice est genere a partir de
  ce vocabulaire (traduction a ecrire ou choix multiple, tirage fixe par lecon) plus des questions
  ecrites a la main (grammaire).
- Bureautique : quiz uniquement, questions a choix multiple avec explication.
"""

import random
from dataclasses import dataclass, field

TEXT, CHOICE = "text", "choice"
CHOICES_PER_QUESTION = 4


@dataclass(frozen=True)
class Item:
    """Une expression : francais -> langue (variantes separees par ' / '), avec une note facultative."""

    fr: str
    target: str
    note: str = ""

    @property
    def variants(self) -> list[str]:
        return [v.strip() for v in self.target.split(" / ")]


@dataclass(frozen=True)
class Question:
    kind: str  # TEXT : reponse a ecrire ; CHOICE : une des propositions
    prompt: str
    answers: tuple[str, ...]  # reponses acceptees (CHOICE : la bonne proposition)
    choices: tuple[str, ...] = ()
    explanation: str = ""


@dataclass(frozen=True)
class Lesson:
    key: str
    title: str
    intro: str
    items: tuple[Item, ...] = ()
    questions: tuple[Question, ...] = ()


@dataclass(frozen=True)
class Level:
    key: str
    label: str
    lessons: tuple[Lesson, ...] = ()


@dataclass(frozen=True)
class Subject:
    key: str
    label: str
    category: str  # "langues" ou "bureautique"
    icon: str
    levels: tuple[Level, ...]
    description: str = ""
    # Langue de la synthese vocale du navigateur pour ecouter le vocabulaire ("" = pas de voix).
    speech: str = ""
    # Contenu pas encore relu (ex. fon, tire d'une recherche web) : affiche "a verifier".
    to_verify: str = ""
    target_label: str = ""  # "en anglais", "en espagnol"...

    def lesson(self, key: str) -> tuple[Level, Lesson] | None:
        for level in self.levels:
            for lesson in level.lessons:
                if lesson.key == key:
                    return level, lesson
        return None


@dataclass
class LessonDraft:
    """Pour ecrire une lecon de langue : vocabulaire + questions a la main ; l'exercice est construit ensuite."""

    key: str
    title: str
    intro: str
    items: list[tuple[str, ...]]
    extra: list[Question] = field(default_factory=list)


def language_lesson(draft: LessonDraft, target_label: str, written: bool = True) -> Lesson:
    """
    Exercice d'une lecon de langue : une question par expression, en alternant traduction a ecrire
    (francais -> langue) et choix multiple (langue -> francais), puis les questions ecrites a la main.
    written=False : choix multiples seulement (orthographe pas encore sure, ex. fon), dans les deux sens.
    """
    items = tuple(Item(*row) for row in draft.items)
    rng = random.Random(draft.key)  # meme exercice a chaque fois pour une lecon donnee
    questions: list[Question] = []
    for i, item in enumerate(items):
        others = [o for o in items if o is not item]
        if written and i % 2 == 0:
            questions.append(
                Question(
                    TEXT,
                    f"Traduis {target_label} : « {item.fr} »",
                    tuple(item.variants),
                    explanation=_explain(item),
                )
            )
        elif i % 2 == 0:
            pool = [o.variants[0] for o in rng.sample(others, min(len(others), CHOICES_PER_QUESTION - 1))]
            choices = [item.variants[0], *pool]
            rng.shuffle(choices)
            questions.append(
                Question(
                    CHOICE,
                    f"Comment dit-on « {item.fr} » {target_label} ?",
                    (item.variants[0],),
                    tuple(choices),
                    _explain(item),
                )
            )
        else:
            pool = [o.fr for o in rng.sample(others, min(len(others), CHOICES_PER_QUESTION - 1))]
            choices = [item.fr, *pool]
            rng.shuffle(choices)
            questions.append(
                Question(CHOICE, f"Que veut dire « {item.variants[0]} » ?", (item.fr,), tuple(choices), _explain(item))
            )
    return Lesson(draft.key, draft.title, draft.intro, items, (*questions, *draft.extra))


def _explain(item: Item) -> str:
    text = f"« {item.fr} » se dit « {' » ou « '.join(item.variants)} »."
    return f"{text} {item.note}" if item.note else text


def choice(prompt: str, choices: list[str], correct: int, explanation: str = "") -> Question:
    """Question a choix multiple ; correct = position de la bonne reponse dans choices."""
    return Question(CHOICE, prompt, (choices[correct],), tuple(choices), explanation)


def written(prompt: str, answers: str, explanation: str = "") -> Question:
    """Reponse a ecrire ; variantes acceptees separees par ' / '."""
    return Question(TEXT, prompt, tuple(a.strip() for a in answers.split(" / ")), explanation=explanation)


def quiz(key: str, title: str, intro: str, questions: list[Question]) -> Lesson:
    return Lesson(key, title, intro, (), tuple(questions))


def mcq_quiz(key: str, title: str, intro: str, rows: list[tuple[str, str, list[str], str]]) -> Lesson:
    """
    Quiz a choix multiple ecrit (question, bonne reponse, mauvaises reponses, explication) : les
    propositions sont melangees, toujours de la meme facon pour une lecon donnee.
    """
    rng = random.Random(key)
    questions = []
    for prompt, good, wrong, explanation in rows:
        choices = [good, *wrong]
        rng.shuffle(choices)
        questions.append(Question(CHOICE, prompt, (good,), tuple(choices), explanation))
    return quiz(key, title, intro, questions)


OFFICE_LEVELS = (
    ("debutant", "Débutant"),
    ("intermediaire", "Intermédiaire"),
    ("avance", "Avancé"),
    ("expert", "Expert"),
)


def office_subject(key: str, label: str, icon: str, description: str, levels: list[list[Lesson]]) -> Subject:
    """Logiciel de bureautique : quatre niveaux, du debutant a l'expert, en quiz uniquement."""
    return Subject(
        key=key,
        label=label,
        category="bureautique",
        icon=icon,
        description=description,
        levels=tuple(Level(k, name, tuple(lessons)) for (k, name), lessons in zip(OFFICE_LEVELS, levels, strict=True)),
    )
