"""Modes de transport choisis entre deux lignes du formulaire (version web)."""

import json

import pytest

from roadtrip import web
from roadtrip.optimisation import respecte_liens
from roadtrip.transports import modes_disponibles


def sejour(ville, transport=""):
    return {"ville": ville, "nuits": 1, "hotel": "H", "ci_debut": "15:00", "ci_fin": "22:00",
            "check_out": "11:00", "transport": transport}


def calculer(destinations, fin="boucle", fin_transport=""):
    donnees = {"depart": {"ville": "Paris", "date": "2027-01-12", "heure": "08:00"}, "destinations": destinations,
               "fin": fin, "fin_transport": fin_transport, "reponses": [], "carte": "voiture"}
    for _ in range(8):
        r = json.loads(web.calculer(json.dumps(donnees)))
        if r["etat"] != "question":
            return r
        donnees["reponses"].append(r["options"][-1]["valeur"])
    raise AssertionError("trop de questions")


def test_modes_disponibles():
    assert modes_disponibles("Paris", "Lyon") == ["vehicule", "train", "bus"]
    assert modes_disponibles("Paris", "Bangkok") == ["avion"]            # vol direct
    assert modes_disponibles("Paris", "Rome") == []                     # Rome : hors du champ


def test_respecte_liens():
    route = [{"ville": v} for v in ("Paris", "Lyon", "Marseille")]
    assert respecte_liens(route, [("Paris", "Lyon")])
    assert not respecte_liens(route, [("Lyon", "Paris")])


def test_mode_choisi_garde_l_ordre_et_le_mode():
    r = calculer([sejour("Marseille", "train"), sejour("Lyon"), sejour("Dijon")])
    assert r["ordre"][1] == {"ville": "Marseille", "mode": "train", "statut": "horaire SNCF"}
    assert r["points"][0].startswith("Paris → Marseille : train, choisi par vous")


@pytest.mark.parametrize("fin_transport, mode", [("train", "train"), ("", None)])
def test_dernier_trajet(fin_transport, mode):
    r = calculer([sejour("Lyon")], fin_transport=fin_transport)
    assert r["ordre"][-1]["ville"] == "Paris"
    if mode:
        assert r["ordre"][-1]["mode"] == mode


def test_vehicule_choisi_n_est_plus_propose_autrement():
    donnees = {"depart": {"ville": "Paris", "date": "2027-01-12", "heure": "08:00"},
               "destinations": [sejour("Marseille", "vehicule")], "fin": "Marseille", "reponses": [],
               "carte": "rapide"}
    r = json.loads(web.calculer(json.dumps(donnees)))
    assert r["etat"] == "resultat" and r["ordre"][1]["mode"] is None


def test_mode_inconnu_refuse():
    r = calculer([sejour("Lyon", "avion")])
    assert r == {"etat": "erreurs", "erreurs": ["Paris → Lyon : pas de trajet en avion dans les données."]}


def test_modes_demandes_par_la_page():
    r = json.loads(web.calculer(json.dumps({"modes": [["Lyon", "Paris"], ["Koh Phi Phi", "Paris"]]})))
    assert r["modes"]["Lyon|Paris"] == ["vehicule", "train", "bus"]
    assert r["modes"]["Koh Phi Phi|Paris"] == ["avion"]                  # avec correspondance à Phuket
    assert "modes" not in json.loads(web.donnees_formulaire())             # trop lourd pour la page


def test_bali_et_lombok():
    assert modes_disponibles("Ubud", "Mataram") == ["bateau"]                 # pas de route : le bateau
    assert set(modes_disponibles("Denpasar", "Mataram")) == {"bateau", "avion"}
    regions = json.loads(web.donnees_formulaire())["regions"]
    assert regions["Ubud"] == "Bali" and regions["Kuta Lombok"] == "Lombok"
    donnees = {"depart": {"ville": "Denpasar", "date": "2027-01-12", "heure": "08:00"}, "fin": "peu importe",
               "destinations": [sejour("Ubud"), sejour("Senggigi", "bateau")], "reponses": [],
               "carte": "voiture"}
    r = json.loads(web.calculer(json.dumps(donnees)))
    while r["etat"] == "question":
        donnees["reponses"].append(r["options"][-1]["valeur"])
        r = json.loads(web.calculer(json.dumps(donnees)))
    assert [o["ville"] for o in r["ordre"]][-1] == "Senggigi" and r["ordre"][-1]["mode"] == "bus + bateau"


def test_koh_samui():
    assert set(modes_disponibles("Bangkok", "Koh Samui")) == {"avion", "bateau"}
    assert modes_disponibles("Surat Thani", "Koh Samui") == ["bateau"]
    assert modes_disponibles("Koh Samui", "Koh Tao") == ["bateau"]
    donnees = {"depart": {"ville": "Bangkok", "date": "2027-01-12", "heure": "08:00"}, "fin": "boucle",
               "destinations": [sejour("Koh Samui"), sejour("Koh Tao")], "reponses": [],
               "carte": "voiture"}
    r = json.loads(web.calculer(json.dumps(donnees)))
    while r["etat"] == "question":
        donnees["reponses"].append(r["options"][0]["valeur"])
        r = json.loads(web.calculer(json.dumps(donnees)))
    assert r["etat"] == "resultat"
    assert {o["ville"] for o in r["ordre"]} >= {"Bangkok", "Koh Samui", "Koh Tao"}
