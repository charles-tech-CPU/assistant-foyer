"""
Seance de sport du jour : regle fixe (soir en semaine, matin le week-end) et, pour chaque jour, ce qu'il y a
concretement a faire (programme de la semaine ci-dessous, sans materiel ou presque).
"""

from datetime import datetime

from app.sources import Section, hhmm

# Programme de la semaine (lundi = 0) : (theme, exercices). Une semaine equilibree : renforcement haut / bas
# du corps, cardio, mobilite, et une sortie plus longue le week-end.
WEEK_PLAN: dict[int, tuple[str, list[str]]] = {
    0: (
        "Renforcement haut du corps (40 min)",
        [
            "Echauffement : 5 min de mobilite epaules et poignets, 20 jumping jacks",
            "Pompes : 4 series de 10 a 15 (sur les genoux si besoin)",
            "Rowing avec un sac a dos charge ou des halteres : 4 x 12",
            "Dips sur une chaise : 3 x 10",
            "Gainage : 3 x 45 s de face, 2 x 30 s sur chaque cote",
        ],
    ),
    1: (
        "Cardio : footing (35 min)",
        [
            "10 min de marche rapide puis trottinement pour s'echauffer",
            "20 min de course a allure facile (on doit pouvoir parler)",
            "5 min de retour au calme en marchant, puis etirements des mollets et des cuisses",
        ],
    ),
    2: (
        "Renforcement bas du corps (40 min)",
        [
            "Echauffement : 5 min de montees de genoux et rotations de hanches",
            "Squats : 4 x 15",
            "Fentes alternees : 3 x 10 par jambe",
            "Pont fessier : 3 x 15",
            "Mollets sur une marche : 3 x 20",
            "Chaise contre le mur : 3 x 40 s",
        ],
    ),
    3: (
        "Mobilite et gainage (30 min)",
        [
            "10 min d'etirements doux (dos, hanches, ischio-jambiers)",
            "Planche : 4 x 40 s",
            "Superman (allonge sur le ventre) : 3 x 12",
            "Dead bug : 3 x 10 par cote",
            "5 min de respiration et d'etirements pour finir",
        ],
    ),
    4: (
        "Fractionne (30 min)",
        [
            "10 min d'echauffement en trottinant",
            "8 x (30 s rapide / 30 s de recuperation en marchant)",
            "10 min de retour au calme et etirements",
        ],
    ),
    5: (
        "Sortie longue (45 min a 1 h)",
        [
            "Course ou velo a allure tranquille, idealement dehors",
            "Boire regulierement ; etirements au retour",
        ],
    ),
    6: (
        "Circuit complet en famille (30 min)",
        [
            "3 tours de : 15 squats, 10 pompes, 20 jumping jacks, 30 s de gainage, 1 min de repos",
            "Ou une balade a velo / une marche d'une heure",
        ],
    ),
}


def sport_section(now: datetime, weekday_time: str, weekend_label: str) -> Section:
    section = Section("sport", "Sport", "🏃")
    if now.weekday() >= 5:
        section.lines.append(f"Seance prevue {weekend_label}.")
    else:
        section.lines.append(f"Seance prevue a {hhmm(weekday_time)}.")
    theme, steps = WEEK_PLAN[now.weekday()]
    section.lines.append(f"Au programme : {theme}.")
    section.lines.extend(f"- {step}" for step in steps)
    return section
