"""
Livres : recherche sur Open Library (gratuite, sans cle) pour retrouver titre, auteur et couverture.
User-Agent generique, sans information personnelle.
"""

from itertools import islice

import httpx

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
