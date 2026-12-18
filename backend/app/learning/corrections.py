"""
Corrections des phrases d'une lecon par une locutrice native (le fon, dont le contenu vient d'une recherche web) :
francais et/ou langue corriges, et l'enregistrement audio de ce qu'elle a dit.

Le contenu d'app/learning/content reste la base : une correction en base remplace le texte de sa phrase a
l'affichage et dans l'exercice (la lecon est reconstruite par catalog.language_lesson, meme tirage).
Audio : un fichier par phrase dans FON_AUDIO_DIR (sinon a cote de la base SQLite, /data en prod), envoye comme
corps de la requete (comme le CV de la recherche d'emploi) et relu par l'API ; la base n'en garde que le nom.
"""

import re
from datetime import datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.learning.catalog import Item, Lesson, Subject, language_lesson, phrase_key
from app.models import FonPhraseCorrection

# Formats produits par MediaRecorder selon le navigateur (Chrome/Firefox : webm ou ogg, Safari : mp4).
AUDIO_TYPES = {
    "audio/webm": ".webm",
    "audio/ogg": ".ogg",
    "audio/mp4": ".m4a",
    "audio/mpeg": ".mp3",
    "audio/wav": ".wav",
    "audio/x-wav": ".wav",
}
AUDIO_MAX_BYTES = 5 * 1024 * 1024  # quelques secondes de voix pesent quelques dizaines de Ko
TEXT_MAX_LENGTH = 200


def correctable(subject: Subject) -> bool:
    """Seules les matieres "a verifier" (contenu pas encore relu) se corrigent."""
    return bool(subject.to_verify)


def folder(settings: Settings) -> Path:
    """Dossier des enregistrements : FON_AUDIO_DIR, sinon a cote de la base SQLite (/data en prod)."""
    base = settings.fon_audio_dir or str(Path(settings.database_url.removeprefix("sqlite:///")).resolve().parent)
    return Path(base) / "fon-audio"


def by_key(session: Session, keys: list[str]) -> dict[str, FonPhraseCorrection]:
    if not keys:
        return {}
    rows = session.scalars(select(FonPhraseCorrection).where(FonPhraseCorrection.phrase_key.in_(keys)))
    return {r.phrase_key: r for r in rows}


def _keys(lesson: Lesson) -> list[str]:
    return [phrase_key(lesson.key, row[0]) for row in lesson.draft.items] if lesson.draft else []


def corrected_lesson(session: Session, lesson: Lesson) -> Lesson:
    """La lecon avec les textes corriges en base (inchangee s'il n'y a rien de corrige)."""
    rows = by_key(session, _keys(lesson))
    if not rows:
        return lesson
    fixes = {key: (r.fr, r.target) for key, r in rows.items()}
    return language_lesson(lesson.draft, lesson.target_label, lesson.written, fixes)


def find_item(lesson: Lesson, key: str) -> Item | None:
    return next((i for i in lesson.items if i.key == key), None)


def _clean(text: str | None) -> str | None:
    value = (text or "").strip()
    if len(value) > TEXT_MAX_LENGTH:
        raise ValueError(f"Texte trop long ({TEXT_MAX_LENGTH} caractères au plus).")
    return value or None


def save(
    session: Session,
    settings: Settings,
    subject: Subject,
    lesson: Lesson,
    key: str,
    fr: str | None,
    target: str | None,
    content: bytes,
    content_type: str,
    now: datetime,
) -> FonPhraseCorrection:
    """
    Enregistre la correction d'une phrase. L'audio est obligatoire la premiere fois (c'est lui qui fait foi),
    ensuite facultatif (corriger un texte sans reenregistrer) ; un nouvel audio remplace l'ancien. Un texte
    vide garde le texte deja corrige (ou celui d'origine).
    """
    if not correctable(subject):
        raise ValueError(f"Le contenu de « {subject.label} » ne se corrige pas.")
    if find_item(lesson, key) is None:
        raise LookupError(f"Phrase inconnue : {key}")
    fr, target = _clean(fr), _clean(target)
    row = by_key(session, [key]).get(key)
    if not content and (row is None or not row.audio_path):
        raise ValueError("Enregistre d'abord la phrase prononcée (audio manquant).")
    if content:
        media = content_type.split(";")[0].strip().lower()
        if media not in AUDIO_TYPES:
            raise ValueError("Format audio non reconnu.")
        if len(content) > AUDIO_MAX_BYTES:
            raise ValueError("Enregistrement trop long (5 Mo au plus).")
        target_dir = folder(settings)
        target_dir.mkdir(parents=True, exist_ok=True)
        stamp = now.strftime("%Y%m%d-%H%M%S")
        name = f"{re.sub(r'[^a-z0-9-]+', '-', key)}-{stamp}{AUDIO_TYPES[media]}"
        (target_dir / name).write_bytes(content)
        if row is not None and row.audio_path and row.audio_path != name:
            (target_dir / row.audio_path).unlink(missing_ok=True)
    if row is None:
        row = FonPhraseCorrection(phrase_key=key)
        session.add(row)
    if content:
        row.audio_path, row.audio_type = name, media
    row.fr = fr or row.fr
    row.target = target or row.target
    row.corrected_at = now.replace(tzinfo=None)
    session.commit()
    return row


def audio_file(settings: Settings, row: FonPhraseCorrection | None) -> Path | None:
    if row is None or not row.audio_path:
        return None
    path = folder(settings) / row.audio_path
    return path if path.is_file() else None
