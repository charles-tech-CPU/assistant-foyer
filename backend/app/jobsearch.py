"""
Suivi de la recherche d'emploi : deux recherches automatiques, tenues ailleurs, remplissent chacune un Google Sheet
("qse" : postes QSE ; "autre" : admin, accueil, logistique). Toutes les JOBSEARCH_REFRESH_HOURS heures et a
l'ouverture de la page, chaque Sheet est retrouve sur Google Drive (titre exact, le plus recemment modifie, jamais une
"archive"), exporte en CSV et recopie dans job_offer. Lecture seule : rien n'est jamais ecrit dans les Sheets.

- Une offre = un lien : la meme offre revue dans une nouvelle version du Sheet (ou dans l'autre) met a jour sa ligne,
  jamais de doublon. Sans lien, "intitule | entreprise" sert de cle.
- Les colonnes sont lues par leur nom ; celles sans champ dedie sont gardees telles quelles (extra).
- Statut et notes locaux ne sont jamais touches par la synchro. Le CV est un seul fichier, remplace a chaque envoi.
"""

import csv
import io
import json
import logging
from datetime import date, datetime
from pathlib import Path

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import gmail
from app.config import Settings
from app.models import JobOffer
from app.textmatch import normalize

LOG = logging.getLogger(__name__)

FILES_URL = "https://www.googleapis.com/drive/v3/files"
SPREADSHEET = "application/vnd.google-apps.spreadsheet"
ORIGINS = {"qse": "QSE", "autre": "Autre secteur"}

# Colonne du Sheet (nom normalise) -> champ de la table ; plusieurs noms possibles pour un meme champ.
COLUMNS = {
    normalize("Date de la recherche"): "search_date",
    normalize("Date"): "search_date",
    normalize("Intitulé du poste"): "job_title",
    normalize("Intitulé"): "job_title",
    normalize("Entreprise"): "company",
    normalize("Plateforme"): "platform",
    normalize("Lien vers l'offre"): "link",
    normalize("Lien"): "link",
    normalize("Lieu / Accessibilité"): "location",
    normalize("Lieu"): "location",
    normalize("Mission principale"): "mission",
    normalize("Salaire"): "salary",
    normalize("Rémunération"): "salary",
    normalize("Horaires"): "schedule",
    normalize("Type de contrat"): "contract",
    normalize("Adresse postale"): "address",
    normalize("Adresse"): "address",
    normalize("Adresse mail de contact"): "contact_email",
    normalize("Téléphone de contact"): "contact_phone",
    normalize("Date de candidature"): "applied_date",
    normalize("Statut de réponse"): "sheet_status",
    normalize("Notes"): "sheet_notes",
}
SHEET_FIELDS = list(dict.fromkeys(COLUMNS.values()))
# Statuts locaux (vide = a postuler). "pas intéressée" : ancien statut, garde pour les offres deja marquees.
LOCAL_STATUSES = (
    "à postuler",
    "à vérifier manuellement",  # offre douteuse a regarder avant de la valider "à postuler"
    "candidaté",
    "entretien obtenu",
    "refusé",
    "sans réponse",
    "poste pourvu ou clos",
    "pas intéressée",
)
CV_EXTENSIONS = {".pdf", ".doc", ".docx", ".odt"}
CV_MAX_BYTES = 10 * 1024 * 1024

# Derniere synchro de ce processus (heure, erreur eventuelle, lignes lues, Sheet lu par origine).
_last: dict = {"at": None, "error": None, "rows": None, "sheets": {}}


class SheetError(Exception):
    """Un des Sheets n'a pas pu etre lu (message pour l'ecran)."""


def _titles(settings: Settings) -> dict[str, str]:
    titles = {"qse": settings.jobsearch_qse_title, "autre": settings.jobsearch_other_title}
    return {origin: title.strip() for origin, title in titles.items() if title.strip()}


def configured(settings: Settings) -> bool:
    return bool(settings.jobsearch_sheet_url.strip()) or (gmail.configured(settings) and bool(_titles(settings)))


def parse_csv(text: str) -> list[dict]:
    """
    Les lignes du CSV, avec les champs de la table (absents = vides) ; les autres colonnes non vides vont dans
    "extra" ({nom: valeur}). Une ligne vide est ignoree.
    """
    reader = csv.DictReader(io.StringIO(text))
    names = [name for name in reader.fieldnames or [] if name and name.strip()]
    mapping = {name: COLUMNS.get(normalize(name)) for name in names}
    rows = []
    for raw in reader:
        row: dict = {field: None for field in SHEET_FIELDS}
        extra = {}
        for name, field in mapping.items():
            value = (raw.get(name) or "").strip()
            if not value:
                continue
            if field and not row[field]:
                row[field] = value
            elif not field:
                extra[name.strip()] = value
        row["extra"] = extra
        if any(v for k, v in row.items() if k != "extra") or extra:
            rows.append(row)
    return rows


def _key(row: dict) -> str:
    """Le lien, sans espace ni "/" final ; sans lien, intitule et entreprise."""
    link = (row["link"] or "").strip().rstrip("/")
    return link or f"{row['job_title'] or ''} | {row['company'] or ''}"


# ----- Lecture des Sheets -----


def _drive_csv(session: Session, client: httpx.Client, settings: Settings, title: str) -> tuple[str, str]:
    """(nom et date du Sheet lu, son contenu CSV) : le plus recemment modifie parmi ceux qui portent ce titre."""
    quoted = title.replace("\\", "\\\\").replace("'", "\\'")  # syntaxe des requetes Drive
    params = {
        "q": f"name = '{quoted}' and mimeType = '{SPREADSHEET}' and trashed = false",
        "orderBy": "modifiedTime desc",
        "fields": "files(id,name,modifiedTime)",
        "pageSize": "10",
    }
    files = gmail.google_get(session, client, settings, FILES_URL, params=params).json().get("files", [])
    files = [f for f in files if f.get("name") == title and "archive" not in normalize(f.get("name", ""))]
    if not files:
        raise SheetError(f"Aucun Google Sheet intitulé « {title} » sur Drive.")
    sheet = files[0]
    export = gmail.google_get(
        session, client, settings, f"{FILES_URL}/{sheet['id']}/export", params={"mimeType": "text/csv"}
    )
    return f"{sheet['name']} (modifié le {sheet.get('modifiedTime', '?')[:10]})", export.content.decode("utf-8-sig")


def _sources(session: Session, client: httpx.Client, settings: Settings) -> tuple[list[tuple[str, list[dict]]], list]:
    """Les lignes de chaque Sheet lisible ([(origine, lignes)]) et les erreurs pour l'ecran."""
    read, errors = [], []
    if gmail.drive_granted(session):
        for origin, title in _titles(settings).items():
            try:
                name, text = _drive_csv(session, client, settings, title)
                read.append((origin, parse_csv(text)))
                _last["sheets"][origin] = name
            except SheetError as e:
                errors.append(str(e))
            except (httpx.HTTPError, gmail.GmailError, UnicodeDecodeError, csv.Error, ValueError) as e:
                LOG.warning("Recherche d'emploi : Sheet « %s » illisible : %s", title, type(e).__name__)
                errors.append(f"Le tableau « {title} » ne répond pas pour le moment.")
        return read, errors
    if settings.jobsearch_sheet_url.strip():  # avant l'autorisation Drive : le Sheet QSE publie en CSV
        try:
            response = client.get(settings.jobsearch_sheet_url.strip(), follow_redirects=True)
            response.raise_for_status()
            read.append(("qse", parse_csv(response.content.decode("utf-8-sig"))))
        except (httpx.HTTPError, UnicodeDecodeError, csv.Error) as e:
            LOG.warning("Recherche d'emploi : Sheet illisible : %s", e)
            errors.append("Le tableau ne répond pas pour le moment.")
    if gmail.configured(settings) and _titles(settings):
        errors.append(
            "Lecture de Google Drive pas encore autorisée : reconnecte Gmail (onglet Mails) pour lire les deux "
            "recherches."
        )
    return read, errors


# ----- Synchro -----


def _merge_duplicates(session: Session) -> None:
    """Une seule ligne par offre : les doublons d'avant (meme lien, autre date) sont fusionnes dans la plus ancienne."""
    groups: dict[str, list[JobOffer]] = {}
    for offer in session.scalars(select(JobOffer).order_by(JobOffer.id)).all():
        groups.setdefault(offer.source_key.strip().rstrip("/"), []).append(offer)
    for key, same in groups.items():
        keep, others = same[0], same[1:]
        keep.source_key = key
        for other in others:
            keep.local_status = keep.local_status or other.local_status
            notes = [n for n in (keep.local_notes, other.local_notes) if n]
            keep.local_notes = "\n".join(dict.fromkeys(notes)) or None
            session.delete(other)
    session.flush()


def _store(session: Session, origin: str, row: dict, stamp: datetime) -> None:
    key = _key(row)
    offer = session.scalar(select(JobOffer).where(JobOffer.source_key == key))
    if offer is None:
        offer = JobOffer(source_key=key, search_date=row["search_date"] or "", origin=origin)
        session.add(offer)
    for field in SHEET_FIELDS:
        if field != "search_date" and row[field] is not None:  # une case videe dans une version ne perd rien
            setattr(offer, field, row[field])
    extra = {**json.loads(offer.extra or "{}"), **row["extra"]}
    offer.extra = json.dumps(extra, ensure_ascii=False) if extra else None
    offer.origin = offer.origin or origin
    offer.synced_at = stamp
    session.flush()  # la meme offre plus bas (ou dans l'autre Sheet) retrouve cette ligne


def sync(session: Session, client: httpx.Client, settings: Settings, now: datetime) -> dict:
    """Relit les Sheets et met a jour la table ; garde les offres deja connues si un Sheet ne repond pas."""
    if not configured(settings):
        return {"configured": False}
    stamp = now.replace(tzinfo=None)
    read, errors = _sources(session, client, settings)
    if read:
        _merge_duplicates(session)
        for origin, rows in read:
            for row in rows:
                _store(session, origin, row, stamp)
        session.commit()
    _last.update(at=stamp, error=" ".join(errors) or None, rows=sum(len(rows) for _, rows in read))
    return status(session, settings)


def status(session: Session, settings: Settings) -> dict:
    last = _last["at"] or session.scalar(select(func.max(JobOffer.synced_at)))
    return {
        "configured": configured(settings),
        "personName": settings.jobsearch_person_name.strip() or None,
        "lastSync": last.isoformat(timespec="minutes") if last else None,
        "error": _last["error"],
        "offers": session.scalar(select(func.count()).select_from(JobOffer)) or 0,
        "driveGranted": gmail.drive_granted(session),
        "sheets": dict(_last["sheets"]),
        "origins": [{"value": k, "label": v} for k, v in ORIGINS.items()],
        "statuses": list(LOCAL_STATUSES),
    }


def _sort_key(offer: JobOffer) -> tuple:
    """Date de la recherche (jj/mm/aaaa ou aaaa-mm-jj) ; illisible = en dernier."""
    text = (offer.search_date or "").strip()
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d/%m/%y", "%d-%m-%Y"):
        try:
            return (1, datetime.strptime(text, fmt).date(), offer.id)
        except ValueError:
            continue
    return (0, date.min, offer.id)


def offers(session: Session) -> list[JobOffer]:
    """Les offres, la recherche la plus recente d'abord."""
    return sorted(session.scalars(select(JobOffer)).all(), key=_sort_key, reverse=True)


def to_dict(offer: JobOffer) -> dict:
    return {
        "id": offer.id,
        "searchDate": offer.search_date or None,
        "jobTitle": offer.job_title,
        "company": offer.company,
        "platform": offer.platform,
        "link": offer.link,
        "location": offer.location,
        "mission": offer.mission,
        "contract": offer.contract,
        "address": offer.address,
        "contactEmail": offer.contact_email,
        "contactPhone": offer.contact_phone,
        "salary": offer.salary,
        "schedule": offer.schedule,
        "origin": offer.origin,
        "extra": json.loads(offer.extra) if offer.extra else {},
        "appliedDate": offer.applied_date,
        "sheetStatus": offer.sheet_status,
        "sheetNotes": offer.sheet_notes,
        "localStatus": offer.local_status,
        "localNotes": offer.local_notes,
    }


# ----- CV (un seul fichier, remplace a chaque envoi) -----


def folder(settings: Settings) -> Path:
    """Dossier du CV : JOBSEARCH_DIR, sinon a cote de la base SQLite (/data en prod)."""
    base = settings.jobsearch_dir or str(Path(settings.database_url.removeprefix("sqlite:///")).resolve().parent)
    return Path(base) / "jobsearch"


def save_cv(settings: Settings, filename: str, content: bytes, now: datetime) -> dict:
    extension = Path(filename).suffix.lower()
    if extension not in CV_EXTENSIONS:
        raise ValueError("Format accepté : PDF, Word ou OpenDocument.")
    if not content:
        raise ValueError("Fichier vide.")
    if len(content) > CV_MAX_BYTES:
        raise ValueError("Fichier trop lourd (10 Mo au plus).")
    target = folder(settings)
    target.mkdir(parents=True, exist_ok=True)
    for old in target.glob("cv.*"):
        old.unlink()
    (target / f"cv{extension}").write_bytes(content)
    info = {"filename": Path(filename).name, "uploadedAt": now.replace(tzinfo=None).isoformat(timespec="minutes")}
    (target / "cv.json").write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")
    return info


def current_cv(settings: Settings) -> tuple[Path, dict] | None:
    target = folder(settings)
    files = [f for f in target.glob("cv.*") if f.suffix.lower() in CV_EXTENSIONS] if target.exists() else []
    if not files:
        return None
    meta = target / "cv.json"
    info = json.loads(meta.read_text(encoding="utf-8")) if meta.exists() else {"filename": files[0].name}
    return files[0], info
