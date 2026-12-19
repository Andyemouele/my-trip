"""Les trois itinéraires proposés (le plus rapide, en voiture, sans voiture) et les hôtels ajoutés ensuite."""

import pytest

from roadtrip.config import PREFERENCES_PAR_DEFAUT, VEHICULES
from roadtrip.modeles import Resultat
from roadtrip.moteur import nouvelles_decisions, prochaine_etape
from roadtrip.scenarios import ajouter_hotel, cartes, figer_ordre, sejour_sans_hotel, transport_du_scenario
from roadtrip.transports import cle_paire


def voyage(depart, villes, fin=None):
    return {"ville_depart": depart, "date": None, "heure": "08:00", "fin": fin or depart,
            "destinations": [sejour_sans_hotel(v, 2) for v in villes],
            "preferences": {**PREFERENCES_PAR_DEFAUT, "attente": "plus tard"}, "decisions": nouvelles_decisions()}


def modes(carte):
    return [etape["mode"] for etape in carte.solution.planning[1:]]


def test_trois_cartes():
    rapide, voiture, sans = cartes(voyage("Paris", ["Lyon", "Marseille", "Nice"]))
    assert [c.titre for c in (rapide, voiture, sans)] == ["Le plus rapide", "En voiture", "Sans voiture"]
    assert all(m in VEHICULES for m in modes(voiture))
    assert not any(m in VEHICULES or m == "avion" for m in modes(sans))     # trains et bus en France
    assert rapide.solution.temps <= voiture.solution.temps


@pytest.mark.parametrize("scenario, attendu", [("voiture", None), ("sans_voiture", "train"), ("rapide", "train")])
def test_mode_par_scenario(scenario, attendu):
    transport = transport_du_scenario("Paris", "Marseille", scenario, PREFERENCES_PAR_DEFAUT)
    assert (transport or {}).get("mode") == attendu


def test_ile_en_voiture():
    voiture = cartes(voyage("Bangkok", ["Koh Samui"]))[1]
    assert modes(voiture)[0] in ("avion", "bateau")              # pas de route : bateau ou avion


def test_mode_choisi_garde_partout():
    v = voyage("Paris", ["Lyon"])
    v["decisions"]["refus"].add(cle_paire("Paris", "Lyon"))     # le voyageur a choisi sa voiture
    assert all(modes(c)[0] in VEHICULES for c in cartes(v))


def test_hotels_sans_changer_l_ordre():
    v = voyage("Paris", ["Lyon", "Marseille", "Dijon"])
    v["scenario"] = "voiture"
    avant = prochaine_etape(v)
    assert isinstance(avant, Resultat)
    figer_ordre(v, avant.solution)
    for destination in v["destinations"]:
        ajouter_hotel(destination, "Hôtel " + destination["ville"], "20:00", "23:00", "10:00")
    apres = prochaine_etape(v)
    assert [d["ville"] for d in apres.solution.route] == [d["ville"] for d in avant.solution.route]
    assert not v["destinations"][0]["horaires_habituels"]


def test_sejour_sans_hotel():
    assert sejour_sans_hotel("Lyon", 2)["check_in_debut"] == "15:00"
    assert sejour_sans_hotel("Lyon", 0, 1.5)["temps_visite"] == 1.5
