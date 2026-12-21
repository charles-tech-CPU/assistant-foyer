"""Questions vocales sur le foot : equipe reconnue, dernier match, prochain match."""

from datetime import date

import httpx
import pytest

from app import foot
from tests.conftest import FOOT

TODAY = date(2026, 12, 21)
NAMES = {
    "France": ["LYON", "MARSEILLE", "PSG", "PARIS FC", "LE HAVRE", "AS MONACO", "France"],
    "Espagne": ["REAL MADRID", "ATL. MADRID", "BARCELONE", "A COROGNE"],
    "Angleterre": ["MANCHESTER CITY", "MANCHESTER UTD", "NOTTINGHAM"],
    "Allemagne": ["BAYER LEVERKUSEN", "B. MONCHENGLADBACH"],
    "Portugal": ["ATLETICO", "Portugal"],
    "Turquie": ["GALATASARAY"],
    None: ["A DETERMINER (1)"],
}
TEAMS = [{"name": n, "country": c} for c, names in NAMES.items() for n in names]
TEAMS = [{"id": i, **t} for i, t in enumerate(TEAMS, start=1)]
ID = {t["name"]: t["id"] for t in TEAMS}


@pytest.mark.parametrize(
    ("said", "names"),
    [
        ("Lyon", ["LYON"]),
        ("l'OL", ["LYON"]),
        ("l'o. m.", ["MARSEILLE"]),
        ("le Paris Saint-Germain", ["PSG"]),
        ("Paris FC", ["PARIS FC"]),
        ("Le Havre", ["LE HAVRE"]),
        ("le Barça", ["BARCELONE"]),
        ("l'Atlético Madrid", ["ATL. MADRID"]),
        ("Manchester United", ["MANCHESTER UTD"]),
        ("Manchester", ["MANCHESTER CITY", "MANCHESTER UTD"]),
        ("Nottingham Forest", ["NOTTINGHAM"]),
        ("Leverkusen", ["BAYER LEVERKUSEN"]),
        ("Galatassarai", ["GALATASARAY"]),
        ("l'équipe de France", ["France"]),
        ("équipe du Portugal", ["Portugal"]),
        ("Poudlard", []),
        ("déterminer", []),
        ("?", []),
    ],
)
def test_equipe_reconnue(said, names):
    found, ambiguous = foot.find_club(said, TEAMS)
    assert [t["name"] for t in found] == names
    assert ambiguous is (len(names) > 1)


def test_noms_a_dire():
    names = ("PSG", "AS MONACO", "ATL. MADRID", "MANCHESTER UTD", "A COROGNE", "France")
    assert [foot.team_name(n) for n in names] == [
        "PSG", "AS Monaco", "Atlético Madrid", "Manchester United", "La Corogne", "France",
    ]  # fmt: skip
    countries = ("France", "Espagne", "Portugal", "Pays-Bas")
    assert [foot.competition_name({"competitionType": "LEAGUE", "competitionCountry": c}) for c in countries] == [
        "championnat de France",
        "championnat d'Espagne",
        "championnat du Portugal",
        "championnat des Pays-Bas",
    ]
    rounds = {
        "J1": "1re journée",
        "J14": "14e journée",
        "3E TOUR QUALIF - Aller": "3e tour de qualification, match aller",
        "8es de finale": "8e de finale",
        "Quarts de finale - Retour": "quart de finale, match retour",
        "PHASE DE LIGUE": "phase de ligue",
        "Coupe nationale (a determiner : QF-QF)": "",
        None: "",
    }
    assert {label: foot.round_name(label) for label in rounds} == rounds


def match(home: str, away: str, day: str | None, score: tuple | None = None, **extra) -> dict:
    s1, s2 = score or (None, None)
    match.count += 1
    base = {"id": match.count, "date": day, "time": None, "score1": s1, "score2": s2, "roundLabel": "J14"}
    teams = {"team1Id": ID[home], "team1Name": home, "team2Id": ID[away], "team2Name": away}
    status = "COMPLETED" if score else "SCHEDULED"
    league = {"competitionType": "LEAGUE", "competitionCountry": "France", "competitionName": "x"}
    return {**base, **teams, **league, "status": status, **extra}


match.count = 0
LDC = {"competitionType": "CONTINENTAL_CUP", "competitionCountry": None, "competitionName": "Ligue des Champions 2027"}


@pytest.fixture
def ask(mock_http):
    mock_http.get(f"{FOOT}/api/teams").respond(json=TEAMS)

    def run(question, matches: list[dict], said="Lyon") -> str:
        mock_http.get(f"{FOOT}/api/matches").respond(json=matches)
        with httpx.Client() as client:
            return question(client, FOOT, TODAY, said)

    return run


def test_dernier_match_toutes_competitions(ask):
    old = match("LYON", "PSG", "2026-12-01", (5, 0))
    europe = match("GALATASARAY", "LYON", "2026-12-13", (0, 3), roundLabel="PHASE DE LIGUE", **LDC)
    undated = match("LYON", "PSG", None, (1, 0))
    coming = match("LYON", "MARSEILLE", "2026-12-28")
    assert ask(foot.last_match, [coming, undated, europe, old]) == (
        "Lyon a joué à l'extérieur contre Galatasaray le dimanche 13 décembre. "
        "Compétition : Ligue des Champions, phase de ligue. Résultat : victoire 3 à 0."
    )
    assert "contre PSG. Compétition : championnat de France" in ask(foot.last_match, [undated])
    assert ask(foot.last_match, [coming]) == "Je n'ai encore aucun match joué enregistré pour Lyon."


@pytest.mark.parametrize(
    ("score", "extra", "expected"),
    [
        ((1, 2), {}, "défaite 2 à 1."),
        ((1, 1), {}, "match nul 1 à 1."),
        ((3, 0), {"status": "FORFEIT"}, "victoire 3 à 0 sur tapis vert."),
        (
            (1, 1),
            {"penaltyScore1": 3, "penaltyScore2": 4, "neutral": True},
            "match nul 1 à 1, puis défaite 4 à 3 aux tirs au but.",
        ),
    ],
)
def test_resultat(ask, score, extra, expected):
    text = ask(foot.last_match, [match("LYON", "MARSEILLE", "2026-12-13", score, **extra)])
    assert text.endswith(f"Résultat : {expected}")
    assert ("sur terrain neutre" if extra.get("neutral") else "à domicile") in text


def test_prochain_match(ask):
    late = match("LYON", "PSG", "2026-12-20")  # resultat pas encore saisi
    postponed = match("LYON", "PSG", "2026-12-22", status="POSTPONED")
    after = match("LYON", "PSG", "2027-01-10")
    nearest = match("MARSEILLE", "LYON", "2027-01-03", time="20:45:00", roundLabel="J15")
    assert ask(foot.next_match, [late, postponed, after, nearest]) == (
        "Lyon joue à l'extérieur contre Marseille le dimanche 3 janvier 2027 à 20 heures 45. "
        "Compétition : championnat de France, 15e journée."
    )
    assert "joue à domicile contre PSG le dimanche 10 janvier 2027. " in ask(foot.next_match, [after])
    assert ask(foot.next_match, [late, postponed]) == "Je ne connais pas encore de prochain match pour Lyon."


def test_prochain_match_sans_date_ni_adversaire(ask):
    cup = {"competitionType": "DOMESTIC_CUP", "roundLabel": "Coupe nationale (a determiner : QF-QF)"}
    text = ask(foot.next_match, [match("LYON", "A DETERMINER (1)", None, **cup)])
    assert text == (
        "Lyon doit jouer contre un adversaire qui n'est pas encore connu, à une date qui n'est pas encore connue. "
        "Compétition : coupe de France."
    )


def test_equipe_ambigue_ou_inconnue(ask):
    assert "par exemple Manchester City ou Manchester United. Redemandez" in ask(foot.next_match, [], "Manchester")
    assert ask(foot.last_match, [], "Poudlard") == "Poudlard ne fait pas partie des équipes que je suis."
