"""
Questions vocales sur un joueur de tennis : dernier match joue et prochain match, lus dans tennis-results (fiche du
joueur et tableaux). Chaque fonction renvoie la phrase a dire ; httpx.HTTPError si tennis-results ne repond pas.
"""

import re
from collections.abc import Callable

import httpx

from app.textmatch import distance, normalize

SURFACES = {"HARD": "dur", "CLAY": "terre battue", "GRASS": "gazon", "CARPET": "moquette"}
CATEGORIES = {"GRAND_SLAM": "Grand Chelem", "MASTERS_1000": "Masters 1000", "NEXT_GEN": "Next Gen Finals"}
ROUNDS = {
    "F": "la finale",
    "SF": "la demi-finale",
    "QF": "le quart de finale",
    "R16": "le huitième de finale",
    "RR": "un match de poule",
}
ENTRY_TYPES = {
    "WILD_CARD": "wildcard",
    "QUALIFIER": "sorti des qualifications",
    "LUCKY_LOSER": "repêché des qualifications",
    "ALTERNATE": "remplaçant",
    "PROTECTED_RANKING": "entré avec un classement protégé",
    "SPECIAL_EXEMPT": "exempté des qualifications",
    "NEW_GENERATION": "invité au titre de la nouvelle génération",
}
TO_PLAY = {"PENDING", "SCHEDULED"}

# Ecritures differentes d'un meme son : "Djokovitch" et "Djokovic", "Roublev" et "Rublev", "Alcarasse" et "Alcaraz".
_SOUNDS = [
    ("tch", "c"), ("ph", "f"), ("h", ""), ("ou", "u"), ("oo", "u"), ("ck", "k"), ("c", "k"), ("q", "k"),
    ("x", "ks"), ("z", "s"), ("w", "v"), ("v", "f"), ("y", "i"),
]  # fmt: skip


def _get(client: httpx.Client, url: str) -> list | dict:
    response = client.get(url)
    response.raise_for_status()
    return response.json()


def _sound(text: str) -> str:
    text = normalize(text).replace(" ", "")
    for written, heard in _SOUNDS:
        text = text.replace(written, heard)
    return re.sub(r"(.)\1+", r"\1", text).rstrip("e")


def find_players(name: str, players: list[dict]) -> list[dict]:
    """
    Les joueurs que designe le nom entendu, du critere le plus sur au plus tolerant : nom complet, nom de famille,
    une partie du nom ("Minaur"), meme prononciation, puis une petite difference (noms d'au moins 7 lettres :
    "Nadal" ne doit pas devenir "Nagal"). Vide si aucun, plusieurs si le nom est ambigu.
    """
    said = normalize(name)
    words, sound = set(said.split()), _sound(name)
    if not sound:
        return []

    def last(p: dict) -> str:
        return normalize(p["lastName"])

    def full(p: dict) -> str:
        return f"{normalize(p.get('firstName') or '')} {last(p)}".strip()

    def sounds(p: dict) -> set[str]:
        return {_sound(last(p)), _sound(full(p)), _sound(f"{last(p)} {p.get('firstName') or ''}")}

    checks: list[Callable[[dict], bool]] = [
        lambda p: words == set(full(p).split()),
        lambda p: said == last(p),
        lambda p: words <= set(full(p).split()) and bool(words & set(last(p).split())),
        lambda p: sound in sounds(p),
    ]
    for check in checks:
        found = [p for p in players if check(p)]
        if found:
            return found
    if len(sound) < 7:
        return []
    gaps = [(min(distance(sound, s) for s in sounds(p)), p) for p in players]
    best = min((gap for gap, _ in gaps), default=99)
    return [p for gap, p in gaps if gap == best] if best <= len(sound) // 5 else []


def _nice(text: str) -> str:
    """Noms en capitales dans tennis-results, qu'Alexa pourrait epeler : "O'CONNELL" -> "O'Connell"."""
    return re.sub(r"(?<![\w'])([od]')?\w", lambda m: m[0].upper(), text.lower())


def player_name(p: dict) -> str:
    return _nice(f"{p.get('firstName') or ''} {p['lastName']}".strip())


def tournament_name(name: str) -> str:
    """'tournoi de Roland Garros', 'tournoi d'Acapulco', 'tournoi de l'US Open', 'tournoi de Lyon Challenger'."""
    text = re.sub(r"\bCh\b", "Challenger", _nice(name)).replace("Us Open", "US Open")
    if text.endswith("Open"):
        return f"tournoi de l'{text}"
    return f"tournoi d'{text}" if text[0] in "AEIOU" else f"tournoi de {text}"


def round_name(label: str | None, order: int) -> str:
    if label in ROUNDS:
        return ROUNDS[label]
    rank = "1er" if order == 1 else f"{order}e"
    return f"le {rank} tour" + (" des qualifications" if (label or "").startswith("Q") else "")


def spoken_score(score: str | None) -> str:
    """'6-4 21ab' -> '6-4, 2-1, abandon'."""
    text = re.sub(r"(\d)-?(\d)\s*ab\b", r"\1-\2 abandon", score or "")
    return ", ".join(text.split()) or "non renseigné"


def _status(entry: dict) -> str:
    seed = f"tête de série numéro {entry['seed']}" if entry.get("seed") else ""
    parts = [seed, ENTRY_TYPES.get(entry.get("entryType") or "", "")]
    return " et ".join(p for p in parts if p) or "qui n'est pas tête de série"


def _about_player(client: httpx.Client, base_url: str, said: str, answer: Callable[[str, dict], str]) -> str:
    """Retrouve le joueur puis repond avec son nom et sa fiche ; sinon dit pourquoi ce n'est pas possible."""
    found = find_players(said, _get(client, f"{base_url}/api/players"))
    if len(found) > 1:
        found = [p for p in found if p.get("favorite")] or found
    if not found:
        return f"{said} ne fait pas partie des joueurs que je suis."
    if len(found) > 1:
        names = [player_name(p) for p in found[:4]]
        return f"Il y a plusieurs joueurs de ce nom, par exemple {' ou '.join(names)}. Redemandez avec le prénom."
    profile = _get(client, f"{base_url}/api/players/{found[0]['id']}/profile")
    return answer(player_name(found[0]), profile)


def last_match(client: httpx.Client, base_url: str, said: str) -> str:
    def answer(name: str, profile: dict) -> str:
        # Tournois et matchs sont deja ranges du plus recent au plus ancien ; un "bye" n'est pas un match joue.
        played = ((t, m) for t in profile["tournaments"] for m in t["matches"] if not m["bye"])
        t, m = next(played, (None, None))
        if m is None:
            return f"Je n'ai encore aucun match joué enregistré pour {name}."
        opponent = player_name(m["opponent"])
        surface = f" sur {SURFACES[t['surface']]}" if t.get("surface") in SURFACES else ""
        category = t.get("category") or ""
        category = f", catégorie {CATEGORIES.get(category, category.replace('_', ' '))}" if category else ""
        # Le score est ecrit du point de vue du vainqueur : sans son nom, on ne saurait pas qui a gagne.
        return (
            f"{name} a joué {round_name(m['roundLabel'], m['roundOrder'])} du {tournament_name(t['tournamentName'])}"
            f"{surface}{category}, contre {opponent}. "
            f"Score : {spoken_score(m['score'])}. Victoire de {name if m['won'] else opponent}."
        )

    return _about_player(client, base_url, said, answer)


def _to_play(matches: list[dict], player_id: int) -> list[tuple[dict, dict | None]]:
    """(match, adversaire ou None) du prochain tour a jouer ; plusieurs seulement dans une poule."""
    mine = []
    for m in matches:
        sides = [m.get("entry1"), m.get("entry2")]
        ids = [(e or {}).get("playerId") for e in sides]
        if m["status"] in TO_PLAY and player_id in ids:
            mine.append((m, sides[1 - ids.index(player_id)]))
    first = min((m["roundOrder"] for m, _ in mine), default=0)
    return [(m, other) for m, other in mine if m["roundOrder"] == first]


def _describe_next(name: str, tournament: str, coming: list[tuple[dict, dict | None]]) -> str:
    match = coming[0][0]
    start = f"{name} doit jouer {round_name(match['roundLabel'], match['roundOrder'])} du {tournament}"
    known = [e for _, e in coming if e and e.get("playerId")]
    if known:
        opponents = [
            f"{player_name({'firstName': e.get('playerFirstName'), 'lastName': e['playerLastName']})}, {_status(e)}"
            for e in known
        ]
        return f"{start}, contre {', et un autre contre '.join(opponents)}."
    other = coming[0][1]
    if other and other.get("entryType") == "QUALIFIER":
        return f"{start}, contre un joueur sorti des qualifications, qui n'est pas encore connu."
    if match["roundOrder"] == 1:
        return f"{start}, mais l'adversaire n'est pas encore connu : le tirage n'est pas complet."
    return f"{start}, mais l'adversaire n'est pas encore connu : il sort d'un match qui reste à jouer."


def next_match(client: httpx.Client, base_url: str, said: str) -> str:
    def answer(name: str, profile: dict) -> str:
        player_id = profile["player"]["id"]
        waiting = None
        # Du plus ancien au plus recent : le tournoi en cours passe avant ceux des semaines suivantes.
        for result in reversed([t for t in profile["tournaments"] if t["inProgress"]]):
            t = _get(client, f"{base_url}/api/tournaments/{result['tournamentId']}")
            if t["status"] == "COMPLETED":
                continue
            tournament = tournament_name(t["name"])
            for draw_id in (t["id"], t.get("qualifyingTournamentId")):
                if draw_id is None:
                    continue
                coming = _to_play(_get(client, f"{base_url}/api/tournaments/{draw_id}/matches"), player_id)
                if coming:
                    return _describe_next(name, tournament, coming)
            waiting = waiting or tournament
        if waiting:
            return f"{name} est toujours en lice au {waiting}, mais son prochain match n'est pas encore connu."
        return (
            f"Je ne connais pas encore le prochain match de {name} : aucun tableau en cours avec ce joueur, "
            "le tirage n'est peut-être pas encore fait."
        )

    return _about_player(client, base_url, said, answer)
