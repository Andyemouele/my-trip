"""Horaires d'une étape selon le check-in de l'hôtel (cahier des charges)."""

from __future__ import annotations

from typing import Any, Optional

from .config import AVANCE_TOLEREE, HEURE_REVEIL, MINUTES_PAR_JOUR
from .temps import debut_du_jour, heure_en_minutes


def fenetre_check_in(moment: int, debut_check_in: str, fin_check_in: str) -> tuple[int, int]:
    """Ouverture et fermeture du check-in le jour de "moment" (en minutes)."""
    jour = debut_du_jour(moment)
    return jour + heure_en_minutes(debut_check_in), jour + heure_en_minutes(fin_check_in)


def statut_arrivee(arrivee: int, ouverture: int, fermeture: int) -> str:
    """Compare une heure d'arrivée à la plage de check-in.


    Renvoie "trop tôt", "en avance" (accepté, au plus AVANCE_TOLEREE minutes), "conforme" ou "trop tard".
    """
    if arrivee < ouverture - AVANCE_TOLEREE:
        return "trop tôt"
    if arrivee < ouverture:
        return "en avance"     # acceptée : on attend au plus AVANCE_TOLEREE minutes
    if arrivee <= fermeture:
        return "conforme"
    return "trop tard"


def calculer_horaires(depart_souhaite: int, duree_trajet: int, debut_check_in: str,
                      fin_check_in: str, depart_au_plus_tot: int) -> dict[str, Any]:
    """Départ et arrivée d'une étape selon le check-in.


    Toutes les heures sont en minutes depuis minuit du jour 1. On ne propose jamais de partir
    avant ``depart_au_plus_tot``. Si aucun départ ne convient, aucun horaire invalide n'est
    donné : ``possible`` vaut False et ``solution_lendemain`` propose de partir le lendemain.
    """
    arrivee_initiale = depart_souhaite + duree_trajet
    ouverture, fermeture = fenetre_check_in(arrivee_initiale, debut_check_in, fin_check_in)
    statut_initial = statut_arrivee(arrivee_initiale, ouverture, fermeture)

    if statut_initial in ("conforme", "en avance"):
        depart_recommande = depart_souhaite
    elif statut_initial == "trop tôt":
        # On part plus tard pour arriver pile à l'ouverture.
        depart_recommande = ouverture - duree_trajet
    else:
        # On part plus tôt pour arriver à l'ouverture, sans partir trop tôt.
        depart_recommande = max(ouverture - duree_trajet, depart_au_plus_tot)

    arrivee_prevue = depart_recommande + duree_trajet

    if arrivee_prevue <= fermeture:
        return {
            "possible": True,
            "arrivee_initiale": arrivee_initiale,
            "statut_initial": statut_initial,
            "depart_recommande": depart_recommande,
            "arrivee_prevue": arrivee_prevue,
            "solution_lendemain": None,
        }

    # Aucun départ ne convient : on ne donne PAS d'horaire invalide.
    # Solution proposée : partir le lendemain pour arriver à l'ouverture.
    lendemain_reveil = debut_du_jour(ouverture) + MINUTES_PAR_JOUR + HEURE_REVEIL
    depart_lendemain: Optional[int] = max(ouverture + MINUTES_PAR_JOUR - duree_trajet, lendemain_reveil)
    if max(ouverture + MINUTES_PAR_JOUR - duree_trajet, lendemain_reveil) + duree_trajet \
            > fermeture + MINUTES_PAR_JOUR:
        depart_lendemain = None

    return {
        "possible": False,
        "arrivee_initiale": arrivee_initiale,
        "statut_initial": statut_initial,
        "depart_recommande": None,
        "arrivee_prevue": None,
        "solution_lendemain": depart_lendemain,
    }
