"""Recherche exacte (≤ 8 étapes) et recherche rapide (plus proche voisin + 2-opt).

La recherche rapide n'est utilisée qu'au-delà de 8 étapes. On mesure ici son écart
avec la solution exacte sur des cas où l'exacte est encore calculable.
"""

import random
import time

import pytest

from roadtrip import donnees
from roadtrip.config import PREFERENCES_PAR_DEFAUT
from roadtrip.donnees import pays_des_villes
from roadtrip.optimisation import optimiser_route


def sejour(nom, nuits=1):
    return {"ville": nom, "nuits": nuits, "temps_visite": 0, "hotel": "H", "check_in_debut": "14:00",
            "check_in_fin": "23:00", "check_out": "11:00"}


def villes(pays):
    return [v for v, p in pays_des_villes.items() if p == pays]


def cas_aleatoires(nombre, taille, graine=7):
    """Voyages tirés au hasard dans un même pays (les temps de route y sont connus)."""
    hasard = random.Random(graine)
    pays = [p for p in set(pays_des_villes.values()) if len(villes(p)) >= taille + 1]
    for _ in range(nombre):
        noms = hasard.sample(villes(hasard.choice(sorted(pays))), taille + 1)
        yield noms[0], [sejour(n, hasard.randint(1, 2)) for n in noms[1:]], hasard.choice([None, noms[0]])


def ecart(depart, destinations, fin):
    p = {**PREFERENCES_PAR_DEFAUT, "conduite_nuit": True, "duree_securite": 24 * 60}
    exacte, _ = optimiser_route(depart, destinations, fin, "08:00", p, exact=True)
    rapide, _ = optimiser_route(depart, destinations, fin, "08:00", p, exact=False)
    assert (exacte is None) == (rapide is None)
    if exacte is None:
        return None
    assert rapide.score >= exacte.score                         # l'exacte est la meilleure possible
    return (rapide.score - exacte.score) / exacte.score


@pytest.mark.parametrize("taille", [3, 4, 5])
def test_recherche_rapide_proche_de_l_exacte(taille):
    ecarts = [e for e in (ecart(*cas) for cas in cas_aleatoires(15, taille)) if e is not None]
    assert ecarts, "aucun cas calculable"
    assert sum(ecarts) / len(ecarts) < 0.05                     # moins de 5 % d'écart en moyenne


def test_ville_d_arrivee_reste_en_dernier_avec_la_recherche_rapide():
    noms = villes("France")[:6]
    resultat, _ = optimiser_route(noms[0], [sejour(n) for n in noms[1:]], noms[3], "08:00",
                                  PREFERENCES_PAR_DEFAUT, exact=False)
    assert resultat is not None and resultat.route[-1]["ville"] == noms[3]


def zone_fictive(nombre):
    """Villes fictives placées sur un cercle : temps de route proportionnel à la distance."""
    import math
    points = {f"V{i}": (math.cos(2 * math.pi * i / nombre), math.sin(2 * math.pi * i / nombre))
              for i in range(nombre)}
    return {(a, b): round(60 * 3 * math.dist(pa, pb)) for a, pa in points.items() for b, pb in points.items()
            if a != b}


def test_plus_de_8_etapes_recherche_rapide(monkeypatch):
    temps = zone_fictive(12)
    monkeypatch.setattr("roadtrip.transports.temps_trajet", {**donnees.temps_trajet, **temps})
    p = {**PREFERENCES_PAR_DEFAUT, "conduite_nuit": True, "duree_securite": 24 * 60}
    etapes = [sejour(f"V{i}") for i in (5, 2, 9, 7, 1, 11, 3, 8, 4, 10, 6)]       # 11 étapes, dans le désordre
    debut = time.perf_counter()
    resultat, _ = optimiser_route("V0", etapes, "V0", "08:00", p)
    assert time.perf_counter() - debut < 5                       # 11! = 39,9 millions d'ordres évités
    assert resultat is not None
    ordre = [int(d["ville"][1:]) for d in resultat.route[1:-1]]
    assert ordre in (list(range(1, 12)), list(range(11, 0, -1)))  # le tour du cercle, dans un sens
