"""Données du projet, chargées depuis les fichiers JSON du dossier ``donnees/``.

Les données ne sont plus écrites dans le code : pour mettre à jour un temps de route,
un vol ou les horaires SNCF, on modifie le fichier JSON, sans toucher au programme.

Les dictionnaires ci-dessous sont remplis au chargement du module. Seul le module
``api`` (recherche en ligne) peut y ajouter une ville.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .config import BUS_DE_NUIT_DES, BUS_DEPART_NUIT, BUS_LENTEUR, BUS_MAX_ROUTE, CORRESPONDANCE, TEMPS_EN_PLUS
from .modeles import Transport

DOSSIER = Path(__file__).resolve().parent / "donnees"


def charger_json(nom: str) -> Any:
    """Lit un fichier JSON du dossier ``donnees/``."""
    with open(DOSSIER / nom, encoding="utf-8") as fichier:
        return json.load(fichier)


def charger_routes() -> dict[tuple[str, str], int]:
    """Transforme les matrices de ``routes.json`` en dictionnaire {(départ, arrivée): minutes}."""
    temps: dict[tuple[str, str], int] = {}
    for zone in charger_json("routes.json")["zones"]:
        villes = zone["villes"]
        for i, depart in enumerate(villes):
            for j, arrivee in enumerate(villes):
                if i != j:
                    temps[(depart, arrivee)] = zone["minutes"][i][j]
    return temps


def charger_routes_estimees() -> set[tuple[str, str]]:
    """Trajets en voiture dont le temps est estimé (pas encore mesuré par OSRM)."""
    estimees: set[tuple[str, str]] = set()
    for zone in charger_json("routes.json")["zones"]:
        mesurees = set(zone.get("villes_mesurees", zone["villes"]))
        estimees |= {(a, b) for a in zone["villes"] for b in zone["villes"]
                     if a != b and not (a in mesurees and b in mesurees)}
    return estimees


def charger_transports(routes: dict[tuple[str, str], int]) -> dict[tuple[str, str], list[Transport]]:
    """Regroupe les autres modes de transport par paire de villes, et ajoute les bus estimés.

    Un bus est estimé d'après la route (25 % plus lent, + 15 min) quand aucun car réel n'est
    connu et que la route fait 14 h au plus. Au-delà de 8 h, c'est un bus de nuit (départ 21:00).
    """
    transports: dict[tuple[str, str], list[Transport]] = {}
    for trajet in charger_json("transports.json")["trajets"]:
        alternative: Transport = {k: v for k, v in trajet.items() if k not in ("de", "a")}  # type: ignore[assignment]
        if trajet.get("modes"):
            alternative["sens"] = trajet["de"]                   # « bus + bateau » se lit depuis « de »
        transports.setdefault((trajet["de"], trajet["a"]), []).append(alternative)
    for (a, b), minutes in routes.items():
        connus = transports.get((a, b), []) + transports.get((b, a), [])
        if a < b and minutes <= BUS_MAX_ROUTE and not any(t["mode"].startswith("bus") for t in connus):
            duree = 5 * round((minutes * BUS_LENTEUR + 15) / 5)
            bus: Transport = {"mode": "bus", "duree": duree, "estimation": True}
            if duree > BUS_DE_NUIT_DES:
                bus = {"mode": "bus de nuit", "duree": duree, "depart": BUS_DEPART_NUIT, "estimation": True}
            transports.setdefault((a, b), []).append(bus)
    return transports


ORDRE_DES_MODES = ["avion", "bateau", "train", "train de nuit", "bus", "bus de nuit"]
ROUTE_SANS_DETOUR = 9 * 60      # au-delà, seule la route relie deux villes : on cherche aussi une correspondance


def ajouter_correspondances(transports: dict[tuple[str, str], list[Transport]],
                            routes: dict[tuple[str, str], int], passes: int = 3) -> int:
    """Relie les villes sans liaison directe (ou par plus de 9 h de route seulement) par une correspondance.

    Exemple : Paris et Koh Phi Phi (pas de vol, île sans aéroport) sont reliés par l'avion
    jusqu'à Phuket, puis le bateau. Pour chaque paire sans aucune liaison, on cherche la ville
    de correspondance qui donne le trajet le plus court (temps d'accès compris, plus
    ``CORRESPONDANCE`` minutes pour changer) ; trois passes permettent jusqu'à trois correspondances
    (Lyon → Paris → Bangkok → Chiang Mai → Pai). Le mode affiché est le principal : l'avion s'il y en
    a un, sinon le bateau, puis le train et le bus. Renvoie le nombre de trajets ajoutés.
    """
    reels: dict[tuple[str, str], tuple[int, str]] = {}          # meilleure liaison directe, par paire triée
    etapes: dict[tuple[str, str], list[str]] = {}               # modes successifs de chaque liaison
    for (a, b), liste in transports.items():
        for t in liste:
            lien = (t["duree"] + TEMPS_EN_PLUS[t["mode"]], t["mode"])
            cle = (min(a, b), max(a, b))
            if cle not in reels or lien < reels[cle]:
                reels[cle] = lien
                modes = list(t.get("modes") or [t["mode"]])
                etapes[cle] = modes if t.get("sens", a) == cle[0] else modes[::-1]
    for (a, b), minutes in routes.items():
        cle = (min(a, b), max(a, b))
        if cle not in reels or (minutes, "route") < reels[cle]:
            reels[cle] = (minutes, "route")
            etapes[cle] = ["bus"]                               # sans voiture : la route se fait en bus
    composes: dict[tuple[str, str], tuple[int, str, str]] = {}  # (porte à porte, mode, ville de correspondance)

    def orientees(x: str, y: str) -> list[str]:
        """Modes successifs de x vers y (les liaisons sont rangées de la plus petite ville à l'autre)."""
        modes = etapes[(min(x, y), max(x, y))]
        return modes if x < y else modes[::-1]
    for _ in range(passes):
        voisins: dict[str, dict[str, tuple[int, str]]] = {}
        for (a, b), lien in list(reels.items()) + [(cle, c[:2]) for cle, c in composes.items()]:
            for x, y in ((a, b), (b, a)):
                if y not in voisins.setdefault(x, {}) or lien < voisins[x][y]:
                    voisins[x][y] = lien
        for a, liens in voisins.items():
            for c, (d1, m1) in liens.items():
                for b, (d2, m2) in voisins[c].items():
                    if b <= a:
                        continue
                    direct = reels.get((a, b))
                    if direct is not None and (direct[1] != "route" or direct[0] <= ROUTE_SANS_DETOUR):
                        continue
                    modes = [m for m in (m1, m2) if m != "route"]
                    if not modes:                     # deux routes à la suite : c'est déjà la route
                        continue
                    total = d1 + CORRESPONDANCE + d2
                    if (a, b) not in composes or total < composes[(a, b)][0]:
                        composes[(a, b)] = (total, min(modes, key=ORDRE_DES_MODES.index), c)
                        suite = orientees(a, c) + orientees(c, b)
                        etapes[(a, b)] = [m for i, m in enumerate(suite) if i == 0 or m != suite[i - 1]]
    for (a, b), (total, mode, via) in composes.items():
        transports.setdefault((a, b), []).append(
            {"mode": mode, "duree": total - TEMPS_EN_PLUS[mode], "estimation": True, "via": via,
             "modes": etapes[(a, b)], "sens": a})
    return len(composes)


def charger_trains() -> dict[tuple[str, str], list[tuple[int, int, str]]]:
    """Horaires réels SNCF : {(départ, arrivée): [(heure de départ, durée, type), …]}."""
    trains = charger_json("trains_sncf.json")["trains"]
    resultat: dict[tuple[str, str], list[tuple[int, int, str]]] = {}
    for cle, liste in trains.items():
        depart, arrivee = cle.split("|")
        resultat[(depart, arrivee)] = [(t[0], t[1], t[2]) for t in liste]
    return resultat


temps_trajet: dict[tuple[str, str], int] = charger_routes()
routes_estimees: set[tuple[str, str]] = charger_routes_estimees()
pays_des_villes: dict[str, str] = charger_json("pays.json")
autres_transports: dict[tuple[str, str], list[Transport]] = charger_transports(temps_trajet)
correspondances: int = ajouter_correspondances(autres_transports, temps_trajet)
trains_reels: dict[tuple[str, str], list[tuple[int, int, str]]] = charger_trains()
alias_villes: dict[str, str] = charger_json("alias.json")
regions_villes: dict[str, str] = {
    nom: v["region"] for nom, v in charger_json("villes.json")["villes"].items() if "region" in v}
grands_aeroports: set[str] = {nom for nom, v in charger_json("villes.json")["villes"].items() if v["aeroport"] == 2}
coordonnees_villes: dict[str, tuple[float, float]] = {
    nom: (v["lat"], v["lon"]) for nom, v in charger_json("villes.json")["villes"].items()}


def villes_connues() -> list[str]:
    """Villes disponibles, triées (calculées à chaque appel : une ville ajoutée en ligne y figure).

    Une ville sans route (une île : Cebu, Jeju…) en fait partie : on y va en avion ou en train.
    """
    return sorted(pays_des_villes)
