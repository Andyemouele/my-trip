"""Ajoute aux données les grandes destinations d'Asie qui manquaient (décembre 2026).

    python outils/ajouter_destinations.py      (une seule fois ; relancer ne change rien)

Pour chaque destination : position, pays, groupe de villes reliées par la route, aéroport
(0 = aucun, 1 = régional, 2 = international), popularité, nuits conseillées, goûts (avis
éditorial d'après les guides de voyage). Les temps de route des nouvelles villes sont
estimés d'après la distance, calibrés sur les temps OSRM réels du même groupe, jusqu'au
prochain ``python outils/completer_donnees.py voiture``. Les vols, trains et bateaux sont
ajoutés ensuite par ``python outils/vols_et_trains_asie.py``.
"""

from __future__ import annotations

import json
import math
import statistics
from pathlib import Path

DONNEES = Path(__file__).resolve().parent.parent / "roadtrip" / "donnees"
CONTINENT = "Asie du Sud-Est (continent)"

#  nom: (pays, groupe, lat, lon, aéroport, popularité, nuits conseillées, goûts, région)
NOUVELLES = {
    "Pai": ("Thaïlande", CONTINENT, 19.3583, 98.4404, 0, 2, 3, ["nature", "calme", "fete"], None),
    "Koh Lanta": ("Thaïlande", CONTINENT, 7.6240, 99.0430, 0, 2, 4, ["plage", "calme", "famille", "nature"], "Krabi"),
    "Hua Hin": ("Thaïlande", CONTINENT, 12.5684, 99.9577, 0, 2, 3, ["plage", "famille", "gastronomie", "calme"], None),
    "Kanchanaburi": ("Thaïlande", CONTINENT, 14.0228, 99.5328, 0, 2, 2, ["nature", "culture", "calme"], None),
    "Sukhothai": ("Thaïlande", CONTINENT, 17.0071, 99.8235, 1, 2, 2, ["culture", "calme"], None),
    "Khao Sok": ("Thaïlande", CONTINENT, 8.9220, 98.5280, 0, 2, 2, ["nature", "calme"], None),
    "Koh Phi Phi": ("Thaïlande", "Thaïlande (Koh Phi Phi)", 7.7407, 98.7784, 0, 1, 2,
                    ["plage", "fete", "nature"], None),
    "Koh Lipe": ("Thaïlande", "Thaïlande (Koh Lipe)", 6.4886, 99.3047, 0, 2, 3, ["plage", "calme", "nature"], None),
    "Koh Chang": ("Thaïlande", "Thaïlande (Koh Chang)", 12.0550, 102.3250, 0, 2, 3,
                  ["plage", "nature", "calme", "famille"], None),
    "Phu Quoc": ("Vietnam", "Vietnam (Phu Quoc)", 10.2170, 103.9600, 1, 1, 4, ["plage", "calme", "famille"], None),
    "Mui Ne": ("Vietnam", CONTINENT, 10.9330, 108.2870, 0, 2, 2, ["plage", "nature"], None),
    "Ha Giang": ("Vietnam", CONTINENT, 22.8233, 104.9836, 0, 2, 3, ["nature"], None),
    "Phong Nha": ("Vietnam", CONTINENT, 17.6000, 106.3100, 0, 2, 2, ["nature"], None),
    "Can Tho": ("Vietnam", CONTINENT, 10.0452, 105.7469, 1, 3, 2, ["nature", "gastronomie"], None),
    "Battambang": ("Cambodge", CONTINENT, 13.0957, 103.2022, 0, 3, 2, ["culture", "calme"], None),
    "Sihanoukville": ("Cambodge", CONTINENT, 10.6093, 103.5296, 1, 3, 1, ["plage"], None),
    "Koh Rong": ("Cambodge", "Cambodge (Koh Rong)", 10.7000, 103.2600, 0, 2, 3, ["plage", "fete", "calme"], None),
    "Pakse": ("Laos", CONTINENT, 15.1202, 105.7999, 1, 3, 1, ["culture", "nature"], None),
    "Si Phan Don": ("Laos", CONTINENT, 13.9570, 105.9140, 0, 2, 3, ["nature", "calme"], None),
    "Nusa Penida": ("Indonésie", "Indonésie (Nusa Penida)", -8.7275, 115.5444, 0, 1, 2, ["nature", "plage"], None),
    "Gili Trawangan": ("Indonésie", "Indonésie (Gili)", -8.3500, 116.0400, 0, 1, 3, ["plage", "fete", "calme"], None),
    "Labuan Bajo": ("Indonésie", "Indonésie (Flores)", -8.4964, 119.8877, 1, 2, 3, ["nature", "plage"], None),
    "Medan": ("Indonésie", "Indonésie (Sumatra)", 3.5952, 98.6722, 2, 3, 1, ["ville", "gastronomie"], "Sumatra"),
    "Lac Toba": ("Indonésie", "Indonésie (Sumatra)", 2.6700, 98.8700, 0, 2, 3, ["nature", "calme"], "Sumatra"),
    "Langkawi": ("Malaisie", "Malaisie (Langkawi)", 6.3500, 99.8000, 1, 1, 3, ["plage", "nature", "famille"], None),
    "Kota Kinabalu": ("Malaisie", "Malaisie (Sabah)", 5.9804, 116.0735, 2, 2, 3, ["nature", "plage"], "Bornéo"),
    "Kuching": ("Malaisie", "Malaisie (Sarawak)", 1.5533, 110.3592, 1, 3, 2, ["nature", "culture"], "Bornéo"),
    "Perhentian": ("Malaisie", "Malaisie (Perhentian)", 5.9100, 102.7400, 0, 2, 3, ["plage", "calme", "nature"], None),
    "Tioman": ("Malaisie", "Malaisie (Tioman)", 2.8200, 104.1600, 0, 3, 3, ["plage", "nature", "calme"], None),
    "Boracay": ("Philippines", "Philippines (Boracay)", 11.9674, 121.9248, 1, 1, 3, ["plage", "fete"], None),
    "Coron": ("Philippines", "Philippines (Coron)", 12.0050, 120.2040, 1, 1, 3, ["plage", "nature"], None),
    "Bohol": ("Philippines", "Philippines (Bohol)", 9.6476, 123.8546, 1, 2, 3, ["nature", "plage", "famille"], None),
    "Siargao": ("Philippines", "Philippines (Siargao)", 9.7840, 126.1590, 1, 2, 4, ["plage", "nature", "fete"], None),
    "Moalboal": ("Philippines", "Philippines (Cebu)", 9.9400, 123.3950, 0, 3, 2, ["plage", "nature"], "Cebu"),
    "Okinawa": ("Japon", "Japon (Okinawa)", 26.2124, 127.6809, 1, 2, 3, ["plage", "culture", "famille"], None),
    "Kawaguchiko": ("Japon", "Japon", 35.5000, 138.7600, 0, 2, 2, ["nature", "calme"], None),
    "Yangshuo": ("Chine", "Chine", 24.7781, 110.4966, 0, 2, 3, ["nature", "calme"], None),
    "Lijiang": ("Chine", "Chine", 26.8721, 100.2299, 1, 2, 3, ["culture", "nature"], None),
    "Kunming": ("Chine", "Chine", 25.0389, 102.7183, 2, 3, 1, ["ville"], None),
    "Kenting": ("Taïwan", "Taïwan", 21.9447, 120.7980, 0, 3, 2, ["plage", "nature"], None),
}

# Saisons qui diffèrent de celles du pays (mois 1 = janvier).
SAISONS = {
    "Ha Giang": {"pluie": [5, 6, 7, 8, 9], "froid": [12, 1, 2]},
    "Phong Nha": {"pluie": [9, 10, 11, 12]},
    "Perhentian": {"pluie": [11, 12, 1, 2]},
    "Tioman": {"pluie": [11, 12, 1, 2]},
    "Kota Kinabalu": {"pluie": [10, 11, 12, 1]},
    "Kuching": {"pluie": [11, 12, 1, 2]},
    "Medan": {"pluie": [9, 10, 11, 12]},
    "Lac Toba": {"pluie": [9, 10, 11, 12]},
    "Okinawa": {"pluie": [5, 6]},
    "Kawaguchiko": {"pluie": [6, 7], "froid": [12, 1, 2]},
    "Yangshuo": {"pluie": [4, 5, 6, 7, 8]},
}

ALIAS = {
    "gili": "Gili Trawangan", "gili t": "Gili Trawangan", "gili air": "Gili Trawangan", "gili meno": "Gili Trawangan",
    "komodo": "Labuan Bajo", "flores": "Labuan Bajo", "nusa lembongan": "Nusa Penida", "penida": "Nusa Penida",
    "toba": "Lac Toba", "lake toba": "Lac Toba", "samosir": "Lac Toba", "tuk tuk": "Lac Toba",
    "phi phi": "Koh Phi Phi", "ko phi phi": "Koh Phi Phi", "koh phiphi": "Koh Phi Phi",
    "ko lanta": "Koh Lanta", "lanta": "Koh Lanta", "ko lipe": "Koh Lipe", "lipe": "Koh Lipe", "ko chang": "Koh Chang",
    "ao nang": "Krabi", "railay": "Krabi", "kep": "Kampot", "tam coc": "Ninh Binh", "angkor": "Siem Reap",
    "kampong saom": "Sihanoukville", "koh rong samloem": "Koh Rong", "4000 iles": "Si Phan Don",
    "4 000 iles": "Si Phan Don", "quatre mille iles": "Si Phan Don", "don det": "Si Phan Don",
    "don khone": "Si Phan Don",
    "phan thiet": "Mui Ne", "dong hoi": "Phong Nha", "delta du mekong": "Can Tho", "mekong": "Can Tho",
    "pulau langkawi": "Langkawi", "kk": "Kota Kinabalu", "sabah": "Kota Kinabalu", "sarawak": "Kuching",
    "perhentian islands": "Perhentian", "iles perhentian": "Perhentian", "pulau perhentian": "Perhentian",
    "pulau tioman": "Tioman", "panglao": "Bohol", "tagbilaran": "Bohol", "general luna": "Siargao",
    "busuanga": "Coron", "naha": "Okinawa", "mont fuji": "Kawaguchiko", "fuji": "Kawaguchiko",
    "lac kawaguchi": "Kawaguchiko", "yunnan": "Kunming",
}

# Excursions d'une journée : on les visite depuis une ville où l'on dort.
EXCURSIONS = {
    "jiufen": ("Jiufen", "Taipei", "1 h en bus"),
    "kamakura": ("Kamakura", "Tokyo", "1 h en train"),
    "miyajima": ("Miyajima", "Hiroshima", "1 h en train et en ferry"),
    "himeji": ("Himeji", "Osaka", "1 h en train"),
    "kobe": ("Kobe", "Osaka", "30 min en train"),
    "shirakawa-go": ("Shirakawa-go", "Takayama", "1 h en bus"),
    "shirakawago": ("Shirakawa-go", "Takayama", "1 h en bus"),
    "bromo": ("le mont Bromo", "Malang", "excursion de nuit pour le lever du soleil, environ 3 h de route"),
    "macao": ("Macao", "Hong Kong", "1 h en ferry"),
    "macau": ("Macao", "Hong Kong", "1 h en ferry"),
    "shenzhen": ("Shenzhen", "Hong Kong", "1 h en métro et en train"),
    "grande muraille": ("la Grande Muraille", "Pékin", "1 h 30 en bus"),
    "ayutthaya": None,
    "chiang rai": None,
}
EXCURSIONS = {cle: v for cle, v in EXCURSIONS.items() if v is not None}

# Destinations hors du champ du projet (France, Asie du Sud-Est et de l'Est).
HORS_ZONE = {
    "Inde": ["inde", "delhi", "new delhi", "mumbai", "bombay", "jaipur", "agra", "goa", "varanasi", "benares",
             "kerala", "calcutta", "kolkata", "udaipur", "rishikesh"],
    "Népal": ["nepal", "katmandou", "kathmandu", "pokhara"],
    "Sri Lanka": ["sri lanka", "colombo", "kandy", "ella", "galle", "sigiriya"],
    "Maldives": ["maldives", "male"],
    "Birmanie": ["birmanie", "myanmar", "yangon", "rangoun", "bagan", "mandalay", "lac inle"],
    "Bhoutan": ["bhoutan", "thimphou"],
    "Mongolie": ["mongolie", "oulan-bator", "oulan bator"],
    "Émirats arabes unis": ["dubai", "abu dhabi"],
    "Indonésie (régions pas encore couvertes)": ["raja ampat", "toraja", "sulawesi", "papouasie"],
}


def distance_km(a: dict[str, float], b: dict[str, float]) -> float:
    """Distance à vol d'oiseau (formule de haversine)."""
    la1, lo1, la2, lo2 = map(math.radians, (a["lat"], a["lon"], b["lat"], b["lon"]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(h))


def minutes_par_km(zone: dict, villes: dict) -> float:
    """Rapport temps réel / distance des trajets mesurés de plus de 100 km du groupe (OSRM)."""
    mesurees = zone.get("villes_mesurees", zone["villes"])
    rapports = [zone["minutes"][i][j] / distance_km(villes[a], villes[b])
                for i, a in enumerate(zone["villes"]) for j, b in enumerate(zone["villes"])
                if a in mesurees and b in mesurees and a != b and distance_km(villes[a], villes[b]) > 100]
    return statistics.median(rapports) if rapports else 1.3 / 55 * 60


def estimer(a: dict, b: dict, rapport: float) -> int:
    """Temps de route estimé : 1,3 km de route par km à 35 km/h sous 100 km, sinon le rapport du groupe."""
    km = distance_km(a, b)
    return round(km * 1.3 / 35 * 60) if km < 100 else round(km * rapport)


def main() -> None:
    """Ajoute les destinations, leurs routes estimées, saisons, alias, excursions et zones hors champ."""
    lire = lambda nom: json.loads((DONNEES / nom).read_text(encoding="utf-8"))  # noqa: E731
    villes_json, pays, routes, saisons, alias = (lire(n) for n in (
        "villes.json", "pays.json", "routes.json", "saisons.json", "alias.json"))
    villes = villes_json["villes"]
    nouvelles = [n for n in NOUVELLES if n not in villes]
    for nom in nouvelles:
        p, groupe, lat, lon, aeroport, popularite, nuits, gouts, region = NOUVELLES[nom]
        villes[nom] = {"pays": p, "groupe": groupe, "lat": lat, "lon": lon, "aeroport": aeroport,
                       **({"region": region} if region else {}), "popularite": popularite,
                       "nuits_conseillees": nuits, "gouts": gouts}
        pays[nom] = p
    zones = {z["nom"]: z for z in routes["zones"]}
    for nom in nouvelles:
        groupe = villes[nom]["groupe"]
        if groupe not in zones:
            zones[groupe] = {"nom": groupe, "source": "Île ou région sans route vers les autres groupes : "
                             "bateau ou avion.", "villes": [], "villes_mesurees": [], "minutes": []}
            routes["zones"].append(zones[groupe])
        zone = zones[groupe]
        rapport = minutes_par_km(zone, villes)
        zone.setdefault("villes_mesurees", list(zone["villes"]))
        for ligne, autre in zip(zone["minutes"], zone["villes"], strict=True):
            ligne.append(estimer(villes[autre], villes[nom], rapport))
        zone["villes"].append(nom)
        zone["minutes"].append([estimer(villes[nom], villes[autre], rapport) if autre != nom else 0
                                for autre in zone["villes"]])
    for nom, saison in SAISONS.items():
        saisons["villes"].setdefault(nom, saison)
    alias.update({cle: ville for cle, ville in ALIAS.items() if cle not in alias or alias[cle] != ville})
    extras = {"excursions": {cle: {"nom": n, "depuis": d, "trajet": t} for cle, (n, d, t) in EXCURSIONS.items()},
              "hors_zone": {nom: pays_ for pays_, noms in HORS_ZONE.items() for nom in noms}}
    ecrire = lambda nom, contenu, indent=1: (DONNEES / nom).write_text(  # noqa: E731
        json.dumps(contenu, ensure_ascii=False, indent=indent), encoding="utf-8")
    ecrire("villes.json", villes_json)
    ecrire("pays.json", pays)
    ecrire("routes.json", routes, None)
    ecrire("saisons.json", saisons, 2)
    ecrire("alias.json", alias)
    ecrire("lieux.json", {"description": "Excursions d'une journée (visitées depuis une ville où l'on dort) et "
                          "destinations hors du champ du projet (France, Asie du Sud-Est et de l'Est).", **extras})
    print(f"{len(nouvelles)} destinations ajoutées ; {len(villes)} villes au total")


if __name__ == "__main__":
    main()
