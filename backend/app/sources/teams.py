"""
Retrouver une equipe suivie dans la liste d'une appli de resultats, meme ecrite autrement :
"Paris Saint Germain", "Paris Saint-Germain", "Paris SG", "PSG", "Paris Saint-Germain FC" designent la meme.

Ordre des essais : nom exact (sans accents, tirets ni majuscules), alias connus, sigle (initiales), mots
significatifs (sans "FC", "Club", "de"...), puis une petite faute de frappe.
"""

from app.textmatch import distance, normalize

# Mots qui ne distinguent pas une equipe d'une autre.
FILLER = {"fc", "cf", "sc", "ac", "as", "afc", "club", "football", "de", "du", "la", "le", "the", "esports", "gaming"}

# Groupes de noms d'une meme equipe (normalises). Le premier sert d'exemple dans les messages.
ALIASES = [
    {"paris saint germain", "psg", "paris sg", "paris saint germain fc", "paris st germain", "paris"},
    {"olympique lyonnais", "lyon", "ol"},
    {"olympique de marseille", "marseille", "om"},
    {"as monaco", "monaco", "asm"},
    {"losc", "lille", "losc lille", "lille osc"},
    {"ogc nice", "nice"},
    {"rc lens", "lens"},
    {"stade rennais", "rennes", "stade rennais fc"},
    {"real madrid", "real", "real madrid cf", "rma"},
    {"fc barcelona", "barcelone", "barcelona", "barca", "fcb"},
    {"atletico madrid", "atletico de madrid", "atl madrid", "atm"},
    {"bayern munich", "bayern", "fc bayern munchen", "bayern munchen", "fcb munich"},
    {"borussia dortmund", "dortmund", "bvb"},
    {"manchester united", "man united", "man utd", "manu", "manchester utd"},
    {"manchester city", "man city", "city"},
    {"juventus", "juve", "juventus turin"},
    {"inter milan", "inter", "internazionale"},
    {"ac milan", "milan"},
    {"nottingham", "nottingham forest"},
    {"leeds", "leeds united"},
    {"newcastle", "newcastle united"},
    {"tottenham", "tottenham hotspur", "spurs"},
    {"brest", "stade brestois"},
    {"naples", "napoli", "ssc napoli"},
    {"as rome", "rome", "roma", "as roma"},
    {"club brugge", "bruges", "fc bruges", "club bruges"},
    {"ath bilbao", "athletic bilbao", "bilbao"},
    {"borussia monchengladbach", "b monchengladbach", "gladbach"},
    {"a corogne", "la corogne", "deportivo la corogne", "corogne"},
    {"karmine corp", "kc", "karmine", "kcorp"},
    {"fnatic", "fnc"},
    {"g2 esports", "g2"},
    {"team vitality", "vitality", "vit"},
    {"team bds", "bds"},
    {"mad lions koi", "mad lions", "koi", "mdk"},
]


def _words(name: str) -> list[str]:
    return [w for w in normalize(name).split() if w not in FILLER]


def _initials(name: str) -> str:
    """Sigle d'un nom : "Paris Saint Germain" -> "psg" (les mots de liaison comptent : "PSG", pas "PG")."""
    return "".join(w[0] for w in normalize(name).split() if w not in {"de", "du", "la", "le", "the"})


def _names(team: dict) -> set[str]:
    """Le nom de l'equipe et ses autres formes donnees par l'appli (nom court, code)."""
    fields = ("name", "shortName", "short_name", "code", "tla", "acronym", "abbreviation")
    names = {normalize(str(team[f])) for f in fields if team.get(f)} - {""}
    # "P.S.G." -> "p s g" -> "psg"
    return names | {n.replace(" ", "") for n in names if all(len(w) == 1 for w in n.split())}


def _alias_group(name: str) -> set[str]:
    key = normalize(name)
    for group in ALIASES:
        if key in group:
            return group
    return {key}


def find_team(name: str, teams: list[dict]) -> dict | None:
    """L'equipe de la liste qui correspond le mieux au nom suivi, ou None."""
    found = find_teams(name, teams)
    # Plusieurs candidats (ex. "Lyon" et "Lyon B") : le nom le plus court, le plus proche de l'equipe premiere.
    return min(found, key=lambda t: len(normalize(str(t.get("name") or "")))) if found else None


def find_teams(name: str, teams: list[dict]) -> list[dict]:
    """
    Toutes les fiches de l'appli qui designent l'equipe suivie. Une appli peut garder un club en double (ex.
    foot-results : "LYON" pour la Ligue 1 et "OLYMPIQUE LYONNAIS" pour la coupe d'Europe, chacune avec ses
    matchs) : les fiches du nom exact et de ses alias sont toutes renvoyees.
    """
    key = normalize(name)
    if not key:
        return []
    names = {id(t): _names(t) for t in teams}
    checks = [
        lambda t: bool(({key} | _alias_group(name)) & names[id(t)]),
        lambda t: any(len(n) >= 2 and " " not in n and n == _initials(name) for n in names[id(t)])
        or any(_initials(n) == key and len(key) >= 2 for n in names[id(t)]),
        lambda t: any(_same_words(name, n) for n in names[id(t)]),
        lambda t: len(key) >= 5
        and any(distance(key, a) <= 1 + len(key) // 10 for n in names[id(t)] for a in _alias_group(n)),
    ]
    for check in checks:
        found = [t for t in teams if check(t)]
        if found:
            return found
    return []


def _same_words(a: str, b: str) -> bool:
    """Memes mots significatifs, l'un contenant tous ceux de l'autre : "Real Madrid" ~ "Real Madrid CF"."""
    wa, wb = set(_words(a)), set(_words(b))
    return bool(wa and wb) and (wa <= wb or wb <= wa) and min(len(wa), len(wb)) >= min(2, max(len(wa), len(wb)))
