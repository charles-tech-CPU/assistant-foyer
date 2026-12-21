"""Questions vocales sur le tennis : joueur reconnu, dernier match, prochain match."""

import httpx
import pytest

from app import tennis
from tests.conftest import TENNIS


def player(pid: int, last: str, first: str | None = None, **extra) -> dict:
    return {"id": pid, "lastName": last, "firstName": first, "favorite": False, **extra}


PLAYERS = [
    player(1, "SINNER", "JANNICK"),
    player(2, "DJOKOVIC", "NOVAK"),
    player(3, "DE MINAUR", "ALEX"),
    player(4, "CERUNDOLO", "FRANCISCO"),
    player(5, "CERUNDOLO", "JUAN MANUEL"),
    player(6, "NAGAL", "SUMIT"),
    player(7, "TSITSIPAS", "STEFANOS", favorite=True),
    player(8, "TSITSIPAS", "PETROS"),
    player(9, "O'CONNELL"),
    player(10, "MONFILS", "GAËL"),
]


@pytest.mark.parametrize(
    ("said", "ids"),
    [
        ("Sinner", [1]),
        ("jannik sinner", [1]),
        ("Djokovitch", [2]),
        ("Djokovic Novak", [2]),
        ("Minaur", [3]),
        ("cérundolo", [4, 5]),
        ("Francisco Cerundolo", [4]),
        ("Gael Monfisse", [10]),
        ("Nadal", []),
        ("Zinedine Zidane", []),
        ("?", []),
    ],
)
def test_joueur_reconnu(said, ids):
    assert [p["id"] for p in tennis.find_players(said, PLAYERS)] == ids


def test_noms_et_scores_a_dire():
    assert tennis.player_name(PLAYERS[8]) == "O'Connell"
    names = ("QUEEN'S", "ACAPULCO", "US OPEN", "LYON CH", "ROLAND GARROS")
    assert [tennis.tournament_name(n) for n in names] == [
        "tournoi de Queen's",
        "tournoi d'Acapulco",
        "tournoi de l'US Open",
        "tournoi de Lyon Challenger",
        "tournoi de Roland Garros",
    ]
    assert [tennis.round_name(*r) for r in (("R128", 1), ("R32", 3), ("Q2", 2), ("QF", 5))] == [
        "le 1er tour",
        "le 3e tour",
        "le 2e tour des qualifications",
        "le quart de finale",
    ]
    scores = ("6-4 7-6", "6-4 21ab", "abandon", None)
    assert [tennis.spoken_score(s) for s in scores] == ["6-4, 7-6", "6-4, 2-1, abandon", "abandon", "non renseigné"]


@pytest.fixture
def api(mock_http):
    """tennis-results avec un tournoi en cours (id 20, qualifs 21) ou figure le joueur 1."""
    mock_http.get(f"{TENNIS}/api/players").respond(json=PLAYERS)

    def setup(tournaments: list[dict], matches=(), qualifying=(), status="IN_PROGRESS"):
        profile = {"player": PLAYERS[0], "tournaments": tournaments}
        mock_http.get(url__regex=rf"{TENNIS}/api/players/\d+/profile").respond(json=profile)
        detail = {"id": 20, "name": "ROME", "status": status, "qualifyingTournamentId": 21 if qualifying else None}
        mock_http.get(f"{TENNIS}/api/tournaments/20").respond(json=detail)
        mock_http.get(f"{TENNIS}/api/tournaments/20/matches").respond(json=list(matches))
        mock_http.get(f"{TENNIS}/api/tournaments/21/matches").respond(json=list(qualifying))

    return setup


def ask(question, said="sinner") -> str:
    with httpx.Client() as client:
        return question(client, TENNIS, said)


def result(**extra) -> dict:
    base = {"tournamentId": 20, "tournamentName": "ROME", "surface": "CLAY", "category": "MASTERS_1000"}
    return {**base, "inProgress": True, "matches": [], **extra}


def played(**extra) -> dict:
    base = {"bye": False, "roundLabel": "R128", "roundOrder": 1, "score": "6-4 6-2", "won": False}
    return {**base, "opponent": PLAYERS[1], **extra}


def test_dernier_match(api):
    bye = {"bye": True, "opponent": None}
    old = result(tournamentName="PAU", matches=[played(won=True)])
    slam = result(tournamentName="ROLAND-GARROS", category="GRAND_SLAM", matches=[played(), bye])
    api([result(matches=[bye]), slam, old])
    assert ask(tennis.last_match) == (
        "Jannick Sinner a joué le 1er tour du tournoi de Roland-Garros sur terre battue, catégorie Grand Chelem, "
        "contre Novak Djokovic. Score : 6-4, 6-2. Victoire de Novak Djokovic."
    )
    # Surface inconnue, categorie sans libelle particulier, victoire.
    api([result(surface=None, category="ATP_250", matches=[played(won=True)])])
    assert "tournoi de Rome, catégorie ATP 250, contre" in ask(tennis.last_match)
    assert ask(tennis.last_match).endswith("Victoire de Jannick Sinner.")
    api([])
    assert "aucun match joué" in ask(tennis.last_match)


def test_joueur_ambigu_ou_favori(api):
    api([])
    assert "Francisco Cerundolo ou Juan Manuel Cerundolo. Redemandez avec le prénom." in ask(
        tennis.last_match, "Cerundolo"
    )
    assert "Stefanos Tsitsipas" in ask(tennis.last_match, "Tsitsipas")  # le favori
    assert ask(tennis.next_match, "Zidane") == "Zidane ne fait pas partie des joueurs que je suis."


def entry(p: dict | None, seed=None, kind=None) -> dict:
    p = p or {}
    names = {"playerId": p.get("id"), "playerLastName": p.get("lastName"), "playerFirstName": p.get("firstName")}
    return {**names, "seed": seed, "entryType": kind}


def match(order: int, label: str, one, two, status="SCHEDULED") -> dict:
    return {"roundOrder": order, "roundLabel": label, "entry1": one, "entry2": two, "status": status}


ME = entry(PLAYERS[0])


@pytest.mark.parametrize(
    ("opponent", "expected"),
    [
        (entry(PLAYERS[1], seed=3), "contre Novak Djokovic, tête de série numéro 3."),
        (entry(PLAYERS[1], kind="WILD_CARD"), "contre Novak Djokovic, wildcard."),
        (entry(PLAYERS[1], kind="QUALIFIER"), "contre Novak Djokovic, sorti des qualifications."),
        (entry(PLAYERS[1], seed=9, kind="WILD_CARD"), "tête de série numéro 9 et wildcard."),
        (entry(PLAYERS[1]), "contre Novak Djokovic, qui n'est pas tête de série."),
        (entry(None, kind="QUALIFIER"), "contre un joueur sorti des qualifications, qui n'est pas encore connu."),
        (None, "l'adversaire n'est pas encore connu : il sort d'un match qui reste à jouer."),
    ],
)
def test_prochain_match(api, opponent, expected):
    done = match(1, "R64", ME, entry(PLAYERS[2]), "COMPLETED")
    other = match(1, "R64", entry(PLAYERS[3]), entry(PLAYERS[4]))
    api([result()], [done, other, match(2, "R32", opponent, ME)])
    text = ask(tennis.next_match)
    assert text.startswith("Jannick Sinner doit jouer le 2e tour du tournoi de Rome, ")
    assert text.endswith(expected)


def test_prochain_match_pas_encore_connu(api):
    api([result()], [match(1, "R64", ME, None, "PENDING")])
    assert "le tirage n'est pas complet" in ask(tennis.next_match)
    api([result()], [match(1, "R64", ME, entry(PLAYERS[1]), "COMPLETED")])
    assert "toujours en lice au tournoi de Rome" in ask(tennis.next_match)
    unknown = "Je ne connais pas encore le prochain match de Jannick Sinner"
    api([result(inProgress=False)])
    assert unknown in ask(tennis.next_match)
    api([result()], [match(1, "R64", ME, entry(PLAYERS[1]))], status="COMPLETED")  # resultat jamais saisi
    assert unknown in ask(tennis.next_match)


def test_prochain_match_en_qualifications_et_en_poule(api):
    api([result()], qualifying=[match(1, "Q1", entry(PLAYERS[1], seed=1), ME)])
    assert "le 1er tour des qualifications du tournoi de Rome, contre Novak Djokovic" in ask(tennis.next_match)
    group = [match(1, "RR", ME, entry(PLAYERS[1])), match(1, "RR", entry(PLAYERS[2]), ME)]
    api([result()], group)
    text = ask(tennis.next_match)
    assert "un match de poule" in text
    assert "contre Novak Djokovic" in text and "et un autre contre Alex De Minaur" in text
