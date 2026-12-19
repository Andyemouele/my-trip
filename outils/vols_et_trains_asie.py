"""Ajoute aux données les trains d'Asie (durées publiées) et les vols estimés.

    python outils/vols_et_trains_asie.py

Trains : il n'existe pas de fichier d'horaires ouvert et complet pour ces pays. Les durées
ci-dessous sont les durées habituelles publiées par les compagnies (trains les plus
courants, en minutes) ; elles sont marquées « durée indicative » et peuvent être
vérifiées une à une avec : python outils/completer_donnees.py verifier VILLE_A VILLE_B

Vols : aucune API de vols n'est gratuite. Les vols sont estimés d'après la distance
(30 min au sol + vol à 750 km/h) entre deux villes qui ont un aéroport, selon des règles
simples (voir ``vol_plausible``). Les vols réels déjà présents ne sont jamais remplacés.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

DONNEES = Path(__file__).resolve().parent.parent / "roadtrip" / "donnees"
SOURCE_TRAIN = "durée indicative publiée par l'opérateur ({}), à vérifier"

# (ville A, ville B, minutes à bord, opérateur) — trains directs les plus courants
TRAINS_ASIE = [
    ("Tokyo", "Nagoya", 100, "JR Central, Shinkansen"),
    ("Tokyo", "Kyoto", 135, "JR Central, Shinkansen"),
    ("Tokyo", "Osaka", 150, "JR Central, Shinkansen"),
    ("Nagoya", "Kyoto", 35, "JR Central, Shinkansen"),
    ("Nagoya", "Osaka", 50, "JR Central, Shinkansen"),
    ("Kyoto", "Osaka", 30, "JR West"),
    ("Kyoto", "Hiroshima", 100, "JR West, Shinkansen"),
    ("Osaka", "Hiroshima", 85, "JR West, Shinkansen"),
    ("Osaka", "Fukuoka", 150, "JR West, Shinkansen"),
    ("Hiroshima", "Fukuoka", 65, "JR West, Shinkansen"),
    ("Tokyo", "Fukuoka", 300, "JR, Shinkansen"),
    ("Kyoto", "Fukuoka", 165, "JR West, Shinkansen"),
    ("Tokyo", "Kanazawa", 150, "JR East, Shinkansen"),
    ("Kyoto", "Kanazawa", 135, "JR West"),
    ("Nagoya", "Kanazawa", 180, "JR West"),
    ("Tokyo", "Sendai", 90, "JR East, Shinkansen"),
    ("Tokyo", "Nikko", 110, "Tobu"),
    ("Tokyo", "Hakone", 85, "Odakyu"),
    ("Kyoto", "Nara", 45, "JR West"),
    ("Osaka", "Nara", 40, "Kintetsu"),
    ("Nagoya", "Takayama", 140, "JR Central"),
    ("Tokyo", "Sapporo", 480, "JR East et JR Hokkaido, Shinkansen + express"),
    ("Séoul", "Busan", 160, "Korail, KTX"),
    ("Séoul", "Gyeongju", 125, "Korail, KTX"),
    ("Séoul", "Jeonju", 100, "Korail, KTX"),
    ("Busan", "Gyeongju", 30, "Korail, KTX"),
    ("Taipei", "Taichung", 50, "THSR"),
    ("Taipei", "Tainan", 105, "THSR"),
    ("Taipei", "Kaohsiung", 95, "THSR"),
    ("Taichung", "Tainan", 40, "THSR"),
    ("Taichung", "Kaohsiung", 50, "THSR"),
    ("Tainan", "Kaohsiung", 15, "THSR"),
    ("Taipei", "Hualien", 130, "TRA"),
    ("Pékin", "Shanghai", 270, "China Railway, TGV"),
    ("Pékin", "Xi'an", 270, "China Railway, TGV"),
    ("Pékin", "Hangzhou", 280, "China Railway, TGV"),
    ("Pékin", "Canton", 500, "China Railway, TGV"),
    ("Shanghai", "Hangzhou", 50, "China Railway, TGV"),
    ("Shanghai", "Suzhou", 25, "China Railway, TGV"),
    ("Suzhou", "Hangzhou", 90, "China Railway, TGV"),
    ("Shanghai", "Canton", 420, "China Railway, TGV"),
    ("Shanghai", "Xi'an", 360, "China Railway, TGV"),
    ("Xi'an", "Chengdu", 190, "China Railway, TGV"),
    ("Canton", "Hong Kong", 50, "MTR et China Railway, TGV"),
    ("Canton", "Guilin", 160, "China Railway, TGV"),
    ("Guilin", "Hong Kong", 200, "China Railway, TGV"),
    ("Hanoï", "Ninh Binh", 135, "VNR"),
    ("Hué", "Da Nang", 150, "VNR"),
    ("Da Nang", "Nha Trang", 540, "VNR"),
    ("Nha Trang", "Hô Chi Minh-Ville", 450, "VNR"),
    ("Bangkok", "Ayutthaya", 90, "SRT"),
    ("Kuala Lumpur", "Ipoh", 140, "KTMB, ETS"),
    ("Kuala Lumpur", "George Town", 240, "KTMB, ETS jusqu'à Butterworth + ferry"),
    ("Ipoh", "George Town", 100, "KTMB, ETS"),
    ("Vientiane", "Vang Vieng", 60, "LCR, ligne Laos-Chine"),
    ("Vientiane", "Luang Prabang", 115, "LCR, ligne Laos-Chine"),
    ("Vang Vieng", "Luang Prabang", 60, "LCR, ligne Laos-Chine"),
    ("Phnom Penh", "Kampot", 270, "Royal Railway"),
    ("Jakarta", "Bandung", 45, "KCIC, Whoosh"),
    ("Jakarta", "Yogyakarta", 400, "KAI"),
    ("Jakarta", "Surabaya", 500, "KAI"),
    ("Yogyakarta", "Surabaya", 270, "KAI"),
    ("Surabaya", "Malang", 120, "KAI"),
    ("Bangkok", "Hua Hin", 240, "SRT"),
    ("Bangkok", "Kanchanaburi", 180, "SRT, depuis la gare de Thonburi"),
    ("Hô Chi Minh-Ville", "Mui Ne", 260, "VNR jusqu'à Phan Thiet, puis 20 min de route"),
    ("Bangkok", "Chiang Mai", 660, "SRT, train express de jour"),
    ("Kunming", "Lijiang", 200, "China Railway, train à grande vitesse"),
    ("Kunming", "Guilin", 330, "China Railway, train à grande vitesse"),
    ("Chengdu", "Kunming", 340, "China Railway, train à grande vitesse"),
    ("Vientiane", "Kunming", 600, "LCR, ligne Laos-Chine (passage de frontière compris)"),
    ("Luang Prabang", "Kunming", 480, "LCR, ligne Laos-Chine (passage de frontière compris)"),
]
# Trains de nuit : (A, B, minutes, départ en minutes depuis minuit, opérateur)
TRAINS_DE_NUIT = [
    ("Hanoï", "Hué", 780, 1170, "VNR, train de nuit SE"),
    ("Bangkok", "Hat Yai", 920, 910, "SRT, train de nuit"),
    ("Bangkok", "Surat Thani", 690, 1170, "SRT, train de nuit pour Koh Samui"),
    ("Hanoï", "Sapa", 540, 1290, "VNR, train de nuit jusqu'à Lao Cai, puis 1 h de bus"),
]


# Bateaux : (villes ou îles de départ, villes ou îles d'arrivée, port de départ, port d'arrivée,
#           traversée en minutes, compagnies). Le trajet jusqu'aux ports est estimé par la route.
DONSAK, NATHON, THONG_SALA, MAE_HAAD = (9.3333, 99.6833), (9.5340, 99.9360), (9.7120, 99.9940), (10.0870, 99.8280)
CONTINENT_SUD = ["Surat Thani", "Krabi", "Phuket", "Hat Yai"]
BATEAUX = [
    (["Bali"], ["Lombok"], (-8.5306, 115.5097), (-8.3500, 116.1270), 90, "bateaux rapides Padangbai - Bangsal"),
    (CONTINENT_SUD, ["Koh Samui"], DONSAK, NATHON, 90, "ferries Raja et Seatran, Donsak - Koh Samui"),
    (CONTINENT_SUD, ["Koh Phangan"], DONSAK, THONG_SALA, 150, "ferries Raja et Lomprayah, Donsak - Koh Phangan"),
    (CONTINENT_SUD, ["Koh Tao"], DONSAK, MAE_HAAD, 240, "Lomprayah, Donsak - Koh Tao"),
    (["Koh Samui"], ["Koh Phangan"], NATHON, THONG_SALA, 30, "Lomprayah et Seatran"),
    (["Koh Samui"], ["Koh Tao"], NATHON, MAE_HAAD, 105, "Lomprayah"),
    (["Koh Phangan"], ["Koh Tao"], THONG_SALA, MAE_HAAD, 75, "Lomprayah"),
]

# Nouvelles destinations (décembre 2026) : ports et traversées habituelles publiées.
RASSADA, TONSAI, KLONG_JILAD, SALADAN = (7.8836, 98.4011), (7.7390, 98.7720), (8.0530, 98.9140), (7.6380, 99.0390)
PAK_BARA, PATTAYA_LIPE, TELAGA = (6.8306, 99.7406), (6.4860, 99.3010), (6.3610, 99.6870)
LAEM_NGOP, KOH_CHANG = (12.1720, 102.3960), (12.1300, 102.3280)
RACH_GIA, HA_TIEN, BAI_VONG = (10.0120, 105.0800), (10.3830, 104.4880), (10.1630, 104.0440)
SIHANOUK, KOH_TOUCH = (10.6380, 103.5040), (10.6950, 103.2600)
SANUR, TOYAPAKEH, PADANGBAI, BANGSAL, GILI_T = ((-8.6780, 115.2630), (-8.6790, 115.4880), (-8.5306, 115.5097),
                                               (-8.3610, 116.1260), (-8.3510, 116.0420))
KUALA_PERLIS, KUAH, PENANG_JETTY = (6.3990, 100.1300), (6.3100, 99.8500), (5.4140, 100.3430)
KUALA_BESUT, PERHENTIAN, MERSING, TEKEK = (5.8300, 102.5600), (5.9100, 102.7300), (2.4312, 103.8405), (2.8160, 104.1600)
EL_NIDO, CORON = (11.1950, 119.4000), (12.0000, 120.2040)
CEBU_PIER, TAGBILARAN = (10.2950, 123.9050), (9.6470, 123.8540)
PENINSULE = ["Kuala Lumpur", "Ipoh", "Cameron Highlands", "Malacca"]
BATEAUX += [
    (["Phuket"], ["Koh Phi Phi"], RASSADA, TONSAI, 120, "ferries Phi Phi Cruiser et Andaman Wave Master"),
    (["Krabi"], ["Koh Phi Phi"], KLONG_JILAD, TONSAI, 90, "ferries et bateaux rapides de Krabi"),
    (["Koh Lanta"], ["Koh Phi Phi"], SALADAN, TONSAI, 90, "bateaux rapides de Koh Lanta"),
    (["Hat Yai"], ["Koh Lipe"], PAK_BARA, PATTAYA_LIPE, 90, "bateaux rapides de Pak Bara"),
    (["Koh Lanta"], ["Koh Lipe"], SALADAN, PATTAYA_LIPE, 240, "Tigerline et Satun Pakbara, bateau rapide"),
    (["Koh Phi Phi"], ["Koh Lipe"], TONSAI, PATTAYA_LIPE, 300, "Tigerline, bateau rapide"),
    (["Langkawi"], ["Koh Lipe"], TELAGA, PATTAYA_LIPE, 90, "bateaux rapides de Langkawi"),
    (["Bangkok", "Pattaya"], ["Koh Chang"], LAEM_NGOP, KOH_CHANG, 45, "ferries de Laem Ngop (Trat)"),
    (["Hô Chi Minh-Ville", "Can Tho"], ["Phu Quoc"], RACH_GIA, BAI_VONG, 150, "Superdong, Rach Gia - Phu Quoc"),
    (["Kampot"], ["Phu Quoc"], HA_TIEN, BAI_VONG, 90, "Superdong, Ha Tien - Phu Quoc"),
    (["Sihanoukville", "Phnom Penh", "Kampot"], ["Koh Rong"], SIHANOUK, KOH_TOUCH, 50,
     "bateaux rapides de Sihanoukville"),
    (["Bali"], ["Nusa Penida"], SANUR, TOYAPAKEH, 45, "bateaux rapides de Sanur"),
    (["Bali"], ["Gili Trawangan"], PADANGBAI, GILI_T, 120, "bateaux rapides de Padangbai"),
    (["Lombok"], ["Gili Trawangan"], BANGSAL, GILI_T, 25, "bateaux publics de Bangsal"),
    (["Nusa Penida"], ["Gili Trawangan"], TOYAPAKEH, GILI_T, 120, "bateaux rapides Nusa Penida - Gili"),
    (["George Town"], ["Langkawi"], PENANG_JETTY, KUAH, 165, "ferries Penang - Langkawi"),
    (PENINSULE + ["Hat Yai"], ["Langkawi"], KUALA_PERLIS, KUAH, 75, "ferries Kuala Perlis - Langkawi"),
    (PENINSULE + ["George Town"], ["Perhentian"], KUALA_BESUT, PERHENTIAN, 40, "bateaux rapides de Kuala Besut"),
    (["Kuala Lumpur", "Malacca", "Singapour"], ["Tioman"], MERSING, TEKEK, 120, "ferries de Mersing"),
    (["El Nido"], ["Coron"], EL_NIDO, CORON, 240, "Montenegro Lines et 2GO, bateau rapide"),
    (["Cebu"], ["Bohol"], CEBU_PIER, TAGBILARAN, 120, "OceanJet et SuperCat"),
]

BATEAUX += [
    (["Busan"], ["Fukuoka"], (35.1170, 129.0450), (33.6050, 130.4020), 220, "JR Kyushu Queen Beetle"),
]

# Vols réels courts ou entre aéroports régionaux, absents des règles : (A, B, minutes de vol, compagnies)
VOLS_REELS = [
    ("Busan", "Fukuoka", 55, "Jin Air, Air Busan"),
    ("Kuala Lumpur", "Singapour", 60, "Malaysia Airlines, Singapore Airlines, AirAsia"),
    ("Kuala Lumpur", "Medan", 70, "AirAsia, Malaysia Airlines"),
    ("Bangkok", "Siem Reap", 65, "Bangkok Airways"),
    ("Chiang Mai", "Krabi", 120, "Thai AirAsia"),
    ("Surabaya", "Mataram", 60, "Lion Air, Garuda"),
    ("Nha Trang", "Phu Quoc", 60, "Vietjet"),
]

# Billets combinés bus + bateau, durées habituelles publiées : (A, B, minutes, compagnie)
COMBINES = [
    ("Bangkok", "Koh Tao", 570, "Lomprayah, bus + bateau rapide via Chumphon"),
    ("Bangkok", "Koh Phangan", 660, "Lomprayah, bus + bateau rapide via Chumphon"),
    ("Bangkok", "Koh Samui", 720, "Lomprayah, bus + bateau rapide via Chumphon"),
    ("Bangkok", "Koh Chang", 360, "bus + ferry via Laem Ngop"),
    ("Pattaya", "Koh Chang", 270, "minibus + ferry via Laem Ngop"),
]

# Vols directs Paris - Asie (décembre 2026) : durée moyenne aller et retour publiée par les compagnies
# (l'aller vers l'est est plus court, le retour plus long), en minutes de vol.
VOLS_PARIS_ASIE = [
    ("Bangkok", 730, "Air France, Thai Airways"),
    ("Phuket", 750, "Air France (hiver)"),
    ("Hanoï", 730, "Vietnam Airlines"),
    ("Hô Chi Minh-Ville", 780, "Air France, Vietnam Airlines"),
    ("Singapour", 800, "Air France, Singapore Airlines"),
    ("Kuala Lumpur", 750, "Malaysia Airlines"),
    ("Manille", 840, "Air France"),
    ("Tokyo", 870, "Air France, Japan Airlines, ANA"),
    ("Osaka", 850, "Air France"),
    ("Séoul", 800, "Air France, Korean Air"),
    ("Pékin", 660, "Air France, Air China"),
    ("Shanghai", 750, "Air France, China Eastern"),
    ("Hong Kong", 765, "Air France, Cathay Pacific"),
    ("Canton", 735, "China Southern"),
    ("Taipei", 860, "EVA Air"),
]


def concerne(nom: str, ville: dict, liste: list[str]) -> bool:
    """La ville est dans la liste, par son nom ou par sa région (« Bali »)."""
    return nom in liste or ville.get("region") in liste


def transfert(ville: dict, port: tuple[float, float]) -> int:
    """Route estimée entre une ville et un port (1,3 km de route par km ; 35 km/h, ou 55 km/h au-delà de 30 km)."""
    km = distance_km(ville, {"lat": port[0], "lon": port[1]})
    return round(km * 1.3 / (35 if km < 30 else 55) * 60)


def distance_km(a: dict[str, float], b: dict[str, float]) -> float:
    """Distance à vol d'oiseau (formule de haversine)."""
    la1, lo1, la2, lo2 = map(math.radians, (a["lat"], a["lon"], b["lat"], b["lon"]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(h))


# Grandes plateformes de correspondance d'Asie (vols internationaux nombreux).
HUBS = {"Bangkok", "Singapour", "Kuala Lumpur", "Hong Kong", "Séoul", "Tokyo", "Osaka", "Taipei", "Manille",
        "Jakarta", "Denpasar", "Hô Chi Minh-Ville", "Hanoï", "Shanghai", "Pékin", "Canton"}


def vol_plausible(a: dict, b: dict, km: float) -> bool:
    """Règles prudentes, pour ne pas inventer de vols (relecture des données du 17/12/2026).

    - deux aéroports, au moins un international (niveau 2) ; pas de vol France - Asie (liste à part) ;
    - même pays : 400 km au moins (80 km si aucune route ne relie les deux villes : îles) ;
    - deux pays : deux aéroports internationaux, dont une grande plateforme (``HUBS``) à 4 000 km au plus,
      ou deux grandes plateformes à 6 000 km au plus ; 150 km au moins.
    Les aéroports régionaux (niveau 1) n'ont donc que des vols intérieurs vers un aéroport international.
    """
    if not (a["aeroport"] and b["aeroport"]) or max(a["aeroport"], b["aeroport"]) < 2:
        return False
    if (a["pays"] == "France") != (b["pays"] == "France"):
        return False
    if a["pays"] == b["pays"]:
        return km >= (400 if a["groupe"] == b["groupe"] else 80)
    if min(a["aeroport"], b["aeroport"]) < 2 or km < 150:
        return False
    hubs = (a["nom"] in HUBS) + (b["nom"] in HUBS)
    return (hubs == 2 and km <= 6000) or (hubs == 1 and km <= 4000)


def main() -> None:
    """Ajoute les trains d'Asie et les vols estimés dans transports.json."""
    villes = json.loads((DONNEES / "villes.json").read_text(encoding="utf-8"))["villes"]
    transports = json.loads((DONNEES / "transports.json").read_text(encoding="utf-8"))
    existants = {(t["de"], t["a"], t["mode"]) for t in transports["trajets"]}
    existants |= {(b, a, m) for a, b, m in existants}
    ajouts = []
    for a, b, duree, operateur in TRAINS_ASIE:
        assert a in villes and b in villes, (a, b)
        if (a, b, "train") not in existants:
            ajouts.append({"de": a, "a": b, "mode": "train", "duree": duree, "source": SOURCE_TRAIN.format(operateur)})
    for a, b, duree, depart, operateur in TRAINS_DE_NUIT:
        if (a, b, "train de nuit") not in existants:
            ajouts.append(
                {
                    "de": a,
                    "a": b,
                    "mode": "train de nuit",
                    "duree": duree,
                    "depart": depart,
                    "source": SOURCE_TRAIN.format(operateur),
                }
            )
    for depart, arrivee, port_a, port_b, traversee, compagnies in BATEAUX:
        for a, va in villes.items():
            for b, vb in villes.items():
                if concerne(a, va, depart) and concerne(b, vb, arrivee) and (a, b, "bateau") not in existants:
                    route = transfert(va, port_a) + transfert(vb, port_b)
                    duree = 5 * round((route + traversee) / 5)
                    ajouts.append({"de": a, "a": b, "mode": "bateau", "duree": duree, "estimation": True,
                                   **({"modes": ["bus", "bateau"]} if route > 90 else {}),
                                   "source": f"{compagnies} (environ {traversee} min) + transferts estimés"})
    for a, b, duree, compagnies in VOLS_REELS:
        if (a, b, "avion") not in existants:
            ajouts.append({"de": a, "a": b, "mode": "avion", "duree": duree, "qualite": "publiée",
                           "source": f"vol direct ({compagnies}), durée habituelle publiée"})
    for ville, duree, compagnies in VOLS_PARIS_ASIE:
        assert ville in villes, ville
        if ("Paris", ville, "avion") not in existants:
            ajouts.append({"de": "Paris", "a": ville, "mode": "avion", "duree": duree,
                           "source": f"vol direct ({compagnies}), durée moyenne aller et retour publiée"})
    for a, b, duree, compagnie in COMBINES:
        if (a, b, "bateau") not in existants:
            ajouts.append({"de": a, "a": b, "mode": "bateau", "duree": duree, "modes": ["bus", "bateau"],
                           "source": SOURCE_TRAIN.format(compagnie)})
    noms = sorted(villes)
    for i, a in enumerate(noms):
        for b in noms[i + 1 :]:
            km = distance_km(villes[a], villes[b])
            if (a, b, "avion") not in existants and vol_plausible({**villes[a], "nom": a}, {**villes[b], "nom": b}, km):
                ajouts.append(
                    {
                        "de": a,
                        "a": b,
                        "mode": "avion",
                        "duree": round((30 + km / 750 * 60) / 5) * 5,
                        "estimation": True,
                        "source": "vol estimé d'après la distance (aucune API de vols gratuite)",
                    }
                )
    transports["trajets"] += ajouts
    (DONNEES / "transports.json").write_text(json.dumps(transports, ensure_ascii=False, indent=1), encoding="utf-8")
    print(
        f"{sum(1 for t in ajouts if 'train' in t['mode'])} trains, "
        f"{sum(1 for t in ajouts if t['mode'] == 'avion')} vols "
        f"et {sum(1 for t in ajouts if t['mode'] == 'bateau')} bateaux ajoutés"
    )


if __name__ == "__main__":
    main()
