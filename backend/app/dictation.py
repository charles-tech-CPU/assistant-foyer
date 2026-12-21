"""
Rendez-vous dictes a la voix (reconnaissance vocale du navigateur) : "Rendez-vous dentiste mardi 14h",
"diner chez Paul demain a 20h30", "reunion le 12 mars de 9h a 10h30 pour Caitlyn". Lu par des regles, sans
modele : date, heure(s), personnes du foyer citees, et le reste devient le titre.
"""

import re
import unicodedata
from datetime import date, time, timedelta

WEEKDAYS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MONTHS = [
    "janvier", "fevrier", "mars", "avril", "mai", "juin",
    "juillet", "aout", "septembre", "octobre", "novembre", "decembre",
]  # fmt: skip
NUMBERS = {
    "un": 1, "une": 1, "deux": 2, "trois": 3, "quatre": 4, "cinq": 5, "six": 6, "sept": 7, "huit": 8, "neuf": 9,
    "dix": 10, "onze": 11, "douze": 12, "treize": 13, "quatorze": 14, "quinze": 15, "seize": 16,
    "dix-sept": 17, "vingt": 20, "trente": 30, "quarante": 40, "premier": 1,
}  # fmt: skip
# Mots de liaison laisses en bord de titre une fois la date et l'heure retirees.
_EDGE_WORDS = {"a", "le", "la", "les", "de", "du", "des", "pour", "et", "avec", "ce", "cet", "cette", "au", "aux"}

_H = r"(?P<{n}h>\d{{1,2}})\s*(?:heures?|h|:)\s*(?P<{n}m>\d{{2}})?\b"
_TIME = re.compile(_H.format(n="a"))
_RANGE = re.compile(r"\b(?:de|entre)\s+" + _H.format(n="a") + r"\s*(?:a|et|jusqu a)\s+" + _H.format(n="b"))
_PERIOD = re.compile(r"\b(du matin|de l apres midi|du soir)\b")
_WORD_TIMES = {"midi": time(12, 0), "minuit": time(0, 0)}


def plain(text: str) -> str:
    """Minuscules, sans accents ni apostrophes : "Après-midi d'été" -> "apres midi d ete"."""
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().casefold()
    return re.sub(r"[^a-z0-9:/]+", " ", text).strip()


_COMPOUND = re.compile(r"\b(dix|vingt)\s+(?:et\s+)?(un|deux|trois|quatre|sept|huit|neuf)\b")
_UNITS = {"heure", "heures", "h", "jour", "jours", *MONTHS}


def _words_to_digits(text: str) -> str:
    """
    "a quatorze heures trente" -> "a 14 heures 30", "le deux mars" -> "le 2 mars" (la reconnaissance vocale ecrit
    parfois les nombres en lettres). Seulement devant une unite (heure, jour, mois) ou apres "heures" : "une
    reunion" reste "une reunion".
    """
    text = _COMPOUND.sub(lambda m: str(NUMBERS[m[1]] + NUMBERS[m[2]]), text)
    words = text.split()
    out = []
    for i, w in enumerate(words):
        after = words[i + 1] if i + 1 < len(words) else ""
        before = words[i - 1] if i else ""
        if w in NUMBERS and (after in _UNITS or before in ("heure", "heures", "h")):
            out.append(str(NUMBERS[w]))
        else:
            out.append(w)
    return " ".join(out)


def _clock(hours: str, minutes: str | None, period: str | None) -> time | None:
    h, m = int(hours), int(minutes or 0)
    if period in ("de l apres midi", "du soir") and h < 12:
        h += 12
    return time(h, m) if h < 24 and m < 60 else None


def _times(text: str) -> tuple[time | None, time | None, list[str]]:
    """(debut, fin, morceaux de texte reconnus)."""
    period_match = _PERIOD.search(text)
    period = period_match.group(1) if period_match else None
    used = [period_match.group(0)] if period_match else []
    match = _RANGE.search(text)
    if match:
        start = _clock(match["ah"], match["am"], period)
        end = _clock(match["bh"], match["bm"], period)
        return start, end, [*used, match.group(0)]
    match = _TIME.search(text)
    if match:
        return _clock(match["ah"], match["am"], period), None, [*used, match.group(0)]
    for word, value in _WORD_TIMES.items():
        if re.search(rf"\b{word}\b", text):
            return value, None, [*used, word]
    return None, None, used


def _next_weekday(today: date, weekday: int, next_week: bool) -> date:
    """Le prochain lundi, mardi... ; le jour meme compte pour la semaine prochaine."""
    days = (weekday - today.weekday()) % 7 or 7
    return today + timedelta(days=days + (7 if next_week and days < 7 else 0))


def _date(text: str, today: date) -> tuple[date | None, list[str]]:
    """(date, morceaux de texte reconnus)."""
    for word, offset in (("apres demain", 2), ("aujourd hui", 0), ("ce soir", 0), ("demain", 1)):
        if re.search(rf"\b{word}\b", text):
            return today + timedelta(days=offset), [word]
    match = re.search(r"\bdans\s+(\d+)\s+jours?\b", text)
    if match:
        return today + timedelta(days=int(match[1])), [match.group(0)]
    match = re.search(r"\b(\d{1,2})\s*(?:er)?\s+(" + "|".join(MONTHS) + r")(?:\s+(\d{4}))?\b", text)
    if match:
        day, month = int(match[1]), MONTHS.index(match[2]) + 1
        year = int(match[3]) if match[3] else today.year
        try:
            found = date(year, month, day)
        except ValueError:
            return None, []
        if not match[3] and found < today:
            found = found.replace(year=year + 1)
        weekday = re.search(rf"\b(?:{'|'.join(WEEKDAYS)})\s+{re.escape(match.group(0))}", text)
        return found, [weekday.group(0) if weekday else match.group(0)]
    match = re.search(r"\b(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?\b", text)
    if match:
        year = int(match[3]) if match[3] else today.year
        year += 2000 if year < 100 else 0
        try:
            found = date(year, int(match[2]), int(match[1]))
        except ValueError:
            return None, []
        return (found.replace(year=year + 1) if not match[3] and found < today else found), [match.group(0)]
    match = re.search(r"\b(" + "|".join(WEEKDAYS) + r")(\s+prochain)?\b", text)
    if match:
        return _next_weekday(today, WEEKDAYS.index(match[1]), bool(match[2])), [match.group(0)]
    match = re.search(r"\ble\s+(\d{1,2})\b(?!\s*(?:h|heures?|:))", text)
    if match:
        day = int(match[1])
        candidate = today.replace(day=1)
        for _ in range(2):
            try:
                found = candidate.replace(day=day)
            except ValueError:
                found = None
            if found and found >= today:
                return found, [match.group(0)]
            candidate = (candidate + timedelta(days=32)).replace(day=1)
    return None, []


def _tokens(original: str) -> tuple[list[str], list[tuple[str, int]]]:
    """
    Les mots dits (ecriture d'origine) et, pour chacun, ses mots "simples" (sans accents, nombres en chiffres) :
    "Rendez-vous" -> "rendez", "vous" ; on retire ensuite des mots d'origine entiers.
    """
    tokens = original.split()
    flat = [(word, i) for i, token in enumerate(tokens) for word in plain(token).split()]
    converted = _words_to_digits(" ".join(w for w, _ in flat)).split()
    if len(converted) == len(flat):  # nombres composes ("dix sept") : on garde les mots tels quels
        flat = [(c, i) for c, (_, i) in zip(converted, flat, strict=True)]
    return tokens, flat


def _title(original: str, used: list[str]) -> str:
    """Le texte dicte sans la date, l'heure ni les personnes citees, avec son ecriture d'origine."""
    tokens, flat = _tokens(original)
    words = [w for w, _ in flat]
    removed: set[int] = set()
    for piece in sorted(used, key=len, reverse=True):
        target = piece.split()
        for start in range(len(words) - len(target) + 1):
            if (
                words[start : start + len(target)] == target
                and not {flat[k][1] for k in range(start, start + len(target))} & removed
            ):
                removed |= {flat[k][1] for k in range(start, start + len(target))}
                break
    kept = [t for i, t in enumerate(tokens) if i not in removed]
    while kept and plain(kept[0]) in _EDGE_WORDS:
        kept.pop(0)
    while kept and plain(kept[-1]) in _EDGE_WORDS:
        kept.pop()
    title = " ".join(kept).strip(" ,.;:!?")
    return title[:1].upper() + title[1:]


def default_end(start: time) -> time | None:
    """Fin par defaut : une heure apres le debut, sans depasser minuit (None a 23h59)."""
    end = time(min(start.hour + 1, 23), start.minute if start.hour < 23 else 59)
    return end if end > start else None


def parse(text: str, today: date, persons: list[dict] | None = None) -> dict:
    """
    Le rendez-vous dicte : {title, date, startTime, endTime, allDay, personIds}. Sans date reconnue :
    aujourd'hui ; sans heure : toute la journee ; sans fin : une heure apres le debut.
    """
    persons = persons or []
    text_plain = " ".join(w for w, _ in _tokens(text)[1])
    start, end, used_time = _times(text_plain)
    day, used_date = _date(text_plain, today)
    if day is None and start is not None and "ce soir" not in text_plain:
        day = today
    mentioned = [
        p["id"]
        for p in persons
        if p.get("firstName") and re.search(rf"\b{re.escape(plain(p['firstName']))}\b", text_plain)
    ]
    who = [f"{link} {plain(p['firstName'])}" for p in persons if p["id"] in mentioned for link in ("pour", "avec")]
    if start and not end:
        end = default_end(start)
    return {
        "title": _title(text, used_time + used_date + who) or "Rendez-vous",
        "date": (day or today).isoformat(),
        "startTime": start.strftime("%H:%M") if start else None,
        "endTime": end.strftime("%H:%M") if end else None,
        "allDay": start is None,
        "personIds": mentioned,
        "dateFound": day is not None,
    }
