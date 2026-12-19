"""Tableau de qualité des données, recalculé à partir des fichiers (pour docs/METHODE.md).

    python outils/qualite_donnees.py           (affiche le tableau)
    python outils/qualite_donnees.py --ecrire  (le remplace dans docs/METHODE.md)

Pour chaque mode : nombre de trajets, et part mesurée (horaires officiels, OSRM), publiée
(durées des compagnies) ou estimée (calcul d'après la distance). Les chiffres ne sont donc
jamais recopiés à la main.
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
DONNEES = RACINE / "roadtrip" / "donnees"
DEBUT, FIN = "<!-- qualite-debut -->", "<!-- qualite-fin -->"


def tableau() -> str:
    """Le tableau Markdown de la qualité des données, par mode."""
    villes = json.loads((DONNEES / "villes.json").read_text(encoding="utf-8"))["villes"]
    routes = json.loads((DONNEES / "routes.json").read_text(encoding="utf-8"))["zones"]
    trajets = json.loads((DONNEES / "transports.json").read_text(encoding="utf-8"))["trajets"]
    mesurees = sum(len(set(z.get("villes_mesurees", z["villes"]))) * (len(set(z.get("villes_mesurees", z["villes"])))
                   - 1) for z in routes)
    toutes = sum(len(z["villes"]) * (len(z["villes"]) - 1) for z in routes)
    pays = Counter(v["pays"] for v in villes.values())
    lignes = [f"{len(villes)} villes dans {len(pays)} pays, {len(routes)} groupes de villes reliées par la route.", "",
              "| Mode | Trajets | Mesurés | Publiés | Estimés |", "|---|---|---|---|---|",
              f"| Voiture (sens compris) | {toutes} | {mesurees} (OSRM) | 0 | {toutes - mesurees} |"]
    par_mode: dict[str, Counter[str]] = {}
    for t in trajets:
        par_mode.setdefault(t["mode"], Counter())[t.get("qualite", "publiée")] += 1
    for mode in ("train", "train de nuit", "bus", "avion", "bateau"):
        c = par_mode.get(mode, Counter())
        lignes.append(f"| {mode} | {sum(c.values())} | {c['mesurée']} | {c['publiée']} | {c['estimée']} |")
    lignes += ["", "Mesuré : horaires SNCF (GTFS) et temps de route OSRM. Publié : durée habituelle annoncée par les "
               "compagnies (source indiquée pour chaque trajet). Estimé : calculé d'après la distance (vols, bus, "
               "transferts jusqu'aux ports). S'y ajoutent au chargement les bus estimés d'après la route et les "
               "trajets avec correspondance, toujours affichés « durée estimée »."]
    return "\n".join(lignes)


def main() -> None:
    """Affiche le tableau, ou le remplace dans docs/METHODE.md avec ``--ecrire``."""
    texte = tableau()
    if "--ecrire" not in sys.argv:
        print(texte)
        return
    methode = RACINE / "docs" / "METHODE.md"
    contenu = methode.read_text(encoding="utf-8")
    debut, fin = contenu.index(DEBUT) + len(DEBUT), contenu.index(FIN)
    methode.write_text(contenu[:debut] + "\n" + texte + "\n" + contenu[fin:], encoding="utf-8")
    print("docs/METHODE.md mis à jour")


if __name__ == "__main__":
    main()
