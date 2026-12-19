"""Nettoie et contrôle les données après la relecture du 17/12/2026.

    python outils/nettoyer_donnees.py      (relancer ne change rien)

1. Aéroports internationaux mal notés (régionaux) : Chiang Mai, Fukuoka, Sapporo, Xi'an…
2. Retire les données hors du champ du projet (Italie, Espagne, Ouest des États-Unis, Maroc,
   Australie : restes d'anciennes versions) ; ces pays sont ajoutés aux destinations non couvertes.
3. Recalcule les vols estimés avec des règles prudentes (``vols_et_trains_asie.py``), pour ne plus
   proposer de vols qui n'existent pas, et ajoute les liaisons réelles qui manquaient.
4. Supprime les doublons (même trajet, même mode : la durée la plus courte est gardée).
5. Donne à chaque trajet une source et une qualité : « mesurée » (horaires SNCF), « publiée »
   (compagnies) ou « estimée » (calcul d'après la distance).
6. Temps de route des villes ajoutées le 17/12 : estimés par la ville mesurée la plus proche
   (A → ville mesurée proche → B) plutôt qu'à vol d'oiseau, jusqu'au prochain
   ``python outils/completer_donnees.py voiture``.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vols_et_trains_asie  # noqa: E402
from ajouter_destinations import distance_km, estimer, minutes_par_km  # noqa: E402

DONNEES = Path(__file__).resolve().parent.parent / "roadtrip" / "donnees"
DANS_LE_CHAMP = {"France", "Thaïlande", "Vietnam", "Cambodge", "Laos", "Indonésie", "Malaisie", "Singapour",
                 "Philippines", "Japon", "Corée du Sud", "Chine", "Taïwan"}
AEROPORTS_INTERNATIONAUX = ["Chiang Mai", "Fukuoka", "Sapporo", "Xi'an", "Hangzhou", "Da Nang", "Surabaya",
                            "Nha Trang", "George Town", "Siem Reap", "Okinawa", "Nagoya"]
HORS_CHAMP = {"Italie": ["italie", "rome", "roma", "florence", "venise", "venezia", "milan", "naples", "bologne"],
              "Espagne": ["espagne", "madrid", "barcelone", "barcelona", "seville", "sevilla", "valence", "grenade",
                          "bilbao"],
              "États-Unis": ["etats-unis", "usa", "los angeles", "san francisco", "las vegas", "new york",
                             "grand canyon", "san diego", "phoenix"],
              "Maroc": ["maroc", "marrakech", "marrakesh", "fes", "fez", "casablanca", "rabat", "chefchaouen",
                        "essaouira"],
              "Australie": ["australie", "sydney", "melbourne", "brisbane", "canberra", "byron bay", "gold coast"]}
SYMETRIQUES = ("avion", "bateau", "bus", "bus de nuit")


def lire(nom: str) -> Any:
    """Un fichier de données."""
    return json.loads((DONNEES / nom).read_text(encoding="utf-8"))


def ecrire(nom: str, contenu: Any, indent: int | None = 1) -> None:
    """Réécrit un fichier de données."""
    (DONNEES / nom).write_text(json.dumps(contenu, ensure_ascii=False, indent=indent), encoding="utf-8")


def retirer_hors_champ() -> int:
    """Étapes 1 et 2 : aéroports, villes et zones hors champ, alias orphelins, pays non couverts."""
    villes = lire("villes.json")
    for nom in AEROPORTS_INTERNATIONAUX:
        villes["villes"][nom]["aeroport"] = 2
    ecrire("villes.json", villes)
    pays = lire("pays.json")
    hors = {v for v, p in pays.items() if p not in DANS_LE_CHAMP}
    ecrire("pays.json", {v: p for v, p in pays.items() if v not in hors})
    routes = lire("routes.json")
    routes["zones"] = [z for z in routes["zones"] if not set(z["villes"]) & hors]
    ecrire("routes.json", routes, None)
    transports = lire("transports.json")
    transports["trajets"] = [t for t in transports["trajets"] if not {t["de"], t["a"]} & hors
                             and not str(t.get("source", "")).startswith("vol estimé")]
    ecrire("transports.json", transports)
    ecrire("alias.json", {k: v for k, v in lire("alias.json").items() if v not in hors})
    lieux = lire("lieux.json")
    for nom_pays, noms in HORS_CHAMP.items():
        for nom in noms:
            lieux["hors_zone"][nom] = nom_pays
    ecrire("lieux.json", lieux)
    return len(hors)


def dedoublonner_et_qualifier() -> tuple[int, int]:
    """Étapes 4 et 5 : un trajet par paire et par mode ; source et qualité pour chacun."""
    transports = lire("transports.json")
    gardes: dict[tuple[Any, ...], dict[str, Any]] = {}
    for t in transports["trajets"]:
        paire = tuple(sorted((t["de"], t["a"]))) if t["mode"] in SYMETRIQUES else (t["de"], t["a"])
        cle = (*paire, t["mode"], t.get("depart"))
        if cle not in gardes or t["duree"] < gardes[cle]["duree"]:
            gardes[cle] = t
    sans_source = 0
    for t in gardes.values():
        if not t.get("source"):
            sans_source += 1
            t["source"] = "durée habituelle publiée par les compagnies (relevé non daté)"
        source = str(t["source"])
        if t["mode"] == "bateau" and "modes" not in t:      # transferts en bus longs : « bus + bateau »
            traversee = int(source.split("environ ")[1].split(" min")[0]) if "(environ " in source else t["duree"]
            if t["duree"] - traversee > 90 or "bus +" in source or "minibus +" in source:
                t["modes"] = ["bus", "bateau"]
        t["qualite"] = ("estimée" if t.get("estimation") else
                        "mesurée" if "GTFS" in source else "publiée")
    doublons = len(transports["trajets"]) - len(gardes)
    transports["trajets"] = list(gardes.values())
    ecrire("transports.json", transports)
    return doublons, sans_source


def temps_par_ville_proche(a: str, b: str, zone: dict[str, Any], villes: dict[str, Any],
                           proche: dict[str, str], rapport: float) -> int:
    """Temps estimé a → b : à vol d'oiseau sous 150 km, sinon par les villes mesurées les plus proches."""
    if distance_km(villes[a], villes[b]) < 150:
        return estimer(villes[a], villes[b], rapport)
    index = {v: i for i, v in enumerate(zone["villes"])}
    ma, mb = proche.get(a, a), proche.get(b, b)
    milieu = zone["minutes"][index[ma]][index[mb]] if ma != mb else 0
    return ((estimer(villes[a], villes[ma], rapport) if ma != a else 0) + milieu
            + (estimer(villes[mb], villes[b], rapport) if mb != b else 0))


def routes_par_ville_proche() -> int:
    """Étape 6 : temps estimés des villes non mesurées, par la ville mesurée la plus proche."""
    villes = lire("villes.json")["villes"]
    routes = lire("routes.json")
    corriges = 0
    for zone in routes["zones"]:
        mesurees = [v for v in zone.get("villes_mesurees", zone["villes"]) if v in villes]
        nouvelles = [v for v in zone["villes"] if v not in mesurees]
        if not mesurees or not nouvelles:
            continue
        rapport = minutes_par_km(zone, villes)
        index = {v: i for i, v in enumerate(zone["villes"])}
        proche = {v: min(mesurees, key=lambda m, v=v: distance_km(villes[v], villes[m])) for v in nouvelles}
        for a in zone["villes"]:
            for b in zone["villes"]:
                if a != b and (a in proche or b in proche):
                    zone["minutes"][index[a]][index[b]] = temps_par_ville_proche(a, b, zone, villes, proche, rapport)
                    corriges += 1
    ecrire("routes.json", routes, None)
    return corriges


def main() -> None:
    """Enchaîne les six étapes et affiche le bilan."""
    hors = retirer_hors_champ()
    vols_et_trains_asie.main()
    doublons, sans_source = dedoublonner_et_qualifier()
    routes = routes_par_ville_proche()
    print(f"{hors} villes hors champ retirées ; {doublons} doublons supprimés ; {sans_source} sources ajoutées ; "
          f"{routes} temps de route recalculés par la ville mesurée la plus proche")


if __name__ == "__main__":
    main()
