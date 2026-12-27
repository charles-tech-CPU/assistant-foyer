"""
Quiz Pokemon : chaque mode prepare une question a partir de la table pokemon (jamais PokeAPI en direct), garde la
reponse cachee dans la partie (QuizRound.state), valide les reponses et compte les points. Un indice coute 1 point.

Types de modes :
- "single" : un nom a trouver (plusieurs acceptes pour "En quoi evolue Evoli ?"), quelques erreurs permises ;
- "number" : un numero du Pokedex a trouver, avec "plus grand" / "plus petit" ;
- "list"   : le plus de noms possibles d'un ensemble (1 point par nom trouve) ;
- "choice" : un choix parmi des propositions, une seule tentative ;
- "draft"  : 6 Pokemon a la suite, une statistique a attribuer a chacun (chaque statistique ne sert qu'une fois) ;
- "guess"  : un Pokemon secret a deviner nom apres nom, chaque proposition comparee au secret (facon Pokedle) ;
- "grid"   : une grille 3x3 a remplir, un Pokemon different par case (criteres : grid.py).

Les noms sont acceptes en francais ou en anglais, sans accents ni majuscules, avec une faute de frappe pour les
noms d'au moins 5 lettres.
"""

import json
import random
import re
import unicodedata
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Pokemon, QuizRound
from app.pokemon import grid
from app.pokemon.labels import STATS, TYPES_FR
from app.textmatch import distance

rng = random.Random()

# Criteres du duel : (colonne, question)
COMPARE = {
    "hp": "Lequel a le plus de PV ?",
    "attack": "Lequel a la plus grande Attaque ?",
    "defense": "Lequel a la plus grande Défense ?",
    "sp_attack": "Lequel a la plus grande Attaque Spéciale ?",
    "sp_defense": "Lequel a la plus grande Défense Spéciale ?",
    "speed": "Lequel est le plus rapide ?",
    "height": "Lequel est le plus grand ?",
    "weight": "Lequel est le plus lourd ?",
}
HINTS = {
    "image": "Image en couleur",
    "silhouette": "Silhouette",
    "types": "Type(s)",
    "number": "Numéro du Pokédex",
    "generation": "Génération",
    "size": "Taille et poids",
}
HINT_COST = 1
# Plus aucun mode n'est chronometre ; le delai ne sert plus qu'a clore les anciennes parties qui en avaient un.
CITE_GRACE_SECONDS = 5  # latence entre l'ecran et le serveur
MAX_TYPO_FREE_LENGTH = 4  # en dessous de 5 lettres, pas de faute toleree
# "Devine-le" : essais permis ; trouve au k-ieme essai = GUESS_MAX_WRONG - (k - 1) points.
GUESS_MAX_WRONG = 8

MODES = {
    "qui": {
        "label": "Qui est-ce ?",
        "description": "Une silhouette : trouve le Pokémon. Les indices révèlent l'image, les types, le numéro…",
        "kind": "single",
        "base": 5,
        "maxWrong": 3,
        "hints": ["image", "types", "number", "generation"],
    },
    "types": {
        "label": "Double type",
        "description": "Trouve tous les Pokémon de type 1 et type 2 donnés, dans une génération.",
        "kind": "list",
        "hints": ["number", "silhouette"],
    },
    "generation": {
        "label": "Toute une génération",
        "description": (
            "Coche une ou plusieurs générations et cite tous leurs Pokémon : ils se placent dans la grille du Pokédex."
        ),
        "kind": "list",
        "hints": ["number", "silhouette"],
    },
    "numero": {
        "label": "Numéro du Pokédex",
        "description": "Quel Pokémon porte ce numéro ? Ou l'inverse : quel est le numéro de ce Pokémon ?",
        "kind": "single",
        "base": 3,
        "maxWrong": 3,
        "hints": ["silhouette", "types", "generation"],
    },
    "citer": {
        "label": "Tout un type",
        "description": "Choisis un type et cite tous ses Pokémon, toutes générations confondues, sans chrono.",
        "kind": "list",
        "hints": ["silhouette"],
    },
    "draft": {
        "label": "Devine les stats",
        "description": "6 Pokémon à la suite : pour chacun, choisis la statistique que tu crois la plus haute. "
        "Chaque statistique ne sert qu'une fois !",
        "kind": "draft",
        "hints": [],
    },
    "compare": {
        "label": "Duel de stats",
        "description": "Deux Pokémon : lequel a le plus d'Attaque, est le plus rapide, le plus lourd… ?",
        "kind": "choice",
        "base": 1,
        "hints": [],
    },
    "evolution": {
        "label": "Évolutions",
        "description": "En quoi évolue ce Pokémon ? Ou de quel Pokémon évolue-t-il ?",
        "kind": "single",
        "base": 4,
        "maxWrong": 3,
        "hints": ["silhouette", "types", "number"],
    },
    "intrus": {
        "label": "L'intrus",
        "description": "Quatre Pokémon : trois partagent un type, lequel est l'intrus ?",
        "kind": "choice",
        "base": 2,
        "hints": ["types"],
    },
    "fort": {
        "label": "Quel est son point fort ?",
        "description": "Un Pokémon, sans ses statistiques : laquelle des 6 est la plus haute ?",
        "kind": "choice",
        "base": 2,
        "hints": [],
    },
    "devine": {
        "label": "Devine-le",
        "description": f"Un Pokémon secret : propose des noms, chacun est comparé au secret (type 1, type 2, stade, "
        f"génération, taille, poids, total des stats). {GUESS_MAX_WRONG} essais.",
        "kind": "guess",
        "base": GUESS_MAX_WRONG,
        "maxWrong": GUESS_MAX_WRONG,
        "hints": [],
    },
    "tout": {
        "label": "Tous les Pokémon",
        "description": "Le Pokédex complet, toutes générations : cite-les tous ! La partie est gardée, "
        "tu la reprends quand tu veux.",
        "kind": "list",
        "hints": ["number", "silhouette"],
    },
    "morpion": {
        "label": "Pokémorpion",
        "description": "Une grille 3 × 3 : trouve pour chaque case un Pokémon qui respecte le critère de sa ligne et "
        "celui de sa colonne. Chaque Pokémon ne sert qu'une fois !",
        "kind": "grid",
        "hints": [],
    },
}
# Modes au long cours : la partie reste ouverte (reprise a chaque visite), ses points comptent au fur et a mesure.
SAVED_MODES = {"tout"}
# Modes repris la ou on en etait (meme choix de generations), mais dont les points ne comptent qu'a la fin.
RESUMED_MODES = {"generation"}
# Le numero vers le nom : a la place, il faut donner un numero (plus grand / plus petit) avec 5 essais.
NUMBER_MAX_WRONG = 5


class QuizError(ValueError):
    """Demande impossible (mode inconnu, generation vide, Pokedex pas importe...)."""


# ----- Noms -----


def plain(name: str) -> str:
    """'Nidoran♀' -> 'nidoranf', 'M. Mime' -> 'mmime', 'Électhor' -> 'electhor'."""
    text = name.replace("♀", "f").replace("♂", "m")
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().casefold()
    return re.sub(r"[^a-z0-9]", "", text)


def _close(text: str, name: str) -> bool:
    return len(name) > MAX_TYPO_FREE_LENGTH and distance(text, name) <= 1


def recognize(answer: str, pokemons: list[Pokemon], candidates: set[int] | None = None) -> list[int]:
    """
    Les Pokemon que designe la reponse : nom exact (francais ou anglais), sinon a une faute pres parmi les
    candidats (les reponses attendues), puis parmi tous.
    """
    text = plain(answer)
    if not text:
        return []
    exact = [p.id for p in pokemons if text in (plain(p.name_fr), plain(p.name_en))]
    if exact:
        return exact
    for pool in ([p for p in pokemons if p.id in candidates] if candidates else [], pokemons):
        close = [p.id for p in pool if _close(text, plain(p.name_fr)) or _close(text, plain(p.name_en))]
        if close:
            return close
    return []


# ----- Donnees -----


def types_fr(p: Pokemon) -> list[str]:
    return [TYPES_FR.get(t, t) for t in (p.type1, p.type2) if t]


def summary(p: Pokemon, image: bool = True) -> dict:
    return {
        "id": p.id,
        "name": p.name_fr,
        "imageUrl": p.image_url if image else None,
        "types": types_fr(p),
        "generation": p.generation,
    }


def _all(session: Session, generation: int | None = None) -> list[Pokemon]:
    query = select(Pokemon).order_by(Pokemon.id)
    if generation:
        query = query.where(Pokemon.generation == generation)
    return list(session.scalars(query).all())


def status(session: Session) -> dict:
    count = session.scalar(select(func.count()).select_from(Pokemon)) or 0
    generations = session.scalars(select(Pokemon.generation).distinct().order_by(Pokemon.generation)).all()
    imported = session.scalar(select(func.max(Pokemon.imported_at)))
    return {
        "count": count,
        "generations": list(generations),
        "importedAt": imported.isoformat(timespec="minutes") if imported else None,
        "types": [{"value": k, "label": v} for k, v in TYPES_FR.items()],
    }


def modes() -> list[dict]:
    return [
        {
            "key": key,
            "label": m["label"],
            "description": m["description"],
            "kind": m["kind"],
            "hints": [{"kind": h, "label": HINTS[h]} for h in m["hints"]],
        }
        for key, m in MODES.items()
    ]


# ----- Questions -----


def _pool(session: Session, generation: int | None) -> list[Pokemon]:
    pool = _all(session, generation)
    if pool:
        return pool
    if generation and session.scalar(select(func.count()).select_from(Pokemon)):
        raise QuizError(f"Aucun Pokémon importé pour la génération {generation}.")
    raise QuizError("Le Pokédex est vide : lance d'abord l'import (python -m app.pokemon.importer).")


def _new_state(question: dict, answer: list[int], **extra) -> dict:
    return {"question": question, "answer": answer, "found": [], "wrong": 0, "hints": [], "feedback": None, **extra}


def _question_qui(session: Session, generation: int | None, **_) -> dict:
    p = rng.choice(_pool(session, generation))
    return _new_state({"prompt": "Qui est-ce ?", "imageUrl": p.image_url, "silhouette": True}, [p.id])


def _question_numero(session: Session, generation: int | None, **_) -> dict:
    p = rng.choice(_pool(session, generation))
    if rng.random() < 0.5:
        return _new_state({"prompt": f"Quel Pokémon porte le numéro {p.id} ?", "number": p.id}, [p.id])
    question = {"prompt": f"Quel est le numéro de {p.name_fr} dans le Pokédex ?", "name": p.name_fr, "askNumber": True}
    return _new_state(question, [p.id], kind="number", maxWrong=NUMBER_MAX_WRONG)


def _question_types(session: Session, generation: int | None, **_) -> dict:
    gen = generation or rng.choice(status(session)["generations"] or [0])
    pool = _pool(session, gen)
    pairs = sorted({(p.type1, p.type2) for p in pool if p.type2})
    if not pairs:
        raise QuizError("Aucun Pokémon à double type dans cette génération.")
    type1, type2 = rng.choice(pairs)
    answer = [p.id for p in pool if p.type1 == type1 and p.type2 == type2]
    question = {
        "prompt": (
            f"Génération {gen} : quels Pokémon sont de type 1 {TYPES_FR[type1]} et de type 2 {TYPES_FR[type2]} ?"
        ),
        "generation": gen,
        "count": len(answer),
    }
    return _new_state(question, answer)


def _gens_label(gens: list[int], available: list[int]) -> str:
    if len(gens) == 1:
        return f"de la génération {gens[0]}"
    if gens == available:
        return "de toutes les générations"
    return "des générations " + ", ".join(map(str, gens[:-1])) + f" et {gens[-1]}"


def _question_generation(session: Session, generation: int | None, generations: list[int] | None = None, **_) -> dict:
    """Une ou plusieurs generations cochees, reunies dans une seule grille (ordre du Pokedex national)."""
    available = status(session)["generations"]
    gens = sorted(set(generations or ([generation] if generation else [rng.choice(available or [0])])))
    for gen in gens:
        _pool(session, gen)  # generation sans Pokemon importe : refus explicite
    answer = [p.id for p in _all(session) if p.generation in gens]
    # "dex" : les numeros, une case chacun dans la grille (les noms restent caches).
    question = {"prompt": f"Cite tous les Pokémon {_gens_label(gens, available)}.", "count": len(answer), "dex": answer}
    if len(gens) == 1:
        question["generation"] = gens[0]
    else:
        question["generations"] = gens
    return _new_state(question, answer)


def _question_citer(session: Session, generation: int | None, type_: str | None = None, **_) -> dict:
    pool = _pool(session, generation)
    chosen = type_ if type_ in TYPES_FR else rng.choice(sorted({p.type1 for p in pool}))
    answer = [p.id for p in pool if chosen in (p.type1, p.type2)]
    where = f" de la génération {generation}" if generation else ""
    question = {
        "prompt": f"Cite tous les Pokémon de type {TYPES_FR[chosen]}{where} !",
        "count": len(answer),
    }
    return _new_state(question, answer)


def _question_compare(session: Session, generation: int | None, **_) -> dict:
    pool = _pool(session, generation)
    if len(pool) < 2:
        raise QuizError("Pas assez de Pokémon pour un duel.")
    column = rng.choice(list(COMPARE))
    for _attempt in range(50):
        a, b = rng.sample(pool, 2)
        if getattr(a, column) != getattr(b, column):
            break
    else:
        raise QuizError("Impossible de trouver un duel sans égalité.")
    winner = "a" if getattr(a, column) > getattr(b, column) else "b"
    question = {
        "prompt": COMPARE[column],
        "choices": [{"key": "a", **summary(a)}, {"key": "b", **summary(b)}],
    }
    values = {"a": _measure(a, column), "b": _measure(b, column)}
    return _new_state(question, [a.id if winner == "a" else b.id], choice=winner, values=values)


def _measure(p: Pokemon, column: str) -> str:
    if column == "height":
        return f"{p.height / 10:g} m"
    if column == "weight":
        return f"{p.weight / 10:g} kg"
    return str(getattr(p, column))


def _question_evolution(session: Session, generation: int | None, **_) -> dict:
    everyone = {p.id: p for p in _all(session)}
    pool = _pool(session, generation)
    children: dict[int, list[int]] = {}
    for p in everyone.values():
        if p.evolves_from:
            children.setdefault(p.evolves_from, []).append(p.id)
    candidates = [p for p in pool if p.id in children or (p.evolves_from and p.evolves_from in everyone)]
    if not candidates:
        raise QuizError("Aucune évolution connue dans cette génération.")
    p = rng.choice(candidates)
    has_parent = bool(p.evolves_from and p.evolves_from in everyone)
    if p.id in children and (not has_parent or rng.random() < 0.5):
        answer = sorted(children[p.id])
        prompt = f"En quoi évolue {p.name_fr} ?"
    else:
        answer = [p.evolves_from]
        prompt = f"De quel Pokémon évolue {p.name_fr} ?"
    return _new_state({"prompt": prompt, "name": p.name_fr, "imageUrl": p.image_url}, answer)


def _question_intrus(session: Session, generation: int | None, **_) -> dict:
    pool = _pool(session, generation)
    by_type: dict[str, list[Pokemon]] = {}
    for p in pool:
        for t in (p.type1, p.type2):
            if t:
                by_type.setdefault(t, []).append(p)
    usable = [t for t, members in by_type.items() if len(members) >= 3 and len(members) < len(pool)]
    if not usable:
        raise QuizError("Pas assez de Pokémon pour trouver l'intrus.")
    shared = rng.choice(sorted(usable))
    group = rng.sample(by_type[shared], 3)
    intruder = rng.choice([p for p in pool if shared not in (p.type1, p.type2)])
    choices = [*group, intruder]
    rng.shuffle(choices)
    question = {"prompt": "Trois de ces Pokémon partagent un type : lequel est l'intrus ?"}
    question["choices"] = [{"key": str(p.id), **summary(p), "types": []} for p in choices]
    return _new_state(question, [intruder.id], choice=str(intruder.id), shared=shared)


def _question_fort(session: Session, generation: int | None, **_) -> dict:
    p = rng.choice(_pool(session, generation))
    best = max(getattr(p, column) for column in STATS)
    question = {
        "prompt": f"Quel est le point fort de {p.name_fr} ?",
        "name": p.name_fr,
        "imageUrl": p.image_url,
        "types": types_fr(p),
        "choices": [{"key": column, "name": label, "imageUrl": None, "types": []} for column, label in STATS.items()],
    }
    # Egalite au sommet : chacune des stats a egalite est une bonne reponse.
    tops = [column for column in STATS if getattr(p, column) == best]
    values = {column: str(getattr(p, column)) for column in STATS}
    return _new_state(question, [p.id], choice=tops, values=values)


def _draft_question(p: Pokemon, used: list[str], turn: int) -> dict:
    """Le tour en cours de "Devine les stats" : le Pokemon (sans ses stats) et les statistiques encore libres."""
    return {
        "prompt": f"Tour {turn} / {len(STATS)} : quelle est la statistique la plus haute de {p.name_fr} ?",
        "name": p.name_fr,
        "imageUrl": p.image_url,
        "types": types_fr(p),
        "choices": [{"key": c, "name": label, "used": c in used} for c, label in STATS.items()],
    }


def _question_draft(session: Session, generation: int | None, **_) -> dict:
    pool = _pool(session, generation)
    if len(pool) < len(STATS):
        raise QuizError("Pas assez de Pokémon pour six tours.")
    lineup = rng.sample(pool, len(STATS))  # cache : les Pokemon des tours a venir
    return _new_state(_draft_question(lineup[0], [], 1), [p.id for p in lineup], turns=[])


def _question_devine(session: Session, generation: int | None, **_) -> dict:
    p = rng.choice(_pool(session, generation))
    where = f" de la génération {generation}" if generation else ""
    question = {"prompt": f"Devine le Pokémon secret{where} !"}
    return _new_state(question, [p.id], guesses=[], maxWrong=GUESS_MAX_WRONG)


def _question_tout(session: Session, generation: int | None, **_) -> dict:
    answer = [p.id for p in _pool(session, None)]  # toujours tout le Pokedex, quelle que soit la generation
    question = {
        "prompt": "Cite tous les Pokémon du Pokédex, toutes générations confondues !",
        "count": len(answer),
        "dex": answer,  # grille facon Pokedex, dans l'ordre national
    }
    return _new_state(question, answer)


def _question_morpion(session: Session, generation: int | None, **_) -> dict:
    built = grid.build(rng, _pool(session, generation), _all(session))
    if built is None:
        raise QuizError("Pas assez de Pokémon pour construire une grille.")
    rows, cols, cells = built
    question = {"prompt": "Remplis la grille : un Pokémon différent par case.", "rows": rows, "cols": cols}
    # "found" suit l'ordre des reponses ; "placed" dit dans quelle case. Les valables ne sont jamais envoyes a l'ecran.
    return _new_state(
        question, [], cells=cells, placed=[None] * grid.CELLS, earned=[0] * grid.CELLS, misses=[0] * grid.CELLS
    )


QUESTIONS = {
    "qui": _question_qui,
    "types": _question_types,
    "generation": _question_generation,
    "numero": _question_numero,
    "citer": _question_citer,
    "draft": _question_draft,
    "compare": _question_compare,
    "evolution": _question_evolution,
    "intrus": _question_intrus,
    "fort": _question_fort,
    "devine": _question_devine,
    "tout": _question_tout,
    "morpion": _question_morpion,
}


# ----- Parties -----


def _state(round_: QuizRound) -> dict:
    return json.loads(round_.state)


def _save(round_: QuizRound, state: dict) -> None:
    round_.state = json.dumps(state, ensure_ascii=False)


def kind_of(round_: QuizRound, state: dict) -> str:
    return state.get("kind") or MODES[round_.mode]["kind"]


def start(
    session: Session,
    person: int,
    mode: str,
    now: datetime,
    generation: int | None = None,
    type_: str | None = None,
    generations: list[int] | None = None,
) -> QuizRound:
    if mode not in MODES:
        raise QuizError(f"Mode inconnu : {mode}")
    if mode in SAVED_MODES:
        ongoing = session.scalars(
            select(QuizRound)
            .where(QuizRound.person_id == person, QuizRound.mode == mode, QuizRound.finished.is_(False))
            .order_by(QuizRound.id.desc())
        ).first()
        if ongoing is not None:
            return ongoing  # on reprend ou on en etait
    state = QUESTIONS[mode](session, generation, now=now, type_=type_, generations=generations)
    if mode in RESUMED_MODES:
        ongoing = _ongoing_same_question(session, person, mode, state["question"])
        if ongoing is not None:
            return ongoing  # meme(s) generation(s) deja commencee(s) : on reprend les Pokemon deja cites
    round_ = QuizRound(person_id=person, mode=mode, points=0, finished=False, started_at=now.replace(tzinfo=None))
    _save(round_, state)
    session.add(round_)
    session.commit()
    return round_


def _ongoing_same_question(session: Session, person: int, mode: str, question: dict) -> QuizRound | None:
    """La derniere partie pas finie de ce mode qui porte sur les memes generations."""
    wanted = question.get("generations") or [question.get("generation")]
    rounds = session.scalars(
        select(QuizRound)
        .where(QuizRound.person_id == person, QuizRound.mode == mode, QuizRound.finished.is_(False))
        .order_by(QuizRound.id.desc())
    )
    for round_ in rounds:
        q = _state(round_)["question"]
        if (q.get("generations") or [q.get("generation")]) == wanted:
            return round_
    return None


def _hint_cost(state: dict) -> int:
    return HINT_COST * len(state["hints"])


def _finish(round_: QuizRound, state: dict, points: int, now: datetime) -> None:
    round_.points = max(0, points)
    round_.finished = True
    round_.finished_at = now.replace(tzinfo=None)
    _save(round_, state)


def _expired(state: dict, now: datetime) -> bool:
    deadline = state.get("deadline")
    if not deadline:
        return False
    limit = datetime.fromisoformat(deadline) + timedelta(seconds=CITE_GRACE_SECONDS)
    return now.replace(tzinfo=None) > limit


def _list_points(state: dict) -> int:
    return len(state["found"]) - _hint_cost(state)


def check_time(session: Session, round_: QuizRound, now: datetime) -> None:
    """Partie chronometree terminee si le temps est ecoule (meme sans nouvelle reponse)."""
    state = _state(round_)
    if not round_.finished and _expired(state, now):
        state["feedback"] = {"ok": False, "message": "Temps écoulé !"}
        _finish(round_, state, _list_points(state), now)
        session.commit()


def answer(session: Session, round_: QuizRound, value: str, now: datetime, cell: int | None = None) -> None:
    if round_.finished:
        raise QuizError("Cette partie est terminée.")
    state = _state(round_)
    kind = kind_of(round_, state)
    value = (value or "").strip()
    if kind == "choice":
        _answer_choice(round_, state, value, now)
    elif kind == "number":
        _answer_number(round_, state, value, now)
    elif kind == "guess":
        _answer_guess(session, round_, state, value, now)
    elif kind == "draft":
        _answer_draft(session, round_, state, value, now)
    elif kind == "list":
        if _expired(state, now):
            state["feedback"] = {"ok": False, "message": "Temps écoulé !"}
            _finish(round_, state, _list_points(state), now)
        else:
            _answer_list(session, round_, state, value, now)
    elif kind == "grid":
        _answer_grid(session, round_, state, value, now, cell)
    else:
        _answer_single(session, round_, state, value, now)
    if round_.mode in SAVED_MODES and not round_.finished:
        round_.points = max(0, _list_points(state))  # points acquis au fur et a mesure
    _save(round_, state)
    session.commit()


def _answer_choice(round_: QuizRound, state: dict, value: str, now: datetime) -> None:
    right = state["choice"]  # une cle, ou plusieurs (point fort : egalite au sommet)
    ok = value in right if isinstance(right, list) else value == right
    state["picked"] = value
    state["feedback"] = {"ok": ok, "message": "Bravo !" if ok else "Raté !"}
    _finish(round_, state, MODES[round_.mode]["base"] - _hint_cost(state) if ok else 0, now)


def _answer_number(round_: QuizRound, state: dict, value: str, now: datetime) -> None:
    if not value.isdigit():
        state["feedback"] = {"ok": False, "message": "Donne un numéro."}
        return
    target = state["answer"][0]
    if int(value) == target:
        state["feedback"] = {"ok": True, "message": "Bravo !"}
        _finish(round_, state, max(1, MODES[round_.mode]["base"] - _hint_cost(state) - state["wrong"] // 2), now)
        return
    state["wrong"] += 1
    direction = "plus grand" if target > int(value) else "plus petit"
    state["feedback"] = {"ok": False, "message": f"Non, c'est {direction} que {value}."}
    if state["wrong"] >= state["maxWrong"]:
        _finish(round_, state, 0, now)


def _answer_single(session: Session, round_: QuizRound, state: dict, value: str, now: datetime) -> None:
    pokemons = _all(session)
    expected = set(state["answer"])
    ids = recognize(value, pokemons, expected)
    if expected & set(ids):
        state["found"] = sorted(expected & set(ids))[:1]
        state["feedback"] = {"ok": True, "message": "Bravo !"}
        mode = MODES[round_.mode]
        _finish(round_, state, max(1, mode["base"] - _hint_cost(state) - state["wrong"]), now)
        return
    if not ids:
        state["feedback"] = {"ok": False, "message": f"Je ne connais pas « {value} »."}
        return
    state["wrong"] += 1
    name = next(p.name_fr for p in pokemons if p.id == ids[0])
    state["feedback"] = {"ok": False, "message": f"Non, ce n'est pas {name}."}
    if state["wrong"] >= MODES[round_.mode]["maxWrong"]:
        _finish(round_, state, 0, now)


def _total(p: Pokemon) -> int:
    return sum(getattr(p, column) for column in STATS)


def _versus(secret: int | float, guessed: int | float) -> str:
    """Le secret compare a la proposition : "higher" (plus grand), "lower" ou "equal"."""
    if secret == guessed:
        return "equal"
    return "higher" if secret > guessed else "lower"


def _slot(secret: Pokemon, guessed_type: str | None, secret_type: str | None) -> str | None:
    """Un emplacement de type compare au meme emplacement du secret : "exact" (meme type), "partial" (le type
    est celui de l'autre emplacement du secret), "none" ; None si la proposition n'a rien a cet emplacement."""
    if guessed_type is None:
        return None
    if guessed_type == secret_type:
        return "exact"
    return "partial" if guessed_type in (secret.type1, secret.type2) else "none"


def stage_depths(pokemons: dict[int, Pokemon]) -> dict[int, int]:
    """Stade de chaque Pokemon dans sa chaine : 0 = base, 1 = evolution 1, 2 = evolution 2."""
    depths = {}
    for p in pokemons.values():
        depth, cur = 0, p.evolves_from
        while cur and cur in pokemons and depth < len(STAGES) - 1:
            depth, cur = depth + 1, pokemons[cur].evolves_from
        depths[p.id] = depth
    return depths


def compare_guess(secret: Pokemon, guessed: Pokemon, depths: dict[int, int]) -> dict:
    """Une proposition de "Devine-le" et ce qu'elle apprend sur le secret, sans jamais le nommer. Les types
    se comparent emplacement par emplacement (type 1 avec type 1, type 2 avec type 2)."""
    secret_types, guessed_types = {secret.type1, secret.type2} - {None}, {guessed.type1, guessed.type2} - {None}
    shared = "partial" if secret_types & guessed_types else "none"
    types = "exact" if secret_types == guessed_types else shared
    return {
        **summary(guessed),
        "type1": TYPES_FR.get(guessed.type1, guessed.type1),
        "type2": TYPES_FR.get(guessed.type2, guessed.type2) if guessed.type2 else None,
        "stage": STAGES[depths.get(guessed.id, 0)],
        "height": f"{guessed.height / 10:g} m",
        "weight": f"{guessed.weight / 10:g} kg",
        "total": _total(guessed),
        "match": {
            "types": types,  # les deux ensemble (anciennes parties)
            "type1": _slot(secret, guessed.type1, secret.type1),
            "type2": _slot(secret, guessed.type2, secret.type2),
            # higher : le secret est plus evolue que la proposition
            "stage": _versus(depths.get(secret.id, 0), depths.get(guessed.id, 0)),
            "generation": _versus(secret.generation, guessed.generation),
            "height": _versus(secret.height, guessed.height),
            "weight": _versus(secret.weight, guessed.weight),
            "total": _versus(_total(secret), _total(guessed)),
        },
    }


def _answer_guess(session: Session, round_: QuizRound, state: dict, value: str, now: datetime) -> None:
    pokemons = {p.id: p for p in _all(session)}
    secret_id = state["answer"][0]
    ids = recognize(value, list(pokemons.values()), {secret_id})
    if not ids:
        state["feedback"] = {"ok": False, "message": f"Je ne connais pas « {value} »."}
        return
    guessed = secret_id if secret_id in ids else ids[0]
    if any(g["id"] == guessed for g in state["guesses"]):
        state["feedback"] = {"ok": False, "message": "Déjà proposé."}
        return
    state["guesses"].append(compare_guess(pokemons[secret_id], pokemons[guessed], stage_depths(pokemons)))
    if guessed == secret_id:
        state["found"] = [secret_id]
        state["feedback"] = {"ok": True, "message": "Bravo !"}
        _finish(round_, state, max(1, MODES[round_.mode]["base"] - state["wrong"]), now)
        return
    state["wrong"] += 1
    state["feedback"] = {"ok": False, "message": f"Non, ce n'est pas {pokemons[guessed].name_fr}."}
    if state["wrong"] >= state["maxWrong"]:
        _finish(round_, state, 0, now)


def _answer_list(session: Session, round_: QuizRound, state: dict, value: str, now: datetime) -> None:
    pokemons = _all(session)
    expected = set(state["answer"])
    remaining = expected - set(state["found"])
    ids = recognize(value, pokemons, remaining)
    new = [i for i in ids if i in remaining]
    if new:
        state["found"].append(new[0])
        name = next(p.name_fr for p in pokemons if p.id == new[0])
        state["feedback"] = {"ok": True, "message": f"{name} : oui !"}
        if len(state["found"]) == len(expected):
            state["feedback"] = {"ok": True, "message": _complete_message(round_, state)}
            _finish(round_, state, _list_points(state), now)
        return
    if set(ids) & expected:
        state["feedback"] = {"ok": False, "message": "Déjà trouvé."}
        return
    if not ids:
        state["feedback"] = {"ok": False, "message": f"Je ne connais pas « {value} »."}
        return
    state["wrong"] += 1
    name = next(p.name_fr for p in pokemons if p.id == ids[0])
    state["feedback"] = {"ok": False, "message": f"{name} : non."}
    if state.get("maxWrong") and state["wrong"] >= state["maxWrong"]:
        state["feedback"] = {"ok": False, "message": f"{name} : non. Plus d'essai !"}
        _finish(round_, state, _list_points(state), now)


def _complete_message(round_: QuizRound, state: dict) -> str:
    if round_.mode != "generation":
        return "Tu les as tous trouvés, bravo !"
    question = state["question"]
    count = len(state["answer"])
    if question.get("generation"):
        return f"🎉 Génération {question['generation']} terminée : les {count} Pokémon sont trouvés, bravo !"
    gens = question.get("generations") or []
    return f"🎉 Générations {', '.join(map(str, gens))} terminées : les {count} Pokémon sont trouvés, bravo !"


def _answer_draft(session: Session, round_: QuizRound, state: dict, value: str, now: datetime) -> None:
    used = [t["stat"] for t in state["turns"]]
    if value not in STATS or value in used:
        raise QuizError("Choisis une statistique encore libre.")
    pokemons = {p.id: p for p in _all(session)}
    p = pokemons[state["answer"][len(used)]]
    values = {column: getattr(p, column) for column in STATS}
    best = max(values.values())
    # Egalite au sommet : chacune des statistiques a egalite est la plus haute.
    tops = [c for c in STATS if values[c] == best]
    state["turns"].append({"id": p.id, "stat": value, "values": values, "tops": tops})
    used.append(value)
    state["feedback"] = {"ok": None, "message": f"{STATS[value]} pour {p.name_fr} : noté."}
    if len(used) == len(STATS):
        score = sum(t["stat"] in t["tops"] for t in state["turns"])
        state["feedback"] = {"ok": score > 0, "message": f"{score} / {len(STATS)} bien vus."}
        state["question"] = {"prompt": "Ta statistique était-elle la plus haute de chaque Pokémon ?"}
        _finish(round_, state, score, now)
        return
    state["question"] = _draft_question(pokemons[state["answer"][len(used)]], used, len(used) + 1)


def _draft_turns(state: dict, pokemons: dict[int, Pokemon], finished: bool) -> list[dict]:
    """Les tours joues : le Pokemon et la statistique choisie ; a la fin seulement, les valeurs et le verdict."""
    turns = []
    for t in state["turns"]:
        turn = {**summary(pokemons[t["id"]]), "stat": t["stat"], "statLabel": STATS[t["stat"]]}
        if finished:
            turn["ok"] = t["stat"] in t["tops"]
            turn["value"] = t["values"][t["stat"]]
            turn["best"] = [{"label": STATS[c], "value": t["values"][c]} for c in t["tops"]]
        turns.append(turn)
    return turns


def _cell_points(state: dict, cell: int) -> int:
    """Valeur actuelle d'une case : sa rarete, moins 1 par erreur dans cette case (au moins 1)."""
    return max(1, grid.points(len(state["cells"][cell])) - state["misses"][cell])


def _answer_grid(session: Session, round_: QuizRound, state: dict, value: str, now: datetime, cell: int | None) -> None:
    if cell is None:
        raise QuizError("Choisis une case.")
    if state["placed"][cell] is not None:
        raise QuizError("Cette case est déjà remplie.")
    pokemons = _all(session)
    used = set(state["found"])
    valid = set(state["cells"][cell])
    ids = recognize(value, pokemons, valid - used)
    if not ids:
        state["feedback"] = {"ok": False, "message": f"Je ne connais pas « {value} »."}
        return
    names = {p.id: p.name_fr for p in pokemons}
    good = next((i for i in ids if i in valid - used), None)
    if good is not None:
        earned = _cell_points(state, cell)
        state["placed"][cell] = good
        state["earned"][cell] = earned
        state["found"].append(good)
        state["feedback"] = {"ok": True, "message": f"{names[good]} : oui ! +{earned}"}
        if None not in state["placed"]:
            state["feedback"] = {"ok": True, "message": "Grille complète, bravo !"}
            _finish(round_, state, sum(state["earned"]), now)
        return
    already = next((i for i in ids if i in used), None)
    if already is not None:  # pas une erreur : rien n'est perdu
        state["feedback"] = {"ok": False, "message": f"{names[already]} est déjà dans la grille."}
        return
    state["wrong"] += 1
    state["misses"][cell] += 1
    state["feedback"] = {"ok": False, "message": f"{names[ids[0]]} : non."}


def hint(session: Session, round_: QuizRound, kind: str) -> None:
    if round_.finished:
        raise QuizError("Cette partie est terminée.")
    if kind not in MODES[round_.mode]["hints"]:
        raise QuizError(f"Indice indisponible : {kind}")
    state = _state(round_)
    list_mode = kind_of(round_, state) == "list"
    if not list_mode and any(h["kind"] == kind for h in state["hints"]):
        raise QuizError("Indice déjà pris.")
    pokemons = {p.id: p for p in _all(session)}
    if round_.mode == "intrus":
        target = None
    elif list_mode:
        remaining = sorted(set(state["answer"]) - set(state["found"]))
        if not remaining:
            raise QuizError("Il ne reste rien à trouver.")
        # Le plus petit numero restant : l'indice suivant porte sur un autre Pokemon si on le trouve.
        target = pokemons[remaining[0]] if kind == "number" else pokemons[rng.choice(remaining)]
    else:
        target = pokemons[state["answer"][0]]
    state["hints"].append({"kind": kind, "label": HINTS[kind], "value": _hint_value(kind, target, state)})
    if round_.mode in SAVED_MODES:
        round_.points = max(0, _list_points(state))
    _save(round_, state)
    session.commit()


def _hint_value(kind: str, p: Pokemon | None, state: dict) -> object:
    if p is None:  # intrus : le type commun
        return TYPES_FR[state["shared"]]
    if kind in ("image", "silhouette"):
        return p.image_url
    if kind == "types":
        return " / ".join(types_fr(p))
    if kind == "number":
        return p.id
    if kind == "generation":
        return p.generation
    return f"{p.height / 10:g} m, {p.weight / 10:g} kg"  # size


def give_up(session: Session, round_: QuizRound, now: datetime) -> None:
    """Abandon (ou "j'ai fini" dans une liste) : les noms trouves comptent, la reponse est devoilee."""
    if round_.finished:
        return
    state = _state(round_)
    kind = kind_of(round_, state)
    points = {"list": _list_points(state), "grid": sum(state.get("earned", []))}.get(kind, 0)
    state["feedback"] = {"ok": None, "message": "Partie terminée."}
    _finish(round_, state, points, now)
    session.commit()


def view(session: Session, round_: QuizRound) -> dict:
    """La partie telle que l'ecran la voit : la reponse n'apparait qu'une fois la partie terminee."""
    state = _state(round_)
    mode = MODES[round_.mode]
    pokemons = {p.id: p for p in _all(session)} if state["found"] or state.get("turns") or round_.finished else {}
    taken = {h["kind"] for h in state["hints"]}
    kind = kind_of(round_, state)
    result = {
        "id": round_.id,
        "mode": round_.mode,
        "label": mode["label"],
        "kind": kind,
        "question": _question_view(round_, state),
        "hints": state["hints"],
        "availableHints": [{"kind": h, "label": HINTS[h]} for h in mode["hints"] if kind == "list" or h not in taken],
        "hintCost": HINT_COST,
        "found": [summary(pokemons[i]) for i in state["found"] if i in pokemons],
        "wrong": state["wrong"],
        "maxWrong": state.get("maxWrong") or mode.get("maxWrong"),
        "deadline": state.get("deadline"),
        "feedback": state.get("feedback"),
        "finished": round_.finished,
        "points": round_.points,
        "solution": None,
    }
    if "guesses" in state:
        result["guesses"] = state["guesses"]
    if round_.finished:
        result["solution"] = [summary(pokemons[i]) for i in state["answer"] if i in pokemons]
        if "values" in state:
            result["values"] = state["values"]
        if "choice" in state:  # choix : la ou les bonnes propositions, et celle choisie
            right = state["choice"]
            result["right"] = right if isinstance(right, list) else [right]
            result["picked"] = state.get("picked")
        if "shared" in state:
            result["shared"] = TYPES_FR[state["shared"]]
        if round_.mode == "intrus":  # les types se devoilent a la fin
            choices = [{**c, "types": types_fr(pokemons[int(c["key"])])} for c in state["question"]["choices"]]
            result["question"] = {**state["question"], "choices": choices}
    if kind == "draft":
        result["turns"] = _draft_turns(state, pokemons, round_.finished)
        if round_.finished:
            result["solution"] = []  # les tours disent deja tout
    if kind == "grid":
        result["cells"] = [_cell_view(state, i, pokemons, round_.finished) for i in range(grid.CELLS)]
    if kind == "list":  # tous trouves : l'ecran l'annonce en grand
        result["complete"] = round_.finished and len(state["found"]) == len(state["answer"])
    if round_.mode in RESUMED_MODES:
        result["resumed"] = True
    if round_.mode in SAVED_MODES:
        result["saved"] = True
        result["byGeneration"] = _by_generation(session, state)
    if result["question"].get("dex"):
        result["dexHints"] = _dex_hints(session, result["question"]["dex"], set(state["found"]))
    return result


STAGES = ("Base", "Évolution 1", "Évolution 2")


def _dex_hints(session: Session, dex: list[int], found: set[int]) -> dict[str, dict]:
    """Grille du Pokedex : pour chaque case pas encore trouvee, le stade d'evolution (position dans la chaine)
    et les types dans l'ordre (type 1, puis type 2 s'il existe). Gratuits : affiches d'office."""
    rows = session.execute(select(Pokemon.id, Pokemon.evolves_from, Pokemon.type1, Pokemon.type2)).all()
    parent = {r.id: r.evolves_from for r in rows}
    by_id = {r.id: r for r in rows}
    hints = {}
    for p_id in dex:
        if p_id in found or p_id not in by_id:
            continue
        depth, cur = 0, parent.get(p_id)
        while cur and depth < len(STAGES) - 1:
            depth += 1
            cur = parent.get(cur)
        r = by_id[p_id]
        types = [TYPES_FR.get(t, t) for t in (r.type1, r.type2) if t]
        hints[str(p_id)] = {"stage": STAGES[depth], "types": types}
    return hints


def _question_view(round_: QuizRound, state: dict) -> dict:
    """La question ; une partie "Tous les Pokemon" commencee avant la grille du Pokedex la recoit aussi."""
    question = state["question"]
    if round_.mode == "tout" and "dex" not in question:
        return {**question, "dex": sorted(state["answer"])}
    return question


def _cell_view(state: dict, cell: int, pokemons: dict[int, Pokemon], finished: bool) -> dict:
    """Une case : son Pokemon et ses points. A la fin, combien de reponses existaient, jamais lesquelles."""
    placed = pokemons.get(state["placed"][cell])
    return {
        "pokemon": summary(placed) if placed else None,
        "points": state["earned"][cell] if placed else _cell_points(state, cell),
        "possible": len(state["cells"][cell]) if finished else None,
    }


def _by_generation(session: Session, state: dict) -> list[dict]:
    """Progression par generation dans le mode "Tous les Pokemon"."""
    found = set(state["found"])
    totals: dict[int, list[int]] = {}
    for p_id, gen in session.execute(select(Pokemon.id, Pokemon.generation)).all():
        if p_id in state["answer"] or not state["answer"]:
            counts = totals.setdefault(gen, [0, 0])
            counts[1] += 1
            counts[0] += p_id in found
    return [{"generation": g, "found": f, "total": t} for g, (f, t) in sorted(totals.items())]


def _counted():
    """Parties qui comptent : terminees, ou en cours dans un mode au long cours (points deja acquis)."""
    return (QuizRound.finished.is_(True)) | (QuizRound.mode.in_(SAVED_MODES))


def scores(session: Session, person: int) -> list[dict]:
    """Par mode : points cumules, parties jouees, meilleure partie."""
    rows = session.execute(
        select(QuizRound.mode, func.sum(QuizRound.points), func.count(), func.max(QuizRound.points))
        .where(QuizRound.person_id == person, _counted())
        .group_by(QuizRound.mode)
    ).all()
    by_mode = {r[0]: r for r in rows}
    return [
        {
            "mode": key,
            "label": m["label"],
            "points": int(by_mode[key][1]) if key in by_mode else 0,
            "played": int(by_mode[key][2]) if key in by_mode else 0,
            "best": int(by_mode[key][3]) if key in by_mode else 0,
        }
        for key, m in MODES.items()
    ]


def leaderboard(session: Session, mode: str | None = None) -> list[dict]:
    """
    Classement par points, toutes personnes du foyer confondues : pour un mode, ou tous modes additionnes.
    A egalite de points, le meilleur record puis le moins de parties passent devant.
    """
    if mode is not None and mode not in MODES:
        raise QuizError(f"Mode inconnu : {mode}")
    query = select(QuizRound.person_id, func.sum(QuizRound.points), func.count(), func.max(QuizRound.points)).where(
        _counted()
    )
    if mode:
        query = query.where(QuizRound.mode == mode)
    rows = session.execute(query.group_by(QuizRound.person_id)).all()
    ranked = sorted(
        ({"person": r[0], "points": int(r[1] or 0), "played": int(r[2]), "best": int(r[3] or 0)} for r in rows),
        key=lambda r: (-r["points"], -r["best"], r["played"], r["person"]),
    )
    rank, previous = 0, None
    for i, row in enumerate(ranked, start=1):
        if row["points"] != previous:
            rank, previous = i, row["points"]
        row["rank"] = rank  # ex-aequo : meme rang
    return ranked
