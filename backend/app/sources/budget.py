"""
Budget (budget-foyer) : objectifs d'epargne voyage actifs ("il te reste X EUR a economiser") et alertes du moment
(categorie au-dela de son budget, objectif en retard), dont les textes arrivent prets de GET /api/brief. S'y ajoute
l'alerte du plafond global du mois (BUDGET_MONTHLY_CAP). La section est absente s'il n'y a rien a signaler.
"""

import logging
from datetime import date

import httpx

from app.sources import Section, get_json

log = logging.getLogger(__name__)


def _euros(amount: float) -> str:
    """'3 000 €', '84,90 €' : comme les textes de budget-foyer."""
    text = f"{amount:,.2f}".removesuffix(".00")
    return text.replace(",", " ").replace(".", ",") + " €"


def _cap_alert(client: httpx.Client, base_url: str, today: date, cap: float) -> list[str]:
    """Depenses du mois, toutes categories (hors epargne). En cas d'echec, les autres alertes s'affichent quand meme."""
    if not cap:
        return []
    try:
        total = float(get_json(client, f"{base_url}/api/summary/month/{today.year}/{today.month}")["totalDepenses"])
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as e:
        log.warning("Plafond global du mois non verifie : %s", e)
        return ["Le plafond global du mois n'a pas pu être vérifié."]
    if total <= cap:
        return []
    return [
        f"Alerte : Toutes catégories : {_euros(total)} dépensés ce mois-ci pour un budget de {_euros(cap)} "
        f"(+{_euros(total - cap)})."
    ]


def budget_section(client: httpx.Client, base_url: str, today: date, cap: float) -> Section | None:
    data = client.get(f"{base_url}/api/brief").json()
    lines = [g["message"] for g in data.get("goals") or []]
    lines += _cap_alert(client, base_url, today, cap)
    lines += [f"Alerte : {a['message']}" for a in data.get("alerts") or []]
    if not lines:
        return None
    return Section("budget", "Budget", "💶", lines=lines)
