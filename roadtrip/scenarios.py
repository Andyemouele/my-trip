"""Plusieurs itinéraires au choix : le plus rapide, en voiture, sans voiture.

Pour chaque trajet « pas défini » par le voyageur, un scénario choisit le mode :

- **le plus rapide** : le mode le plus court porte à porte (la voiture seulement si elle respecte
  la durée de sécurité) ;
- **en voiture** : le véhicule du voyageur partout où il y a une route (bateau ou avion pour les îles) ;
- **sans voiture** : train, bus ou bateau ; l'avion seulement s'il n'y a rien d'autre.

Les modes choisis dans le formulaire sont gardés dans tous les scénarios. ``cartes()`` calcule
les trois itinéraires sans poser de question ; le voyageur en choisit un, puis le moteur pose
les questions qui restent pour celui-là (trajet trop long, attente au check-in).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from .config import DESTINATIONS_MAX_EXACT, HORAIRES_HABITUELS, TEMPS_EN_PLUS, VEHICULES
from .donnees import grands_aeroports, pays_des_villes, temps_trajet
from .modeles import Destination, Preferences, Solution, Transport, Voyage
from .optimisation import optimiser_route, trajets_trop_longs
from .transports import alternatives, cle_paire, limite_conduite

SCENARIOS = [("rapide", "Le plus rapide"), ("voiture", "En voiture"), ("sans_voiture", "Sans voiture")]


@dataclass
class Carte:
    """Un itinéraire proposé : son scénario et la meilleure solution trouvée (None : impossible)."""

    scenario: str
    titre: str
    solution: Optional[Solution]
    trop_longs: int = 0                 # trajets en voiture au-delà de la durée de sécurité
    approche: bool = False


def porte_a_porte(transport: Transport) -> int:
    """Durée porte à porte d'un autre mode (accès à la gare, à l'aéroport, au port compris)."""
    return transport["duree"] + TEMPS_EN_PLUS[transport["mode"]]


def transport_du_scenario(ville_a: str, ville_b: str, scenario: str, preferences: Preferences
                          ) -> Optional[Transport]:
    """Mode retenu par le scénario pour un trajet ; None = le véhicule du voyageur (ou rien d'autre)."""
    autres = alternatives(ville_a, ville_b)
    if scenario == "voiture" or not autres:
        return None
    if scenario == "sans_voiture":
        au_sol = [t for t in autres if t["mode"] != "avion"]
        return min(au_sol or autres, key=porte_a_porte)
    plus_court = min(autres, key=porte_a_porte)
    route = temps_trajet.get((ville_a, ville_b))
    if route is not None and route <= limite_conduite(preferences):
        voiture = route + preferences["nb_pauses"] * preferences["duree_pause"]
        if voiture <= porte_a_porte(plus_court):
            return None
    return plus_court


def villes_du_voyage(voyage: Voyage) -> list[str]:
    """Ville de départ, étapes et ville d'arrivée."""
    villes = [voyage["ville_depart"]] + [d["ville"] for d in voyage["destinations"]]
    return villes + ([voyage["fin"]] if voyage["fin"] and voyage["fin"] not in villes else [])


def modes_du_scenario(voyage: Voyage, scenario: Optional[str]) -> dict[tuple[str, str], Transport]:
    """Modes de tous les trajets possibles du voyage ; les choix du voyageur passent en priorité."""
    decisions = voyage["decisions"]
    if scenario is None:
        return dict(decisions["modes"])
    villes = villes_du_voyage(voyage)
    modes: dict[tuple[str, str], Transport] = {}
    for i, a in enumerate(villes):
        for b in villes[i + 1:]:
            cle = cle_paire(a, b)
            if cle in decisions["refus"]:                 # le voyageur a choisi son véhicule
                continue
            transport = transport_du_scenario(a, b, scenario, voyage["preferences"])
            if transport is not None:
                modes[cle] = transport
    return {**modes, **decisions["modes"]}


def carte(voyage: Voyage, scenario: str, titre: str) -> Carte:
    """Meilleur itinéraire d'un scénario, sans question (les trajets trop longs sont comptés)."""
    modes = modes_du_scenario(voyage, scenario)
    liens = voyage["decisions"]["liens"]

    def meilleur_ordre(respecter_limite: bool) -> Optional[Solution]:
        """Meilleure solution du scénario, avec ou sans la durée de sécurité."""
        solution, _ = optimiser_route(voyage["ville_depart"], voyage["destinations"], voyage["fin"], voyage["heure"],
                                      voyage["preferences"], modes, {}, respecter_limite=respecter_limite, liens=liens)
        return solution

    meilleur = meilleur_ordre(True)
    trop_longs = 0
    if meilleur is None:
        meilleur = meilleur_ordre(False)
        if meilleur is not None:
            trop_longs = len(trajets_trop_longs(meilleur.route, voyage["preferences"], modes))
    return Carte(scenario, titre, meilleur, trop_longs, len(voyage["destinations"]) > DESTINATIONS_MAX_EXACT)


def cartes(voyage: Voyage) -> list[Carte]:
    """Les itinéraires proposés au voyageur (trois au plus) ; deux itinéraires identiques n'en font qu'un.

    Par exemple, quand tous les trajets se font en avion, « en voiture » et « sans voiture »
    donnent le même itinéraire que « le plus rapide » : une seule carte, dont le titre le dit.
    """
    distinctes: list[Carte] = []
    reunies: dict[str, list[str]] = {}
    for scenario, titre in SCENARIOS:
        nouvelle = carte(voyage, scenario, titre)
        signature = trajets_de(nouvelle)
        identique = next((c for c in distinctes if signature is not None and trajets_de(c) == signature), None)
        if identique is None:
            distinctes.append(nouvelle)
        else:
            reunies.setdefault(identique.scenario, []).append(titre[0].lower() + titre[1:])
    for c in distinctes:
        if c.scenario == "voiture" and c.solution is not None and \
                not any(e.get("mode") in VEHICULES for e in c.solution.planning[1:]):
            # aucune route sur ce voyage : le titre « en voiture » serait trompeur
            c.titre = "Sans voiture" if reunies.pop(c.scenario, None) else "Autre ordre des villes"
        if len(reunies.get(c.scenario, [])) == 2:
            c.titre = "Itinéraire proposé (le même avec ou sans voiture)"
        elif c.scenario in reunies:
            c.titre += f" (identique {reunies[c.scenario][0]})"
    return distinctes


def trajets_de(c: Carte) -> Optional[tuple[tuple[str, str], ...]]:
    """L'itinéraire d'une carte : villes et modes, dans l'ordre (None s'il n'y a pas de solution)."""
    if c.solution is None:
        return None
    return tuple((e["ville"], str(e.get("mode"))) for e in c.solution.planning)


def sejour_sans_hotel(ville: str, nuits: int, visite: float = 0) -> Destination:
    """Étape saisie sans hôtel : horaires habituels (check-in 15:00-22:00, check-out 11:00), à confirmer."""
    if nuits == 0:
        return {"ville": ville, "nuits": 0, "temps_visite": visite, "hotel": None,
                "check_in_debut": None, "check_in_fin": None, "check_out": None}
    debut, fin, check_out = HORAIRES_HABITUELS
    return {"ville": ville, "nuits": nuits, "temps_visite": 0, "hotel": "hôtel à choisir (horaires habituels)",
            "check_in_debut": debut, "check_in_fin": fin, "check_out": check_out, "horaires_habituels": True}


def ajouter_hotel(destination: Destination, nom: str, debut: str, fin: str, check_out: str) -> None:
    """L'hôtel choisi remplace les horaires habituels."""
    destination.update({"hotel": nom, "check_in_debut": debut, "check_in_fin": fin, "check_out": check_out,
                        "horaires_habituels": False})


def garder_ordre_saisi(voyage: Voyage) -> Optional[str]:
    """« Garder mon ordre » : les étapes dans l'ordre tapé ; renvoie une erreur si la fin le contredit."""
    villes = [voyage["ville_depart"]] + [d["ville"] for d in voyage["destinations"]]
    fin = voyage["fin"]
    if fin is not None and fin in villes[1:-1]:
        return f"Avec « garder mon ordre », la ville de fin ({fin}) doit être la dernière étape."
    if fin is not None and fin != villes[-1]:
        villes.append(fin)
    voyage["decisions"]["liens"] = list(zip(villes, villes[1:], strict=False))
    return None


def relie(ville_a: str, ville_b: str) -> bool:
    """Un trajet connu (route ou autre mode) relie les deux villes."""
    return (ville_a, ville_b) in temps_trajet or bool(alternatives(ville_a, ville_b))


def trajets_sans_liaison(voyage: Voyage) -> list[str]:
    """Avec l'ordre gardé : les trajets qu'aucun mode connu ne relie, avec une ville étape à ajouter."""
    messages = []
    for a, b in voyage["decisions"]["liens"]:
        if relie(a, b):
            continue
        relais = [c for c in sorted(grands_aeroports) if c not in (a, b) and relie(a, c) and relie(c, b)]
        pays = {pays_des_villes.get(a), pays_des_villes.get(b)}
        relais = [c for c in relais if pays_des_villes.get(c) in pays] or relais     # même pays d'abord
        conseil = f" : ajoutez une étape entre les deux (par exemple {', '.join(relais[:3])})" if relais else ""
        messages.append(f"{a} → {b} : aucun trajet direct connu{conseil}, ou changez l'ordre.")
    return messages


def figer_ordre(voyage: Voyage, solution: Solution) -> None:
    """Garde l'ordre de l'itinéraire choisi : chaque ville reste juste après la précédente."""
    villes = [d["ville"] for d in solution.route]
    voyage["decisions"]["liens"] = [(a, b) for a, b in zip(villes, villes[1:], strict=False)]
