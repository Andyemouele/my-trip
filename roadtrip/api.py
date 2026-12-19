"""Module API (facultatif) : ajouter une ville absente des données.

Services gratuits issus d'OpenStreetMap :

- Nominatim trouve la ville (coordonnées et pays) ;
- OSRM calcule les temps de route vers les villes connues du même pays
  (ou openrouteservice si une clé gratuite ``ORS_API_KEY`` est fournie).

Règles d'usage respectées : une requête par seconde au plus vers Nominatim, une
identification de l'application, la mention d'OpenStreetMap et un cache des résultats
dans un fichier (une ville n'est demandée qu'une fois). Plan B : si un service ne
répond pas, les fonctions renvoient None et l'assistant continue avec ses données.
"""

from __future__ import annotations

import json
import math
import os
import time
import unicodedata
import urllib.parse
import urllib.request
from typing import Any, Optional

from .config import charger_env

APPLICATION = "AssistantRoadtripEtudiant/1.0 (projet etudiant CNAM)"
URL_NOMINATIM = "https://nominatim.openstreetmap.org/search"
URL_OSRM = "https://router.project-osrm.org/table/v1/driving/"
URL_ORS = "https://api.openrouteservice.org/v2/matrix/driving-car"
charger_env()                                    # clé facultative lue dans .env (jamais dans le code)
CLE_ORS = os.environ.get("ORS_API_KEY")          # facultatif : clé gratuite openrouteservice
FICHIER_CACHE = os.environ.get("ROADTRIP_CACHE", os.path.join(os.getcwd(), "cache_api.json"))
DELAI_NOMINATIM = 1.0                            # secondes entre deux requêtes Nominatim
DELAI_MAX_REPONSE = 10                           # secondes avant d'abandonner une requête
MENTION = "Données © les contributeurs d'OpenStreetMap (Nominatim, OSRM)."

# Vols estimés pour les villes ajoutées : pas de service de vols gratuit,
# donc une estimation à partir de la distance (vitesse moyenne et temps au sol).
VITESSE_AVION_KMH = 750
TEMPS_AU_SOL_AVION = 30                          # décollage, roulage, atterrissage (minutes)
DISTANCE_MIN_AVION_KM = 500                      # en dessous, l'avion n'a pas de sens

Point = tuple[float, float]                      # (latitude, longitude)
ETAT: dict[str, Any] = {"cache": None, "derniere_requete": 0.0}   # état du module, sans variable globale



def charger_cache() -> dict[str, dict[str, Any]]:
    """Cache des villes et des trajets déjà demandés (lu une seule fois sur le disque)."""
    cache: Optional[dict[str, dict[str, Any]]] = ETAT["cache"]
    if cache is None:
        try:
            with open(FICHIER_CACHE, encoding="utf-8") as f:
                cache = json.load(f)
        except (OSError, ValueError):
            cache = None
        cache = cache if isinstance(cache, dict) else {}
        cache.setdefault("villes", {})
        cache.setdefault("trajets", {})
        ETAT["cache"] = cache
    return cache


def enregistrer_cache() -> None:
    """Écrit le cache sur le disque (sans erreur si c'est impossible : le cache est un bonus)."""
    try:
        with open(FICHIER_CACHE, "w", encoding="utf-8") as f:
            json.dump(charger_cache(), f, ensure_ascii=False, indent=1)
    except OSError:
        pass                                     # le cache est un bonus, pas une obligation



def lire_json(url: str, donnees: Optional[dict[str, Any]] = None,
              entetes: Optional[dict[str, str]] = None) -> Any:
    """Réponse JSON du service, ou None s'il ne répond pas (plan B)."""
    tous_entetes = {"User-Agent": APPLICATION, "Accept-Language": "fr"}
    tous_entetes.update(entetes or {})
    corps = json.dumps(donnees).encode() if donnees is not None else None
    requete = urllib.request.Request(url, data=corps, headers=tous_entetes)
    try:
        with urllib.request.urlopen(requete, timeout=DELAI_MAX_REPONSE) as reponse:
            return json.loads(reponse.read().decode("utf-8"))
    except (OSError, ValueError):
        return None


def geocoder(nom: str) -> Optional[dict[str, Any]]:
    """« Nice » donne {"nom": "Nice", "lat": 43.70, "lon": 7.27, "pays": "France"}, ou None."""
    cle = nom.strip().lower()
    cache = charger_cache()["villes"]
    if cle in cache:
        return None if cache[cle].get("introuvable") else cache[cle]
    attente = DELAI_NOMINATIM - (time.monotonic() - ETAT["derniere_requete"])
    if attente > 0:
        time.sleep(attente)
    parametres = urllib.parse.urlencode({"q": nom, "format": "jsonv2", "limit": 1,
                                         "addressdetails": 1, "featureType": "city"})
    reponse = lire_json(f"{URL_NOMINATIM}?{parametres}")
    ETAT["derniere_requete"] = time.monotonic()
    if reponse == []:                            # réponse vide : lieu inconnu, gardé pour ne pas redemander
        cache[cle] = {"introuvable": True}
        enregistrer_cache()
        return None
    if not reponse:                              # service indisponible : on pourra réessayer plus tard
        return None
    lieu = reponse[0]
    adresse = lieu.get("address", {})
    ville = {"nom": adresse.get("city") or adresse.get("town") or adresse.get("village") or lieu.get("name") or nom,
             "lat": float(lieu["lat"]), "lon": float(lieu["lon"]), "pays": adresse.get("country")}
    cache[cle] = ville
    enregistrer_cache()
    return ville


def matrice_temps(points: list[Point]) -> Optional[list[list[Optional[int]]]]:
    """Temps de route (minutes) entre tous les points, ou None."""
    if CLE_ORS:
        reponse = lire_json(URL_ORS, {"locations": [[lon, lat] for lat, lon in points],
                                      "metrics": ["duration"]},
                            {"Authorization": CLE_ORS, "Content-Type": "application/json"})
    else:
        coordonnees = ";".join(f"{lon:.5f},{lat:.5f}" for lat, lon in points)
        reponse = lire_json(f"{URL_OSRM}{coordonnees}?annotations=duration")
    if not reponse or reponse.get("durations") is None or len(reponse["durations"]) != len(points):
        return None
    return [[None if s is None else round(s / 60) for s in ligne] for ligne in reponse["durations"]]



def distance_km(a: Point, b: Point) -> float:
    """Distance à vol d'oiseau (formule de haversine)."""
    lat1, lon1, lat2, lon2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(h))


def estimer_vol(a: Point, b: Point) -> Optional[int]:
    """Durée à bord estimée (30 min au sol + distance à 750 km/h), ou None sous 500 km."""
    km = distance_km(a, b)
    if km < DISTANCE_MIN_AVION_KM:
        return None
    return round((TEMPS_AU_SOL_AVION + km / VITESSE_AVION_KMH * 60) / 5) * 5



def sans_accents(texte: str) -> str:
    """Minuscules sans accents."""
    decompose = unicodedata.normalize("NFD", texte.lower())
    return "".join(c for c in decompose if unicodedata.category(c) != "Mn")


def zone_du_pays(pays_api: str, zones: set[str]) -> Optional[str]:
    """« États-Unis d'Amérique » (Nominatim) donne « États-Unis (Ouest) » (zone de la maquette)."""
    cible = sans_accents(pays_api)
    for zone in zones:
        base = sans_accents(zone.split(" (")[0])
        if cible.startswith(base) or base.startswith(cible):
            return zone
    return None


def completer_cache_trajets(nom_ville: str, points: list[Point], voisines: list[str]) -> bool:
    """Demande les temps de route manquants (un seul appel pour toute la matrice). False si échec."""
    cache = charger_cache()["trajets"]
    manquants = [v for v in voisines if f"{nom_ville}|{v}" not in cache or f"{v}|{nom_ville}" not in cache]
    if not manquants:
        return True
    matrice = matrice_temps(points)
    if matrice is None:
        return False
    for j, voisine in enumerate(voisines, start=1):
        if matrice[0][j] is not None and matrice[j][0] is not None:
            cache[f"{nom_ville}|{voisine}"] = matrice[0][j]
            cache[f"{voisine}|{nom_ville}"] = matrice[j][0]
    enregistrer_cache()
    return True


def enregistrer_trajets(nom_ville: str, point: Point, coordonnees: dict[str, Point],
                        temps_trajet: dict[tuple[str, str], int], autres_transports: dict[tuple[str, str], list[Any]],
                        limite_route: int) -> int:
    """Copie les temps du cache dans les données (et un vol estimé si la route est trop longue)."""
    cache = charger_cache()["trajets"]
    ajoutees = 0
    for voisine, point_voisine in coordonnees.items():
        aller, retour = cache.get(f"{nom_ville}|{voisine}"), cache.get(f"{voisine}|{nom_ville}")
        if aller is None or retour is None:
            continue
        temps_trajet[(nom_ville, voisine)] = aller
        temps_trajet[(voisine, nom_ville)] = retour
        ajoutees += 1
        vol = estimer_vol(point, point_voisine)
        if vol is not None and max(aller, retour) > limite_route:
            a, b = sorted((nom_ville, voisine))
            autres_transports.setdefault((a, b), []).append({"mode": "avion", "duree": vol, "estimation": True})
    return ajoutees


def ajouter_ville(nom: str, temps_trajet: dict[tuple[str, str], int], pays_des_villes: dict[str, str],
                  autres_transports: dict[tuple[str, str], list[Any]], limite_route: int,
                  coordonnees_connues: Optional[dict[str, Point]] = None) -> Optional[str]:
    """Ajoute une ville aux données : temps de route vers les villes du même pays, vol estimé.

    Renvoie le nom retenu (« Nice »), ou None si la ville est introuvable, hors des zones
    du projet, ou si le service est indisponible. Les coordonnées déjà connues
    (``coordonnees_connues``) évitent de géocoder chaque ville voisine.
    """
    ville = geocoder(nom)
    if ville is None or ville["pays"] is None:
        return None
    nom_ville = str(ville["nom"])
    if nom_ville in pays_des_villes:
        return nom_ville                         # ville déjà connue sous un autre nom (ex. "Roma")
    zone = zone_du_pays(ville["pays"], set(pays_des_villes.values()))
    if zone is None:
        return None                              # pays hors du champ du projet
    voisines = [v for v, pays in pays_des_villes.items() if pays == zone]
    if not voisines:
        return None                              # aucune ville connue dans ce pays : rien à relier
    coordonnees: dict[str, Point] = {}
    for voisine in voisines:
        if coordonnees_connues and voisine in coordonnees_connues:
            coordonnees[voisine] = coordonnees_connues[voisine]
            continue
        infos = geocoder(voisine)
        if infos is not None:
            coordonnees[voisine] = (infos["lat"], infos["lon"])
    if not coordonnees:
        return None

    points = [(ville["lat"], ville["lon"])] + list(coordonnees.values())
    if not completer_cache_trajets(nom_ville, points, list(coordonnees)):
        return None
    ajoutees = enregistrer_trajets(nom_ville, points[0], coordonnees, temps_trajet, autres_transports, limite_route)
    if ajoutees == 0:
        return None
    pays_des_villes[nom_ville] = zone
    return nom_ville
