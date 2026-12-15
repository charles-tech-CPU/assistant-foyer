"""
Livres : recherche sur Open Library (gratuite, sans cle) pour retrouver titre, auteur et couverture.
User-Agent generique, sans information personnelle.
"""

from itertools import islice

import httpx

from app.textmatch import normalize

COVERS = "https://covers.openlibrary.org/b/id/{}-M.jpg"
FIELDS = "key,title,author_name,first_publish_year,cover_i"
HEADERS = {"User-Agent": "assistant-foyer/1.0"}
SEARCH_LIMIT = 8


def _result(doc: dict) -> dict:
    cover = doc.get("cover_i")
    authors = ", ".join(islice(doc.get("author_name") or (), 2))  # deux auteurs au plus
    return {
        "olKey": doc.get("key"),
        "title": doc.get("title") or "",
        "author": authors or None,
        "year": doc.get("first_publish_year"),
        "coverUrl": COVERS.format(cover) if cover else None,
    }


def search(
    client: httpx.Client, base_url: str, query: str, author: str | None = None, limit: int = SEARCH_LIMIT
) -> list[dict]:
    params = {"q": query, "fields": FIELDS, "limit": str(limit)}
    if author:
        params = {"title": query, "author": author, "fields": FIELDS, "limit": str(limit)}
    response = client.get(f"{base_url}/search.json", params=params, headers=HEADERS)
    response.raise_for_status()
    return [_result(d) for d in response.json().get("docs") or [] if d.get("title")]


def find_cover(client: httpx.Client, base_url: str, title: str, author: str | None) -> dict | None:
    """Premier resultat avec couverture pour ce titre (et cet auteur), ou None."""
    return next((r for r in search(client, base_url, title, author, limit=5) if r["coverUrl"]), None)


# ----- Recommandations par personne -----

# Sujets Open Library qui ne disent rien des gouts (format, bibliotheque, langue...).
NOISE_SUBJECTS = {
    "fiction", "accessible book", "protected daisy", "in library", "lending library", "large type books",
    "open library staff picks", "french language", "english language", "translations into french",
    "translations into english", "nonfiction", "juvenile literature", "readers", "general", "roman",
    "romans", "literature", "livres", "reading level", "fiction, general", "new york times bestseller",
    "long now manual for civilization", "overdrive", "textbooks", "comics & graphic novels, general",
}  # fmt: skip
LIKED_RATING = 7  # note a partir de laquelle un livre "plait"
DISLIKED_RATING = 4  # note jusqu'a laquelle il "ne plait pas"
MAX_SEEDS = 6  # livres de reference interroges au plus
MAX_SUBJECTS = 3  # sujets favoris cherches
MAX_AUTHORS = 2  # auteurs favoris cherches
RECO_COUNT = 8
DISLIKE_WEIGHT = 1.5  # un sujet d un livre pas aime pese plus lourd qu un sujet aime
RECO_FIELDS = f"{FIELDS},subject"

# Recommandations deja calculees : (personne, jour, livres de reference) -> resultat.
_cache: dict[tuple, dict] = {}


def _subjects(doc: dict) -> list[str]:
    found = []
    for raw in doc.get("subject") or []:
        subject = raw.strip().casefold()
        if subject and ":" not in subject and len(subject) <= 40 and subject not in NOISE_SUBJECTS:
            found.append(subject)
    return found[:25]


def _key(title: str, author: str | None) -> str:
    return normalize(f"{title} {author or ''}")


def _seed_doc(client: httpx.Client, base_url: str, seed: dict) -> dict | None:
    params = {"title": seed["title"], "fields": RECO_FIELDS, "limit": "1"}
    if seed.get("author"):
        params["author"] = seed["author"]
    response = client.get(f"{base_url}/search.json", params=params, headers=HEADERS)
    response.raise_for_status()
    docs = response.json().get("docs") or []
    return docs[0] if docs else None


def _candidates(client: httpx.Client, base_url: str, **params) -> list[dict]:
    response = client.get(
        f"{base_url}/search.json",
        params={**params, "fields": RECO_FIELDS, "limit": "25", "sort": "rating"},
        headers=HEADERS,
    )
    response.raise_for_status()
    return [d for d in response.json().get("docs") or [] if d.get("title")]


def recommend(client: httpx.Client, base_url: str, person: int, read: list[dict], today) -> dict:
    """
    Recommandations pour une personne d'apres ses propres livres (read : {title, author, rating, status,
    olKey}) : sujets et auteurs des livres qu'elle a aimes (note >= 7, ou en cours / lu sans note), moins ceux
    des livres qu'elle n'a pas aimes (note <= 4). Chacun a ses gouts : rien n'est melange entre personnes.
    """
    liked = sorted(
        (b for b in read if (b["rating"] or 0) >= LIKED_RATING or (b["rating"] is None and b["status"] != "A_LIRE")),
        key=lambda b: -(b["rating"] or 6),
    )[:MAX_SEEDS]
    disliked = [b for b in read if b["rating"] is not None and b["rating"] <= DISLIKED_RATING][:MAX_SEEDS]
    if not liked:
        return {"basedOn": [], "items": []}
    cache_key = (person, today, tuple(_key(b["title"], b["author"]) for b in liked + disliked))
    if cache_key in _cache:
        return _cache[cache_key]

    weights: dict[str, float] = {}
    origin: dict[str, str] = {}  # sujet -> livre aime qui l'a apporte
    for seed in liked:
        doc = _seed_doc(client, base_url, seed)
        for subject in _subjects(doc or {}):
            weights[subject] = weights.get(subject, 0) + (seed["rating"] or 6) / 10
            origin.setdefault(subject, seed["title"])
    for seed in disliked:
        for subject in _subjects(_seed_doc(client, base_url, seed) or {}):
            weights[subject] = weights.get(subject, 0) - DISLIKE_WEIGHT

    top_subjects = [s for s, w in sorted(weights.items(), key=lambda x: -x[1]) if w > 0][:MAX_SUBJECTS]
    authors: list[tuple[str, str]] = []
    for seed in liked:
        if seed["author"] and seed["author"] not in [a for a, _ in authors]:
            authors.append((seed["author"].split(",")[0].strip(), seed["title"]))
    authors = authors[:MAX_AUTHORS]

    known = {_key(b["title"], b["author"]) for b in read} | {b["olKey"] for b in read if b.get("olKey")}
    known_titles = {_key(b["title"], None) for b in read}
    scored: dict[str, tuple[float, dict, str]] = {}

    def consider(doc: dict, bonus: float, reason: str) -> None:
        result = _result(doc)
        if result["olKey"] in known or _key(result["title"], result["author"]) in known:
            return
        if _key(result["title"], None) in known_titles:
            return
        subjects = set(_subjects(doc))
        score = bonus + sum(weights.get(s, 0) for s in subjects)
        if score <= 0:
            return
        if result["olKey"] not in scored or scored[result["olKey"]][0] < score:
            scored[result["olKey"]] = (score, result, reason)

    for subject in top_subjects:
        for doc in _candidates(client, base_url, subject=subject):
            consider(doc, 0.5, f"Parce que tu as aimé « {origin[subject]} » ({subject})")
    for author, title in authors:
        for doc in _candidates(client, base_url, author=author):
            consider(doc, 1.5, f"Du même auteur que « {title} »")

    ranked = sorted(scored.values(), key=lambda x: (-x[0], x[1]["title"]))
    items, per_author = [], {}
    for _, result, reason in ranked:
        # Varier : deux livres d'un meme auteur au plus.
        author = result["author"] or ""
        if per_author.get(author, 0) >= 2:
            continue
        per_author[author] = per_author.get(author, 0) + 1
        items.append({**result, "reason": reason})
        if len(items) == RECO_COUNT:
            break
    found = {"basedOn": [b["title"] for b in liked], "items": items}
    if len(_cache) > 50:
        _cache.clear()
    _cache[cache_key] = found
    return found
