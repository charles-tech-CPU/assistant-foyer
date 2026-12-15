"""
Recherche musicale Spotify depuis le chat : "mets de la musique de Stromae", "trouve-moi l'album Racine carree"...
L'intention est reconnue par des regles (reponse immediate, sans le modele local), puis Spotify est interroge
(artiste, album ou titre) et la reponse donne un lien open.spotify.com : il ouvre l'appli Spotify si elle est
installee, sinon le lecteur web. Aucune lecture a distance : un compte gratuit et le flux "client credentials"
ne le permettent pas, la recherche suffit. Le jeton Spotify (1 h) est garde en memoire et redemande a expiration.
"""

import re
import threading
import time
import unicodedata
from dataclasses import dataclass

import httpx

from app.config import Settings

API = "https://api.spotify.com/v1"
TOKEN_URL = "https://accounts.spotify.com/api/token"
TOKEN_MARGIN_SECONDS = 60
SEARCH_LIMIT = 5
MAX_CHOICES = 3
TYPES = {"artist": "artists", "album": "albums", "track": "tracks"}
LABELS = {"artist": "l'artiste", "album": "l'album", "track": "le titre"}

_token: dict = {"value": None, "client_id": None, "expires": 0.0}
_lock = threading.Lock()


class NotConfiguredError(Exception):
    """SPOTIFY_CLIENT_ID / SPOTIFY_CLIENT_SECRET absents."""


@dataclass(frozen=True)
class MusicRequest:
    """Ce qui est demande : kind = artist, album, track, ou None (on ne sait pas : on cherche les trois)."""

    query: str
    kind: str | None = None
    artist: str | None = None  # "l'album X de Y" : Y


# ----- Reconnaissance de la demande -----

_ASK = (
    r"(?:(?:est-ce que\s+)?(?:tu peux|peux-tu|pourrais-tu|tu pourrais|tu veux bien|veux-tu)\s+"
    r"|(?:je veux|j'aimerais|je voudrais|on peut|on va)\s+)?"
)
_VERB = (
    r"(?P<verb>mets|met|mettre|joue|jouer|lance|lancer|passe|passer|[ée]coute|[ée]couter|[ée]coutons"
    r"|trouve|trouver|cherche|chercher|recherche|rechercher|ouvre|ouvrir)"
)
_REQUEST = re.compile(
    rf"^\W*{_ASK}(?:me\s+|nous\s+|m['’]\s*)?{_VERB}(?:[- ]moi|[- ]nous)?\s+(?P<rest>.+)$", re.IGNORECASE
)
# Verbes qui, seuls, parlent de musique ("joue Formidable") ; "trouve"/"cherche" ont besoin d'un mot de musique.
_PLAY_VERBS = {"mets", "met", "mettre", "joue", "jouer", "lance", "lancer", "passe", "passer"}
_PLAY_VERBS |= {"ecoute", "ecouter", "ecoutons", "écoute", "écouter", "écoutons"}
_TAIL = re.compile(r"(?:\s+(?:sur|dans|avec)\s+spotify|\s*(?:,\s*)?(?:s'il te pla[iî]t|stp|svp|merci))+\s*$", re.I)
_ARTIST = [
    re.compile(
        r"^(?:(?:de\s+)?(?:la|une)\s+)?(?:musique|chanson|chansons|sons?|titres?|morceaux?|playlist)\s+"
        r"(?:de\s+|d['’]\s*|du\s+)(?P<q>.+)$",
        re.I,
    ),
    re.compile(
        r"^(?:des|quelques)\s+(?:chansons|sons|titres|morceaux|tubes)\s+(?:de\s+|d['’]\s*|du\s+)(?P<q>.+)$", re.I
    ),
    re.compile(r"^(?:quelque chose|un peu)\s+(?:de\s+|d['’]\s*|du\s+)(?P<q>.+)$", re.I),
    re.compile(
        r"^(?:l['’]\s*artiste|le groupe|le chanteur|la chanteuse|le rappeur|la rappeuse|le dj)\s+(?P<q>.+)$", re.I
    ),
]
_PARTITIVE = re.compile(r"^(?:du|des)\s+(?P<q>.+)$", re.I)  # "mets du Stromae"
_ALBUM = re.compile(r"^(?:l['’]\s*|un\s+|cet\s+|le\s+|son\s+|leur\s+)?album\s+(?P<q>.+)$", re.I)
_TRACK = re.compile(r"^(?:la\s+|une\s+|cette\s+|le\s+|ce\s+)?(?:chanson|titre|morceau|single|tube)\s+(?P<q>.+)$", re.I)
# Coupe au dernier "de" : "Bal de Paris de X" -> ("Bal de Paris", "X").
_BY = re.compile(r"^(?P<q>.+)\s+(?:de\s+|d['’]\s*|du\s+|par\s+)(?P<artist>\S.{0,60})$", re.I)
# "mets un minuteur", "lance la machine", "joue avec moi" : un article ou une preposition en tete, sans mot de
# musique, ce n'est pas une demande de musique.
_NOT_MUSIC = re.compile(
    r"^(?:un|une|le|la|les|l['’]|mon|ma|mes|ton|ta|tes|son|sa|ses|ce|cette|ces"
    r"|avec|a|à|au|aux|pour|en|dans|sur|chez|contre|vers|y)\b",
    re.I,
)


def _plain(text: str) -> str:
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().casefold().strip()


def _clean(text: str) -> str:
    return _TAIL.sub("", text).strip(" \t\"'«»“”.!?,;:")


def _with_artist(kind: str, text: str) -> MusicRequest:
    """'Racine carree de Stromae' -> titre + artiste (le titre seul si la recherche avec l'artiste ne donne rien)."""
    by = _BY.match(text)
    if by and len(by["artist"].split()) <= 4:
        return MusicRequest(_clean(by["q"]), kind, _clean(by["artist"]))
    return MusicRequest(text, kind)


def parse(message: str) -> MusicRequest | None:
    """La demande de musique contenue dans le message, ou None si ce n'en est pas une (question pour l'IA)."""
    match = _REQUEST.match(message.strip())
    if not match:
        return None
    verb = _plain(match["verb"])
    spotify = "spotify" in message.casefold()
    rest = _clean(match["rest"])
    if not rest:
        return None
    for pattern in _ARTIST:
        found = pattern.match(rest)
        if found:
            return MusicRequest(_clean(found["q"]), "artist")
    for kind, pattern in (("album", _ALBUM), ("track", _TRACK)):
        found = pattern.match(rest)
        if found:
            return _with_artist(kind, _clean(found["q"]))
    if verb not in _PLAY_VERBS and not spotify:
        return None
    partitive = _PARTITIVE.match(rest)
    if partitive:
        return MusicRequest(_clean(partitive["q"]), "artist")
    if _NOT_MUSIC.match(rest) and not spotify:
        return None
    return MusicRequest(rest)


# ----- Spotify -----


def configured(settings: Settings) -> bool:
    return bool(settings.spotify_client_id.strip() and settings.spotify_client_secret.strip())


def forget_token() -> None:
    with _lock:
        _token.update(value=None, client_id=None, expires=0.0)


def _access_token(client: httpx.Client, settings: Settings, renew: bool) -> str:
    client_id = settings.spotify_client_id.strip()
    with _lock:
        fresh = _token["value"] and _token["client_id"] == client_id and time.monotonic() < _token["expires"]
        if renew or not fresh:
            response = client.post(
                TOKEN_URL,
                data={"grant_type": "client_credentials"},
                auth=(client_id, settings.spotify_client_secret.strip()),
            )
            response.raise_for_status()
            body = response.json()
            _token.update(
                value=body["access_token"],
                client_id=client_id,
                expires=time.monotonic() + int(body.get("expires_in", 0)) - TOKEN_MARGIN_SECONDS,
            )
        return _token["value"]


def _search(client: httpx.Client, settings: Settings, query: str, types: list[str]) -> dict:
    """Recherche Spotify ; un jeton refuse (expire, revoque) est redemande une fois."""
    if not configured(settings):
        raise NotConfiguredError("Spotify")
    params = {"q": query, "type": ",".join(types), "limit": SEARCH_LIMIT, "market": settings.spotify_market}
    for renew in (False, True):
        token = _access_token(client, settings, renew)
        response = client.get(f"{API}/search", params=params, headers={"Authorization": f"Bearer {token}"})
        if response.status_code != 401 or renew:
            response.raise_for_status()
            return response.json()
    raise AssertionError("inatteignable")  # pragma: no cover


def _image(images: list[dict] | None) -> str | None:
    """L'image la plus petite d'au moins 160 px (les vignettes du chat), sinon la plus grande."""
    usable = [i for i in images or [] if i.get("url")]
    if not usable:
        return None
    big_enough = [i for i in usable if (i.get("width") or 0) >= 160]
    if big_enough:
        return min(big_enough, key=lambda i: i.get("width") or 0)["url"]
    return usable[0]["url"]


def _artists(item: dict) -> str:
    return ", ".join(a["name"] for a in item.get("artists") or [] if a.get("name"))


def result(kind: str, item: dict) -> dict:
    """Un resultat tel que le chat l'affiche."""
    if kind == "artist":
        genres = item.get("genres") or []
        details = ["Artiste", *genres[:1]]
        image = _image(item.get("images"))
    elif kind == "album":
        year = (item.get("release_date") or "")[:4]
        details = ["Album", _artists(item), year]
        image = _image(item.get("images"))
    else:
        details = ["Titre", _artists(item), (item.get("album") or {}).get("name", "")]
        image = _image((item.get("album") or {}).get("images"))
    return {
        "kind": kind,
        "name": item["name"],
        "details": " · ".join(d for d in details if d),
        "imageUrl": image,
        "url": (item.get("external_urls") or {}).get("spotify") or f"https://open.spotify.com/{kind}/{item['id']}",
    }


def _items(body: dict, kind: str) -> list[dict]:
    return [i for i in (body.get(TYPES[kind]) or {}).get("items") or [] if i and i.get("name")]


def search(client: httpx.Client, settings: Settings, request: MusicRequest) -> list[dict]:
    """
    Les resultats a proposer : un seul s'il correspond exactement a la demande, sinon les 2-3 meilleurs pour
    laisser choisir (plusieurs artistes du meme nom, demande vague...).
    """
    kinds = [request.kind] if request.kind else ["artist", "track", "album"]
    body: dict = {}
    if request.artist:
        body = _search(client, settings, f"{request.query} artist:{request.artist}", kinds)
    if not any(_items(body, k) for k in kinds):
        text = f"{request.query} {request.artist}" if request.artist else request.query
        body = _search(client, settings, text, kinds)
    found = [(k, i) for k in kinds for i in _items(body, k)]
    if not request.kind:  # demande vague : le meilleur de chaque type, artiste d'abord
        found = [(k, items[0]) for k in kinds if (items := _items(body, k))]
    wanted = _plain(request.query)
    exact = [(k, i) for k, i in found if _plain(i["name"]) == wanted]
    if len(exact) == 1:
        chosen = exact
    elif exact:
        chosen = exact[:MAX_CHOICES]
    else:
        chosen = found[:MAX_CHOICES]
    return [result(k, i) for k, i in chosen]


def reply_text(request: MusicRequest, results: list[dict]) -> str:
    asked = f"{request.query} ({request.artist})" if request.artist else request.query
    if not results:
        return f"Je n'ai rien trouvé sur Spotify pour « {asked} »."
    if len(results) == 1:
        r = results[0]
        return f"Voici {LABELS[r['kind']]} « {r['name']} » sur Spotify."
    return f"J'ai trouvé plusieurs résultats pour « {asked} » sur Spotify : lequel veux-tu ?"
