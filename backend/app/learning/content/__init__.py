"""Les matieres, dans l'ordre d'affichage."""

from app.learning.catalog import Subject
from app.learning.content import english, excel, fon, powerpoint, spanish, word

SUBJECTS: dict[str, Subject] = {
    s.key: s for s in (english.SUBJECT, spanish.SUBJECT, fon.SUBJECT, word.SUBJECT, excel.SUBJECT, powerpoint.SUBJECT)
}
