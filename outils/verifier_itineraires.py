"""Vérifie que des itinéraires se calculent dans les grandes destinations de France et d'Asie.

    python outils/verifier_itineraires.py

674 itinéraires tirés au hasard (graine fixe, donc toujours les mêmes) :

1. chaque ville, en aller-retour depuis Paris ;
2. des circuits dans chaque pays, depuis sa ville d'arrivée ;
3. Paris → un pays d'Asie → Paris ;
4. plusieurs pays d'Asie dans le même voyage ;
5. d'autres villes de France vers l'Asie.

Chaque itinéraire va jusqu'au programme jour par jour (première réponse à chaque question).
Le script affiche les itinéraires impossibles, les correspondances avec un gros détour
(plus de deux fois la distance directe) et les trajets de plus de 30 h porte à porte.
"""

from __future__ import annotations

import json
import math
import random
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from roadtrip import web  # noqa: E402
from roadtrip.donnees import coordonnees_villes, pays_des_villes  # noqa: E402

ARRIVEE = {"Thaïlande": "Bangkok", "Vietnam": "Hanoï", "Cambodge": "Phnom Penh", "Laos": "Vientiane",
           "Indonésie": "Denpasar", "Malaisie": "Kuala Lumpur", "Singapour": "Singapour",
           "Philippines": "Manille", "Japon": "Tokyo", "Corée du Sud": "Séoul", "Chine": "Pékin",
           "Taïwan": "Taipei", "France": "Paris"}
PAYS_ASIE = [p for p in ARRIVEE if p != "France"]
PLUSIEURS_PAYS = [["Thaïlande", "Cambodge", "Vietnam"], ["Thaïlande", "Laos"], ["Malaisie", "Singapour", "Indonésie"],
                  ["Japon", "Corée du Sud"], ["Vietnam", "Cambodge", "Laos"], ["Philippines", "Taïwan"],
                  ["Chine", "Japon"], ["Thaïlande", "Malaisie"]]
AUTRES_DEPARTS = ["Lyon", "Nice", "Marseille", "Bordeaux", "Toulouse", "Lille", "Nantes", "Strasbourg"]

Cas = tuple[str, str, list[str], str]          # (groupe, ville de départ, étapes, fin du voyage)


def calculer(donnees: dict[str, Any]) -> dict[str, Any]:
    """Appelle le moteur comme le fait la page web."""
    return json.loads(web.calculer(json.dumps(donnees)))


def jusqu_au_programme(donnees: dict[str, Any]) -> dict[str, Any]:
    """Choisit l'itinéraire le plus rapide, puis répond à chaque question par la première option."""
    r = calculer(donnees)
    if r["etat"] != "cartes":
        return r
    donnees = {**donnees, "carte": r["cartes"][0]["scenario"]}
    r = calculer(donnees)
    for _ in range(20):
        if r["etat"] != "question":
            break
        donnees["reponses"].append(r["options"][0]["valeur"] if r["options"] else "1")
        r = calculer(donnees)
    return r


def distance_km(a: str, b: str) -> float:
    """Distance à vol d'oiseau entre deux villes connues (formule de haversine)."""
    (la1, lo1), (la2, lo2) = coordonnees_villes[a], coordonnees_villes[b]
    la1, lo1, la2, lo2 = map(math.radians, (la1, lo1, la2, lo2))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(h))


def cas_a_verifier(graine: int = 17) -> list[Cas]:
    """Les itinéraires à calculer, toujours les mêmes pour une graine donnée."""
    hasard = random.Random(graine)
    villes_pays: dict[str, list[str]] = defaultdict(list)
    for ville, pays in sorted(pays_des_villes.items()):
        villes_pays[pays].append(ville)
    cas: list[Cas] = [("chaque ville depuis Paris", "Paris", [v], "boucle") for v in sorted(pays_des_villes)
                      if pays_des_villes[v] in ARRIVEE and v != "Paris"]
    for pays in ARRIVEE:
        autres = [v for v in villes_pays[pays] if v != ARRIVEE[pays]]
        for _ in range(25 if len(autres) > 3 else 0):
            etapes = hasard.sample(autres, hasard.randint(1, min(5, len(autres))))
            cas.append((f"circuit {pays}", ARRIVEE[pays], etapes, hasard.choice(["boucle", "peu importe"])))
    for pays in PAYS_ASIE:
        for _ in range(8 if len(villes_pays[pays]) > 2 else 0):
            etapes = hasard.sample(villes_pays[pays], hasard.randint(2, min(5, len(villes_pays[pays]))))
            cas.append((f"Paris - {pays}", "Paris", etapes, "boucle"))
    for combinaison in PLUSIEURS_PAYS:
        for _ in range(10):
            depart = hasard.choice(["Paris", ARRIVEE[combinaison[0]]])
            etapes = [v for p in combinaison
                      for v in hasard.sample([x for x in villes_pays[p] if x != depart], min(2, len(villes_pays[p])))]
            cas.append(("plusieurs pays : " + " + ".join(combinaison), depart, etapes, "boucle"))
    for depart in AUTRES_DEPARTS:
        for pays in ["Thaïlande", "Vietnam", "Japon", "Indonésie", "Philippines"]:
            cas.append((f"{depart} - Asie", depart, hasard.sample(villes_pays[pays], 2), "boucle"))
    return cas


def detours_et_longs(resultat: dict[str, Any]) -> tuple[list[tuple[float, str, str, str]], list[str]]:
    """Correspondances avec un gros détour, et trajets de plus de 30 h porte à porte, d'un programme."""
    detours, longs = [], []
    for jour in resultat["jours"]:
        for evenement in jour["evenements"]:
            texte = evenement["texte"]
            if "correspondance à " in texte:
                via = texte.split("correspondance à ")[1].split(" (")[0]
                a, b = texte.split("Départ de ")[1].split(" vers ")[0], texte.split(" vers ")[1].split(" — ")[0]
                rapport = (distance_km(a, via) + distance_km(via, b)) / max(distance_km(a, b), 1)
                if rapport > 2 and distance_km(a, b) > 150:
                    detours.append((round(rapport, 1), a, via, b))
            if "porte à porte" in texte:
                duree = texte.split("environ ")[1].split(" porte")[0]
                if " h" in duree and int(duree.split(" h")[0]) >= 30:
                    longs.append(texte[:150])
    return detours, longs


def main() -> None:
    """Calcule tous les itinéraires et affiche le bilan."""
    debut, bilan, problemes = time.time(), Counter[str](), []
    detours: set[tuple[float, str, str, str]] = set()
    longs: set[str] = set()
    tous = cas_a_verifier()
    for groupe, depart, etapes, fin in tous:
        donnees = {"depart": {"ville": depart, "date": "2027-03-10", "heure": "08:00"},
                   "destinations": [{"ville": v, "nuits": 2} for v in etapes], "fin": fin, "reponses": []}
        try:
            r = jusqu_au_programme(donnees)
        except Exception as erreur:            # noqa: BLE001 — un plantage est justement ce qu'on cherche
            bilan["plantage"] += 1
            problemes.append(f"{groupe} | {depart} → {etapes} | PLANTAGE {erreur!r}")
            continue
        if r["etat"] != "resultat":
            bilan[r["etat"]] += 1
            problemes.append(f"{groupe} | {depart} → {etapes} | {r.get('message') or r.get('erreurs')}")
            continue
        bilan["programme complet"] += 1
        d, lg = detours_et_longs(r)
        detours.update(d)
        longs.update(lg)
    print(f"{len(tous)} itinéraires en {time.time() - debut:.0f} s : {dict(bilan)}")
    print(f"\nItinéraires sans programme ({len(problemes)}) :", *problemes[:40], sep="\n - ")
    print(f"\nCorrespondances avec un gros détour ({len(detours)}) :", *sorted(detours, reverse=True)[:25], sep="\n - ")
    print(f"\nTrajets de plus de 30 h porte à porte ({len(longs)}) :", *sorted(longs)[:10], sep="\n - ")


if __name__ == "__main__":
    main()
