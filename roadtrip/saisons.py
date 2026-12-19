"""Saison des pluies et hiver froid d'une ville, pour le mois du séjour (avis indicatif).

Les mois viennent de ``donnees/saisons.json`` : d'abord la ville (quand sa région a un autre
climat que le reste du pays, comme les îles du golfe de Thaïlande), sinon le pays.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any, Optional

from .donnees import pays_des_villes

_SAISONS: dict[str, Any] = json.loads(
    (Path(__file__).parent / "donnees" / "saisons.json").read_text(encoding="utf-8"))

MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre",
        "octobre", "novembre", "décembre"]


def climat(ville: str) -> dict[str, list[int]]:
    """Mois de pluie et de froid de la ville (sa région, sinon son pays ; vide si rien de connu)."""
    infos = _SAISONS["villes"].get(ville) or _SAISONS["pays"].get(pays_des_villes.get(ville, ""), {})
    return {"pluie": list(infos.get("pluie", [])), "froid": list(infos.get("froid", []))}


def meteo(ville: str, mois: int) -> Optional[str]:
    """Avertissement pour ce mois (« saison des pluies », « hiver froid »), ou None."""
    c = climat(ville)
    if mois in c["pluie"]:
        return "saison des pluies (averses fréquentes)"
    if mois in c["froid"]:
        return "hiver froid (neige possible)"
    return None


def avertissements_meteo(sejours: list[tuple[str, date]]) -> list[str]:
    """Une ligne par ville concernée, pour le mois où l'on y arrive : (ville, date d'arrivée)."""
    lignes, vues = [], set()
    for ville, jour in sejours:
        texte = meteo(ville, jour.month)
        if texte and ville not in vues:
            vues.add(ville)
            lignes.append(f"Météo : {ville} en {MOIS[jour.month - 1]}, {texte} — indication générale, "
                          "à vérifier avant de partir.")
    return lignes
