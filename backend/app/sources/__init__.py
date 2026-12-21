"""Sources du brief : chacune produit une section (titre, lignes), sans dependre des autres."""

from dataclasses import asdict, dataclass, field

import httpx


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
    # Boutons rattaches a une ligne : {"line": index, "type": "wish", "kind", "externalId", "name"}
    # (ex. ajouter le film propose a sa liste "a voir").
    actions: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def hhmm(value: str | None) -> str:
    """'18:30:00' -> '18h30'."""
    if not value:
        return ""
    hours, minutes = value[:5].split(":")
    return f"{int(hours)}h{minutes}"


def get_json(client: httpx.Client, url: str, **params) -> list | dict:
    """GET dont une reponse en erreur leve httpx.HTTPError."""
    response = client.get(url, params=params)
    response.raise_for_status()
    return response.json()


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
