"""Chercher le meilleur ordre de visite.

Score d'un ordre = temps de trajet + PENALITE_IMPREVU × imprévus ; à égalité, la fin la
plus tôt. Le trajet vers la ville d'arrivée du voyage, si elle est choisie, est compté.

Jusqu'à ``DESTINATIONS_MAX_EXACT`` étapes (8), tous les ordres sont essayés : la solution
est la meilleure possible (8! = 40 320 ordres). Au-delà, le nombre d'ordres explose
(10! = 3,6 millions) : une recherche rapide est utilisée (plus proche voisin, puis
amélioration 2-opt). Sa solution est bonne mais pas garantie optimale.
"""

from __future__ import annotations

from itertools import permutations
from typing import Callable, Iterator, Optional

from .config import DESTINATIONS_MAX_EXACT, PENALITE_IMPREVU
from .modeles import Destination, InfoTrajet, Preferences, Solution, Transport
from .planning import compter_imprevus, construire_planning
from .transports import infos_trajet, trajet_trop_long

PENALITE_TROP_LONG = 100000     # sans respecter la limite : le moins de trajets trop longs d'abord
INFINI = 10 ** 12
Evaluation = tuple[Solution, int]  # (solution, nombre d'imprévus)


def etape_vide(ville: str, fin: bool = False) -> Destination:
    """Étape sans hôtel : ville de départ, ou ville d'arrivée ajoutée à la fin du voyage."""
    return {"ville": ville, "nuits": 0, "temps_visite": 0, "hotel": None, "check_in_debut": None,
            "check_in_fin": None, "check_out": None, "fin": fin}


def route_complete(ville_depart: str, ordre: list[Destination], ville_fin: Optional[str]) -> list[Destination]:
    """Ajoute la ville de départ et, si besoin, la ville d'arrivée autour d'un ordre d'étapes."""
    route = [etape_vide(ville_depart)] + list(ordre)
    if ville_fin is not None and all(d["ville"] != ville_fin for d in ordre):
        route.append(etape_vide(ville_fin, fin=True))
    return route


def respecte_liens(route: list[Destination], liens: list[tuple[str, str]]) -> bool:
    """Vrai si, pour chaque lien (A, B), la ville B vient juste après A dans la route."""
    villes = [d["ville"] for d in route]
    return all(any(villes[i] == a and villes[i + 1] == b for i in range(len(villes) - 1)) for a, b in liens)


def construire_routes(ville_depart: str, destinations: list[Destination],
                      ville_fin: Optional[str]) -> Iterator[list[Destination]]:
    """Tous les ordres possibles (la ville d'arrivée, si c'est une étape, reste en dernier)."""
    etape_fin = next((d for d in destinations if d["ville"] == ville_fin), None)
    for ordre in permutations(destinations):
        if etape_fin is not None and ordre[-1] is not etape_fin:
            continue
        yield route_complete(ville_depart, list(ordre), ville_fin)


def evaluer(route: list[Destination], heure_depart: str, preferences: Preferences,
            modes_choisis: dict[tuple[str, str], Transport], choix_attente: Optional[dict[tuple[str, str], str]],
            respecter_limite: bool) -> Optional[Evaluation]:
    """Évalue un ordre : (solution, nombre d'imprévus), ou None s'il est impossible."""
    infos: list[Optional[InfoTrajet]] = [
        infos_trajet(route[k]["ville"], route[k + 1]["ville"], preferences, modes_choisis)
        for k in range(len(route) - 1)]
    connus = [info for info in infos if info is not None]
    if len(connus) < len(infos):
        return None
    trop_longs = sum(1 for info in connus if trajet_trop_long(info, preferences))
    if respecter_limite and trop_longs > 0:
        return None
    planning = construire_planning(route, heure_depart, preferences, modes_choisis, choix_attente)
    if planning is None:
        return None
    temps = sum(info["duree"] for info in connus)
    imprevus = compter_imprevus(planning)
    score = temps + PENALITE_IMPREVU * imprevus + PENALITE_TROP_LONG * trop_longs
    return Solution(score, planning[-1]["fin_etape"], route, temps, planning), imprevus


def garder_meilleures(evaluations: Iterator[Optional[Evaluation]]
                      ) -> tuple[Optional[Solution], Optional[Solution]]:
    """Meilleure solution (score, puis fin la plus tôt) et meilleure solution sans imprévu."""
    meilleur: Optional[Solution] = None
    sans_imprevu: Optional[Solution] = None
    for evaluation in evaluations:
        if evaluation is None:
            continue
        candidat, imprevus = evaluation
        if meilleur is None or (candidat.score, candidat.fin) < (meilleur.score, meilleur.fin):
            meilleur = candidat
        if imprevus == 0 and (sans_imprevu is None or candidat.temps < sans_imprevu.temps):
            sans_imprevu = candidat
    return meilleur, sans_imprevu


def plus_proche_voisin(ville_depart: str, a_placer: list[Destination],
                       duree: Callable[[str, str], Optional[int]],
                       liens: Optional[list[tuple[str, str]]] = None) -> list[Destination]:
    """Ordre glouton : à chaque fois, la destination la plus proche (en temps de trajet).

    Un lien (A, B) impose B juste après A : B est prise dès qu'on est à A, et jamais avant.
    """
    liens = liens or []
    restantes, ordre, position = list(a_placer), [], ville_depart
    while restantes:
        imposee = [d for d in restantes if (position, d["ville"]) in liens]
        libres = [d for d in restantes if all(b != d["ville"] for _, b in liens)]
        candidates = imposee or libres or restantes
        suivante = min(candidates, key=lambda d: duree(position, d["ville"]) or INFINI)
        ordre.append(suivante)
        restantes.remove(suivante)
        position = suivante["ville"]
    return ordre


def voisins_de(ordre: list[Destination], fixe: int) -> Iterator[list[Destination]]:
    """Ordres voisins : un morceau inversé (2-opt), puis une ville déplacée ailleurs (or-opt).

    Le déplacement d'une seule ville corrige les allers-retours que le 2-opt laisse passer
    (une ville d'un autre pays placée au milieu d'un circuit, par exemple).
    """
    n = len(ordre) - fixe
    for i in range(n - 1):
        for j in range(i + 1, n):
            yield ordre[:i] + ordre[i:j + 1][::-1] + ordre[j + 1:]
    for i in range(n):
        reste = ordre[:i] + ordre[i + 1:]
        for k in range(n):
            if k != i:
                yield reste[:k] + [ordre[i]] + reste[k:]


def recherche_rapide(ville_depart: str, destinations: list[Destination], ville_fin: Optional[str],
                     duree: Callable[[str, str], Optional[int]],
                     evaluer_route: Callable[[list[Destination]], Optional[Evaluation]],
                     liens: Optional[list[tuple[str, str]]] = None) -> Iterator[Optional[Evaluation]]:
    """Heuristique pour beaucoup d'étapes : plus proche voisin, puis amélioration locale.

    On part de l'ordre « ville la plus proche d'abord », puis on inverse des morceaux de
    l'ordre (2-opt) ou on déplace une ville (or-opt) tant que cela améliore le score.
    Produit chaque ordre évalué.
    Coût : quelques centaines d'évaluations au lieu de n! (10! = 3,6 millions).
    """
    etape_fin = next((d for d in destinations if d["ville"] == ville_fin), None)
    a_placer = [d for d in destinations if d is not etape_fin]
    # Plusieurs départs : le plus proche voisin, puis le même en commençant par chacune des
    # 2 villes les plus proches ; chacun est amélioré, la meilleure solution est gardée.
    proches = sorted(a_placer, key=lambda d: duree(ville_depart, d["ville"]) or INFINI)[:2]
    departs = [plus_proche_voisin(ville_depart, a_placer, duree, liens)]
    for premiere in proches:
        suite = plus_proche_voisin(premiere["ville"], [d for d in a_placer if d is not premiere], duree, liens)
        if [premiere] + suite not in departs:
            departs.append([premiere] + suite)
    for depart in departs:
        yield from ameliorer(depart + ([etape_fin] if etape_fin is not None else []), int(etape_fin is not None),
                             ville_depart, ville_fin, evaluer_route)


def ameliorer(ordre: list[Destination], fixe: int, ville_depart: str, ville_fin: Optional[str],
              evaluer_route: Callable[[list[Destination]], Optional[Evaluation]]) -> Iterator[Optional[Evaluation]]:
    """Recherche locale depuis un ordre : 2-opt et or-opt tant que le score s'améliore."""

    def cle(evaluation: Optional[Evaluation]) -> tuple[int, int]:
        """Clé de comparaison : score puis fin ; un ordre impossible passe en dernier."""
        return (evaluation[0].score, evaluation[0].fin) if evaluation else (INFINI, 0)

    actuelle = evaluer_route(route_complete(ville_depart, ordre, ville_fin))
    yield actuelle
    ameliore = True
    while ameliore:
        ameliore = False
        for essai in voisins_de(ordre, fixe):        # 2-opt puis déplacement d'une ville (or-opt)
            evaluation = evaluer_route(route_complete(ville_depart, essai, ville_fin))
            yield evaluation
            if cle(evaluation) < cle(actuelle):
                ordre, actuelle, ameliore = essai, evaluation, True
                break                                # on repart du nouvel ordre


def optimiser_route(ville_depart: str, destinations: list[Destination], ville_fin: Optional[str],
                    heure_depart: str, preferences: Preferences,
                    modes_choisis: Optional[dict[tuple[str, str], Transport]] = None,
                    choix_attente: Optional[dict[tuple[str, str], str]] = None,
                    respecter_limite: bool = True,
                    exact: Optional[bool] = None,
                    liens: Optional[list[tuple[str, str]]] = None) -> tuple[Optional[Solution], Optional[Solution]]:
    """Meilleur ordre de visite et meilleur ordre sans imprévu.

    ``exact`` : None = automatique (tous les ordres jusqu'à 8 étapes, recherche rapide au-delà).
    ``liens`` : paires (A, B) où B doit suivre A (mode de transport choisi entre les deux).
    """
    modes = modes_choisis or {}
    liens = liens or []
    if exact is None:
        exact = len(destinations) <= DESTINATIONS_MAX_EXACT

    def evaluer_route(route: list[Destination]) -> Optional[Evaluation]:
        """Évaluation d'un ordre avec les paramètres du voyage (None si un lien n'est pas respecté)."""
        if liens and not respecte_liens(route, liens):
            return None
        return evaluer(route, heure_depart, preferences, modes, choix_attente, respecter_limite)

    def duree(ville_a: str, ville_b: str) -> Optional[int]:
        """Durée d'un trajet (pour le plus proche voisin)."""
        info = infos_trajet(ville_a, ville_b, preferences, modes)
        return info["duree"] if info is not None else None

    if exact:
        routes = construire_routes(ville_depart, destinations, ville_fin)
        return garder_meilleures(evaluer_route(route) for route in routes)
    return garder_meilleures(recherche_rapide(ville_depart, destinations, ville_fin, duree, evaluer_route, liens))


def trajets_trop_longs(route: list[Destination], preferences: Preferences,
                       modes_choisis: dict[tuple[str, str], Transport]) -> list[tuple[str, str, InfoTrajet]]:
    """Trajets d'un ordre qui dépassent la durée de sécurité en voiture."""
    resultat = []
    for k in range(len(route) - 1):
        ville_a, ville_b = route[k]["ville"], route[k + 1]["ville"]
        info = infos_trajet(ville_a, ville_b, preferences, modes_choisis)
        if info is not None and trajet_trop_long(info, preferences):
            resultat.append((ville_a, ville_b, info))
    return resultat
