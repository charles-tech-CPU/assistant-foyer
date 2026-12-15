"""
Anniversaires : ceux des personnes du foyer (calendrier-foyer, champ birthDate, avec l'age) et ceux des amis
et de la famille saisis comme evenements du calendrier ("Anniversaire Michel", repete chaque annee). Celui du
jour, et ceux des WINDOW_DAYS prochains jours en rappel ; sinon, toujours le prochain a venir (meme dans des
mois). Aucun anniversaire connu = pas de section du tout dans le brief.
"""

import logging
import re
import unicodedata
from datetime import date, timedelta

import httpx

from app.sources import Section, day_month

LOG = logging.getLogger(__name__)

WINDOW_DAYS = 7
# Jusqu'ou chercher le prochain anniversaire saisi dans le calendrier.
HORIZON_DAYS = 366
KEYWORD = "anniversaire"
# "Anniversaire de Michel (60 ans)" -> "Michel" : mot-cle, "de" / "d'" / "du" eventuel, puis le reste du titre.
_TITLE = re.compile(r"^\W*anniversaire\b\s*(?:(?:de|du|d['’])\s*)?(?P<rest>.*)$", re.IGNORECASE)
_PARENS = re.compile(r"\s*[(\[].*?[)\]]\s*")
_VOWELS = set("AEIOUYÉÈÊÂÎÔ")
# Debuts de titre qui ne sont pas un prenom ("Anniversaire de mariage", "Anniversaire de la boite"...).
_NOT_A_NAME = {
    "mariage", "rencontre", "pacs", "naissance", "deces", "couple", "boite", "societe", "entreprise",
    "la", "le", "les", "l", "un", "une", "des", "mon", "ma", "mes", "ton", "ta", "tes", "son", "sa", "ses",
    "notre", "nos", "votre", "vos", "leur", "leurs",
}  # fmt: skip
MAX_NAME_WORDS = 3

# (jours avant l'anniversaire, nom pour trier, ligne affichee)
Entry = tuple[int, str, str]


def next_birthday(birth: date, today: date) -> date:
    """Prochain anniversaire (aujourd'hui compris) ; un 29 fevrier se fete le 28 les annees non bissextiles."""

    def in_year(year: int) -> date:
        try:
            return birth.replace(year=year)
        except ValueError:  # 29 fevrier
            return date(year, 2, 28)

    day = in_year(today.year)
    return day if day >= today else in_year(today.year + 1)


def _of(name: str) -> str:
    """'de Michel', mais 'd'Anne'."""
    return f"d'{name}" if name[:1].upper() in _VOWELS else f"de {name}"


def _when(days: int) -> str:
    return "demain" if days == 1 else f"dans {days} jours"


def _key(name: str) -> str:
    """Prenom compare sans casse ni accents : 'Sèlomè' == 'selome'."""
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return plain.casefold().strip()


def name_in_title(title: str) -> str | None:
    """
    Le nom fete d'apres le titre de l'evenement ("Anniversaire Michel", "Anniversaire de Mamie (80 ans)") ;
    None si le reste du titre n'est pas un prenom ("Anniversaire de mariage"). Un prenom saisi en minuscules
    prend sa majuscule ("Anniversaire michel" -> "Michel").
    """
    match = _TITLE.match(title.strip())
    if not match:
        return None
    words = _PARENS.sub(" ", match["rest"]).strip(" -–—:!.,").split()
    if not words or len(words) > MAX_NAME_WORDS or _key(re.split(r"\W", words[0])[0]) in _NOT_A_NAME:
        return None
    return " ".join("-".join(part[:1].upper() + part[1:] for part in w.split("-")) for w in words)


def _person_entries(persons: list[dict], today: date) -> list[Entry]:
    entries: list[Entry] = []
    for p in persons:
        if not p.get("birthDate"):
            continue
        birth = date.fromisoformat(p["birthDate"])
        day = next_birthday(birth, today)
        days = (day - today).days
        name, age = p["firstName"], day.year - birth.year
        if days == 0:
            entries.append((days, name, f"C'est l'anniversaire {_of(name)} aujourd'hui : {age} ans !"))
        elif days <= WINDOW_DAYS:
            entries.append((days, name, f"L'anniversaire {_of(name)} approche ({_when(days)}, {age} ans)."))
        else:
            entries.append((days, name, f"{_next(name, day, days)} ({age} ans)."))
    return entries


def _next(name: str, day: date, days: int) -> str:
    return f"Prochain anniversaire : {name}, le {day_month(day)}, dans {days} jours"


def _event_entries(events: list[dict], today: date, household: set[str]) -> list[Entry]:
    """
    Evenements dont le titre contient "anniversaire" : sans age (on n'a que le titre). Ecartes : ceux que
    calendrier-foyer genere lui-meme pour les personnes du foyer (sans eventId) et ceux d'une personne du foyer,
    deja annonces avec leur age ; un evenement sur plusieurs jours ou en double ne compte qu'une fois.
    """
    entries: list[Entry] = []
    seen: set[str] = set()
    for e in sorted(events, key=lambda e: e.get("date") or ""):
        title = (e.get("title") or "").strip()
        if e.get("eventId") is None or KEYWORD not in title.casefold() or not e.get("date"):
            continue
        name = name_in_title(title)
        key = _key(name) if name else title.casefold()
        if key in seen or key in household:
            continue
        seen.add(key)
        day = date.fromisoformat(e["date"])
        days = (day - today).days
        if days < 0:
            continue
        if days > WINDOW_DAYS:
            entries.append((days, name or title, f"{_next(name or f'« {title} »', day, days)}."))
            continue
        if name:
            line = (
                f"C'est l'anniversaire {_of(name)} aujourd'hui !"
                if days == 0
                else f"L'anniversaire {_of(name)} approche ({_when(days)})."
            )
        else:
            line = f"Aujourd'hui : {title}." if days == 0 else f"« {title} » approche ({_when(days)})."
        entries.append((days, name or title, line))
    return entries


def birthday_lines(persons: list[dict], today: date, events: list[dict] | None = None) -> list[str]:
    """
    Foyer et calendrier ensemble, du plus proche au plus lointain : tous ceux des WINDOW_DAYS prochains jours,
    ou, s'il n'y en a pas, le prochain a venir.
    """
    household = {_key(p["firstName"]) for p in persons if p.get("firstName")}
    entries = _person_entries(persons, today) + _event_entries(events or [], today, household)
    entries.sort(key=lambda e: (e[0], _key(e[1])))
    near = [line for days, _, line in entries if days <= WINDOW_DAYS]
    return near or [line for _, _, line in entries[:1]]


def birthday_section(client: httpx.Client, base_url: str, today: date) -> Section | None:
    """
    La section, ou None si aucun anniversaire n'est connu. Si les evenements ne repondent pas, ceux du foyer
    sont quand meme annonces.
    """
    persons = client.get(f"{base_url}/api/persons").json()
    try:
        until = today + timedelta(days=HORIZON_DAYS)
        params = {"from": today.isoformat(), "to": until.isoformat()}
        events = client.get(f"{base_url}/api/events", params=params).json()
    except (httpx.HTTPError, ValueError) as e:
        LOG.warning("Evenements d'anniversaire indisponibles : %s", e)
        events = []
    lines = birthday_lines(persons, today, events)
    return Section("birthdays", "Anniversaires", "🎂", lines=lines) if lines else None
