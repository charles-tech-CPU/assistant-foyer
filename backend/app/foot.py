"""
Questions vocales sur une equipe de foot : dernier match joue et prochain match, toutes competitions confondues, lus
dans foot-results. Chaque fonction renvoie la phrase a dire, ou None si l'equipe est inconnue ; httpx.HTTPError si
foot-results ne repond pas.
"""

import re
from collections.abc import Callable
from datetime import date

import httpx

from app.alexa import parse_time, spoken_day, spoken_time
from app.sources import get_json
from app.sources.teams import find_teams
from app.textmatch import heard, nice, normalize

# Equipes fictives de foot-results, pour un adversaire pas encore connu : "A DETERMINER (1)".
UNKNOWN_TEAM = "A DETERMINER"
_PREFIX = re.compile(r"^(?:l['’]\s*)?(?:[ée]quipe\s+(?:de\s+la\s+|de\s+l['’]\s*|des\s+|de\s+|du\s+|d['’]\s*))?", re.I)
_ARTICLE = re.compile(r"^(?:le|la|les)\s+", re.I)
# Abreviations de foot-results a dire en entier, et sigles a laisser en capitales (ceux sans voyelle le restent seuls).
_SPOKEN = {"ATL.": "Atlético", "ATH.": "Athletic", "UTD": "United", "B.": "Borussia", "A COROGNE": "La Corogne"}
_ACRONYMS = {"AC", "AS", "AZ", "AEK", "AIK", "CE", "KAA", "PAOK", "RAAL", "VA", "II"}
_MASCULINE = {"Portugal", "Danemark", "Luxembourg", "Montenegro", "Kosovo", "Belarus", "Liechtenstein", "Kazakhstan"}
_MASCULINE |= {"Pays de Galles"}


def find_club(name: str, teams: list[dict]) -> tuple[list[dict], bool]:
    """
    Les equipes que designe le nom entendu : nom, alias ou sigle (find_teams, comme pour le brief), avec ou sans
    article ("l'OM", "le Barça", "l'equipe de France"), puis une partie du nom ("Leverkusen"), puis la prononciation.
    Le booleen dit si le nom est ambigu ; sinon, plusieurs fiches sont un meme club en double (meme pays).
    """
    teams = [t for t in teams if not t["name"].upper().startswith(UNKNOWN_TEAM)]
    # Le nom complet d'abord : "Le Havre", "La Corogne".
    forms = [name, _PREFIX.sub("", name), _ARTICLE.sub("", _PREFIX.sub("", name))]
    if re.fullmatch(r"\w( \w)+", spelled := normalize(forms[-1])):
        forms.append(spelled.replace(" ", ""))  # sigle epele par Alexa : "o. m."
    for form in forms:
        found = find_teams(form, teams)
        if found:
            return found, len({t.get("country") for t in found}) > 1
    words = set(normalize(forms[-1]).split())
    partial = [t for t in teams if words and words <= set(normalize(t["name"]).split())]
    found = partial or heard(forms[-1], teams, lambda t: [t["name"]])
    return found, len(found) > 1


def team_name(name: str) -> str:
    """'ATL. MADRID' -> 'Atlético Madrid', 'AS MONACO' -> 'AS Monaco', 'PSG' -> 'PSG'."""
    if name in _SPOKEN:
        return _SPOKEN[name]

    def word(w: str) -> str:
        if w in _SPOKEN:
            return _SPOKEN[w]
        return w if w in _ACRONYMS or not re.search(r"[AEIOUY]", w.upper()) else nice(w)

    return " ".join(word(w) for w in name.split())


def competition_name(m: dict) -> str:
    """'championnat d'Espagne', 'coupe du Portugal', 'Ligue des Champions' (sans l'annee)."""
    kind = {"LEAGUE": "championnat", "DOMESTIC_CUP": "coupe"}.get(m.get("competitionType") or "")
    country = m.get("competitionCountry")
    if not kind or not country:
        return re.sub(r"\s+\d{4}$", "", m["competitionName"])
    if country in ("Pays-Bas", "Iles Feroe"):
        return f"{kind} des {country}"
    if country in _MASCULINE:
        return f"{kind} du {country}"
    return f"{kind} d'{country}" if normalize(country)[0] in "aeiou" else f"{kind} de {country}"


def round_name(label: str | None) -> str:
    """'J14' -> '14e journée', '3E TOUR QUALIF - Aller' -> '3e tour de qualification, match aller' ; '' si vague."""
    # "Coupe nationale (a determiner : QF-QF)" : le tour n'est pas encore connu.
    text = re.sub(r"\s*\(.*?\)", "", label or "").strip().lower()
    if day := re.fullmatch(r"j(\d+)", text):
        return "1re journée" if day[1] == "1" else f"{day[1]}e journée"
    if text == "coupe nationale":
        return ""
    text = re.sub(r"\bqualif\b", "de qualification", text)
    text = re.sub(r"\b(\d+e|quart|barrage|demi-finale)s\b", r"\1", text)
    return re.sub(r"\s+-\s+(aller|retour)$", r", match \1", text)


def _context(m: dict) -> str:
    return "Compétition : " + ", ".join(p for p in (competition_name(m), round_name(m.get("roundLabel"))) if p) + "."


def _versus(m: dict, ids: set[int]) -> str:
    """'à domicile contre Lyon' ; sans lieu si l'adversaire n'est pas connu (le tirage non plus)."""
    home = m["team1Id"] in ids
    opponent = m["team2Name"] if home else m["team1Name"]
    if opponent.upper().startswith(UNKNOWN_TEAM):
        return "contre un adversaire qui n'est pas encore connu"
    place = "sur terrain neutre" if m.get("neutral") else "à domicile" if home else "à l'extérieur"
    return f"{place} contre {team_name(opponent)}"


def _outcome(own: int, other: int) -> str:
    """Le plus grand score d'abord, comme on le dit : 'défaite 2 à 1'."""
    word = "match nul" if own == other else "victoire" if own > other else "défaite"
    return f"{word} {max(own, other)} à {min(own, other)}"


def _result(m: dict, ids: set[int]) -> str:
    own, other = ("1", "2") if m["team1Id"] in ids else ("2", "1")
    text = _outcome(m[f"score{own}"], m[f"score{other}"])
    if m.get("status") == "FORFEIT":
        text += " sur tapis vert"
    if m.get("penaltyScore1") is not None and m.get("penaltyScore2") is not None:
        text += f", puis {_outcome(m[f'penaltyScore{own}'], m[f'penaltyScore{other}'])} aux tirs au but"
    return f"Résultat : {text}."


def _when(m: dict) -> tuple[str, str, int]:
    return m.get("date") or "", m.get("time") or "", m["id"]


Reply = Callable[[str, set[int], list[dict]], str]


def _about_team(client: httpx.Client, base_url: str, said: str, answer: Reply) -> str | None:
    """Retrouve l'equipe puis repond avec son nom, ses fiches et ses matchs ; None si elle est inconnue."""
    found, ambiguous = find_club(said, get_json(client, f"{base_url}/api/teams"))
    if not found:
        return None
    if ambiguous:
        names = " ou ".join(team_name(t["name"]) for t in found[:4])
        return f"Il y a plusieurs équipes de ce nom, par exemple {names}. Redemandez avec le nom complet."
    matches = {
        m["id"]: m for t in found for m in get_json(client, f"{base_url}/api/matches", teamId=t["id"])
    }  # fmt: skip
    return answer(team_name(found[0]["name"]), {t["id"] for t in found}, list(matches.values()))


def last_match(client: httpx.Client, base_url: str, today: date, said: str) -> str | None:
    def answer(name: str, ids: set[int], matches: list[dict]) -> str:
        # Sans date (vieux tours de qualification) : range avant tous les autres.
        played = [m for m in matches if m.get("score1") is not None and m.get("score2") is not None]
        if not played:
            return f"Je n'ai encore aucun match joué enregistré pour {name}."
        m = max(played, key=_when)
        day = f" {spoken_day(date.fromisoformat(m['date']), today)}" if m.get("date") else ""
        return f"{name} a joué {_versus(m, ids)}{day}. {_context(m)} {_result(m, ids)}"

    return _about_team(client, base_url, said, answer)


def next_match(client: httpx.Client, base_url: str, today: date, said: str) -> str | None:
    def answer(name: str, ids: set[int], matches: list[dict]) -> str:
        coming = [m for m in matches if m.get("status") == "SCHEDULED" and m.get("score1") is None]
        dated = [m for m in coming if m.get("date") and m["date"] >= today.isoformat()]
        undated = [m for m in coming if not m.get("date")]
        if not dated and not undated:
            return f"Je ne connais pas encore de prochain match pour {name}."
        m = min(dated or undated, key=_when)
        if not dated:
            return f"{name} doit jouer {_versus(m, ids)}, à une date qui n'est pas encore connue. {_context(m)}"
        clock = parse_time(m.get("time"))
        when = spoken_day(date.fromisoformat(m["date"]), today) + (f" à {spoken_time(clock)}" if clock else "")
        return f"{name} joue {_versus(m, ids)} {when}. {_context(m)}"

    return _about_team(client, base_url, said, answer)
