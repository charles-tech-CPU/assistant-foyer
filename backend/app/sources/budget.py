"""
Budget (budget-foyer, GET /api/brief) : objectifs d'epargne voyage actifs ("il te reste X EUR a
economiser") et alertes du moment (categorie au-dela de son budget, objectif en retard). Les textes
arrivent prets de budget-foyer ; la section est absente s'il n'y a rien a signaler.
"""

import httpx

from app.sources import Section


def budget_section(client: httpx.Client, base_url: str) -> Section | None:
    data = client.get(f"{base_url}/api/brief").json()
    lines = [g["message"] for g in data.get("goals") or []]
    lines += [f"Alerte : {a['message']}" for a in data.get("alerts") or []]
    if not lines:
        return None
    return Section("budget", "Budget", "💶", lines=lines)
