"""
Fon (Benin) : salutations de depart, issues d'une recherche web, orthographe non garantie. A faire valider
par une locutrice native avant d'aller plus loin ; en attendant, exercices a choix multiple seulement
(pas de reponse a ecrire, l'orthographe n'etant pas sure) et niveaux suivants a venir.
"""

from app.learning.catalog import LessonDraft, Level, Subject, language_lesson

T = "en fon"

SALUTATIONS = LessonDraft(
    "fon-salutations",
    "Salutations",
    "Pour saluer, prendre des nouvelles, remercier. Contenu issu d'une recherche web : l'orthographe n'est pas "
    "garantie, il est à vérifier avec une personne qui parle fon.",
    [
        ("Bonjour / Bonsoir", "A dji gangdji ?", "Littéralement : « As-tu bien dormi ? »."),
        ("Réponse : oui, j'ai bien dormi", "Eee, n dji gangdji"),
        ("Comment vas-tu ?", "Nyon a ? / A do gangdji ?"),
        ("Je vais bien", "Un do gangdji"),
        ("Bienvenue", "Kabo"),
        ("Au revoir", "Odabo / Ayi dji gangdji", "« Ayi dji gangdji » : va en paix."),
        ("Merci", "Awadjidji / Koutou"),
        ("Merci beaucoup", "Tanti koutou"),
        ("S'il te plaît", "Kènklèn"),
        ("Combien ça coûte ?", "Nabi wè ?"),
    ],
)

SUBJECT = Subject(
    key="fon",
    label="Fon",
    category="langues",
    icon="FON",
    description="Langue du Bénin : salutations pour commencer.",
    target_label=T,
    to_verify="Contenu issu d'une recherche web, orthographe non garantie : à vérifier par une locutrice native.",
    levels=(
        Level("debutant", "Débutant", (language_lesson(SALUTATIONS, T, written=False),)),
        Level("intermediaire", "Intermédiaire"),
        Level("avance", "Avancé"),
    ),
)
