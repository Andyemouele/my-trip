"""Construire le planning d'un ordre de visite : départs, trajets, check-in, nuits, événements.

``construire_planning()`` enchaîne les étapes ; chaque partie du calcul est une fonction
courte, que l'on peut lire et tester séparément :

1. ``nuit_apres_passage()``   : trop tard pour repartir après un simple passage ;
2. ``adapter_au_train()``     : choix d'un train réel (horaires SNCF) ;
3. ``choisir_depart()``       : heure de départ selon le check-in de l'hôtel suivant ;
4. ``evenements_du_trajet()`` : check-out, départ, pauses, frontière, conduite de nuit, arrivée ;
5. ``sejour()``               : check-in et nuits à l'hôtel, ou visite d'un simple passage.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from .config import (
    ATTENTE_MAX,
    ESTIMATION_FRONTIERE,
    HEURE_COUCHER,
    HEURE_DEBUT_VISITE,
    HEURE_DEPART_HOTEL,
    HEURE_DERNIER_DEPART,
    HEURE_FIN_VISITE,
    HEURE_REVEIL,
    MARGE_FIN_TRAJET,
    MARGE_SECURITE_CHECK_IN,
    MINUTES_PAR_JOUR,
    TEMPS_EN_PLUS,
    VEHICULES,
)
from .donnees import pays_des_villes
from .horaires import calculer_horaires, fenetre_check_in, statut_arrivee
from .modeles import Destination, EtapePlanning, Evenement, InfoTrajet, Nuit, Preferences, Transport
from .temps import (
    debut_du_jour,
    faire_activite,
    formater_duree,
    formater_minutes,
    heure_en_minutes,
    heure_seule,
    numero_jour,
    ramener_dans_plage,
)
from .transports import change_de_pays, choisir_train, cle_paire, decrire_mode, infos_trajet


@dataclass
class Horloge:
    """Où en est le voyageur : le moment présent et l'heure la plus tôt où il peut repartir."""

    actuelle: int
    au_plus_tot: int


def placer_dans_la_journee(depart: int, info: InfoTrajet, preferences: Preferences) -> int:
    """Heure de départ possible pour ce trajet.

    Horaire fixe (train de nuit, train réel) : cet horaire, le jour même ou le lendemain.
    Voiture avec conduite de nuit acceptée : tout de suite. Sinon : le trajet doit tenir
    entre 06:00 et 22:00 (+ 1 h de marge).
    """
    depart_fixe = info.get("depart_fixe")
    if depart_fixe is not None:
        depart_du_jour = debut_du_jour(depart) + depart_fixe
        return depart_du_jour if depart_du_jour >= depart else depart_du_jour + MINUTES_PAR_JOUR
    if info["conduite"] > 0 and preferences["conduite_nuit"]:
        return depart
    possible = ramener_dans_plage(depart, HEURE_REVEIL, HEURE_COUCHER)
    if possible + info["duree"] > debut_du_jour(possible) + HEURE_COUCHER + MARGE_FIN_TRAJET:
        possible = debut_du_jour(possible) + MINUTES_PAR_JOUR + HEURE_REVEIL
    return possible


def nuit_avant_depart(i: int, precedente: Destination, jour: int) -> Nuit:
    """Nuit passée dans la ville précédente parce que le départ a lieu le lendemain."""
    if i == 1:                     # ville de départ : souvent chez soi, la nuit n'est pas « à trouver »
        return (jour, precedente["ville"], f"à {precedente['ville']}, avant le départ "
                f"(hébergement à prévoir si vous n'y habitez pas)", "départ")
    if precedente.get("hotel"):
        return (jour, precedente["ville"], f"nuit supplémentaire à {precedente['ville']}, "
                f"{precedente['hotel']} (à prolonger)", "supplémentaire")
    return (jour, precedente["ville"], f"à {precedente['ville']} (hébergement à trouver)", "à trouver")


def nuit_apres_passage(i: int, precedente: Destination, horloge: Horloge, nuit_ok: bool) -> list[Nuit]:
    """Après un simple passage, trop tard pour repartir (après 18:00) : on dort sur place."""
    if i > 1 and precedente["nuits"] == 0 and not nuit_ok \
            and horloge.actuelle % MINUTES_PAR_JOUR >= HEURE_DERNIER_DEPART:
        nuit = nuit_avant_depart(i, precedente, numero_jour(horloge.actuelle))
        horloge.actuelle = debut_du_jour(horloge.actuelle) + MINUTES_PAR_JOUR + HEURE_DEPART_HOTEL
        horloge.au_plus_tot = debut_du_jour(horloge.actuelle) + HEURE_REVEIL
        return [nuit]
    return []


def adapter_au_train(info: InfoTrajet, precedente: Destination, destination: Destination,
                     heure_libre: int) -> tuple[InfoTrajet, Optional[str]]:
    """Remplace la durée moyenne d'un train par un train réel, et prévient s'il faut partir le lendemain."""
    if info["mode"] != "train" or info.get("reserve"):
        return info, None
    train = choisir_train(precedente["ville"], destination["ville"], heure_libre,
                          destination.get("check_in_debut"))
    if train is None:
        return info, None
    info = {**info, "a_bord": train["duree"], "duree": train["duree"] + TEMPS_EN_PLUS["train"],
            "depart_fixe": (train["depart"] - TEMPS_EN_PLUS["train"]) % MINUTES_PAR_JOUR, "train": train}
    if not train["lendemain"]:
        return info, None
    message = (f"{precedente['ville']} → {destination['ville']} : plus de train direct ce "
               f"jour-là (le dernier part à {heure_seule(train['dernier'])}, il faut être à la gare "
               f"30 min avant). Départ le lendemain avec le {train['type']} de "
               f"{heure_seule(train['depart'])} : une nuit de plus à {precedente['ville']}")
    return info, message


def choisir_depart(info: InfoTrajet, destination: Destination, horloge: Horloge, preferences: Preferences,
                   choix_attente: dict[tuple[str, str], str], cle: tuple[str, str]) -> dict[str, Any]:
    """Heure de départ retenue selon le check-in de l'hôtel suivant (``calculer_horaires``).

    Une attente de plus de 3 h donne deux possibilités : partir plus tard (choix par défaut)
    ou arriver plus tôt pour visiter avant le check-in. Si aucun départ ne convient, on part
    le lendemain (une nuit de plus) ou au plus tôt (retard minimal).
    """
    nuit_ok = preferences["conduite_nuit"]
    depart_souhaite = placer_dans_la_journee(horloge.actuelle, info, preferences)
    if numero_jour(depart_souhaite) > numero_jour(horloge.actuelle):
        horloge.au_plus_tot = debut_du_jour(depart_souhaite) + (0 if nuit_ok else HEURE_REVEIL)

    horaires, attente = None, None
    depart_retenu, nuit_supplementaire = depart_souhaite, False
    check_in_debut, check_in_fin = destination.get("check_in_debut"), destination.get("check_in_fin")
    if destination["nuits"] > 0 and info.get("depart_fixe") is None \
            and check_in_debut is not None and check_in_fin is not None:
        horaires = calculer_horaires(depart_souhaite, info["duree"], check_in_debut, check_in_fin,
                                     horloge.au_plus_tot)
        if horaires["possible"]:
            depart_retenu = horaires["depart_recommande"]
            if horaires["statut_initial"] == "trop tôt" and depart_retenu - depart_souhaite > ATTENTE_MAX:
                choix = choix_attente.get(cle, "plus tôt" if preferences["attente"] == "plus tôt"
                                          else "plus tard")
                attente = {"plus_tard": depart_retenu, "plus_tot": depart_souhaite, "choix": choix}
                if choix == "plus tôt":
                    depart_retenu = depart_souhaite
        elif horaires["solution_lendemain"] is not None:
            depart_retenu = horaires["solution_lendemain"]     # solution appliquée : une nuit de plus
            nuit_supplementaire = True
        else:
            depart_retenu = horloge.au_plus_tot                 # on part au plus tôt : retard minimal
    return {"depart_souhaite": depart_souhaite, "depart_retenu": depart_retenu, "horaires": horaires,
            "attente": attente, "nuit_supplementaire": nuit_supplementaire}


def evenements_du_trajet(i: int, precedente: Destination, destination: Destination, info: InfoTrajet,
                         depart: int, preferences: Preferences, mode_precedent: Optional[str],
                         evenements: list[Evenement]) -> dict[str, Any]:
    """Événements du trajet (check-out, départ, véhicule, pauses, frontière, conduite de nuit, arrivée)."""
    heure_arrivee = depart + info["duree"]
    nuits: list[Nuit] = []
    if i > 1 and precedente.get("hotel") and precedente.get("check_out"):
        check_out = debut_du_jour(depart) + heure_en_minutes(precedente["check_out"])  # type: ignore[arg-type]
        evenements.append((min(check_out, depart), f"Check-out : {precedente['hotel']}"))
        if depart - check_out >= 60:
            evenements.append((check_out, f"Temps libre à {precedente['ville']} (repas, visite) "
                                          f"jusqu'au départ"))
    evenements.append((depart, f"Départ de {precedente['ville']} vers {destination['ville']} "
                               f"— {decrire_mode(info)}"))
    if info["conduite"] == 0 and mode_precedent in VEHICULES:
        evenements.append((depart, f"Votre {preferences['mode']} : si elle est louée, à rendre à "
                                   f"{precedente['ville']} (ou à reprendre à {destination['ville']})"))
    for k in range(1, info["nb_pauses"] + 1):
        moment = depart + round(k * info["conduite"] / (info["nb_pauses"] + 1)) \
            + (k - 1) * preferences["duree_pause"]
        evenements.append((moment, f"Pause repos ({preferences['duree_pause']} min)"))
    # Frontière par la route seulement (en avion ou en train, les formalités sont comptées ailleurs).
    frontiere = info["conduite"] > 0 and change_de_pays(precedente["ville"], destination["ville"])
    if frontiere:
        evenements.append((depart + info["duree"] // 2,
                           f"Passage de la frontière {pays_des_villes[precedente['ville']]}–"
                           f"{pays_des_villes[destination['ville']]} : prévoyez {ESTIMATION_FRONTIERE}"))
    conduite_de_nuit = info["conduite"] > 0 and (
        depart % MINUTES_PAR_JOUR < HEURE_REVEIL or heure_arrivee > debut_du_jour(depart) + HEURE_COUCHER)
    if conduite_de_nuit:
        evenements.append((depart, "Conduite de nuit : soyez prudent, arrêtez-vous en cas de fatigue"))
    if numero_jour(heure_arrivee) > numero_jour(depart):
        texte = (f"dans le {info['mode']} {precedente['ville']} → {destination['ville']}"
                 if info["de_nuit"] else f"en route vers {destination['ville']} (trajet de nuit)")
        nuits.append((numero_jour(depart), None, texte, "transport"))
    evenements.append((heure_arrivee, f"Arrivée à {destination['ville']}"
                                      + (" — fin du roadtrip" if destination.get("fin") else "")))
    return {"heure_arrivee": heure_arrivee, "frontiere": frontiere, "conduite_de_nuit": conduite_de_nuit,
            "nuits": nuits}


def message_check_in(destination: Destination, info: InfoTrajet, heure_arrivee: int, horloge: Horloge,
                     statut: str, heure_check_in: int, fermeture: int, retard: int) -> tuple[str, bool, Optional[str]]:
    """Texte du check-in, avec l'avance, le retard ou une arrivée serrée (moins de 30 min de marge)."""
    texte = f"Check-in : {destination['hotel']}"
    serree, conseil_serree = False, None
    if statut == "en avance":
        texte += f" (vous arrivez {heure_check_in - heure_arrivee} min en avance)"
    if statut == "trop tard":
        texte += f" — ALERTE : {formater_minutes(retard)} de retard, prévenez l'hôtel"
    if statut == "conforme" and fermeture - heure_arrivee < MARGE_SECURITE_CHECK_IN:
        serree = True
        depart_conseille = fermeture - MARGE_SECURITE_CHECK_IN - info["duree"]
        conseil_serree = (f"partez avant {heure_seule(depart_conseille)} pour garder "
                          f"{MARGE_SECURITE_CHECK_IN} min de marge"
                          if depart_conseille >= horloge.au_plus_tot and info.get("depart_fixe") is None
                          else "prévenez l'hôtel de votre heure d'arrivée")
        texte += f" — arrivée serrée : {fermeture - heure_arrivee} min avant la fermeture, {conseil_serree}"
    return texte, serree, conseil_serree


def sejour(destination: Destination, info: InfoTrajet, heure_arrivee: int, horloge: Horloge,
           nuit_ok: bool, evenements: list[Evenement], nuits: list[Nuit]) -> dict[str, Any]:
    """Check-in et nuits réservées à l'hôtel, ou visite d'un simple passage. Met l'horloge à jour."""
    resultat: dict[str, Any] = {"serree": False, "conseil_serree": None}
    if destination["nuits"] > 0:
        ouverture, fermeture = fenetre_check_in(heure_arrivee, destination["check_in_debut"],  # type: ignore[arg-type]
                                                destination["check_in_fin"])  # type: ignore[arg-type]
        statut = statut_arrivee(heure_arrivee, ouverture, fermeture)
        heure_check_in = ouverture if statut in ("trop tôt", "en avance") else heure_arrivee
        retard = heure_arrivee - fermeture if statut == "trop tard" else 0
        if statut == "trop tôt":
            evenements.append((heure_arrivee, f"Visite de {destination['ville']} avant le check-in "
                                              f"(dépôt des bagages à l'hôtel si possible)"))
        texte, serree, conseil = message_check_in(destination, info, heure_arrivee, horloge, statut,
                                                  heure_check_in, fermeture, retard)
        evenements.append((heure_check_in, texte))
        jour_arrivee = numero_jour(heure_check_in)
        for n in range(destination["nuits"]):
            nuits.append((jour_arrivee + n, destination["ville"],
                          f"{destination['hotel']}, à {destination['ville']}", "réservée"))
        jour_depart = jour_arrivee + destination["nuits"]
        heure_check_out = heure_en_minutes(destination["check_out"])  # type: ignore[arg-type]
        fin_etape = jour_depart * MINUTES_PAR_JOUR + min(HEURE_DEPART_HOTEL, heure_check_out)
        horloge.au_plus_tot = jour_depart * MINUTES_PAR_JOUR + (0 if nuit_ok else HEURE_REVEIL)
        resultat.update(statut=statut, heure_check_in=heure_check_in, retard=retard, serree=serree,
                        conseil_serree=conseil)
    else:
        visite = round(destination["temps_visite"] * 60)
        fin_etape = faire_activite(heure_arrivee, visite)
        if visite > 0:
            debut_visite = ramener_dans_plage(heure_arrivee, HEURE_DEBUT_VISITE, HEURE_FIN_VISITE)
            evenements.append((debut_visite, f"Visite de {destination['ville']} "
                                             f"({formater_duree(destination['temps_visite'])})"))
        for jour in range(numero_jour(heure_arrivee), numero_jour(fin_etape)):
            nuits.append((jour, destination["ville"],
                          f"à {destination['ville']} (hébergement à trouver)", "à trouver"))
        horloge.au_plus_tot = fin_etape
        resultat.update(statut="passage", heure_check_in=None, retard=0)
    horloge.actuelle = fin_etape
    resultat["fin_etape"] = fin_etape
    return resultat


def nuits_avant_trajet(i: int, precedente: Destination, maintenant: int, depart: int) -> list[Nuit]:
    """Nuits passées dans la ville précédente parce que le départ a lieu un jour suivant."""
    return [nuit_avant_depart(i, precedente, jour) for jour in range(numero_jour(maintenant), numero_jour(depart))]


def etape_planning(precedente: Destination, destination: Destination, info: InfoTrajet, depart: dict[str, Any],
                   trajet: dict[str, Any], arrivee: dict[str, Any], nuit_supplementaire: bool,
                   train_lendemain: Optional[str], nuits: list[Nuit], evenements: list[Evenement]) -> EtapePlanning:
    """Rassemble tout ce qui a été calculé pour une étape (lu par l'affichage et la page web)."""
    return {
        "ville": destination["ville"], "ville_precedente": precedente["ville"],
        "hotel": destination.get("hotel"), "nuits_hotel": destination["nuits"],
        "check_out": destination.get("check_out"), "depart": False, "fin": destination.get("fin", False),
        "mode": info["mode"], "info": info, "depart_souhaite": depart["depart_souhaite"],
        "heure_depart_trajet": depart["depart_retenu"], "trajet": info["duree"], "horaires": depart["horaires"],
        "attente": depart["attente"], "nuit_supplementaire": nuit_supplementaire,
        "heure_arrivee": trajet["heure_arrivee"], "heure_check_in": arrivee["heure_check_in"],
        "statut": arrivee["statut"], "check_in_ok": arrivee["statut"] != "trop tard",
        "retard": arrivee["retard"], "serree": arrivee["serree"], "conseil_serree": arrivee["conseil_serree"],
        "frontiere": trajet["frontiere"], "conduite_de_nuit": trajet["conduite_de_nuit"],
        "train_lendemain": train_lendemain, "temps_visite": destination.get("temps_visite", 0),
        "fin_etape": arrivee["fin_etape"], "nuits": nuits, "evenements": evenements,
    }


def construire_planning(route: list[Destination], heure_depart: str, preferences: Preferences,
                        modes_choisis: Optional[dict[tuple[str, str], Transport]] = None,
                        choix_attente: Optional[dict[tuple[str, str], str]] = None
                        ) -> Optional[list[EtapePlanning]]:
    """Planning complet d'un ordre de visite, ou None si un trajet manque dans les données.

    ``route[0]`` est la ville de départ (sans hôtel) ; ``route[1:]`` les étapes dans l'ordre
    (la dernière peut être la ville d'arrivée du voyage, sans hôtel).
    """
    modes_choisis = modes_choisis or {}
    choix_attente = choix_attente or {}
    nuit_ok = preferences["conduite_nuit"]
    heure_demandee = heure_en_minutes(heure_depart)
    horloge = Horloge(heure_demandee, debut_du_jour(heure_demandee) + (0 if nuit_ok else HEURE_REVEIL))
    planning: list[EtapePlanning] = [{
        "ville": route[0]["ville"], "depart": True, "fin_etape": heure_demandee, "statut": "départ",
        "check_in_ok": True, "nuit_supplementaire": False, "nuits": [], "evenements": []}]

    for i in range(1, len(route)):
        precedente, destination = route[i - 1], route[i]
        info = infos_trajet(precedente["ville"], destination["ville"], preferences, modes_choisis)
        if info is None:
            return None
        cle = cle_paire(precedente["ville"], destination["ville"])
        evenements: list[Evenement] = []
        nuits = nuit_apres_passage(i, precedente, horloge, nuit_ok)
        info, train_lendemain = adapter_au_train(info, precedente, destination, horloge.actuelle)
        depart = choisir_depart(info, destination, horloge, preferences, choix_attente, cle)
        depart_retenu, nuit_supplementaire = depart["depart_retenu"], depart["nuit_supplementaire"]

        nuits += nuits_avant_trajet(i, precedente, horloge.actuelle, depart_retenu)
        nuit_supplementaire = nuit_supplementaire or any(n[3] == "supplémentaire" for n in nuits)
        if i == 1 and numero_jour(depart_retenu) > numero_jour(heure_demandee) and not nuit_supplementaire:
            raison = ("plus de train direct ce soir" if train_lendemain
                      else "pas de route la nuit" if info["conduite"]
                      else "l'heure de départ est calculée pour arriver pendant le check-in")
            evenements.append((heure_demandee, f"Départ reporté au lendemain : {raison}"))

        trajet = evenements_du_trajet(i, precedente, destination, info, depart_retenu, preferences,
                                      planning[-1].get("mode"), evenements)
        nuits += trajet["nuits"]
        arrivee = sejour(destination, info, trajet["heure_arrivee"], horloge, nuit_ok, evenements, nuits)
        planning.append(etape_planning(precedente, destination, info, depart, trajet, arrivee,
                                       nuit_supplementaire, train_lendemain, nuits, evenements))

    derniere = planning[-1]
    if not derniere["fin"]:
        texte_fin = (f"Check-out : {derniere['hotel']} — fin du roadtrip" if derniere["hotel"]
                     else "Fin du roadtrip")
        derniere["evenements"].append((derniere["fin_etape"], texte_fin))
    return planning


def compter_alertes(planning: list[EtapePlanning]) -> int:
    """Nombre d'arrivées après la fermeture du check-in."""
    return sum(1 for etape in planning if not etape["check_in_ok"])


def compter_imprevus(planning: list[EtapePlanning]) -> int:
    """Imprévus : arrivées après la fermeture du check-in et nuits supplémentaires à l'hôtel."""
    return compter_alertes(planning) + sum(1 for etape in planning if etape["nuit_supplementaire"])
