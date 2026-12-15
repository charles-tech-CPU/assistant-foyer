"""
Import initial des series : series_vues.json (deja vues) et a_voir.json (envies), pour une personne.
Chaque serie est cherchee chez TMDB (titre + annee + pays) ; non trouvee, elle est gardee telle quelle
(fiche "manuelle"). Les infos du fichier (genre, personnages, notes...) restent visibles sur la fiche.
On peut relancer l'import : une serie deja dans la liste de la personne n'est pas touchee.

    docker exec assistant-foyer-backend python -m app.media.importer --person 1 \\
        --vues /data/series_vues.json --a-voir /data/a_voir.json
"""

import argparse
import json
import logging
import re
import unicodedata
from datetime import datetime
from pathlib import Path

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db import init_engine, new_session
from app.media import library, tmdb
from app.models import Title

LOG = logging.getLogger(__name__)

# Series validees en plus de a_voir.json (theme voyage dans le temps / univers paralleles).
EXTRA_A_VOIR = [
    {"titre": "Reset", "annees": "2024", "nationalite": "FR"},
    {"titre": "Life After Life", "annees": "2022", "nationalite": "UK"},
    {"titre": "The Lazarus Project", "annees": "2022-2023", "nationalite": "UK"},
    {"titre": "Dark Matter", "annees": "2024", "nationalite": "US"},
    {"titre": "The Devil's Hour", "annees": "2022-2023", "nationalite": "UK"},
    {"titre": "Shining Girls", "annees": "2022", "nationalite": "US"},
]
for _serie in EXTRA_A_VOIR:
    _serie["theme"] = "Voyage dans le temps / univers parallèles"

# Le format exact des fichiers peut varier un peu : plusieurs noms de champ sont acceptes.
TITLE_KEYS = ("titre", "title", "nom", "name")
YEAR_KEYS = ("annee debut", "annees", "annee", "years", "year", "date")
COUNTRY_KEYS = ("nationalite", "nationality", "pays", "country")
# "Mon suivi" (Termine / En cours / Abandonne). "Statut" decrit la serie elle-meme (Terminee, Annulee...).
FOLLOW_KEYS = ("mon suivi",)
RATING_KEYS = ("note /20",)
REMAINING_KEYS = ("episodes restants",)
# Codes TMDB (ISO 3166) des pays ecrits autrement dans les fichiers.
COUNTRIES = {
    "UK": "GB", "ROYAUME-UNI": "GB", "ANGLETERRE": "GB", "GB": "GB", "US": "US", "USA": "US", "ETATS-UNIS": "US",
    "FR": "FR", "FRANCE": "FR", "ES": "ES", "ESPAGNE": "ES", "DE": "DE", "ALLEMAGNE": "DE", "KR": "KR",
    "COREE": "KR", "COREE DU SUD": "KR", "KOR": "KR", "CN": "CN", "CHINE": "CN",
    "JP": "JP", "JAPON": "JP", "CA": "CA", "CANADA": "CA", "IT": "IT",
    "ITALIE": "IT", "BE": "BE", "BELGIQUE": "BE", "DK": "DK", "DANEMARK": "DK", "SE": "SE", "SUEDE": "SE",
    "NO": "NO", "NORVEGE": "NO", "AU": "AU", "AUSTRALIE": "AU",
}  # fmt: skip


def _plain(text: str) -> str:
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().upper().strip()


def _field(item: dict, keys: tuple[str, ...]):
    lowered = {_plain(k).lower(): v for k, v in item.items()}
    for key in keys:
        if lowered.get(key) not in (None, ""):
            return lowered[key]
    return None


def first_year(value) -> int | None:
    match = re.search(r"(19|20)\d{2}", str(value or ""))
    return int(match.group()) if match else None


def countries(value) -> set[str]:
    parts = value if isinstance(value, list) else re.split(r"[/,;]", str(value or ""))
    return {COUNTRIES.get(_plain(p), _plain(p)) for p in parts if str(p).strip()}


def follow_up(item: dict, default: str) -> tuple[str, bool]:
    """
    (statut, abandonnee) d'apres "Mon suivi" ; le statut ne sert qu'a cocher les episodes ("VU" : tous),
    l'etat de la serie est ensuite calcule.
    """
    raw = _plain(str(_field(item, FOLLOW_KEYS) or ""))
    if default != "VU":
        return default, False
    if "ABANDON" in raw:
        return "EN_COURS", True
    return ("EN_COURS" if "COURS" in raw else "VU"), False


def rating(item: dict) -> int | None:
    """ "Note /20" -> note sur 10 (arrondie, au moins 1)."""
    try:
        note = float(_field(item, RATING_KEYS))
    except (TypeError, ValueError):
        return None
    return max(1, min(10, int(note / 2 + 0.5)))


def remaining(item: dict) -> int | None:
    try:
        return int(float(_field(item, REMAINING_KEYS)))
    except (TypeError, ValueError):
        return None


def find_on_tmdb(client: httpx.Client, settings: Settings, item: dict) -> tuple[dict | None, bool]:
    """
    (meilleur resultat TMDB, sur ou non) : annee et pays d'origine concordants de preference. "Sur" = meme
    nom et annee ou pays confirme ; sinon le titre est signale "a verifier" dans le rapport.
    """
    name = str(_field(item, TITLE_KEYS))
    year = first_year(_field(item, YEAR_KEYS))
    wanted = countries(_field(item, COUNTRY_KEYS))
    results = tmdb.search(client, settings, "SERIE", name, year) if year else []
    results = results or tmdb.search(client, settings, "SERIE", name)
    if not results:
        return None, False

    def score(r: dict) -> tuple:
        same_country = bool(wanted & set(r.get("origin_country") or []))
        same_year = year is not None and first_year(r.get("first_air_date")) == year
        same_name = _plain(r.get("name") or "") == _plain(name) or _plain(r.get("original_name") or "") == _plain(name)
        return (same_country, same_year, same_name)

    best = max(results, key=score)  # a egalite, l'ordre de TMDB (pertinence)
    same_country, same_year, same_name = score(best)
    return best, same_name and (same_year or same_country)


def import_items(
    session: Session, client: httpx.Client, settings: Settings, person: int, items: list[dict], default: str, now
) -> dict:
    report = {"imported": 0, "alreadyThere": 0, "notFoundOnTmdb": [], "toCheck": []}
    for item in items:
        name = _field(item, TITLE_KEYS)
        if not name:
            continue
        try:
            found, sure = find_on_tmdb(client, settings, item)
            title = None
            if found:
                title = library.ensure_title(session, client, settings, "SERIE", "tmdb", str(found["id"]), now)
                if not sure:
                    report["toCheck"].append(f"{name} -> {found.get('name')} ({found.get('first_air_date') or '?'})")
        except library.SOURCE_ERRORS as e:
            LOG.warning("TMDB indisponible pour %s : %s", name, e)
            title = None
        if title is None:
            title = _manual(session, item, str(name), now)
            report["notFoundOnTmdb"].append(str(name))
        data = library.data_of(title)
        data["import"] = item
        title.data = json.dumps(data, ensure_ascii=False)
        if library.link(session, person, title.id):
            report["alreadyThere"] += 1
            session.commit()
            continue
        state, archived = follow_up(item, default)
        pt = library.set_status(session, person, title, state, now)
        pt.abandoned = archived
        pt.rating = rating(item)
        left = remaining(item)
        if state == "EN_COURS" and left is not None:
            # Episodes restants connus : on coche les premiers, dans l'ordre.
            episodes = library.all_episodes(title, now.date())
            library.mark_first(session, person, title, max(0, len(episodes) - left), now)
        session.commit()
        report["imported"] += 1
    return report


def _manual(session: Session, item: dict, name: str, now) -> Title:
    year = first_year(_field(item, YEAR_KEYS))
    existing = session.scalars(
        select(Title).where(Title.source == "manual", Title.kind == "SERIE", Title.name == name)
    ).first()
    if existing:
        return existing
    title = Title(
        kind="SERIE", source="manual", external_id=None, name=name, year=year, data="{}", created_at=library.naive(now)
    )
    session.add(title)
    session.flush()
    return title


def run(session: Session, client: httpx.Client, settings: Settings, person: int, vues, a_voir, now) -> dict:
    return {
        "vues": import_items(session, client, settings, person, vues, "VU", now),
        "aVoir": import_items(session, client, settings, person, [*a_voir, *EXTRA_A_VOIR], "A_VOIR", now),
    }


def data_folder(database_url: str) -> Path:
    """Dossier de la base SQLite (/data en prod) : le seul d'ou l'import lit ses fichiers."""
    return Path(database_url.removeprefix("sqlite:///")).resolve().parent


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Import initial des series (vues et a voir) pour une personne.")
    parser.add_argument("--person", type=int, required=True, help="id de la personne dans calendrier-foyer")
    parser.add_argument("--vues", type=Path, help="series_vues.json, dans le dossier de la base")
    parser.add_argument("--a-voir", type=Path, help="a_voir.json, dans le dossier de la base")
    args = parser.parse_args(argv)
    settings = get_settings()
    if not settings.tmdb_api_key:
        parser.error("TMDB_API_KEY n'est pas defini : sans lui, aucune serie ne serait reliee a sa fiche TMDB.")
    init_engine(settings.database_url)
    folder = data_folder(settings.database_url)

    def load(path: Path | None) -> list[dict]:
        if path is None:
            return []
        resolved = (folder / path).resolve()
        if not resolved.is_relative_to(folder):
            parser.error(f"{path} : le fichier doit etre dans le dossier de la base ({folder}).")
        return json.loads(resolved.read_text(encoding="utf-8"))

    with new_session() as session, httpx.Client(timeout=settings.http_timeout_seconds) as client:
        report = run(session, client, settings, args.person, load(args.vues), load(args.a_voir),
                     datetime.now(settings.zone))  # fmt: skip
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":  # pragma: no cover
    main()
