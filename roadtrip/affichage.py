"""Mise en forme du résultat. Chaque fonction RENVOIE des lignes de texte (aucun ``print``) :
le terminal les affiche, la page web les réutilise, les tests les vérifient.
"""

from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING, Any, Optional

from .config import ESTIMATION_FRONTIERE, VEHICULES
from .modeles import EtapePlanning, Evenement, Solution
from .planning import compter_imprevus
from .temps import formater_minutes, heure_seule, minutes_en_jour_heure, nom_du_jour, numero_jour
from .transports import decrire_mode, libelle_mode

if TYPE_CHECKING:
    from .scenarios import Carte

LIGNE = "=" * 55



def nuits_avec_hotel(planning: list[EtapePlanning]) -> int:
    """Nuits dans un hôtel que le voyageur a nommé (les autres comptent avec les horaires habituels)."""
    return sum(e["nuits_hotel"] for e in planning[1:]
               if e.get("hotel") and "horaires habituels" not in str(e["hotel"]))

def rassembler(planning: list[EtapePlanning]) -> tuple[list[Evenement], dict[int, tuple]]:
    """Tous les événements triés par heure (ordre conservé à égalité) et la nuit de chaque jour."""
    evenements: list[Evenement] = []
    nuits: dict[int, tuple] = {}
    for etape in planning:
        evenements += etape["evenements"]
        for jour, ville, texte, type_nuit in etape["nuits"]:
            nuits[jour] = (ville, texte, type_nuit)
    evenements.sort(key=lambda evenement: evenement[0])
    return evenements, nuits


def titre(texte: str) -> list[str]:
    """Titre encadré de deux lignes de « = »."""
    return ["\n" + LIGNE, " " * 13 + texte, LIGNE]


def programme(planning: list[EtapePlanning], date_depart: Optional[date] = None) -> list[str]:
    """Programme jour par jour : horaires des événements, puis la nuit."""
    evenements, nuits = rassembler(planning)
    ville_actuelle = planning[0]["ville"]
    lignes = titre("PROGRAMME JOUR PAR JOUR")
    for jour in range(numero_jour(planning[-1]["fin_etape"]) + 1):
        lignes.append(f"\n{nom_du_jour(jour, date_depart).capitalize()}")
        du_jour = [e for e in evenements if numero_jour(e[0]) == jour]
        lignes += [f"  {heure_seule(minute)}  {texte}" for minute, texte in du_jour]
        if not du_jour:
            lignes.append(f"  Journée libre à {ville_actuelle}")
        if jour in nuits:
            ville, texte, _ = nuits[jour]
            lignes.append(f"  Nuit : {texte}")
            if ville is not None:
                ville_actuelle = ville
    return lignes


def sejours(planning: list[EtapePlanning], date_depart: Optional[date] = None) -> list[str]:
    """Séjours à l'hôtel : ville, nombre de nuits, jours d'arrivée et de départ."""
    lignes = ["\nVos séjours :"]
    for etape in planning[1:]:
        if etape["nuits_hotel"] > 0:
            arrivee, depart = numero_jour(etape["heure_check_in"]), numero_jour(etape["fin_etape"])
            pluriel = "s" if etape["nuits_hotel"] > 1 else ""
            lignes.append(f"  {etape['ville']} : {etape['nuits_hotel']} nuit{pluriel}, du "
                          f"{nom_du_jour(arrivee, date_depart)} au {nom_du_jour(depart, date_depart)} "
                          f"— {etape['hotel']}")
    return lignes


def points_a_savoir(planning: list[EtapePlanning]) -> list[str]:
    """Arrivées serrées, retards, frontières, conduite de nuit, train le lendemain."""
    points = []
    for etape in planning[1:]:
        trajet = f"{etape['ville_precedente']} → {etape['ville']}"
        if etape["serree"]:
            points.append(f"Arrivée serrée à {etape['ville']} : {etape['conseil_serree']}.")
        if not etape["check_in_ok"]:
            points.append(f"Arrivée en retard à {etape['ville']} : prévenez l'hôtel.")
        if etape["frontiere"]:
            points.append(f"{trajet} : passage de frontière, prévoyez {ESTIMATION_FRONTIERE}.")
        if etape["conduite_de_nuit"]:
            points.append(f"{trajet} : conduite de nuit, soyez prudent.")
        if etape.get("train_lendemain"):
            points.append(etape["train_lendemain"] + ".")
    return points


def message_imprevus(solution: Solution, sans_imprevu: Optional[Solution]) -> list[str]:
    """Explique les imprévus restants et pourquoi un ordre sans imprévu n'a pas été retenu."""
    imprevus = compter_imprevus(solution.planning)
    if imprevus == 0:
        return []
    lignes = [f"\n{imprevus} imprévu(s) : alerte(s) de check-in ou nuit(s) supplémentaire(s)."]
    if sans_imprevu is None:
        lignes.append("Aucun ordre ne permet de les éviter.")
    else:
        villes = " → ".join(d["ville"] for d in sans_imprevu.route)
        lignes.append(f"Un ordre sans imprévu existe ({villes}), mais il ajoute "
                      f"{formater_minutes(sans_imprevu.temps - solution.temps)} de trajet : "
                      f"le programme préfère cette solution.")
    return lignes


def ordre_conseille(solution: Solution) -> str:
    """Villes dans l'ordre, avec le mode quand ce n'est pas le véhicule du voyageur."""
    etapes = [solution.route[0]["ville"]] + [
        etape["ville"] + ("" if etape["mode"] in VEHICULES else f" ({libelle_mode(etape['info'])})")
        for etape in solution.planning[1:]]
    return " → ".join(etapes)


def resultat(solution: Solution, sans_imprevu: Optional[Solution], date_depart: Optional[date] = None,
             approche: bool = False) -> list[str]:
    """Le résultat complet : résumé, séjours, points à savoir, programme, imprévus."""
    _, nuits = rassembler(solution.planning)
    types = [type_nuit for _, _, type_nuit in nuits.values()]
    lignes = titre("VOTRE ITINÉRAIRE ROADTRIP")
    lignes += [f"\nOrdre conseillé : {ordre_conseille(solution)}",
               f"Temps de trajet total : {formater_minutes(solution.temps)}",
               f"Fin du voyage : {minutes_en_jour_heure(solution.fin, date_depart)}",
               f"Nuits : {types.count('réservée')} prévue(s) à l'hôtel "
               f"(dont {nuits_avec_hotel(solution.planning)} avec un hôtel choisi), {types.count('supplémentaire')} "
               f"supplémentaire(s), {types.count('à trouver')} à trouver, {types.count('transport')} en transport"]
    if approche:
        lignes.append("(Plus de 8 étapes : ordre trouvé par recherche rapide, très bon mais pas garanti optimal.)")
    lignes += sejours(solution.planning, date_depart)
    points = points_a_savoir(solution.planning)
    if points:
        lignes += ["\nÀ savoir :"] + ["  - " + point for point in points]
    lignes += programme(solution.planning, date_depart)
    lignes += message_imprevus(solution, sans_imprevu)
    return lignes


def details(planning: list[EtapePlanning], date_depart: Optional[date] = None) -> list[str]:
    """Détail des trajets (départ souhaité, départ retenu, arrivée, check-in)."""
    def quand(minutes: int) -> str:
        """Jour et heure."""
        return minutes_en_jour_heure(minutes, date_depart)

    lignes = ["\n--- DÉTAIL DES TRAJETS ---"]
    for etape in planning[1:]:
        lignes.append(f"\n{etape['ville_precedente']} → {etape['ville']} : {decrire_mode(etape['info'])}")
        lignes.append(f"  Départ souhaité : {quand(etape['depart_souhaite'])}")
        horaires = etape["horaires"]
        if horaires is not None:
            lignes.append(f"  Arrivée initiale : {quand(horaires['arrivee_initiale'])} "
                          f"({horaires['statut_initial']} pour le check-in)")
            if not horaires["possible"]:
                lignes.append("  AVERTISSEMENT : aucune heure de départ ne permet d'arriver pendant le check-in.")
                if etape["nuit_supplementaire"]:
                    lignes.append("  Solution appliquée : une nuit de plus avant de partir.")
        lignes.append(f"  Départ retenu : {quand(etape['heure_depart_trajet'])}")
        lignes.append(f"  Arrivée : {quand(etape['heure_arrivee'])}")
        if etape["statut"] == "passage":
            lignes.append(f"  {'Fin du voyage' if etape['fin'] else 'Simple passage'}.")
        else:
            lignes.append(f"  Check-in : {quand(etape['heure_check_in'])} ({etape['statut']})")
    return lignes


def resume_carte(carte: Carte, date_depart: Optional[date] = None) -> dict[str, Any]:
    """Les chiffres d'un itinéraire proposé : temps de trajet, fin, nuits, modes utilisés."""
    assert carte.solution is not None
    planning = carte.solution.planning
    _, nuits = rassembler(planning)
    modes: dict[str, int] = {}
    for etape in planning[1:]:
        mode = "voiture" if etape["mode"] in VEHICULES else etape["mode"]
        modes[mode] = modes.get(mode, 0) + 1
    return {"titre": carte.titre, "ordre": ordre_conseille(carte.solution),
            "temps": formater_minutes(carte.solution.temps),
            "fin": minutes_en_jour_heure(carte.solution.fin, date_depart),
            "nuits_a_trouver": sum(1 for _, _, t in nuits.values() if t == "à trouver"),
            "modes": modes, "trop_longs": carte.trop_longs,
            "voiture": any(etape["mode"] in VEHICULES for etape in planning[1:])}


def cartes(propositions: list[Carte], date_depart: Optional[date] = None) -> list[str]:
    """Les itinéraires proposés, numérotés, pour que le voyageur en choisisse un."""
    lignes = titre("ITINÉRAIRES PROPOSÉS")
    for numero, carte in enumerate(propositions, 1):
        r = resume_carte(carte, date_depart)
        modes = ", ".join(f"{mode} ×{n}" for mode, n in r["modes"].items())
        lignes += [f"\n{numero}. {r['titre']} : {r['ordre']}",
                   f"   {r['temps']} de trajet ({modes}) ; fin du voyage : {r['fin']}"]
        if r["nuits_a_trouver"]:
            lignes.append(f"   {r['nuits_a_trouver']} nuit(s) à trouver en route")
        if r["trop_longs"]:
            lignes.append(f"   {r['trop_longs']} trajet(s) au-delà de votre durée de sécurité : "
                          "une étape ou un autre mode vous sera proposé")
    return lignes
