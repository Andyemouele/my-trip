"""Mode « je connais seulement le pays » : proposer des villes et répartir les nuits.

Le voyageur donne un pays, un nombre total de nuits, un rythme et ses goûts (plages,
culture, nature…). L'assistant choisit les villes une à une, autant que les nuits le
permettent, en donnant à chacune une note (``note_ville``) :

- 3 points par goût du voyageur que la ville partage (étiquettes « gouts » de ``villes.json``) ;
- 2 points pour une ville incontournable, 1 pour une ville conseillée ;
- moins 1 point par tranche de 800 km jusqu'à la ville déjà choisie la plus proche (ou la
  ville d'arrivée) : les villes proposées restent groupées, pour éviter les grands détours.

Une ville n'est retenue que si elle partage au moins un goût du voyageur (ou, sans goût
indiqué, si elle est incontournable ou conseillée) : les nuits qui restent vont aux villes
déjà choisies plutôt qu'à une ville qui ne lui correspond pas. Puis il répartit les nuits. Le voyage part de la
grande ville d'arrivée du pays (son principal aéroport) et y revient : ses nuits sont placées
à la fin du voyage. Ensuite, c'est le parcours habituel : le voyageur modifie la liste s'il
le veut, puis l'assistant propose ses trois itinéraires.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional

from .donnees import charger_json

GOUTS = {"plage": "plages et îles", "culture": "culture et histoire", "nature": "nature et randonnée",
         "gastronomie": "gastronomie", "fete": "vie nocturne", "ville": "grandes villes et shopping",
         "calme": "calme et détente", "famille": "en famille"}
POINTS_PAR_GOUT, KM_PAR_POINT = 3, 800
RYTHMES = {"tranquille": 1.4, "équilibré": 1.0, "intense": 0.7}   # nuits conseillées × ce coefficient
ARRIVEES = {"France": "Paris", "Vietnam": "Hanoï", "Thaïlande": "Bangkok", "Japon": "Tokyo", "Indonésie": "Denpasar",
            "Malaisie": "Kuala Lumpur", "Chine": "Pékin", "Corée du Sud": "Séoul", "Taïwan": "Taipei",
            "Philippines": "Manille", "Cambodge": "Phnom Penh", "Laos": "Vientiane"}
VILLES = charger_json("villes.json")["villes"]


@dataclass
class Proposition:
    """Villes proposées pour un pays : ville d'arrivée, puis (ville, nuits) dans l'ordre de préférence."""

    pays: str
    ville_depart: str
    villes: list[tuple[str, int]]


def pays_proposables() -> list[str]:
    """Pays pour lesquels l'assistant sait conseiller des villes (deux villes au moins)."""
    compte: dict[str, int] = {}
    for v in VILLES.values():
        if "popularite" in v:
            compte[v["pays"]] = compte.get(v["pays"], 0) + 1
    return sorted(pays for pays, n in compte.items() if n >= 2)


def nuits_conseillees(ville: str) -> int:
    """Séjour habituel dans une ville (2 nuits si la ville n'est pas renseignée)."""
    return int(VILLES.get(ville, {}).get("nuits_conseillees", 2))


def repartir_nuits(villes: list[str], total: int, rythme: str = "équilibré") -> list[int]:
    """Répartit ``total`` nuits entre les villes, en proportion des nuits conseillées (1 nuit au moins chacune).

    Partage proportionnel, puis méthode du plus fort reste : la somme fait exactement ``total``
    (si ``total`` ≥ nombre de villes).
    """
    if not villes:
        return []
    poids = [nuits_conseillees(v) * RYTHMES.get(rythme, 1.0) for v in villes]
    total = max(total, len(villes))
    parts = [p / sum(poids) * total for p in poids]
    nuits = [max(1, int(part)) for part in parts]
    while sum(nuits) > total:                               # le minimum d'une nuit a fait déborder
        i = max(range(len(nuits)), key=lambda k: nuits[k] - parts[k])
        nuits[i] -= 1
    ordre = sorted(range(len(villes)), key=lambda i: parts[i] - nuits[i], reverse=True)
    for i in ordre[:total - sum(nuits)]:                    # plus forts restes
        nuits[i] += 1
    return nuits


def ville_d_arrivee(pays: str) -> str:
    """Grande ville d'arrivée du pays : celle des vols internationaux, sinon le grand aéroport le plus conseillé."""
    if pays in ARRIVEES:
        return ARRIVEES[pays]
    villes = [(v["aeroport"] != 2, v["popularite"], -v["nuits_conseillees"], nom)
              for nom, v in VILLES.items() if v["pays"] == pays and "popularite" in v]
    return str(min(villes)[3])


def distance_km(ville_a: str, ville_b: str) -> float:
    """Distance à vol d'oiseau entre deux villes (formule de haversine)."""
    a, b = VILLES[ville_a], VILLES[ville_b]
    la1, lo1, la2, lo2 = map(math.radians, (a["lat"], a["lon"], b["lat"], b["lon"]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(h))


def note_ville(ville: str, gouts: list[str], deja: list[str]) -> float:
    """Note d'une ville pour ce voyageur : goûts partagés, popularité, proximité des villes déjà choisies."""
    infos = VILLES[ville]
    note = float(POINTS_PAR_GOUT * len(set(gouts) & set(infos.get("gouts", []))) + 3 - int(infos["popularite"]))
    if deja:
        note -= min(distance_km(ville, autre) for autre in deja) / KM_PAR_POINT
    return note


def convient(ville: str, gouts: list[str]) -> bool:
    """La ville partage un goût du voyageur ; sans goût indiqué, elle est incontournable ou conseillée."""
    infos = VILLES[ville]
    if gouts:
        return bool(set(gouts) & set(infos.get("gouts", [])))
    return int(infos["popularite"]) <= 2


def proposer_villes(pays: str, nuits: int, rythme: str = "équilibré", gouts: Optional[list[str]] = None) -> Proposition:
    """Les villes du pays les mieux notées pour ce voyageur, qui tiennent dans ``nuits`` nuits, avec leurs nuits.

    Rythme tranquille : moins de villes, plus de nuits dans chacune ; intense : l'inverse.
    """
    gouts = [g for g in (gouts or []) if g in GOUTS]
    coefficient = RYTHMES.get(rythme, 1.0)
    depart = ville_d_arrivee(pays)
    restantes = [nom for nom, v in VILLES.items() if v["pays"] == pays and "popularite" in v]
    choisies: list[str] = []
    utilisees = 0.0
    while restantes:
        meilleure = max(sorted(restantes), key=lambda v: (note_ville(v, gouts, choisies or [depart]),
                                                         nuits_conseillees(v)))
        restantes.remove(meilleure)
        if not convient(meilleure, gouts):
            continue                                        # ne correspond pas au voyageur
        besoin = max(1.0, nuits_conseillees(meilleure) * coefficient)
        if choisies and utilisees + besoin > nuits:
            continue
        choisies.append(meilleure)
        utilisees += besoin
    if depart in choisies:                                  # ses nuits à la fin du voyage
        choisies.remove(depart)
        choisies.append(depart)
    return Proposition(pays, depart, list(zip(choisies, repartir_nuits(choisies, nuits, rythme), strict=True)))


def raison(ville: str, gouts: list[str]) -> str:
    """Pourquoi la ville est proposée : les goûts partagés, sinon sa popularité."""
    communs = [GOUTS[g] for g in gouts if g in VILLES[ville].get("gouts", [])]
    if communs:
        return ", ".join(communs)
    return "incontournable" if int(VILLES[ville]["popularite"]) == 1 else "ville conseillée"


def remplacant(pays: str, villes: list[str], ville: str, gouts: Optional[list[str]] = None) -> Optional[str]:
    """Meilleure autre ville du pays pour remplacer ``ville`` (pas déjà dans le voyage), ou None."""
    gouts = gouts or []
    autres = [v for v in villes if v != ville]
    candidates = [v for v, infos in VILLES.items() if infos["pays"] == pays and v not in villes
                  and v != ville_d_arrivee(pays)]
    adaptees = [v for v in candidates if convient(v, gouts)] or candidates
    if not adaptees:
        return None
    return str(max(adaptees, key=lambda v: note_ville(v, gouts, autres or [ville_d_arrivee(pays)])))
