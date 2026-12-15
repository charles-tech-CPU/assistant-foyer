"""Resultats de foot : equipes telles que foot-results les stocke (noms en majuscules, clubs en double)."""

from datetime import date

import httpx
import pytest

from app.sources.results import TeamSport, team_lines
from app.sources.teams import find_teams
from tests.conftest import FOOT

TODAY = date(2027, 1, 19)  # un mardi
FOOTBALL = TeamSport("Foot", FOOT, "team1Name", "competitionName")

# Extrait de la vraie table team de foot-results : "PSG" (Ligue 1), un autre club parisien, Lyon en double.
TEAMS = [
    {"id": 687, "name": "LYON", "country": "France"},
    {"id": 689, "name": "PARIS FC", "country": "France"},
    {"id": 698, "name": "REAL MADRID", "country": "Espagne"},
    {"id": 723, "name": "PSG", "country": "France"},
    {"id": 863, "name": "OLYMPIQUE LYONNAIS", "country": "FRA"},
    {"id": 901, "name": "PARIS SAINT GERMAIN", "country": "FRA"},  # fiche de coupe d'Europe
]


def match(id_, day, t1, t2, status="SCHEDULED", time=None, score=(None, None), competition="Ligue 1"):
    return {
        "id": id_,
        "date": day,
        "time": time,
        "status": status,
        "team1Name": t1,
        "team2Name": t2,
        "score1": score[0],
        "score2": score[1],
        "competitionName": competition,
    }


@pytest.fixture
def foot(mock_http):
    mock_http.get(f"{FOOT}/api/teams").respond(json=TEAMS)

    def matches(team_id, rows):
        mock_http.get(f"{FOOT}/api/matches", params={"teamId": str(team_id)}).respond(json=rows)

    return matches


def lines(followed):
    with httpx.Client() as client:
        return team_lines(client, FOOTBALL, followed, TODAY)


@pytest.mark.parametrize("followed", ["Paris Saint-Germain", "Paris Saint Germain", "Paris SG", "PSG"])
def test_psg_retrouve_avec_ses_deux_fiches(followed):
    assert sorted(t["id"] for t in find_teams(followed, TEAMS)) == [723, 901]  # jamais le Paris FC


def test_psg_dernier_resultat_et_prochain_match(foot):
    # Ligue 1 sur la fiche "PSG", Ligue des champions sur la fiche en double : les deux sont lues.
    foot(723, [
        match(1, "2027-01-15", "PSG", "LENS", "COMPLETED", score=(3, 0)),
        match(2, "2027-01-24", "MARSEILLE", "PSG", time="20:45:00"),
        match(3, "2027-01-10", "PSG", "NICE", "COMPLETED", score=(1, 1)),
    ])  # fmt: skip
    foot(901, [
        match(4, "2027-01-17", "PARIS SAINT GERMAIN", "INTER", "COMPLETED", score=(2, 1), competition="LDC"),
        match(2, "2027-01-24", "MARSEILLE", "PSG", time="20:45:00"),  # meme match vu deux fois
    ])  # fmt: skip
    assert lines(["Paris Saint-Germain"]) == [
        "Foot : PARIS SAINT GERMAIN 2-1 INTER (LDC)",  # joue il y a 2 jours : avant, rien ne s'affichait
        "Foot : MARSEILLE - PSG, dimanche 24 janvier a 20h45 (Ligue 1)",
    ]


def test_prochain_match_meme_dans_plusieurs_jours(foot):
    foot(698, [
        match(10, "2027-01-17", "REAL MADRID", "GETAFE", "COMPLETED", score=(2, 0), competition="Liga"),
        match(11, "2027-01-19", "REAL MADRID", "BETIS", "POSTPONED", competition="Liga"),  # reporte : pas lui
        match(12, "2027-02-06", "SEVILLE", "REAL MADRID", competition="Liga"),
        match(13, "2027-01-30", "REAL MADRID", "VALENCE", time="21:00:00", competition="Liga"),
        match(14, None, "REAL MADRID", "BILBAO", competition="Coupe du Roi"),  # pas encore date
    ])  # fmt: skip
    assert lines(["Real Madrid"]) == [
        "Foot : REAL MADRID 2-0 GETAFE (Liga)",
        "Foot : REAL MADRID - VALENCE, samedi 30 janvier a 21h00 (Liga)",
    ]


def test_lyon_et_sa_fiche_europeenne(foot):
    foot(687, [match(20, "2027-01-20", "RENNES", "LYON", time="18:45:00")])
    foot(863, [match(21, "2027-01-16", "OLYMPIQUE LYONNAIS", "PORTO", "COMPLETED", score=(1, 0), competition="EL")])
    assert lines(["Lyon"]) == [
        "Foot : OLYMPIQUE LYONNAIS 1-0 PORTO (EL)",
        "Foot : RENNES - LYON, demain a 18h45 (Ligue 1)",
    ]


def test_rien_a_afficher_ou_equipe_inconnue_le_dit(foot, caplog):
    foot(723, [match(30, "2027-01-02", "PSG", "LENS", "COMPLETED", score=(1, 0))])  # trop ancien, rien a venir
    foot(901, [])
    with caplog.at_level("INFO"):
        assert lines(["PSG", "Saint-Etienne"]) == [
            "Foot : PSG, pas de match recent ni programme.",
            'Foot : equipe introuvable "Saint-Etienne".',
        ]
    assert "sans match recent ni programme" in caplog.text and "introuvable" in caplog.text
