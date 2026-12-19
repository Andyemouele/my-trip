"""Modes de transport : voiture, avion, train, train de nuit et trains réels SNCF."""

from __future__ import annotations

from typing import Optional

from .config import ATTENTE_MAX, ETAPES_MAX_PROPOSEES, MARGE_FIN_TRAJET, MINUTES_PAR_JOUR, TEMPS_EN_PLUS
from .donnees import (
    autres_transports,
    grands_aeroports,
    pays_des_villes,
    routes_estimees,
    temps_trajet,
    trains_reels,
    villes_connues,
)
from .modeles import Destination, InfoTrajet, Preferences, Train, Transport
from .temps import debut_du_jour, formater_minutes, heure_en_minutes, heure_seule


def cle_paire(ville_a: str, ville_b: str) -> tuple[str, str]:
    """Même clé dans les deux sens : ("Bangkok", "Phuket") = ("Phuket", "Bangkok")."""
    premiere, seconde = sorted((ville_a, ville_b))
    return premiere, seconde


def alternatives(ville_a: str, ville_b: str) -> list[Transport]:
    """Autres modes de transport connus entre deux villes.

    Un mode connu dans un seul sens vaut pour les deux ; s'il est connu dans les deux sens,
    on garde celui du sens demandé.
    """
    directs = autres_transports.get((ville_a, ville_b), [])
    modes = {t["mode"] for t in directs}
    return directs + [t for t in autres_transports.get((ville_b, ville_a), []) if t["mode"] not in modes]


def modes_disponibles(ville_a: str, ville_b: str) -> list[str]:
    """Modes connus pour un trajet : "vehicule" s'il existe une route, puis avion, train…"""
    modes = ["vehicule"] if (ville_a, ville_b) in temps_trajet else []
    for alternative in alternatives(ville_a, ville_b):
        if alternative["mode"] not in modes:
            modes.append(alternative["mode"])
    return modes


def infos_trajet(ville_a: str, ville_b: str, preferences: Preferences,
                 modes_choisis: dict[tuple[str, str], Transport]) -> Optional[InfoTrajet]:
    """Décrit le trajet a -> b avec le mode retenu, ou None si aucune donnée."""
    choix = modes_choisis.get(cle_paire(ville_a, ville_b))
    billet = (choix or {}).get("billets", {}).get(f"{ville_a}|{ville_b}")
    if choix is not None:
        duree = billet["duree"] if billet else choix["duree"]    # billet réservé pour ce sens : horaire et durée fixés
        return {"mode": choix["mode"], "a_bord": duree, "duree": duree + TEMPS_EN_PLUS[choix["mode"]],
                "conduite": 0, "nb_pauses": 0, "depart_fixe": billet["depart"] if billet else choix.get("depart"),
                "de_nuit": "nuit" in choix["mode"], "estimation": False if billet else choix.get("estimation", False),
                "reserve": billet is not None, **({"via": choix["via"]} if choix.get("via") else {}),
                **({"modes": list(choix["modes"]) if choix.get("sens", ville_a) == ville_a else choix["modes"][::-1]}
                   if choix.get("modes") else {})}

    conduite = temps_trajet.get((ville_a, ville_b))
    if conduite is None:
        autres = alternatives(ville_a, ville_b)            # pas de route (île, autre pays) : le plus rapide
        if not autres:
            return None
        plus_rapide = min(autres, key=lambda a: a["duree"] + TEMPS_EN_PLUS[a["mode"]])
        return infos_trajet(ville_a, ville_b, preferences, {cle_paire(ville_a, ville_b): plus_rapide})
    pauses = preferences["nb_pauses"]
    return {"mode": preferences["mode"], "a_bord": conduite,
            "duree": conduite + pauses * preferences["duree_pause"],
            "conduite": conduite, "nb_pauses": pauses, "depart_fixe": None, "de_nuit": False,
            "estimation": (ville_a, ville_b) in routes_estimees}


def limite_conduite(preferences: Preferences) -> int:
    """Durée maximale d'un trajet conduit : durée de sécurité + marge d'une heure."""
    return preferences["duree_securite"] + MARGE_FIN_TRAJET


def trajet_trop_long(info: InfoTrajet, preferences: Preferences) -> bool:
    """Seuls les trajets conduits par le voyageur sont limités."""
    return info["conduite"] > limite_conduite(preferences)


def temps_de_visite_perdu(info: InfoTrajet) -> int:
    """Un trajet de nuit ne prend pas de temps de visite ; sinon, toute la durée porte à porte."""
    return 0 if info["de_nuit"] else info["duree"]


def options_autres_modes(ville_a: str, ville_b: str, preferences: Preferences) -> list[tuple[Transport, InfoTrajet]]:
    """Autres modes possibles : trains et avions d'abord, puis bus ; chacun du moins coûteux en temps
    de visite au plus coûteux (un bus, surtout de nuit, est moins reposant et sa durée est estimée).
    """
    options = []
    for alternative in alternatives(ville_a, ville_b):
        info = infos_trajet(ville_a, ville_b, preferences, {cle_paire(ville_a, ville_b): alternative})
        if info is not None:
            options.append((alternative, info))
    return sorted(options, key=lambda option: (option[0]["mode"].startswith("bus"), temps_de_visite_perdu(option[1])))


def avec_article(mode: str) -> str:
    """Nom du mode avec son article : "avion" -> "l'avion", "moto" -> "la moto"."""
    if mode[0] in "aeiouy":
        return "l'" + mode
    return ("la " if mode == "moto" else "le ") + mode


def libelle_mode(info: InfoTrajet) -> str:
    """Nom du mode pour le voyageur : « avion », ou « avion + bateau » pour un trajet combiné."""
    return " + ".join(info.get("modes") or [info["mode"]])


def decrire_mode(info: InfoTrajet) -> str:
    """Description d'un trajet pour le voyageur ("voiture (4 h 40 de trajet)", "TGV inOui de 11:00…")."""
    if info.get("reserve"):
        depart = (info["depart_fixe"] or 0) + TEMPS_EN_PLUS[info["mode"]]
        return (f"{info['mode']} de {heure_seule(depart)}, arrivée {heure_seule(depart + info['a_bord'])} "
                f"(billet réservé ; temps d'accès compté : {formater_minutes(TEMPS_EN_PLUS[info['mode']])})")
    if info["de_nuit"]:
        return (f"{info['mode']} ({formater_minutes(info['a_bord'])} à bord, départ vers "
                f"{heure_seule(info['depart_fixe'] or 0)}) : aucune journée de visite perdue")
    if info["conduite"]:
        estimee = ", durée estimée" if info.get("estimation") else ""
        return f"{info['mode']} ({formater_minutes(info['duree'])} de trajet{estimee})"
    if info.get("train"):
        t = info["train"]
        return (f"{t['type']} de {heure_seule(t['depart'])}, arrivée {heure_seule(t['depart'] + t['duree'])} "
                f"({formater_minutes(t['duree'])} à bord, horaires SNCF ; soyez à la gare 30 min avant)")
    estimee = ", durée estimée" if info.get("estimation") else ""
    if info.get("via"):
        return (f"{libelle_mode(info)} avec correspondance à {info['via']} (environ {formater_minutes(info['duree'])} "
                f"porte à porte, correspondance comprise{estimee})")
    return (f"{libelle_mode(info)} ({formater_minutes(info['a_bord'])} à bord, environ "
            f"{formater_minutes(info['duree'])} porte à porte{estimee})")


def duree_moitie(ville_a: str, ville_b: str, preferences: Preferences) -> Optional[tuple[str, int]]:
    """Durée d'une moitié de trajet et façon de la faire.


    ("route", minutes) si elle respecte la durée de sécurité, sinon ("autre mode", minutes porte à porte)
    s'il existe un vol ou un train, sinon None.
    """
    route = temps_trajet.get((ville_a, ville_b))
    if route is None:
        return None
    if route <= limite_conduite(preferences):
        return ("route", route)
    autres = alternatives(ville_a, ville_b)
    if autres:
        return ("autre mode", min(a["duree"] + TEMPS_EN_PLUS[a["mode"]] for a in autres))
    return None


def villes_etapes_possibles(ville_a: str, ville_b: str, preferences: Preferences,
                            villes_exclues: list[str]) -> list[str]:
    """Villes où couper un trajet trop long (3 au plus, les plus directes d'abord).


    Trois cas : les deux moitiés se font par la route ; une moitié par la route et l'autre en
    avion, en train ou en bus (Malacca -> Kuala Lumpur en voiture, puis l'avion pour Bangkok) ;
    ou deux trajets sans voiture, si l'étape est un grand aéroport (Hat Yai -> Bangkok -> Hanoï).
    La ville doit être sur le chemin : le détour en temps de route ne dépasse pas 30 %.
    À égalité, une ville du même pays passe avant une ville d'un autre pays.
    """
    direct = temps_trajet.get((ville_a, ville_b))
    candidats: list[tuple[bool, bool, int, str]] = []
    pays = {pays_des_villes.get(ville_a), pays_des_villes.get(ville_b)}
    for ville in villes_connues():
        if ville in (ville_a, ville_b) or ville in villes_exclues:
            continue
        aller, suite = duree_moitie(ville_a, ville, preferences), duree_moitie(ville, ville_b, preferences)
        if aller is None or suite is None:
            continue
        par_la_route = aller[0] == "route" and suite[0] == "route"
        detour = temps_trajet[(ville_a, ville)] + temps_trajet[(ville, ville_b)]
        if direct is not None and detour > 1.3 * direct:
            continue
        if not par_la_route and "route" not in (aller[0], suite[0]) and ville not in grands_aeroports:
            continue                      # deux vols : seulement par un grand aéroport (Bangkok, Hanoï…)
        candidats.append((not par_la_route, pays_des_villes.get(ville) not in pays, aller[1] + suite[1], ville))
    candidats.sort()                      # par la route, puis dans le même pays, puis la plus rapide
    return [ville for _, _, _, ville in candidats[:ETAPES_MAX_PROPOSEES]]


def change_de_pays(ville_a: str, ville_b: str) -> bool:
    """Vrai si le trajet passe une frontière."""
    pays_a, pays_b = pays_des_villes.get(ville_a), pays_des_villes.get(ville_b)
    return pays_a is not None and pays_b is not None and pays_a != pays_b


def calculer_temps_route(route: list[Destination]) -> Optional[int]:
    """Temps de route en voiture d'un ordre de villes (None si un trajet manque)."""
    total = 0
    for i in range(len(route) - 1):
        duree = temps_trajet.get((route[i]["ville"], route[i + 1]["ville"]))
        if duree is None:
            return None
        total += duree
    return total


def choisir_train(ville_a: str, ville_b: str, heure_libre: int,
                  check_in_debut: Optional[str]) -> Optional[Train]:
    """Train réel (horaires SNCF) à prendre quand on est libre de partir à ``heure_libre``.


    Le premier dont l'arrivée ne tombe pas plus de 3 h avant le check-in, sinon le premier
    possible ; s'il n'y en a plus ce jour-là, un train du lendemain (``lendemain`` vaut True).
    """
    trains = trains_reels.get((ville_a, ville_b))
    if not trains:
        return None
    marge = TEMPS_EN_PLUS["train"]                 # temps pour rejoindre la gare
    for decalage, jour in enumerate((debut_du_jour(heure_libre), debut_du_jour(heure_libre) + MINUTES_PAR_JOUR)):
        possibles = [(jour + depart, duree, type_train) for depart, duree, type_train in trains
                     if jour + depart - marge >= heure_libre]
        if not possibles:
            continue
        bons = possibles
        if check_in_debut is not None:
            bons = [t for t in possibles if t[0] + t[1] >= debut_du_jour(t[0] + t[1])
                    + heure_en_minutes(check_in_debut) - ATTENTE_MAX] or possibles
        depart, duree, type_train = bons[0]
        dernier = max(d for d, _, _ in trains)
        return {"depart": depart, "duree": duree, "type": type_train, "lendemain": decalage == 1,
                "dernier": dernier}
    return None


def message_sans_liaison(villes: list[str]) -> str:
    """Explique pourquoi aucun itinéraire n'existe : les villes qu'aucun trajet connu ne relie aux autres."""
    connues = [v for v in dict.fromkeys(villes) if v]
    isolees = [v for v in connues
               if not any((v, w) in temps_trajet or alternatives(v, w) for w in connues if w != v)]
    if isolees:
        return (f"Aucun trajet connu ne relie {', '.join(isolees)} aux autres villes de votre voyage "
                "(ni route, ni train, ni vol, ni bateau dans les données). Retirez cette ville ou "
                "choisissez-en une autre.")
    return "Aucun ordre de visite ne permet de relier toutes les villes de votre voyage avec les trajets connus."
