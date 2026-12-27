import pytest

from app import assassins

ERAS = [
    "Odyssey", "Origins", "Mirage", "Valhalla", "Altaïr", "Ezio", "Chronicles: China", "Shadows", "Caraïbes",
    "Colonies", "Unity", "Chronicles: India", "Syndicate", "Chronicles: Russia",
]  # fmt: skip


@pytest.fixture
def checklist(monkeypatch):
    """Un catalogue avec une checklist dans AC II, en attendant le vrai contenu."""
    data = assassins.catalog()
    ezio = next(era for era in data["eras"] if era["id"] == "ezio")
    ac2 = {**ezio["games"][0], "checklist": [
        {"id": "sequences", "title": "Séquences", "items": [
            {"id": "seq-1", "label": "Séquence 1", "zone": "florence"},
            {"id": "seq-2", "label": "Séquence 2"},
        ]},
    ]}  # fmt: skip
    eras = [era if era["id"] != "ezio" else {**era, "games": [ac2, *era["games"][1:]]} for era in data["eras"]]
    monkeypatch.setattr(assassins, "catalog", lambda: {**data, "eras": eras})


def test_les_14_epoques_dans_l_ordre_du_recit(client):
    r = client.get("/api/assassins").json()
    assert [era["title"] for era in r["eras"]] == ERAS
    assert r["eras"][0]["period"] == "431-422 av. J.-C."
    assert r["eras"][-1]["period"] == "1918"
    ezio = r["eras"][5]
    assert [g["title"] for g in ezio["games"]] == ["Assassin's Creed II", "Brotherhood", "Revelations"]
    assert [g["title"] for g in r["eras"][8]["games"]] == ["Black Flag", "Freedom Cry"]
    game = ezio["games"][0]
    assert (game["checklist"], game["done"], game["total"]) == ([], 0, 0)  # vide pour l'instant
    assert game["map"] == {"image": None, "width": None, "height": None, "zones": []}
    assert "fresque" not in r  # servie a part (/api/assassins/fresque), depuis le serveur


def test_identifiants_uniques():
    data = assassins.catalog()
    games = [g["id"] for era in data["eras"] for g in era["games"]]
    assert len(set(games)) == len(games)
    assert len({era["id"] for era in data["eras"]}) == 14


def test_cocher_et_decocher(client, checklist):
    r = client.put("/api/assassins/progress", json={"key": "ac2/seq-1", "done": True})
    assert r.status_code == 200
    ezio = r.json()["eras"][5]
    items = ezio["games"][0]["checklist"][0]["items"]
    assert [(i["id"], i["done"]) for i in items] == [("seq-1", True), ("seq-2", False)]
    assert (ezio["games"][0]["done"], ezio["games"][0]["total"], ezio["done"], ezio["total"]) == (1, 2, 1, 2)
    # Cocher deux fois ne change rien ; la progression est commune au foyer (pas de personne).
    client.put("/api/assassins/progress", json={"key": "ac2/seq-1", "done": True})
    assert client.get("/api/assassins").json()["eras"][5]["done"] == 1
    r = client.put("/api/assassins/progress", json={"key": "ac2/seq-1", "done": False}).json()
    assert r["eras"][5]["done"] == 0


def test_element_inconnu(client, checklist):
    r = client.put("/api/assassins/progress", json={"key": "ac2/inconnu", "done": True})
    assert r.status_code == 404


# Fresque de demonstration, inventee pour les tests : la vraie reste sur le serveur, hors du depot.
DEMO = {
    "title": "Fresque de démonstration",
    "lede": "Deux époques inventées.",
    "eras": [{"name": "Époque A", "dates": "100 à 120", "color": "#1d5f8c"}],
    "sections": [
        {"id": "lignee", "title": "Une lignée", "blocks": [
            {"t": "chain", "nodes": [{"gen": "Génération 1", "cards": [
                {"color": "#1d5f8c", "label": "VILLE", "name": "Ancêtre", "text": "Le premier."}]}]},
            {"t": "callout", "paras": [{"text": [{"t": "Je n'ai pas vu cette parenté ailleurs."}], "warn": True}]},
        ]},
        {"id": "frise", "title": "La frise", "blocks": [
            {"t": "timeline", "events": [{"date": "100", "color": "#1d5f8c", "chips": ["Jeu A", "Jeu"],
                                          "title": "Début", "paras": [[{"t": "Tout commence."}]]}]},
        ]},
    ],
}  # fmt: skip


@pytest.fixture
def fresque_file(settings, tmp_path):
    path = tmp_path / "fresque.json"
    settings.ac_fresque_file = str(path)
    return path


def test_fresque_absente(client, fresque_file):
    r = client.get("/api/assassins/fresque")
    assert r.status_code == 404
    assert "pas encore déposée" in r.json()["detail"]


def test_fresque_deposee_puis_modifiee(client, fresque_file):
    import json
    import os

    fresque_file.write_text(json.dumps(DEMO), encoding="utf-8")
    r = client.get("/api/assassins/fresque")
    assert r.status_code == 200
    assert [s["id"] for s in r.json()["sections"]] == ["lignee", "frise"]
    assert r.json()["sections"][0]["blocks"][1]["paras"][0]["warn"] is True

    # Fichier remplace sur le serveur : relu sans redemarrage
    fresque_file.write_text(json.dumps({**DEMO, "title": "Nouvelle version"}), encoding="utf-8")
    os.utime(fresque_file, (1, 1))
    assert client.get("/api/assassins/fresque").json()["title"] == "Nouvelle version"


def test_fresque_mal_formee(client, fresque_file):
    import json

    bad = {**DEMO, "sections": [{"id": "x", "title": "X", "blocks": [{"t": "video"}]}]}
    fresque_file.write_text(json.dumps(bad), encoding="utf-8")
    r = client.get("/api/assassins/fresque")
    assert r.status_code == 500
    assert "bloc inconnu" in r.json()["detail"]
