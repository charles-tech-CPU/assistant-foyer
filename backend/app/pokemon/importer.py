"""
Import ponctuel du Pokedex depuis PokeAPI (gratuite, sans cle) dans la table pokemon : les quiz lisent ensuite la
base locale, jamais PokeAPI. Deux appels par Pokemon (pokemon-species : nom francais, generation, evolution ;
pokemon : types, stats, taille, poids, image), puis un par famille d'evolution (pierre, niveau, echange...), 4 en
parallele pour menager l'API. Relancer l'import met a jour.

    python -m app.pokemon.importer            # tout le Pokedex (quelques minutes)
    python -m app.pokemon.importer --max 151  # les 151 premiers
    python -m app.pokemon.importer --evolutions  # seulement les methodes d'evolution d'un Pokedex deja importe
"""

import argparse
import logging
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import init_engine, new_session
from app.models import Pokemon

LOG = logging.getLogger(__name__)

API = "https://pokeapi.co/api/v2"
WORKERS = 4
ROMAN = {"i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5, "vi": 6, "vii": 7, "viii": 8, "ix": 9, "x": 10}
STATS = {
    "hp": "hp",
    "attack": "attack",
    "defense": "defense",
    "special-attack": "sp_attack",
    "special-defense": "sp_defense",
    "speed": "speed",
}
# Formes regionales : le Pokedex local ne garde que la forme par defaut.
REGIONAL_FORMS = ("-alola", "-galar", "-hisui", "-paldea")


def _id_of(url: str | None) -> int | None:
    """'https://pokeapi.co/api/v2/pokemon-species/25/' -> 25."""
    return int(url.rstrip("/").rsplit("/", 1)[1]) if url else None


def _get(client: httpx.Client, path: str) -> dict:
    for attempt in range(3):
        try:
            response = client.get(f"{API}{path}")
            response.raise_for_status()
            return response.json()
        except httpx.HTTPError:
            if attempt == 2:
                raise
    raise AssertionError("inatteignable")  # pragma: no cover


def species_ids(client: httpx.Client, limit: int | None = None) -> list[int]:
    results = _get(client, "/pokemon-species?limit=100000")["results"]
    ids = sorted(i for r in results if (i := _id_of(r["url"])))
    return ids[:limit] if limit else ids


def _name(species: dict, language: str) -> str | None:
    return next((n["name"] for n in species.get("names") or [] if n["language"]["name"] == language), None)


def fetch(client: httpx.Client, dex: int) -> dict:
    """Les champs de la table pokemon pour un numero du Pokedex."""
    species = _get(client, f"/pokemon-species/{dex}")
    default = next((v["pokemon"]["url"] for v in species.get("varieties") or [] if v.get("is_default")), None)
    pokemon = _get(client, f"/pokemon/{_id_of(default) or dex}")
    types = [t["type"]["name"] for t in sorted(pokemon["types"], key=lambda t: t["slot"])]
    stats = {STATS[s["stat"]["name"]]: s["base_stat"] for s in pokemon["stats"] if s["stat"]["name"] in STATS}
    sprites = pokemon.get("sprites") or {}
    artwork = ((sprites.get("other") or {}).get("official-artwork") or {}).get("front_default")
    english = _name(species, "en") or species["name"].capitalize()
    return {
        "id": dex,
        "name_fr": _name(species, "fr") or english,
        "name_en": english,
        "generation": ROMAN[species["generation"]["name"].rsplit("-", 1)[1]],
        "type1": types[0],
        "type2": types[1] if len(types) > 1 else None,
        **{column: stats.get(column, 0) for column in STATS.values()},
        "height": pokemon["height"],
        "weight": pokemon["weight"],
        "image_url": artwork or sprites.get("front_default"),
        "evolves_from": _id_of((species.get("evolves_from_species") or {}).get("url")),
        "chain_id": _id_of((species.get("evolution_chain") or {}).get("url")),
    }


def _is_regional(detail: dict) -> bool:
    forms = (detail.get("required_pokemon_form"), detail.get("evolved_pokemon_form"))
    return any(region in (form or {}).get("name", "") for form in forms for region in REGIONAL_FORMS)


def evolution_methods(details: list[dict]) -> str:
    """
    Methodes d'une evolution, separees par des virgules ('' si aucune n'est reconnue). Celles d'une forme regionale
    ne comptent que s'il n'y en a pas d'autre (Berserkatt ne vient que du Miaouss de Galar).
    """
    methods = set()
    for d in [d for d in details if not _is_regional(d)] or details:
        trigger = (d.get("trigger") or {}).get("name")
        if trigger == "use-item" and (d.get("item") or {}).get("name", "").endswith("-stone"):
            methods.add("stone")
        if trigger == "trade":
            methods.add("trade")
        if d.get("min_level"):
            methods.add("level")
        if d.get("min_happiness") or d.get("min_affection"):
            methods.add("happiness")
    return ",".join(sorted(methods))


def chain_methods(client: httpx.Client, chain_id: int) -> dict[int, str]:
    """Numero du Pokemon -> methodes, pour toute une famille (le premier stade n'en a pas)."""
    found: dict[int, str] = {}
    nodes = [_get(client, f"/evolution-chain/{chain_id}")["chain"]]
    while nodes:
        node = nodes.pop()
        found[_id_of(node["species"]["url"])] = evolution_methods(node.get("evolution_details") or [])
        nodes.extend(node.get("evolves_to") or [])
    return found


def import_evolutions(session: Session, client: httpx.Client) -> int:
    """Complete les methodes d'evolution des Pokemon deja en base ; renvoie le nombre de familles lues."""
    pokemons = {p.id: p for p in session.scalars(select(Pokemon)).all()}
    chains = sorted({p.chain_id for p in pokemons.values() if p.chain_id})
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        for methods in pool.map(lambda chain: chain_methods(client, chain), chains):
            for dex, value in methods.items():
                if dex in pokemons:
                    pokemons[dex].evolution_methods = value
    session.commit()
    return len(chains)


def import_all(
    session: Session,
    client: httpx.Client,
    now: datetime,
    limit: int | None = None,
    progress: Callable[[int, int], None] | None = None,
) -> int:
    """Importe (ou met a jour) le Pokedex ; renvoie le nombre de Pokemon enregistres."""
    ids = species_ids(client, limit)
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        for done, row in enumerate(pool.map(lambda dex: fetch(client, dex), ids), start=1):
            session.merge(Pokemon(**row, imported_at=now.replace(tzinfo=None)))
            if done % 100 == 0:
                session.commit()
                if progress:
                    progress(done, len(ids))
    session.commit()
    import_evolutions(session, client)
    return len(ids)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Import du Pokedex depuis PokeAPI (une fois, puis base locale).")
    parser.add_argument("--max", type=int, help="seulement les N premiers numeros du Pokedex")
    parser.add_argument("--evolutions", action="store_true", help="seulement les methodes d'evolution (rapide)")
    args = parser.parse_args(argv)
    settings = get_settings()
    init_engine(settings.database_url)
    with new_session() as session, httpx.Client(timeout=30) as client:
        if args.evolutions:
            print(f"{import_evolutions(session, client)} familles d'evolution lues.")
            return
        count = import_all(
            session,
            client,
            datetime.now(settings.zone),
            args.max,
            lambda done, total: print(f"{done} / {total}", flush=True),
        )
    print(f"{count} Pokemon importes.")


if __name__ == "__main__":  # pragma: no cover
    main()
