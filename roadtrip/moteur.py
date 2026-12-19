"""Moteur de l'assistant : il organise le voyage SANS lire le clavier ni afficher quoi que ce soit.

À chaque appel, ``prochaine_etape(voyage)`` renvoie :

- une ``Question`` si une décision du voyageur est nécessaire (trajet trop long, autre mode
  de transport plus adapté, attente de plus de 3 h au check-in) ;
- un ``Resultat`` quand tout est décidé ;
- ``Impossible`` si les données ne permettent aucun voyage.

L'interface (terminal ou page web) affiche la question, puis enregistre la réponse avec
``appliquer()`` (ou ``ajouter_etape()`` pour une ville étape) et rappelle ``prochaine_etape()``.
Le calcul est déterministe : mêmes données et mêmes décisions donnent le même voyage.
"""

from __future__ import annotations

from typing import Optional, Union

from .config import DESTINATIONS_MAX_EXACT, GAIN_MIN_AUTRE_MODE
from .modeles import (
    Decisions,
    Destination,
    EtapePlanning,
    Impossible,
    InfoTrajet,
    Option,
    Question,
    Resultat,
    Solution,
    Voyage,
)
from .optimisation import optimiser_route, trajets_trop_longs
from .planning import construire_planning
from .scenarios import modes_du_scenario
from .temps import formater_minutes, heure_seule
from .transports import (
    alternatives,
    avec_article,
    cle_paire,
    decrire_mode,
    duree_moitie,
    infos_trajet,
    message_sans_liaison,
    options_autres_modes,
    temps_de_visite_perdu,
    villes_etapes_possibles,
)

Etape = Union[Question, Resultat, Impossible]


def nouvelles_decisions() -> Decisions:
    """Aucune décision prise : à mettre dans ``voyage["decisions"]`` avant le calcul."""
    return {"modes": {}, "refus": set(), "attente": {}, "retirees": [], "liens": []}


def question_trajet_trop_long(ville_a: str, ville_b: str, info: InfoTrajet,
                              voyage: Voyage) -> Union[Question, Impossible]:
    """Trajet au-delà de la durée de sécurité : ville étape, autre mode ou retrait d'une ville."""
    preferences, decisions = voyage["preferences"], voyage["decisions"]
    lignes = [f"\n{ville_a} → {ville_b} : {formater_minutes(info['conduite'])} de route, au-delà de votre "
              f"durée de sécurité en {preferences['mode']} ({formater_minutes(preferences['duree_securite'])})."]
    noms = [d["ville"] for d in voyage["destinations"]]
    options: list[Option] = []
    exclues = noms + [voyage["ville_depart"]] + decisions["retirees"]    # jamais une ville retirée
    etapes = villes_etapes_possibles(ville_a, ville_b, preferences, exclues)
    if etapes:
        noms_etapes = []
        for ville in etapes:                       # préciser si une moitié se fait en avion ou en train
            moities = (duree_moitie(ville_a, ville, preferences), duree_moitie(ville, ville_b, preferences))
            avec_autre_mode = any(m is not None and m[0] != "route" for m in moities)
            noms_etapes.append(ville + (" + autre transport" if avec_autre_mode else ""))
        options.append(Option(f"Ajouter une étape intermédiaire ({', '.join(noms_etapes)})", "etape", etapes))
    for alternative, info_alt in options_autres_modes(ville_a, ville_b, preferences):
        options.append(Option(f"Prendre {avec_article(decrire_mode(info_alt))}", "mode", alternative))
    for ville in (ville_b, ville_a):
        if ville in noms and len(noms) > 1 and ville != voyage["fin"]:
            options.append(Option(f"Retirer {ville} du voyage", "retirer", ville))
            break
    if not options:
        return Impossible(lignes + ["Aucune solution dans les données de la maquette "
                                    "(pas de ville étape ni d'autre transport)."])
    return Question("trajet_trop_long", lignes, "Votre choix : ", options, cle_paire(ville_a, ville_b),
                    {"ville_a": ville_a, "ville_b": ville_b})


def question_autre_mode(route: list[Destination], voyage: Voyage) -> Optional[Question]:
    """Premier trajet où un autre mode fait gagner au moins 2 h de visite (jamais imposé)."""
    preferences, decisions = voyage["preferences"], voyage["decisions"]
    for k in range(len(route) - 1):
        ville_a, ville_b = route[k]["ville"], route[k + 1]["ville"]
        cle = cle_paire(ville_a, ville_b)
        if cle in decisions["modes"] or cle in decisions["refus"]:
            continue
        options = options_autres_modes(ville_a, ville_b, preferences)
        info_vehicule = infos_trajet(ville_a, ville_b, preferences, {})
        if not options or info_vehicule is None:
            continue
        alternative, info_alt = options[0]
        gain = temps_de_visite_perdu(info_vehicule) - temps_de_visite_perdu(info_alt)
        if gain < GAIN_MIN_AUTRE_MODE:
            continue
        lignes = [f"\n{ville_a} → {ville_b} : en {decrire_mode(info_vehicule)}.",
                  f"En {decrire_mode(info_alt)}.",
                  f"Vous gagneriez environ {formater_minutes(gain)} de visite."]
        return Question("autre_mode", lignes, f"Prendre {avec_article(alternative['mode'])} pour ce trajet ?",
                        [Option("Oui", "oui", alternative), Option("Non", "non")], cle)
    return None


def question_attente(planning: list[EtapePlanning], voyage: Voyage) -> Optional[Question]:
    """Attente de plus de 3 h au check-in : partir plus tard (A) ou visiter avant le check-in (B)."""
    for numero, etape in enumerate(planning[1:], start=1):
        cle = cle_paire(etape["ville_precedente"], etape["ville"])
        if etape["attente"] is None or cle in voyage["decisions"]["attente"]:
            continue
        attente = etape["attente"]
        profiter = "hôtel jusqu'au check-out, repas, visite" if planning[numero - 1].get("hotel") \
            else "repas, visite"
        lignes = [f"\n{etape['ville_precedente']} → {etape['ville']} : si vous partez à "
                  f"{heure_seule(attente['plus_tot'])}, vous arrivez plus de 3 h avant le check-in."]
        options = [Option(f"Partir plus tard, à {heure_seule(attente['plus_tard'])} : profiter de "
                          f"{etape['ville_precedente']} ({profiter}).", "plus tard"),
                   Option(f"Partir à {heure_seule(attente['plus_tot'])} : visiter {etape['ville']} "
                          f"avant le check-in.", "plus tôt")]
        return Question("attente", lignes, "Votre choix (A ou B) : ", options, cle)
    return None


def appliquer(voyage: Voyage, question: Question, option: Option) -> None:
    """Enregistre la réponse du voyageur (sauf une ville étape : voir ``ajouter_etape``)."""
    decisions = voyage["decisions"]
    if option.action in ("mode", "oui"):
        decisions["modes"][question.cle] = option.valeur
    elif option.action == "non":
        decisions["refus"].add(question.cle)
    elif option.action == "retirer":
        voyage["destinations"] = [d for d in voyage["destinations"] if d["ville"] != option.valeur]
        decisions["retirees"].append(option.valeur)
        decisions["liens"] = [lien for lien in decisions["liens"] if option.valeur not in lien]
    elif option.action in ("plus tard", "plus tôt"):
        decisions["attente"][question.cle] = option.action
    else:
        raise ValueError("Une ville étape s'ajoute avec ajouter_etape().")


def ajouter_etape(voyage: Voyage, destination: Destination, question: Optional[Question] = None) -> None:
    """Ajoute la ville étape choisie, avec ses nuits et son hôtel.

    Si le trajet coupé était imposé (A puis B), la ville étape s'insère dans la chaîne : A, étape, B.
    """
    voyage["destinations"].append(destination)
    if question is None:
        return
    liens, ville = voyage["decisions"]["liens"], destination["ville"]
    for a, b in list(liens):
        if cle_paire(a, b) == question.cle:
            liens.remove((a, b))
            liens += [(a, ville), (ville, b)]


def prochaine_etape(voyage: Voyage) -> Etape:
    """Question suivante à poser au voyageur, ou le voyage organisé."""
    preferences, decisions = voyage["preferences"], voyage["decisions"]
    depart, destinations, fin, heure = (voyage["ville_depart"], voyage["destinations"], voyage["fin"],
                                        voyage["heure"])
    scenario = voyage.get("scenario")
    modes = modes_du_scenario(voyage, scenario)          # itinéraire choisi parmi les cartes
    # Les choix d'attente ne servent qu'à la fin : l'ordre est choisi sans eux.
    meilleur, sans_imprevu = optimiser_route(depart, destinations, fin, heure, preferences, modes, {},
                                               liens=decisions["liens"])
    if meilleur is None:
        sans_limite, _ = optimiser_route(depart, destinations, fin, heure, preferences, modes, {},
                                         respecter_limite=False, liens=decisions["liens"])
        if sans_limite is None:
            villes = [depart] + [d["ville"] for d in destinations] + ([fin] if fin else [])
            return Impossible(["\nImpossible de calculer une route avec les données disponibles.",
                               message_sans_liaison(villes)])
        # On traite d'abord un trajet trop long qui a une solution (autre mode ou ville étape).
        longs = trajets_trop_longs(sans_limite.route, preferences, modes)
        if longs:
            noms = [d["ville"] for d in destinations] + [depart]
            longs.sort(key=lambda t: not (alternatives(t[0], t[1])
                                          or villes_etapes_possibles(t[0], t[1], preferences, noms)))
            ville_a, ville_b, info = longs[0]
            return question_trajet_trop_long(ville_a, ville_b, info, voyage)
        # Plus de 8 étapes : la recherche rapide a trouvé un ordre sans trajet trop long au second essai.
        meilleur = sans_limite

    if preferences["proposer_mode"] and scenario is None:      # avec les cartes, les modes sont déjà proposés
        question = question_autre_mode(meilleur.route, voyage)
        if question is not None:
            return question
    if preferences["attente"] == "demander":
        question = question_attente(meilleur.planning, voyage)
        if question is not None:
            return question
        if any(etape.get("attente") for etape in meilleur.planning[1:]):
            planning = construire_planning(meilleur.route, heure, preferences, modes, decisions["attente"])
            if planning is not None:
                meilleur = Solution(meilleur.score, planning[-1]["fin_etape"], meilleur.route, meilleur.temps,
                                    planning)
    return Resultat(meilleur, sans_imprevu, approche=len(destinations) > DESTINATIONS_MAX_EXACT)
