"""
Tri automatique des mails Gmail (un seul compte, scope gmail.modify) avec le modele local (Ollama). La meme
autorisation demande aussi la lecture de Google Drive (drive.readonly), pour la recherche d'emploi (jobsearch.py) :
facultative, elle n'empeche jamais le tri des mails.

- Connexion OAuth "Web" : /api/gmail/oauth/start -> consentement Google -> /api/gmail/oauth/callback, qui echange
  le code et garde le refresh token en base (jamais dans les journaux).
- Chaque matin (GMAIL_SORT_TIME, avant le brief) : mails de la boite de reception non lus, OU importants, OU recus
  aujourd'hui, jamais deja vus (table gmail_mail). Pour chacun, le modele propose une etiquette (existante de
  preference, sinon nouvelle) avec une confiance. decide() tranche : classement automatique (etiquette, archive,
  lu) ou file "a valider" avec les suggestions.
- La page Mails valide a la main (etiquette existante ou nouvelle) ou laisse le mail tel quel.

L'API Gmail est appelee directement (httpx), sans bibliotheque Google.
"""

import base64
import html
import json
import logging
import re
import secrets
import threading
import time
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from email.utils import parseaddr
from urllib.parse import urlencode

import httpx
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app import llm
from app.config import Settings
from app.models import Brief, GmailAccount, GmailMail
from app.sources import Section
from app.textmatch import normalize

LOG = logging.getLogger(__name__)

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
API_URL = "https://gmail.googleapis.com/gmail/v1/users/me"
SCOPE = "https://www.googleapis.com/auth/gmail.modify"
DRIVE_SCOPE = "https://www.googleapis.com/auth/drive.readonly"

AUTO, PENDING, VALIDATED, LEFT = "AUTO", "ATTENTE", "VALIDE", "LAISSE"
ACCOUNT_ID = 1
STATE_TTL_SECONDS = 600
LABEL_MAX_LENGTH = 40
# Noms reserves par Gmail (etiquettes systeme) : jamais proposes ni crees.
RESERVED = {
    normalize(n)
    for n in ("INBOX", "SPAM", "TRASH", "UNREAD", "STARRED", "IMPORTANT", "SENT", "DRAFT", "DRAFTS", "CHAT")
} | {"boite de reception", "corbeille", "brouillons", "envoyes", "messages envoyes", "importants", "suivis"}
BODY_CHARS = 1200
# Lignes "classe" du brief au-dela desquelles on resume ("... et 12 autres").
BRIEF_MAX_LINES = 15
# Le brief remonte au plus loin a ce nombre de jours (apres une longue absence sans brief).
BRIEF_MAX_DAYS = 7
# Historique de la page Mails : taille maximale d'une page.
HISTORY_MAX_PAGE = 200

CLASSIFY_PROMPT = (
    "Tu ranges les mails d'une boite Gmail personnelle dans des etiquettes. On te donne les etiquettes existantes "
    "et un mail (expediteur, objet, extrait). Choisis l'etiquette existante qui convient clairement. Si aucune ne "
    "convient clairement, propose le nom d'une nouvelle etiquette : 1 a 3 mots en francais, generique et "
    "reutilisable (exemples : Factures, Banque, Voyages, Ecole, Commandes, Newsletters). "
    "Reponds uniquement avec ce JSON : "
    '{"etiquette": "nom", "nouvelle": true ou false, "confiance": entier de 0 a 100, "autres": ["nom", "nom"]}. '
    "confiance = ta certitude que ce mail va dans cette etiquette. Sois honnete : mail personnel, ambigu ou qui "
    "irait dans plusieurs etiquettes = confiance basse (moins de 60). autres = 0 a 2 autres etiquettes possibles."
)


class GmailError(Exception):
    """Google a refuse ou n'a pas repondu (message lisible, sans jeton)."""


class NotConnectedError(GmailError):
    """Pas de compte connecte, ou autorisation expiree / retiree."""


class AlreadyRunningError(GmailError):
    """Un tri est deja en cours (tache du matin ou bouton)."""


# Etats OAuth en attente (anti-CSRF) : state -> (expiration, page de retour). Un seul processus, un seul compte.
_states: dict[str, tuple[float, str]] = {}
# Jeton d'acces (1 h) garde en memoire seulement.
_token: dict = {"value": None, "expires": 0.0}
_run_lock = threading.Lock()
_last_run: dict = {"at": None, "report": None}


def configured(settings: Settings) -> bool:
    return all(v.strip() for v in (settings.gmail_client_id, settings.gmail_client_secret, settings.gmail_redirect_uri))


def account(session: Session) -> GmailAccount | None:
    return session.get(GmailAccount, ACCOUNT_ID)


def reset_memory() -> None:
    """Oublie jeton, etats OAuth et dernier tri (tests, deconnexion)."""
    _states.clear()
    _token.update(value=None, expires=0.0)
    _last_run.update(at=None, report=None)


# --- Connexion OAuth -------------------------------------------------------------------------------------------


def authorization_url(settings: Settings, return_to: str) -> str:
    """Adresse de l'ecran de consentement ; offline + consent : Google renvoie toujours un refresh token."""
    now = time.monotonic()
    for key in [k for k, (expires, _) in _states.items() if expires < now]:
        del _states[key]
    state = secrets.token_urlsafe(24)
    _states[state] = (now + STATE_TTL_SECONDS, return_to)
    params = {
        "client_id": settings.gmail_client_id,
        "redirect_uri": settings.gmail_redirect_uri,
        "response_type": "code",
        "scope": f"{SCOPE} {DRIVE_SCOPE}",
        "access_type": "offline",
        "prompt": "consent",
        "include_granted_scopes": "true",
        "state": state,
    }
    return f"{AUTH_URL}?{urlencode(params)}"


def take_state(state: str | None) -> str | None:
    """Page de retour associee a un state valide (a usage unique), sinon None."""
    if not state:
        return None
    found = _states.pop(state, None)
    if found is None or found[0] < time.monotonic():
        return None
    return found[1]


def _google_error(response: httpx.Response) -> str:
    """Code d'erreur OAuth de Google (invalid_grant...), sans rien d'autre de la reponse."""
    try:
        return str(response.json().get("error") or response.status_code)
    except ValueError:
        return str(response.status_code)


def finish_authorization(
    session: Session, client: httpx.Client, settings: Settings, code: str, now: datetime
) -> GmailAccount:
    """Echange le code contre les jetons et garde le refresh token ; leve GmailError si Google refuse."""
    response = client.post(
        TOKEN_URL,
        data={
            "code": code,
            "client_id": settings.gmail_client_id,
            "client_secret": settings.gmail_client_secret,
            "redirect_uri": settings.gmail_redirect_uri,
            "grant_type": "authorization_code",
        },
    )
    if response.status_code != 200:
        raise GmailError(f"Google a refuse l'echange du code ({_google_error(response)}).")
    tokens = response.json()
    if SCOPE not in str(tokens.get("scope", "")).split():
        raise GmailError("L'autorisation de lire et ranger les mails n'a pas ete accordee.")
    refresh = tokens.get("refresh_token")
    if not refresh:
        raise GmailError("Google n'a pas fourni de jeton durable (refresh token).")
    _token.update(value=tokens.get("access_token"), expires=time.monotonic() + float(tokens.get("expires_in", 0)))
    email = None
    try:
        email = _api(session, client, settings, "GET", "/profile").get("emailAddress")
    except (httpx.HTTPError, GmailError, ValueError) as e:
        LOG.warning("Adresse du compte Gmail non lue : %s", type(e).__name__)
    acc = account(session) or GmailAccount(id=ACCOUNT_ID)
    acc.refresh_token = refresh
    acc.email = email
    acc.connected_at = now.replace(tzinfo=None)
    acc.last_error = None
    acc.scopes = str(tokens.get("scope", ""))
    session.add(acc)
    session.commit()
    LOG.info("Compte Gmail connecte")
    return acc


def disconnect(session: Session, client: httpx.Client) -> None:
    """Retire l'autorisation chez Google (au mieux) et oublie le compte ; les mails deja vus restent connus."""
    acc = account(session)
    if acc is None:
        return
    try:
        client.post(REVOKE_URL, data={"token": acc.refresh_token})
    except httpx.HTTPError as e:
        LOG.warning("Revocation Gmail non confirmee : %s", type(e).__name__)
    session.delete(acc)
    session.commit()
    reset_memory()


def status(session: Session, settings: Settings) -> dict:
    acc = account(session)
    pending = session.scalar(select(func.count()).select_from(GmailMail).where(GmailMail.status == PENDING))
    return {
        "configured": configured(settings),
        "connected": acc is not None and acc.last_error is None,
        "email": acc.email if acc else None,
        "connectedAt": acc.connected_at.isoformat(timespec="minutes") if acc else None,
        "error": acc.last_error if acc else None,
        "aiEnabled": llm.enabled(settings),
        "driveGranted": drive_granted(session),
        "pending": pending or 0,
        "lastRun": _last_run["at"],
        "lastReport": _last_run["report"],
    }


# --- API Gmail -------------------------------------------------------------------------------------------------


def _access_token(session: Session, client: httpx.Client, settings: Settings) -> str:
    if _token["value"] and _token["expires"] - 60 > time.monotonic():
        return _token["value"]
    acc = account(session)
    if acc is None or acc.last_error:
        raise NotConnectedError("Gmail n'est pas connecte.")
    response = client.post(
        TOKEN_URL,
        data={
            "refresh_token": acc.refresh_token,
            "client_id": settings.gmail_client_id,
            "client_secret": settings.gmail_client_secret,
            "grant_type": "refresh_token",
        },
    )
    if response.status_code in (400, 401) and _google_error(response) in ("invalid_grant", "unauthorized_client"):
        acc.last_error = "Autorisation Gmail expiree ou retiree : reconnecter Gmail."
        session.commit()
        raise NotConnectedError(acc.last_error)
    if response.status_code != 200:
        raise GmailError(f"Jeton Gmail non renouvele ({_google_error(response)}).")
    tokens = response.json()
    if tokens.get("scope") and tokens["scope"] != acc.scopes:
        acc.scopes = tokens["scope"]  # Google redit ce qui est accorde a chaque renouvellement
        session.commit()
    _token.update(value=tokens["access_token"], expires=time.monotonic() + float(tokens.get("expires_in", 0)))
    return _token["value"]


def drive_granted(session: Session) -> bool:
    """Le compte connecte a-t-il aussi autorise la lecture de Drive ? (comptes connectes avant : non)"""
    acc = account(session)
    return acc is not None and not acc.last_error and DRIVE_SCOPE in (acc.scopes or "").split()


def google_get(session: Session, client: httpx.Client, settings: Settings, url: str, **kwargs) -> httpx.Response:
    """GET authentifie sur une autre API Google (Drive) avec le jeton du compte ; 401 : jeton renouvele une fois."""
    for attempt in range(2):
        token = _access_token(session, client, settings)
        response = client.get(url, headers={"Authorization": f"Bearer {token}"}, **kwargs)
        if response.status_code == 401 and attempt == 0:
            _token.update(value=None, expires=0.0)
            continue
        response.raise_for_status()
        return response
    raise GmailError("Jeton Google refuse.")  # pragma: no cover (la boucle rend ou leve toujours)


def _api(session: Session, client: httpx.Client, settings: Settings, method: str, path: str, **kwargs) -> dict:
    """Appel de l'API Gmail ; un jeton refuse (401) est renouvele une fois."""
    for attempt in range(2):
        token = _access_token(session, client, settings)
        response = client.request(method, f"{API_URL}{path}", headers={"Authorization": f"Bearer {token}"}, **kwargs)
        if response.status_code == 401 and attempt == 0:
            _token.update(value=None, expires=0.0)
            continue
        response.raise_for_status()
        return response.json() if response.content else {}
    return {}  # pragma: no cover (la boucle rend ou leve toujours)


def user_labels(session: Session, client: httpx.Client, settings: Settings) -> list[dict]:
    """Etiquettes creees par l'utilisateur ({id, name}), par nom ; les etiquettes systeme ne comptent pas."""
    labels = _api(session, client, settings, "GET", "/labels").get("labels", [])
    found = [{"id": lb["id"], "name": lb["name"]} for lb in labels if lb.get("type") == "user"]
    return sorted(found, key=lambda lb: normalize(lb["name"]))


def find_label(labels: list[dict], name: str) -> dict | None:
    """Etiquette du meme nom, sans tenir compte des accents, majuscules ni ponctuation."""
    wanted = normalize(name)
    return next((lb for lb in labels if normalize(lb["name"]) == wanted), None)


def ensure_label(session: Session, client: httpx.Client, settings: Settings, labels: list[dict], name: str):
    """(etiquette, creee ?) : l'etiquette existante du meme nom, sinon une nouvelle (ajoutee a labels)."""
    existing = find_label(labels, name)
    if existing:
        return existing, False
    body = {"name": name, "labelListVisibility": "labelShow", "messageListVisibility": "show"}
    try:
        created = _api(session, client, settings, "POST", "/labels", json=body)
    except httpx.HTTPStatusError as e:
        if e.response.status_code != 409:
            raise
        # Creee entre-temps (dans Gmail) : on la relit.
        labels[:] = user_labels(session, client, settings)
        existing = find_label(labels, name)
        if existing is None:
            raise
        return existing, False
    label = {"id": created["id"], "name": created.get("name", name)}
    labels.append(label)
    return label, True


def file_message(session: Session, client: httpx.Client, settings: Settings, message_id: str, label_id: str) -> None:
    """Applique l'etiquette, archive (retire de la boite de reception) et marque comme lu."""
    body = {"addLabelIds": [label_id], "removeLabelIds": ["INBOX", "UNREAD"]}
    _api(session, client, settings, "POST", f"/messages/{message_id}/modify", json=body)


def selection_query(now: datetime) -> str:
    """Boite de reception : non lus, OU importants, OU recus depuis minuit (heure du foyer)."""
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    return f"in:inbox (is:unread OR is:important OR after:{int(midnight.timestamp())})"


def new_message_ids(session: Session, client: httpx.Client, settings: Settings, now: datetime, limit: int) -> list[str]:
    """Identifiants des mails a traiter, jamais deja vus ; au plus limit (les suivants au prochain tri)."""
    known = set(session.scalars(select(GmailMail.message_id)))
    ids: list[str] = []
    page_token = None
    for _ in range(10):
        params = {"q": selection_query(now), "maxResults": 100}
        if page_token:
            params["pageToken"] = page_token
        page = _api(session, client, settings, "GET", "/messages", params=params)
        for m in page.get("messages", []):
            if m["id"] not in known and m["id"] not in ids:
                ids.append(m["id"])
                if len(ids) >= limit:
                    return ids
        page_token = page.get("nextPageToken")
        if not page_token:
            break
    return ids


# --- Lecture d'un mail -----------------------------------------------------------------------------------------


def _decode(data: str) -> str:
    return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4)).decode("utf-8", errors="replace")


def html_to_text(value: str) -> str:
    value = re.sub(r"(?is)<(style|script|head)\b.*?</\1>", " ", value)
    value = re.sub(r"(?s)<[^>]+>", " ", value)
    return re.sub(r"\s+", " ", html.unescape(value)).strip()


def body_text(payload: dict) -> str:
    """Texte du mail : la premiere partie text/plain, sinon le HTML sans balises."""
    plain: list[str] = []
    rich: list[str] = []

    def walk(part: dict) -> None:
        mime = part.get("mimeType", "")
        data = (part.get("body") or {}).get("data")
        if data and mime == "text/plain":
            plain.append(_decode(data))
        elif data and mime == "text/html":
            rich.append(_decode(data))
        for child in part.get("parts") or []:
            walk(child)

    walk(payload)
    if plain:
        return re.sub(r"\s+", " ", plain[0]).strip()
    return html_to_text(rich[0]) if rich else ""


@dataclass
class Mail:
    id: str
    thread_id: str | None
    sender: str  # "Nom <adresse>"
    sender_email: str
    subject: str
    snippet: str
    body: str
    received_at: datetime | None


def parse_message(raw: dict, settings: Settings) -> Mail:
    payload = raw.get("payload") or {}
    headers = {h["name"].lower(): h["value"] for h in payload.get("headers", [])}
    sender = headers.get("from", "").strip()
    email = parseaddr(sender)[1].lower() or sender.lower()
    received = None
    if raw.get("internalDate"):
        received = datetime.fromtimestamp(int(raw["internalDate"]) / 1000, settings.zone).replace(tzinfo=None)
    return Mail(
        id=raw["id"],
        thread_id=raw.get("threadId"),
        sender=sender or "(expediteur inconnu)",
        sender_email=email[:200],
        subject=(headers.get("subject") or "(sans objet)").strip(),
        snippet=html.unescape(raw.get("snippet", "")).strip(),
        body=body_text(payload)[:BODY_CHARS],
        received_at=received,
    )


def sender_name(sender: str) -> str:
    """'Banque Exemple <info@banque.test>' -> 'Banque Exemple' ; sans nom, l'adresse."""
    name, address = parseaddr(sender)
    return name.strip() or address or sender


# --- Classement ------------------------------------------------------------------------------------------------


def clean_label_name(value: object) -> str | None:
    """Nom d'etiquette utilisable : sans guillemets ni espaces en trop, 40 caracteres, jamais un nom systeme."""
    if not isinstance(value, str):
        return None
    name = re.sub(r"\s+", " ", value.strip().strip("\"'`«» ").strip())
    name = name.strip("/").strip()
    if not name or len(name) > LABEL_MAX_LENGTH or not normalize(name):
        return None
    if normalize(name) in RESERVED or normalize(name).startswith("category "):
        return None
    return name


@dataclass
class Proposal:
    """Reponse du modele (avant decision)."""

    label: str | None
    confidence: int
    others: list[str] = field(default_factory=list)


def parse_proposal(text: str) -> Proposal:
    """Lit le JSON du modele ; illisible = aucune etiquette, confiance nulle (le mail ira a valider)."""
    try:
        data = json.loads(text)
    except ValueError:
        match = re.search(r"\{.*\}", text, re.S)
        try:
            data = json.loads(match.group(0)) if match else {}
        except ValueError:
            data = {}
    if not isinstance(data, dict):
        data = {}
    try:
        confidence = max(0, min(100, int(round(float(data.get("confiance", data.get("confidence", 0)))))))
    except (TypeError, ValueError):
        confidence = 0
    others = data.get("autres", data.get("others", []))
    return Proposal(
        label=clean_label_name(data.get("etiquette", data.get("label"))),
        confidence=confidence,
        others=[n for n in (clean_label_name(o) for o in others if isinstance(others, list)) if n],
    )


@dataclass
class Decision:
    auto: bool
    label: str | None  # etiquette retenue (classement auto) ou premiere suggestion
    new_label: bool
    confidence: int
    suggestions: list[str]
    reason: str | None = None


def decide(proposal: Proposal, labels: list[dict], manual_label: str | None, settings: Settings) -> Decision:
    """
    Classement automatique seulement si tout va dans le meme sens :
    - le modele a propose une etiquette utilisable ;
    - sa confiance atteint GMAIL_AUTO_CONFIDENCE (etiquette existante) ou GMAIL_AUTO_CONFIDENCE_NEW_LABEL (etiquette
      a creer, plus exigeant : une etiquette creee a tort encombre Gmail) ; "existante" est verifie ici, sur les
      vraies etiquettes, sans croire le champ "nouvelle" du modele ;
    - elle ne contredit pas l'etiquette choisie a la main pour un mail du meme expediteur.
    Sinon le mail attend une validation, avec les suggestions (etiquette du modele, autres pistes, choix manuel).
    """
    existing = find_label(labels, proposal.label) if proposal.label else None
    label = existing["name"] if existing else proposal.label
    suggestions: list[str] = []
    for name in [label, *proposal.others, manual_label]:
        if not name:
            continue
        found = find_label(labels, name)
        name = found["name"] if found else name
        if normalize(name) not in {normalize(s) for s in suggestions}:
            suggestions.append(name)
    suggestions = suggestions[:3]

    def pending(reason: str) -> Decision:
        return Decision(False, label, label is not None and existing is None, proposal.confidence, suggestions, reason)

    if label is None:
        return pending("Aucune etiquette proposee par l'IA.")
    threshold = settings.gmail_auto_confidence if existing else settings.gmail_auto_confidence_new_label
    if proposal.confidence < threshold:
        kind = "etiquette existante" if existing else "nouvelle etiquette"
        return pending(f"Confiance {proposal.confidence} % (il faut {threshold} % pour une {kind}).")
    if manual_label and normalize(manual_label) != normalize(label):
        return pending(f"Tu avais range un mail de cet expediteur dans « {manual_label} ».")
    return Decision(True, label, existing is None, proposal.confidence, suggestions)


def sender_history(session: Session, sender_email: str) -> tuple[list[str], str | None]:
    """(etiquettes deja appliquees a cet expediteur, plus frequentes d'abord ; etiquette la plus choisie a la main)."""
    rows = session.execute(
        select(GmailMail.label, GmailMail.status).where(
            GmailMail.sender_email == sender_email, GmailMail.status.in_((AUTO, VALIDATED)), GmailMail.label.isnot(None)
        )
    ).all()
    counts = Counter(label for label, _ in rows)
    manual = Counter(label for label, st in rows if st == VALIDATED)
    return [label for label, _ in counts.most_common(3)], (manual.most_common(1)[0][0] if manual else None)


def classify(client: httpx.Client, settings: Settings, mail: Mail, labels: list[dict], history: list[str]) -> Proposal:
    """Demande une etiquette au modele local ; leve llm.LlmUnavailableError s'il ne repond pas."""
    lines = [
        "Etiquettes existantes : " + (", ".join(lb["name"] for lb in labels) or "(aucune)"),
        f"Expediteur : {mail.sender}",
        f"Objet : {mail.subject}",
    ]
    if history:
        lines.append("Mails precedents de cet expediteur ranges dans : " + ", ".join(history))
    lines.append(f"Extrait : {mail.body or mail.snippet}")
    answer = llm.chat(
        client,
        settings,
        [{"role": "system", "content": CLASSIFY_PROMPT}, {"role": "user", "content": "\n".join(lines)}],
        max_tokens=120,
        temperature=0.0,
        json_format=True,
    )
    return parse_proposal(answer)


# --- Tri -------------------------------------------------------------------------------------------------------


def sort_mails(session: Session, client: httpx.Client, settings: Settings, now: datetime) -> dict:
    """
    Trie les nouveaux mails. Un mail n'est enregistre (donc jamais repris) qu'une fois classe ou mis a valider :
    si le modele ou Gmail ne repond pas pour lui, il sera repris au prochain tri.
    """
    # mails : le detail de CE tri (expediteur, objet, etiquette ou "a valider"), dans l'ordre de traitement.
    report = {"seen": 0, "classified": 0, "pending": 0, "createdLabels": [], "mails": [], "error": None}
    if not configured(settings):
        return {**report, "error": "Gmail n'est pas configure sur le serveur."}
    if not llm.enabled(settings):
        return {**report, "error": "Le modele local (Ollama) n'est pas configure."}
    if not _run_lock.acquire(blocking=False):
        raise AlreadyRunningError("Un tri est deja en cours.")
    try:
        _sort(session, client, settings, now, report)
    except GmailError as e:
        report["error"] = str(e)
    except httpx.HTTPError as e:
        LOG.warning("Gmail indisponible : %s", type(e).__name__)
        report["error"] = "Gmail ne repond pas pour le moment."
    finally:
        _run_lock.release()
    _last_run.update(at=now.replace(tzinfo=None).isoformat(timespec="minutes"), report=report)
    return report


def _sort(session: Session, client: httpx.Client, settings: Settings, now: datetime, report: dict) -> None:
    labels = user_labels(session, client, settings)
    stamp = now.replace(tzinfo=None)
    for message_id in new_message_ids(session, client, settings, now, settings.gmail_max_per_run):
        try:
            mail = parse_message(_api(session, client, settings, "GET", f"/messages/{message_id}"), settings)
        except httpx.HTTPStatusError as e:
            LOG.warning("Mail illisible (%s), repris au prochain tri", e.response.status_code)
            continue
        report["seen"] += 1
        history, manual = sender_history(session, mail.sender_email)
        try:
            proposal = classify(client, settings, mail, labels, history)
        except llm.LlmUnavailableError as e:
            LOG.warning("Modele local indisponible, tri interrompu : %s", e)
            report["error"] = "Le modele local ne repond pas : les mails restants seront tries plus tard."
            return
        decision = decide(proposal, labels, manual, settings)
        row = GmailMail(
            message_id=mail.id,
            thread_id=mail.thread_id,
            sender=mail.sender[:300],
            sender_email=mail.sender_email,
            subject=mail.subject[:500],
            snippet=mail.snippet,
            received_at=mail.received_at,
            confidence=decision.confidence,
            suggestions=json.dumps(decision.suggestions, ensure_ascii=False),
            processed_at=stamp,
        )
        if decision.auto:
            try:
                label, created = ensure_label(session, client, settings, labels, decision.label)
                file_message(session, client, settings, mail.id, label["id"])
            except httpx.HTTPStatusError as e:
                LOG.warning("Classement refuse par Gmail (%s), repris au prochain tri", e.response.status_code)
                continue
            row.status, row.label, row.label_created, row.classified_at = AUTO, label["name"], created, stamp
            report["classified"] += 1
            if created:
                report["createdLabels"].append(label["name"])
        else:
            row.status, row.label, row.reason = PENDING, None, decision.reason
            report["pending"] += 1
        session.add(row)
        session.commit()
        report["mails"].append(mail_to_dict(row))
    LOG.info("Tri Gmail : %s classes, %s a valider", report["classified"], report["pending"])


# --- Validation manuelle ---------------------------------------------------------------------------------------


def mail_to_dict(mail: GmailMail) -> dict:
    return {
        "id": mail.id,
        "sender": mail.sender,
        "senderName": sender_name(mail.sender),
        "subject": mail.subject,
        "snippet": mail.snippet,
        "receivedAt": mail.received_at.isoformat(timespec="minutes") if mail.received_at else None,
        "status": mail.status,
        "label": mail.label,
        "confidence": mail.confidence,
        "suggestions": json.loads(mail.suggestions or "[]"),
        "reason": mail.reason,
        "labelCreated": bool(mail.label_created),
        "processedAt": mail.processed_at.isoformat(timespec="minutes") if mail.processed_at else None,
        "classifiedAt": mail.classified_at.isoformat(timespec="minutes") if mail.classified_at else None,
    }


def pending_mails(session: Session) -> list[GmailMail]:
    query = select(GmailMail).where(GmailMail.status == PENDING)
    return list(session.scalars(query.order_by(GmailMail.received_at.desc(), GmailMail.id.desc())))


def history(session: Session, query: str | None, limit: int, offset: int) -> dict:
    """
    Mails deja traites (ranges par l'IA, ranges a la main, laisses tels quels), les plus recents d'abord ;
    query cherche dans l'expediteur, l'objet et l'etiquette. {"total": n, "items": [...]}.
    """
    done = select(GmailMail).where(GmailMail.status.in_((AUTO, VALIDATED, LEFT)))
    text = (query or "").strip()
    if text:
        pattern = f"%{text}%"
        done = done.where(
            or_(GmailMail.sender.ilike(pattern), GmailMail.subject.ilike(pattern), GmailMail.label.ilike(pattern))
        )
    total = session.scalar(select(func.count()).select_from(done.subquery())) or 0
    when = func.coalesce(GmailMail.classified_at, GmailMail.processed_at)
    page = session.scalars(done.order_by(when.desc(), GmailMail.id.desc()).limit(limit).offset(offset))
    return {"total": total, "items": [mail_to_dict(m) for m in page]}


def validate(
    session: Session, client: httpx.Client, settings: Settings, mail: GmailMail, label_name: str, now: datetime
) -> GmailMail:
    """Range un mail en attente dans l'etiquette choisie (creee si besoin) : etiquette, archive, lu."""
    if mail.status != PENDING:
        raise ValueError("Ce mail n'est plus en attente.")
    name = clean_label_name(label_name)
    if name is None:
        raise ValueError(f"Nom d'etiquette invalide (1 a {LABEL_MAX_LENGTH} caracteres, pas un nom systeme).")
    labels = user_labels(session, client, settings)
    label, created = ensure_label(session, client, settings, labels, name)
    file_message(session, client, settings, mail.message_id, label["id"])
    mail.status, mail.label, mail.label_created = VALIDATED, label["name"], created
    mail.classified_at = now.replace(tzinfo=None)
    session.commit()
    return mail


def leave(session: Session, mail: GmailMail) -> GmailMail:
    """Laisse le mail tel quel dans Gmail (non lu, boite de reception) ; il n'est plus propose ni retraite."""
    if mail.status != PENDING:
        raise ValueError("Ce mail n'est plus en attente.")
    mail.status = LEFT
    session.commit()
    return mail


# --- Journaux -------------------------------------------------------------------------------------------------


class RedactOAuthQuery(logging.Filter):
    """Masque code et state du retour OAuth dans les journaux d'acces d'uvicorn (le code vaut un jeton)."""

    PATTERN = re.compile(r"([?&](?:code|state)=)[^&\s]+")

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.args, tuple):
            record.args = tuple(self.PATTERN.sub(r"\1***", a) if isinstance(a, str) else a for a in record.args)
        elif isinstance(record.msg, str):
            record.msg = self.PATTERN.sub(r"\1***", record.msg)
        return True


# --- Brief -----------------------------------------------------------------------------------------------------


def mail_section(session: Session, settings: Settings, now: datetime) -> Section | None:
    """Section "Mails" du brief (base locale seulement) ; absente si Gmail n'est pas configure et connecte."""
    acc = account(session)
    if not configured(settings) or acc is None:
        return None
    start = brief_window_start(session, now)
    classified = list(
        session.scalars(
            select(GmailMail)
            .where(GmailMail.status.in_((AUTO, VALIDATED)), GmailMail.classified_at >= start)
            .order_by(GmailMail.classified_at, GmailMail.id)
        )
    )
    pending = session.scalar(select(func.count()).select_from(GmailMail).where(GmailMail.status == PENDING)) or 0
    lines: list[str] = []
    if acc.last_error:
        lines.append(acc.last_error)
    if classified:
        lines.append(
            f"{len(classified)} mail{'s' if len(classified) > 1 else ''} rangé{'s' if len(classified) > 1 else ''} :"
        )
        for m in classified[:BRIEF_MAX_LINES]:
            lines.append(f"- {sender_name(m.sender)} : {m.subject} → {m.label}")
        if len(classified) > BRIEF_MAX_LINES:
            lines.append(f"- … et {len(classified) - BRIEF_MAX_LINES} autres (historique complet : page Mails)")
    created = list(dict.fromkeys(m.label for m in classified if m.label_created))
    if created:
        lines.append("Nouvelles étiquettes : " + ", ".join(created))
    if pending:
        lines.append(f"{pending} mail{'s' if pending > 1 else ''} à valider (page Mails)")
    return Section(
        "mails", "Mails", "📧", lines=lines, empty="Aucun mail rangé depuis le dernier brief, rien à valider."
    )


def brief_window_start(session: Session, now: datetime) -> datetime:
    """
    Debut de la periode resumee par le brief : la preparation du brief precedent (un mail range hier soir apres
    le brief y figure), au plus tot BRIEF_MAX_DAYS jours avant ; sans brief precedent, minuit.
    """
    midnight = now.replace(tzinfo=None, hour=0, minute=0, second=0, microsecond=0)
    previous = session.scalar(
        select(Brief.generated_at).where(Brief.day < now.date()).order_by(Brief.day.desc()).limit(1)
    )
    if previous is None:
        return midnight
    return max(min(previous, midnight), midnight - timedelta(days=BRIEF_MAX_DAYS))
