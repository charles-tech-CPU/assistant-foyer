"""Sources du brief : chacune produit une section (titre, lignes), sans dependre des autres."""

from dataclasses import asdict, dataclass, field


@dataclass
class Section:
    key: str
    title: str
    icon: str
    lines: list[str] = field(default_factory=list)
    # Texte affiche quand il n'y a rien a signaler.
    empty: str = "Rien de prevu."
    # Message si la source n'a pas repondu (le reste du brief est quand meme construit).
    error: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)


def hhmm(value: str | None) -> str:
    """'18:30:00' -> '18h30'."""
    if not value:
        return ""
    hours, minutes = value[:5].split(":")
    return f"{int(hours)}h{minutes}"


MONTHS = [
    "janvier", "février", "mars", "avril", "mai", "juin",
    "juillet", "août", "septembre", "octobre", "novembre", "décembre",
]  # fmt: skip


def day_month(day) -> str:
    """'12 mars' (sans dependre de la locale du serveur)."""
    return f"{day.day} {MONTHS[day.month - 1]}"


WEEKDAYS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]


def day_label(day, today) -> str:
    """'aujourd'hui', 'demain' ou 'samedi 23 janvier'."""
    if day == today:
        return "aujourd'hui"
    if (day - today).days == 1:
        return "demain"
    return f"{WEEKDAYS[day.weekday()]} {day_month(day)}"
