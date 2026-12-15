"""
Suivi de la recherche d'emploi : le Google Sheet (publie en CSV, maintenu ailleurs) est relu toutes les
JOBSEARCH_REFRESH_HOURS heures et recopie dans la table job_offer (upsert). Les colonnes sont lues par leur nom,
pas leur position. Statut et notes locaux ne sont jamais touches par la synchro. Le CV est un seul fichier,
remplace a chaque envoi.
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

from app.config import Settings
from app.models import JobOffer
from app.textmatch import normalize

LOG = logging.getLogger(__name__)

# Colonne du Sheet (nom normalise) -> champ de la table.
COLUMNS = {
    normalize("Date de la recherche"): "search_date",
    normalize("Intitulé du poste"): "job_title",
    normalize("Entreprise"): "company",
    normalize("Plateforme"): "platform",
    normalize("Lien vers l'offre"): "link",
    normalize("Lieu / Accessibilité"): "location",
    normalize("Mission principale"): "mission",
    normalize("Type de contrat"): "contract",
    normalize("Adresse postale"): "address",
    normalize("Adresse mail de contact"): "contact_email",
    normalize("Téléphone de contact"): "contact_phone",
    normalize("Date de candidature"): "applied_date",
    normalize("Statut de réponse"): "sheet_status",
    normalize("Notes"): "sheet_notes",
}
SHEET_FIELDS = list(COLUMNS.values())
LOCAL_STATUSES = ("candidature envoyée", "pas intéressée")
CV_EXTENSIONS = {".pdf", ".doc", ".docx", ".odt"}
CV_MAX_BYTES = 10 * 1024 * 1024

# Derniere synchro de ce processus (heure, erreur eventuelle, lignes lues).
_last: dict = {"at": None, "error": None, "rows": None}


def configured(settings: Settings) -> bool:
    return bool(settings.jobsearch_sheet_url.strip())


def parse_csv(text: str) -> list[dict]:
    """Les lignes du CSV, avec les champs de la table (colonnes inconnues ignorees, absentes = vides)."""
    reader = csv.DictReader(io.StringIO(text))
    mapping = {name: COLUMNS[normalize(name)] for name in reader.fieldnames or [] if normalize(name) in COLUMNS}
    rows = []
    for raw in reader:
        row = {field: None for field in SHEET_FIELDS}
        for name, field in mapping.items():
            value = (raw.get(name) or "").strip()
            row[field] = value or None
        if any(row.values()):
            rows.append(row)
    return rows


def _key(row: dict) -> str:
    return row["link"] or f"{row['job_title'] or ''} | {row['company'] or ''}"


def sync(session: Session, client: httpx.Client, settings: Settings, now: datetime) -> dict:
    """Relit le Sheet et met a jour la table ; garde les offres deja connues si le Sheet ne repond pas."""
    if not configured(settings):
        return {"configured": False}
    try:
        response = client.get(settings.jobsearch_sheet_url.strip(), follow_redirects=True)
        response.raise_for_status()
        rows = parse_csv(response.content.decode("utf-8-sig"))
    except (httpx.HTTPError, UnicodeDecodeError, csv.Error) as e:
        LOG.warning("Recherche d'emploi : Sheet illisible : %s", e)
        _last.update(at=now.replace(tzinfo=None), error="Le tableau ne répond pas pour le moment.")
        return status(session, settings)
    stamp = now.replace(tzinfo=None)
    for row in rows:
        key, day = _key(row), row["search_date"] or ""
        offer = session.scalar(select(JobOffer).where(JobOffer.source_key == key, JobOffer.search_date == day))
        if offer is None:
            offer = JobOffer(source_key=key, search_date=day)
            session.add(offer)
        for field in SHEET_FIELDS:
            if field != "search_date":
                setattr(offer, field, row[field])
        offer.synced_at = stamp
    session.commit()
    _last.update(at=stamp, error=None, rows=len(rows))
    return status(session, settings)


def status(session: Session, settings: Settings) -> dict:
    last = _last["at"] or session.scalar(select(func.max(JobOffer.synced_at)))
    return {
        "configured": configured(settings),
        "personName": settings.jobsearch_person_name.strip() or None,
        "lastSync": last.isoformat(timespec="minutes") if last else None,
        "error": _last["error"],
        "offers": session.scalar(select(func.count()).select_from(JobOffer)) or 0,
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
