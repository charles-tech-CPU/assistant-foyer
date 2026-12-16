"""
Modele de langage local (Ollama, gemma3:4b par defaut) : redige l'intro du brief et repond dans le chat.
Tout tourne sur le serveur du foyer : aucune donnee ne part sur Internet.
"""

import logging

import httpx

from app.config import Settings
from app.sources import Section

LOG = logging.getLogger(__name__)

# Erreurs attendues quand Ollama est arrete, lent ou repond de travers.
LLM_ERRORS = (httpx.HTTPError, ValueError, KeyError, TypeError)

INTRO_PROMPT = (
    "Tu es l'assistant d'un foyer familial. A partir du brief du jour ci-dessous, ecris une introduction "
    "en francais de 2 ou 3 phrases courtes, chaleureuses et concretes : ce qui compte aujourd'hui "
    "(rendez-vous, devoirs en retard, sport). N'invente aucune information absente du brief, "
    "pas de liste, pas de titre, pas d'emoji."
)

CHAT_PROMPT = (
    "Tu es l'assistant d'un foyer familial. Reponds en francais, brievement et simplement. "
    "Pour les questions sur la journee, appuie-toi uniquement sur le brief ci-dessous ; "
    "si l'information n'y est pas, dis que tu ne sais pas plutot que d'inventer."
)


class LlmUnavailableError(Exception):
    """Ollama n'est pas configure ou n'a pas repondu."""


def enabled(settings: Settings) -> bool:
    return bool(settings.ollama_url.strip())


def chat(
    client: httpx.Client,
    settings: Settings,
    messages: list[dict],
    max_tokens: int = 400,
    temperature: float = 0.4,
    json_format: bool = False,
) -> str:
    """
    Un echange complet (sans streaming) avec Ollama ; leve LlmUnavailableError en cas de souci.
    json_format : Ollama contraint la reponse a du JSON valide (classement des mails).
    """
    if not enabled(settings):
        raise LlmUnavailableError("Modele de langage non configure")
    try:
        payload = {
            "model": settings.ollama_model,
            "messages": messages,
            "stream": False,
            "options": {"temperature": temperature, "num_predict": max_tokens},
        }
        if json_format:
            payload["format"] = "json"
        response = client.post(
            f"{settings.ollama_url.rstrip('/')}/api/chat", json=payload, timeout=settings.ollama_timeout_seconds
        )
        response.raise_for_status()
        text = response.json()["message"]["content"].strip()
    except LLM_ERRORS as e:
        raise LlmUnavailableError(str(e)) from e
    if not text:
        raise LlmUnavailableError("Reponse vide")
    return text


def brief_as_text(sections: list[Section] | list[dict], day_label: str) -> str:
    """Le brief en texte brut, pour le donner au modele."""
    parts = [f"Brief du {day_label}"]
    for s in sections:
        d = s.to_dict() if isinstance(s, Section) else s
        if d.get("error"):
            body = d["error"]
        elif d.get("lines"):
            body = "\n".join(f"- {line}" for line in d["lines"])
        else:
            body = d.get("empty", "")
        parts.append(f"{d['title']} :\n{body}")
    return "\n\n".join(parts)


def write_intro(client: httpx.Client, settings: Settings, brief_text: str) -> str | None:
    """Intro du brief ; None si le modele ne repond pas (le brief reste utilisable sans)."""
    if not enabled(settings):
        return None
    try:
        return chat(
            client,
            settings,
            [{"role": "system", "content": INTRO_PROMPT}, {"role": "user", "content": brief_text}],
            max_tokens=200,
        )
    except LlmUnavailableError as e:
        LOG.warning("Intro du brief non redigee : %s", e)
        return None
