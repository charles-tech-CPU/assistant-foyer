"""
Skill Alexa "assistant maison" : evenements, depenses, films et series, resultats sportifs a la voix.
Le SDK officiel d'Amazon verifie la requete (signature, certificat, horodatage, identifiant du skill) puis l'aiguille
vers les reponses ci-dessous.
"""

import logging
import re
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import date, datetime, time
from decimal import Decimal
from pathlib import Path
from xml.sax.saxutils import escape

import certifi
import httpx
from ask_sdk_core.dispatch_components import AbstractExceptionHandler, AbstractRequestHandler
from ask_sdk_core.handler_input import HandlerInput
from ask_sdk_core.skill_builder import SkillBuilder
from ask_sdk_core.utils import is_intent_name, is_request_type
from ask_sdk_model import Response, Slot
from cryptography import x509
from cryptography.x509.verification import PolicyBuilder, Store

from app.budget import NotConfirmed, UnknownCategory
from app.dictation import plain
from app.media.library import SOURCE_ERRORS
from app.media.tmdb import NotConfiguredError
from app.sources import day_label, day_month

log = logging.getLogger(__name__)

_OSCRYPTO_VERSION = r"\b(\d\.\d\.\d[a-z]*)\b"


@contextmanager
def openssl_version_fix() -> Iterator[None]:
    """
    oscrypto 1.3.0 (utilise par le SDK, derniere version publiee) refuse de se charger si un numero de version
    d'OpenSSL a deux chiffres (3.0.13, 3.5.10...). On elargit son expression, le temps de l'import seulement.
    """
    search = re.search

    def patched(pattern, string, flags=0):
        return search(r"\b(\d+\.\d+\.\d+[a-z]*)\b" if pattern == _OSCRYPTO_VERSION else pattern, string, flags)

    re.search = patched
    try:
        yield
    finally:
        re.search = search


with openssl_version_fix():
    from ask_sdk_webservice_support.verifier import AbstractVerifier, RequestVerifier
    from ask_sdk_webservice_support.webservice_handler import WebserviceSkillHandler


class SignatureVerifier(RequestVerifier):
    """
    Verificateur du SDK (adresse et validite du certificat, signature du corps), sauf la chaine de certificats :
    le SDK la confie a oscrypto, dont le code natif fait planter Python avec OpenSSL 3. cryptography s'en charge.
    """

    def __init__(self, roots: list[x509.Certificate]):
        super().__init__()
        self._store = Store(roots)

    def _validate_cert_chain(self, cert_chain: bytes) -> None:
        leaf, *intermediates = x509.load_pem_x509_certificates(cert_chain)
        verifier = PolicyBuilder().store(self._store).build_server_verifier(x509.DNSName("echo-api.amazon.com"))
        verifier.verify(leaf, intermediates)  # leve VerificationError si la chaine n'est pas sure


# Moments vagues d'AMAZON.TIME (matin, apres-midi, soir, nuit) : une heure par defaut, annoncee dans la reponse.
VAGUE_TIMES = {"MO": time(9), "AF": time(14), "EV": time(19), "NI": time(21)}

EXAMPLE = "ajoute dentiste vendredi à 14 heures"
TENNIS_EXAMPLE = "quel est le prochain match de Sinner"
FOOT_EXAMPLE = "quel a été le dernier match de Lyon"
FILM_EXAMPLE = "ajoute le film Dune à voir"
EXPENSE_EXAMPLE = "enregistre une dépense de 20 euros pour loisirs sur Amazon"
HELP = (
    "Je peux ajouter un évènement au calendrier, enregistrer une dépense, noter un film ou une série, "
    "ou donner le dernier ou le prochain "
    f"match d'un joueur de tennis ou d'une équipe de foot. Dites par exemple : {EXAMPLE}, "
    f"ou : {EXPENSE_EXAMPLE}, ou : {FILM_EXAMPLE}, ou : {TENNIS_EXAMPLE}."
)

# Ajoute (titre, jour, heure ou None = journee entiere, tous les ans) ; False si le calendrier ne repond pas.
AddEvent = Callable[[str, date, time | None, bool], bool]
# Enregistre (montant, formes entendues de la categorie, lieu) et renvoie la categorie retenue (app/budget.py).
AddExpense = Callable[[Decimal, list[str], str], str]
# Phrase a dire pour le nom entendu, None s'il est inconnu ; httpx.HTTPError si l'appli de resultats est en panne.
Answer = Callable[[str], str | None]


def parse_date(value: str | None) -> date | None:
    """Un jour precis seulement : AMAZON.DATE peut aussi donner une semaine (2026-W52), un mois ou une annee."""
    if not value or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def parse_time(value: str | None) -> time | None:
    if not value:
        return None
    if value in VAGUE_TIMES:
        return VAGUE_TIMES[value]
    match = re.fullmatch(r"(\d{2})(?::(\d{2}))?(?::\d{2})?", value)
    try:
        return time(int(match[1]), int(match[2] or 0)) if match else None
    except ValueError:
        return None


def spoken_day(day: date, today: date) -> str:
    """'demain', 'le vendredi 25 decembre', 'le vendredi premier janvier 2027' (annee si ce n'est pas celle-ci)."""
    label = day_label(day, today)
    if " " not in label:
        return label
    year = f" {day.year}" if day.year != today.year else ""
    return f"le {label.replace(' 1 ', ' premier ')}{year}"


def spoken_yearly_day(day: date) -> str:
    """'le 25 decembre' : ni jour de la semaine ni annee, qui changent d'une fois a l'autre."""
    return f"le {'premier' if day.day == 1 else day.day} {day_month(day).split()[1]}"


def spoken_time(t: time) -> str:
    if t.minute == 0 and t.hour in (0, 12):
        return "midi" if t.hour else "minuit"
    return f"{t.hour} heure{'s' if t.hour > 1 else ''}{f' {t.minute}' if t.minute else ''}"


def _say(handler_input: HandlerInput, text: str) -> Response:
    """Repond et termine la session."""
    return handler_input.response_builder.speak(escape(text)).set_should_end_session(True).response


def _ask(handler_input: HandlerInput, text: str, example: str = EXAMPLE) -> Response:
    """Repond et laisse le micro ouvert pour que la personne reformule."""
    return handler_input.response_builder.speak(escape(text)).ask(escape(f"Dites par exemple : {example}.")).response


def _slots(handler_input: HandlerInput) -> dict[str, str]:
    """Valeur de chaque slot ; "?" (envoye par Alexa quand elle n'a pas compris) devient vide."""
    slots = handler_input.request_envelope.request.intent.slots or {}
    return {name: (slot.value or "").strip(" ?") for name, slot in slots.items()}


class AddEventHandler(AbstractRequestHandler):
    def __init__(self, add_event: AddEvent, today: date):
        self._add_event = add_event
        self._today = today

    def can_handle(self, handler_input: HandlerInput) -> bool:
        return is_intent_name("AjouterEvenementIntent")(handler_input)

    def handle(self, handler_input: HandlerInput) -> Response:
        slots = handler_input.request_envelope.request.intent.slots or {}
        values = _slots(handler_input)
        title = values.get("titre", "")
        day = parse_date(values.get("date"))
        spoken_hour = slots["heure"].value if "heure" in slots else None
        start = parse_time(values.get("heure"))
        if not title:
            return _ask(handler_input, f"Je n'ai pas compris le titre. Redites tout, par exemple : {EXAMPLE}.")
        if day is None:
            return _ask(handler_input, f"Je n'ai pas compris le jour. Redites tout, par exemple : {EXAMPLE}.")
        yearly = "anniversaire" in plain(title)
        if yearly:
            start = None  # un anniversaire dure toujours la journee entiere, meme si une heure est dite
        elif start is None and spoken_hour:  # une heure a ete dite, mais pas comprise
            return _ask(handler_input, f"Je n'ai pas compris l'heure. Redites tout, par exemple : {EXAMPLE}.")
        title = title[:1].upper() + title[1:200]
        if not self._add_event(title, day, start, yearly):
            return _say(handler_input, f"Le calendrier ne répond pas, je n'ai pas pu ajouter {title}.")
        if yearly:
            when = f"{spoken_yearly_day(day)}, tous les ans"
        elif start is None:
            when = f"{spoken_day(day, self._today)}, toute la journée"
        else:
            when = f"{spoken_day(day, self._today)} à {spoken_time(start)}"
        return _say(handler_input, f"J'ai ajouté {title} {when}.")


def parse_amount(value: str | None) -> Decimal | None:
    """Montant strictement positif ; AMAZON.NUMBER ne donne que des chiffres."""
    amount = Decimal(value) if re.fullmatch(r"\d{1,8}(\.\d{1,2})?", value or "") else Decimal(0)
    return amount or None


def _resolved(slot: Slot) -> list[str]:
    """Valeur du type personnalise a laquelle Alexa rattache le mot dit (synonymes saisis dans la console)."""
    authorities = (slot.resolutions.resolutions_per_authority if slot.resolutions else None) or []
    return [match.value.name for authority in authorities for match in (authority.values or [])[:1]]


class AddExpenseHandler(AbstractRequestHandler):
    def __init__(self, add_expense: AddExpense):
        self._add_expense = add_expense

    def can_handle(self, handler_input: HandlerInput) -> bool:
        return is_intent_name("AjouterDepenseIntent")(handler_input)

    def handle(self, handler_input: HandlerInput) -> Response:
        values = _slots(handler_input)
        amount = parse_amount(values.get("montant"))
        category = values.get("categorie", "")
        source = values.get("source", "")
        checks = ((amount, "le montant"), (category, "la catégorie"), (source, "où la dépense a été faite"))
        for value, what in checks:
            if not value:
                text = f"Je n'ai pas compris {what}. Redites tout, par exemple : {EXPENSE_EXAMPLE}."
                return _ask(handler_input, text, EXPENSE_EXAMPLE)
        source = source[:1].upper() + source[1:]
        said = [*_resolved(handler_input.request_envelope.request.intent.slots["categorie"]), category]
        try:
            name = self._add_expense(amount, said, source)
        except UnknownCategory as e:
            text = (
                f"Je ne connais pas la catégorie {category}. Il y a : {', '.join(e.names)}. Redites toute la dépense."
            )
            return _ask(handler_input, text, EXPENSE_EXAMPLE)
        except NotConfirmed as e:
            log.warning("Alexa : depense non confirmee (%s)", e)
            text = "Le budget n'a pas confirmé la dépense. Vérifiez si elle y est avant de recommencer."
            return _say(handler_input, text)
        except httpx.HTTPError as e:
            log.warning("Alexa : budget-foyer indisponible (%s : %s)", type(e).__name__, e)
            return _say(handler_input, "Le budget ne répond pas, je n'ai pas enregistré la dépense.")
        euros = f"{amount} euro{'s' if amount >= 2 else ''}".replace(".", ",")
        return _say(handler_input, f"J'ai ajouté une dépense de {euros} pour {name}, sur {source}.")


class TitleHandler(AbstractRequestHandler):
    """Liste films et series (slot "titreMedia") : chaque intent a son action, qui renvoie la phrase a dire."""

    def __init__(self, actions: dict[str, Callable[[str], str]]):
        self._actions = actions

    def can_handle(self, handler_input: HandlerInput) -> bool:
        return any(is_intent_name(name)(handler_input) for name in self._actions)

    def handle(self, handler_input: HandlerInput) -> Response:
        said = _slots(handler_input).get("titreMedia", "")
        if not said:
            text = f"Je n'ai pas compris le titre. Redites tout, par exemple : {FILM_EXAMPLE}."
            return _ask(handler_input, text, FILM_EXAMPLE)
        try:
            return _say(handler_input, self._actions[handler_input.request_envelope.request.intent.name](said))
        except (*SOURCE_ERRORS, NotConfiguredError) as e:
            log.warning("Alexa : fiches TMDB indisponibles (%s : %s)", type(e).__name__, e)
            return _say(handler_input, "La recherche de films et de séries ne répond pas. Réessayez plus tard.")


class ChildTodayHandler(AbstractRequestHandler):
    """ "Qu'est-ce que je peux faire ?" : le programme de l'enfant (app/child_today.py)."""

    def __init__(self, summary: Callable[[], str]):
        self._summary = summary

    def can_handle(self, handler_input: HandlerInput) -> bool:
        return is_intent_name("QueFaireIntent")(handler_input)

    def handle(self, handler_input: HandlerInput) -> Response:
        return _say(handler_input, self._summary())


class QuestionHandler(AbstractRequestHandler):
    """
    Questions sur un nom (slot "joueur" ou "equipe"). Les phrases etant les memes pour le tennis et le foot, Alexa
    peut se tromper d'intent : chaque intent a la reponse du sport attendu, puis celle de l'autre sport, demandee
    seulement si le premier ne connait pas le nom.
    """

    def __init__(self, slot: str, example: str, answers: dict[str, list[tuple[str, Answer]]]):
        self._slot = slot
        self._example = example
        self._answers = answers

    def can_handle(self, handler_input: HandlerInput) -> bool:
        return any(is_intent_name(name)(handler_input) for name in self._answers)

    def handle(self, handler_input: HandlerInput) -> Response:
        said = _slots(handler_input).get(self._slot, "")
        if not said:
            return _ask(handler_input, "Je n'ai pas compris le nom.", self._example)
        down = []
        for sport, answer in self._answers[handler_input.request_envelope.request.intent.name]:
            try:
                text = answer(said)
            except httpx.HTTPError as e:
                log.warning("Alexa : resultats de %s indisponibles (%s : %s)", sport, type(e).__name__, e)
                down.append(sport)
                continue
            if text:
                return _say(handler_input, text)
        if down:  # le nom est peut-etre connu du sport qui n'a pas repondu
            sports = " et de ".join(down)
            return _say(
                handler_input, f"Les résultats de {sports} ne répondent pas pour le moment. Réessayez plus tard."
            )
        return _say(handler_input, f"{said} ne fait pas partie des joueurs ni des équipes que je suis.")


class HelpHandler(AbstractRequestHandler):
    """Aide, ouverture du skill sans demande, ou phrase non reconnue."""

    def can_handle(self, handler_input: HandlerInput) -> bool:
        return is_request_type("LaunchRequest")(handler_input) or any(
            is_intent_name(name)(handler_input) for name in ("AMAZON.HelpIntent", "AMAZON.FallbackIntent")
        )

    def handle(self, handler_input: HandlerInput) -> Response:
        return _ask(handler_input, HELP)


class StopHandler(AbstractRequestHandler):
    def can_handle(self, handler_input: HandlerInput) -> bool:
        return any(is_intent_name(name)(handler_input) for name in ("AMAZON.CancelIntent", "AMAZON.StopIntent"))

    def handle(self, handler_input: HandlerInput) -> Response:
        return _say(handler_input, "D'accord, à bientôt.")


class SessionEndedHandler(AbstractRequestHandler):
    """Fin de session signalee par Alexa : aucune parole n'est permise dans la reponse."""

    def can_handle(self, handler_input: HandlerInput) -> bool:
        return is_request_type("SessionEndedRequest")(handler_input)

    def handle(self, handler_input: HandlerInput) -> Response:
        return handler_input.response_builder.response


class ErrorHandler(AbstractExceptionHandler):
    """Dernier recours : toujours une reponse vocale, jamais une requete qui plante."""

    def can_handle(self, handler_input: HandlerInput, exception: Exception) -> bool:
        return True

    def handle(self, handler_input: HandlerInput, exception: Exception) -> Response:
        log.error("Alexa : erreur pendant la reponse", exc_info=exception)
        return _say(
            handler_input, "Désolé, il y a eu un problème. Vérifiez ce qui a été enregistré avant de recommencer."
        )


def build_handler(
    skill_id: str,
    signature: AbstractVerifier,
    add_event: AddEvent,
    add_expense: AddExpense,
    others: list[AbstractRequestHandler],
    now: datetime,
) -> WebserviceSkillHandler:
    builder = SkillBuilder()
    builder.skill_id = skill_id
    handlers = (
        AddEventHandler(add_event, now.date()),
        AddExpenseHandler(add_expense),
        *others,
        HelpHandler(),
        StopHandler(),
        SessionEndedHandler(),
    )
    for handler in handlers:
        builder.add_request_handler(handler)
    builder.add_exception_handler(ErrorHandler())
    # La signature EST verifiee, par le verificateur du SDK recu en parametre : il est partage entre les requetes
    # pour garder le certificat d'Amazon en memoire. verify_signature=True en recreerait un, vide, a chaque fois.
    return WebserviceSkillHandler(
        builder.create(), verify_signature=False, verify_timestamp=True, verifiers=[signature]
    )


# Verificateur de signature partage (cache du certificat).
signature_verifier = SignatureVerifier(x509.load_pem_x509_certificates(Path(certifi.where()).read_bytes()))
