"""
Moteur d'apprentissage : vues des matieres / lecons pour une personne, correction des exercices et
progression. Un niveau s'ouvre quand toutes les lecons des niveaux precedents sont reussies (>= 70 %).
Les reponses attendues ne sont envoyees qu'avec la correction.
"""

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.learning import corrections
from app.learning.catalog import CHOICE, Lesson, Level, Question, Subject
from app.learning.content import SUBJECTS
from app.models import LearningProgress
from app.textmatch import distance, normalize

PASS_PERCENT = 70
TYPO_MIN_LENGTH = 6  # a partir de 6 lettres, une faute de frappe est toleree (signalee)
CATEGORIES = {"langues": "Langues", "bureautique": "Bureautique"}


class LearningError(ValueError):
    """Matiere ou lecon inconnue (404)."""


class LockedError(ValueError):
    """Niveau pas encore ouvert pour cette personne (409)."""


def lesson_of(subject: Subject, lesson_key: str) -> Lesson:
    """La lecon du catalogue (textes d'origine), sans verifier le niveau."""
    found = subject.lesson(lesson_key)
    if found is None:
        raise LearningError(f"Leçon inconnue : {lesson_key}")
    return found[1]


def subject_of(key: str) -> Subject:
    subject = SUBJECTS.get(key)
    if subject is None:
        raise LearningError(f"Matière inconnue : {key}")
    return subject


def _progress(session: Session, person: int, subject: str | None = None) -> dict[tuple[str, str], LearningProgress]:
    query = select(LearningProgress).where(LearningProgress.person_id == person)
    if subject:
        query = query.where(LearningProgress.subject == subject)
    return {(p.subject, p.lesson): p for p in session.scalars(query)}


def _passed(progress: dict, subject: Subject, lesson: Lesson) -> bool:
    row = progress.get((subject.key, lesson.key))
    return bool(row and row.passed_at)


def _unlocked_levels(subject: Subject, progress: dict) -> list[bool]:
    """Le premier niveau est ouvert ; les suivants quand toutes les lecons d'avant sont reussies."""
    result, all_passed = [], True
    for level in subject.levels:
        result.append(all_passed)
        all_passed = all_passed and all(_passed(progress, subject, lesson) for lesson in level.lessons)
    return result


def _counts(subject: Subject, progress: dict) -> tuple[int, int]:
    lessons = [lesson for level in subject.levels for lesson in level.lessons]
    return sum(_passed(progress, subject, lesson) for lesson in lessons), len(lessons)


def subjects(session: Session, person: int) -> list[dict]:
    """Les matieres par categorie, avec la progression de la personne."""
    progress = _progress(session, person)
    groups = []
    for category, label in CATEGORIES.items():
        items = []
        for s in SUBJECTS.values():
            if s.category != category:
                continue
            passed, total = _counts(s, progress)
            unlocked = _unlocked_levels(s, progress)
            current = next(
                (
                    lv.label
                    for lv, ok in zip(s.levels, unlocked, strict=True)
                    if ok and lv.lessons and not _level_done(s, lv, progress)
                ),
                None,
            )
            items.append(
                {
                    **_subject_summary(s),
                    "passed": passed,
                    "total": total,
                    "percent": round(100 * passed / total) if total else 0,
                    "currentLevel": current,
                }
            )
        groups.append({"key": category, "label": label, "subjects": items})
    return groups


def _level_done(subject: Subject, level: Level, progress: dict) -> bool:
    return bool(level.lessons) and all(_passed(progress, subject, lesson) for lesson in level.lessons)


def _subject_summary(s: Subject) -> dict:
    return {
        "key": s.key,
        "label": s.label,
        "category": s.category,
        "icon": s.icon,
        "description": s.description,
        "toVerify": s.to_verify or None,
        "speech": s.speech or None,
        # Phrases a faire corriger par une locutrice native (bouton "Corriger" sur chaque ligne).
        "correctable": corrections.correctable(s),
    }


def subject_detail(session: Session, key: str, person: int) -> dict:
    subject = subject_of(key)
    progress = _progress(session, person, key)
    unlocked = _unlocked_levels(subject, progress)
    levels = []
    for level, is_open in zip(subject.levels, unlocked, strict=True):
        lessons = []
        for lesson in level.lessons:
            row = progress.get((key, lesson.key))
            lessons.append(
                {
                    "key": lesson.key,
                    "title": lesson.title,
                    "questionCount": len(lesson.questions),
                    "bestScore": row.best_score if row else None,
                    "attempts": row.attempts if row else 0,
                    "passed": bool(row and row.passed_at),
                }
            )
        levels.append(
            {
                "key": level.key,
                "label": level.label,
                "unlocked": is_open,
                "done": _level_done(subject, level, progress),
                "comingSoon": not level.lessons,
                "lessons": lessons,
            }
        )
    passed, total = _counts(subject, progress)
    return {
        **_subject_summary(subject),
        "passed": passed,
        "total": total,
        "passPercent": PASS_PERCENT,
        "levels": levels,
    }


def _find(session: Session, key: str, lesson_key: str, person: int) -> tuple[Subject, Level, Lesson]:
    subject = subject_of(key)
    found = subject.lesson(lesson_key)
    if found is None:
        raise LearningError(f"Leçon inconnue : {lesson_key}")
    level, lesson = found
    unlocked = _unlocked_levels(subject, _progress(session, person, key))
    index = subject.levels.index(level)
    if not unlocked[index]:
        previous = subject.levels[index - 1].label
        raise LockedError(f"Niveau {level.label} pas encore ouvert : termine d'abord le niveau {previous}.")
    # Textes corriges en base (fon) : ils remplacent ceux du catalogue, dans la lecon comme dans l'exercice.
    return subject, level, corrections.corrected_lesson(session, lesson)


def lesson_view(session: Session, key: str, lesson_key: str, person: int) -> dict:
    """La lecon et son exercice, sans les reponses."""
    subject, level, lesson = _find(session, key, lesson_key, person)
    row = _progress(session, person, key).get((key, lesson_key))
    fixes = corrections.by_key(session, [i.key for i in lesson.items if i.key])
    return {
        "subject": _subject_summary(subject),
        "level": {"key": level.key, "label": level.label},
        "key": lesson.key,
        "title": lesson.title,
        "intro": lesson.intro,
        "items": [_item_view(i, fixes.get(i.key)) for i in lesson.items],
        "questions": [
            {"index": n, "kind": q.kind, "prompt": q.prompt, "choices": list(q.choices)}
            for n, q in enumerate(lesson.questions)
        ],
        "bestScore": row.best_score if row else None,
        "passPercent": PASS_PERCENT,
    }


def _item_view(item, fix) -> dict:
    """Une phrase de la lecon ; corrigee : date et version de l'audio (pour l'ecouter)."""
    return {
        "key": item.key or None,
        "fr": item.fr,
        "target": item.variants,
        "note": item.note or None,
        "corrected": fix is not None,
        "correctedAt": fix.corrected_at.isoformat(timespec="minutes") if fix else None,
        "hasAudio": bool(fix and fix.audio_path),
    }


def check(question: Question, given: str) -> tuple[bool, str | None]:
    """(juste ?, remarque). Texte : sans accents, ponctuation ni majuscules ; une faute toleree et signalee."""
    given = (given or "").strip()
    if question.kind == CHOICE:
        return given == question.answers[0], None
    text = normalize(given)
    if not text:
        return False, None
    expected = [normalize(a) for a in question.answers]
    if text in expected:
        return True, None
    close = [
        a
        for a, n in zip(question.answers, expected, strict=True)
        if len(n) >= TYPO_MIN_LENGTH and distance(text, n) <= 1
    ]
    if close:
        return True, f"Petite faute : on écrit « {close[0]} »."
    return False, None


def submit(session: Session, key: str, lesson_key: str, person: int, answers: list[str], now: datetime) -> dict:
    subject, _, lesson = _find(session, key, lesson_key, person)
    answers = [*answers, *[""] * (len(lesson.questions) - len(answers))][: len(lesson.questions)]
    results, correct = [], 0
    for n, (question, given) in enumerate(zip(lesson.questions, answers, strict=True)):
        ok, note = check(question, given)
        correct += ok
        results.append(
            {
                "index": n,
                "correct": ok,
                "given": given,
                "expected": list(question.answers),
                "note": note,
                "explanation": question.explanation or None,
            }
        )
    score = round(100 * correct / len(lesson.questions)) if lesson.questions else 0
    passed = score >= PASS_PERCENT

    progress = _progress(session, person, key)
    before = _unlocked_levels(subject, progress)
    row = progress.get((key, lesson_key))
    if row is None:
        row = LearningProgress(person_id=person, subject=key, lesson=lesson_key, best_score=0, attempts=0)
        session.add(row)
    stamp = now.replace(tzinfo=None)
    row.attempts += 1
    row.last_score = score
    row.best_score = max(row.best_score, score)
    row.updated_at = stamp
    if passed and not row.passed_at:
        row.passed_at = stamp
    session.commit()

    detail = subject_detail(session, key, person)
    # Niveau qui vient de s'ouvrir grace a cette lecon (pour feliciter), s'il a du contenu.
    opened = [
        lv["label"]
        for lv, was_open in zip(detail["levels"], before, strict=True)
        if lv["unlocked"] and not was_open and not lv["comingSoon"]
    ]
    return {
        "score": score,
        "correct": correct,
        "total": len(lesson.questions),
        "passed": passed,
        "bestScore": row.best_score,
        "results": results,
        "newLevel": opened[0] if opened else None,
        "subject": detail,
    }
