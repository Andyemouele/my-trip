"""Compléter les données de l'assistant avec des sources gratuites.

Trois commandes, à lancer depuis le dossier du projet :

    python outils/completer_donnees.py voiture [--groupe France]
        Temps de route réels entre toutes les villes de chaque groupe (roadtrip/donnees/villes.json),
        avec OSRM (sans clé) ou openrouteservice (clé gratuite dans la variable ORS_API_KEY).
        Une seule requête par groupe. Remplace les estimations de roadtrip/donnees/routes.json.

    python outils/completer_donnees.py gtfs FICHIER.zip --date 20270112 [--source "SNCF"]
        Trains et cars directs entre les villes, lus dans un fichier d'horaires GTFS
        (SNCF, FlixBus… : voir transport.data.gouv.fr). Met à jour roadtrip/donnees/transports.json
        et, pour les trains, les horaires réels (roadtrip/donnees/trains_sncf.json).

    python outils/completer_donnees.py verifier "Hanoï" "Hué"
        Un trajet en transports en commun calculé par Transitous (une seule requête),
        pour vérifier une durée à la main. Usage limité : Transitous est gratuit mais
        bénévole ; pas de requêtes en masse (voir https://transitous.org/api/).
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import math
import os
import statistics
import sys
import time
import urllib.parse
import urllib.request
import zipfile
from collections import defaultdict
from pathlib import Path
from typing import Any, Iterator, Optional

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))
from roadtrip.config import charger_env  # noqa: E402

charger_env()                                    # clé facultative ORS_API_KEY lue dans .env
DONNEES = RACINE / "roadtrip" / "donnees"
APPLICATION = "MyTrip-roadtrip/9.0 (projet etudiant CNAM ; https://github.com/)"
URL_OSRM = "https://router.project-osrm.org/table/v1/driving/"
URL_ORS = "https://api.openrouteservice.org/v2/matrix/driving-car"
URL_TRANSITOUS = "https://api.transitous.org/api/v1/plan"
TRAINS_RAPIDES = ("TGV INOUI", "OUIGO", "OUIGO Train Classique", "ICE", "Lyria", "INTERCITES", "Eurostar", "TGV")
NOMS_TRAINS = {"Train TER": "TER", "TGV INOUI": "TGV inOui", "INTERCITES": "Intercités"}


# ---------------------------------------------------------------- outils communs


def lire_json(nom: str) -> Any:
    """Lit un fichier de roadtrip/donnees."""
    return json.loads((DONNEES / nom).read_text(encoding="utf-8"))


def ecrire_json(nom: str, contenu: Any, compact: bool = False) -> None:
    """Écrit un fichier de roadtrip/donnees."""
    texte = json.dumps(
        contenu, ensure_ascii=False, indent=None if compact else 1, separators=(",", ":") if compact else None
    )
    (DONNEES / nom).write_text(texte, encoding="utf-8")


def appeler(url: str, donnees: Optional[dict[str, Any]] = None, entetes: Optional[dict[str, str]] = None) -> Any:
    """Requête HTTP ; renvoie la réponse JSON ou None (le service ne répond pas)."""
    tous = {"User-Agent": APPLICATION, **(entetes or {})}
    corps = json.dumps(donnees).encode() if donnees is not None else None
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=corps, headers=tous), timeout=60) as rep:
            return json.loads(rep.read().decode("utf-8"))
    except (OSError, ValueError) as erreur:
        print(f"  service indisponible : {erreur}")
        return None


def distance_km(a: dict[str, float], b: dict[str, float]) -> float:
    """Distance à vol d'oiseau entre deux villes (formule de haversine)."""
    la1, lo1, la2, lo2 = map(math.radians, (a["lat"], a["lon"], b["lat"], b["lon"]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(h))


# ---------------------------------------------------------------- 1. voiture


def matrice(villes: list[str], coord: dict[str, dict[str, float]]) -> Optional[list[list[Optional[float]]]]:
    """Temps de route en secondes entre toutes les villes (OSRM, ou openrouteservice avec une clé)."""
    cle = os.environ.get("ORS_API_KEY")
    if cle:
        rep = appeler(
            URL_ORS,
            {"locations": [[coord[v]["lon"], coord[v]["lat"]] for v in villes], "metrics": ["duration"]},
            {"Authorization": cle, "Content-Type": "application/json"},
        )
    else:
        points = ";".join(f"{coord[v]['lon']:.5f},{coord[v]['lat']:.5f}" for v in villes)
        rep = appeler(f"{URL_OSRM}{points}?annotations=duration")
    if not rep or rep.get("durations") is None:
        return None
    return rep["durations"]  # type: ignore[no-any-return]


def commande_voiture(groupe_demande: Optional[str]) -> None:
    """Remplace les temps estimés par des temps réels, groupe par groupe."""
    coord = lire_json("villes.json")["villes"]
    routes = lire_json("routes.json")
    for zone in routes["zones"]:
        if groupe_demande and zone["nom"] != groupe_demande:
            continue
        if len(zone["villes"]) < 2 or set(zone.get("villes_mesurees", zone["villes"])) == set(zone["villes"]):
            continue
        print(f"{zone['nom']} : {len(zone['villes'])} villes…")
        secondes = matrice(zone["villes"], coord)
        if secondes is None:
            print("  inchangé (plan B : les estimations restent)")
            continue
        n, manquants = len(zone["villes"]), 0
        for i in range(n):
            for j in range(n):
                if i != j and secondes[i][j] is not None:
                    zone["minutes"][i][j] = round(secondes[i][j] / 60)  # type: ignore[operator]
                elif i != j:
                    manquants += 1
        if manquants == 0:
            zone["villes_mesurees"] = list(zone["villes"])
            zone["source"] = "OSRM (OpenStreetMap)" if not os.environ.get("ORS_API_KEY") else "openrouteservice"
        print(f"  temps réels enregistrés ({manquants} trajet(s) sans route gardent l'estimation)")
        time.sleep(1.5)  # règle d'usage : pas plus d'une requête par seconde
    ecrire_json("routes.json", routes, compact=True)


# ---------------------------------------------------------------- 2. horaires GTFS


def lire_csv(archive: zipfile.ZipFile, nom: str) -> Iterator[dict[str, str]]:
    """Lignes d'un fichier du GTFS (absent : aucune ligne)."""
    if nom not in archive.namelist():
        return iter(())
    return csv.DictReader(io.TextIOWrapper(archive.open(nom), encoding="utf-8-sig"))


def gares_des_villes(
    archive: zipfile.ZipFile, coord: dict[str, dict[str, Any]], rayon: float
) -> dict[str, tuple[str, float]]:
    """Arrêt GTFS -> (ville la plus proche, distance au centre en km), à moins de ``rayon`` km."""
    arrets: dict[str, tuple[str, float]] = {}
    parent: dict[str, str] = {}
    for s in lire_csv(archive, "stops.txt"):
        if s.get("parent_station"):
            parent[s["stop_id"]] = s["parent_station"]
        point = {"lat": float(s["stop_lat"]), "lon": float(s["stop_lon"])}
        proches = sorted((distance_km(point, c), v) for v, c in coord.items())
        if proches and proches[0][0] <= rayon:
            arrets[s["stop_id"]] = (proches[0][1], proches[0][0])
    for arret, station in parent.items():  # un quai prend la ville de sa gare
        if station in arrets:
            arrets[arret] = arrets[station]
    return arrets


def services_du_jour(archive: zipfile.ZipFile, date: str) -> set[str]:
    """Services qui circulent ce jour-là (calendar.txt et calendar_dates.txt)."""
    jour = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"][
        time.strptime(date, "%Y%m%d").tm_wday
    ]
    actifs = {
        c["service_id"]
        for c in lire_csv(archive, "calendar.txt")
        if c["start_date"] <= date <= c["end_date"] and c[jour] == "1"
    }
    for c in lire_csv(archive, "calendar_dates.txt"):
        if c["date"] == date:
            (actifs.add if c["exception_type"] == "1" else actifs.discard)(c["service_id"])
    return actifs


def minutes(heure: str) -> int:
    """« 25:10:00 » (après minuit, format GTFS) -> 1510."""
    h, m = heure.split(":")[:2]
    return int(h) * 60 + int(m)


def departs_directs(
    archive: zipfile.ZipFile, arrets: dict[str, tuple[str, float]], date: str
) -> dict[tuple[str, str, str], list[tuple[int, int, str]]]:
    """(ville A, ville B, train ou bus) -> [(départ, durée, type)] pour les trajets directs du jour."""
    services = services_du_jour(archive, date)
    type_route = {r["route_id"]: r["route_type"] for r in lire_csv(archive, "routes.txt")}
    voyages = {
        t["trip_id"]: type_route.get(t["route_id"], "2")
        for t in lire_csv(archive, "trips.txt")
        if t["service_id"] in services
    }
    passages: dict[str, list[tuple[int, str, str, dict[str, str]]]] = defaultdict(list)
    for r in lire_csv(archive, "stop_times.txt"):
        if r["trip_id"] in voyages and r["stop_id"] in arrets:
            passages[r["trip_id"]].append((int(r["stop_sequence"]), arrets[r["stop_id"]][0], r["stop_id"], r))
    for voyage, liste in passages.items():  # une seule gare par ville : la plus proche du centre
        meilleure: dict[str, tuple[float, str]] = {}
        for _, ville, arret, _ in liste:
            if ville not in meilleure or arrets[arret][1] < meilleure[ville][0]:
                meilleure[ville] = (arrets[arret][1], arret)
        passages[voyage] = [x for x in liste if meilleure[x[1]][1] == x[2]]
    resultat: dict[tuple[str, str, str], list[tuple[int, int, str]]] = defaultdict(list)
    for voyage, liste in passages.items():
        liste.sort(key=lambda x: x[0])
        mode = "bus" if voyages[voyage] == "3" else "train"
        for i, (_, ville_a, arret_a, a) in enumerate(liste):
            for _, ville_b, _, b in liste[i + 1 :]:
                if ville_a == ville_b or a.get("pickup_type") == "1" or b.get("drop_off_type") == "1":
                    continue
                type_ = arret_a.split(":")[1].split("-")[0].replace("OCE", "") if ":" in arret_a else mode
                duree = minutes(b["arrival_time"]) - minutes(a["departure_time"])
                resultat[(ville_a, ville_b, mode)].append((minutes(a["departure_time"]) % 1440, duree, type_))
    return resultat


def commande_gtfs(fichier: str, date: str, source: str, rayon: float) -> None:
    """Trains et cars directs du fichier GTFS -> transports.json (+ horaires des trains)."""
    coord = lire_json("villes.json")["villes"]
    with zipfile.ZipFile(fichier) as archive:
        arrets = gares_des_villes(archive, coord, rayon)
        print(f"{len(arrets)} arrêts rattachés à {len({v for v, _ in arrets.values()})} villes")
        departs = departs_directs(archive, arrets, date)
    transports = lire_json("transports.json")
    horaires = lire_json("trains_sncf.json")
    nouveaux, trains = [], {}
    for (a, b, mode), liste in sorted(departs.items()):
        uniques = sorted(set(liste))
        rapides = [t for t in uniques if t[2] in TRAINS_RAPIDES] if mode == "train" else []
        garde = rapides if len(rapides) >= 6 else uniques  # peu de trains rapides : on garde tout
        plus_court = min(t[1] for t in garde)
        garde = [t for t in garde if t[1] <= 1.5 * plus_court]
        nouveaux.append(
            {
                "de": a,
                "a": b,
                "mode": mode,
                "duree": int(statistics.median(t[1] for t in garde)),
                "source": f"{source}, horaires du {date[6:]}/{date[4:6]}/{date[:4]} ({len(uniques)} départs directs)",
            }
        )
        if mode == "train":
            trains[f"{a}|{b}"] = [[t[0], t[1], NOMS_TRAINS.get(t[2], t[2])] for t in garde]
    deja = {(t["de"], t["a"], t["mode"]) for t in nouveaux}
    paires = {(t["de"], t["a"]) for t in nouveaux} | {(t["a"], t["de"]) for t in nouveaux}
    gardes = [
        t
        for t in transports["trajets"]
        if (t["de"], t["a"], t["mode"]) not in deja and not ((t["de"], t["a"]) in paires and t["mode"] == "train")
    ]
    transports["trajets"] = gardes + nouveaux
    ecrire_json("transports.json", transports)
    horaires["trains"].update(trains)
    ecrire_json("trains_sncf.json", horaires, compact=True)
    print(
        f"{sum(1 for t in nouveaux if t['mode'] == 'train')} trajets en train et "
        f"{sum(1 for t in nouveaux if t['mode'] == 'bus')} en car enregistrés"
    )


# ---------------------------------------------------------------- 3. vérification ponctuelle


def commande_verifier(ville_a: str, ville_b: str) -> None:
    """Affiche le trajet le plus rapide en transports en commun selon Transitous."""
    coord = lire_json("villes.json")["villes"]
    a, b = coord[ville_a], coord[ville_b]
    parametres = urllib.parse.urlencode(
        {
            "fromPlace": f"{a['lat']},{a['lon']}",
            "toPlace": f"{b['lat']},{b['lon']}",
            "time": time.strftime("%Y-%m-%dT08:00:00Z"),
        }
    )
    rep = appeler(f"{URL_TRANSITOUS}?{parametres}")
    if not rep or not rep.get("itineraries"):
        print("Aucun trajet trouvé (ou service indisponible).")
        return
    for trajet in sorted(rep["itineraries"], key=lambda t: t["duration"])[:3]:
        modes = " + ".join(etape["mode"] for etape in trajet["legs"] if etape["mode"] != "WALK")
        print(f"{trajet['duration'] // 60} min : {modes}")
    print("Données : Transitous (https://transitous.org/sources/) et contributeurs d'OpenStreetMap.")


def main(arguments: Optional[list[str]] = None) -> None:
    """Lit la ligne de commande et lance la commande demandée."""
    lecteur = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    sous = lecteur.add_subparsers(dest="commande", required=True)
    voiture = sous.add_parser("voiture")
    voiture.add_argument("--groupe")
    gtfs = sous.add_parser("gtfs")
    gtfs.add_argument("fichier")
    gtfs.add_argument("--date", required=True, help="jour type, AAAAMMJJ (un mardi hors vacances)")
    gtfs.add_argument("--source", default="Horaires GTFS")
    gtfs.add_argument("--rayon", type=float, default=15.0, help="distance max gare / centre-ville (km)")
    verifier = sous.add_parser("verifier")
    verifier.add_argument("ville_a")
    verifier.add_argument("ville_b")
    args = lecteur.parse_args(arguments)
    if args.commande == "voiture":
        commande_voiture(args.groupe)
    elif args.commande == "gtfs":
        commande_gtfs(args.fichier, args.date, args.source, args.rayon)
    else:
        commande_verifier(args.ville_a, args.ville_b)


if __name__ == "__main__":
    sys.exit(main())
