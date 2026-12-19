"""Essai réel du module API, à lancer sur un ordinateur connecté à internet.

    python outils/essai_api.py      (depuis le dossier du projet)

Chaque vérification affiche OK ou ERREUR. Copiez tout ce qui s'affiche
pour le rapport (ou pour corriger le module en cas d'erreur).
"""

import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from roadtrip import api  # noqa: E402
from roadtrip.config import PREFERENCES_PAR_DEFAUT  # noqa: E402
from roadtrip.donnees import coordonnees_villes, pays_des_villes, temps_trajet  # noqa: E402
from roadtrip.temps import formater_minutes  # noqa: E402
from roadtrip.transports import limite_conduite  # noqa: E402

resultats = []


def verifier(nom: str, condition: bool, detail: str = "") -> None:
    """Affiche OK ou ERREUR pour une vérification."""
    resultats.append(condition)
    print(f"{'OK    ' if condition else 'ERREUR'} {nom}" + (f" — {detail}" if detail else ""))


def main() -> None:
    """Lance les 7 vérifications."""
    print("Essai réel du module API —", time.strftime("%d/%m/%Y %H:%M"))
    if os.path.exists(api.FICHIER_CACHE):
        os.remove(api.FICHIER_CACHE)                 # on part d'un cache vide pour tout tester
        api.ETAT["cache"] = None

    # 1. Nominatim trouve une ville absente des données (Angers) : les services sont vraiment appelés.
    debut = time.monotonic()
    angers = api.geocoder("Angers")
    verifier("1. Nominatim trouve Angers", angers is not None and angers.get("pays") == "France", str(angers))
    if angers is None:
        print("\nNominatim ne répond pas : vérifiez la connexion internet, puis relancez.")
        return

    # 2. OSRM calcule les temps de route et la ville est ajoutée à la maquette.
    temps, pays, autres = dict(temps_trajet), dict(pays_des_villes), {}
    # Comme dans l'application : les coordonnées des villes connues ne sont pas redemandées.
    ville = api.ajouter_ville("Angers", temps, pays, autres, limite_conduite(PREFERENCES_PAR_DEFAUT),
                              coordonnees_villes)
    paris_angers = temps.get(("Paris", "Angers"))
    verifier("2. OSRM calcule Paris → Angers", ville == "Angers" and paris_angers is not None,
             f"{formater_minutes(paris_angers)} de route" if paris_angers else "aucun temps reçu")
    if paris_angers:
        verifier("3. Le temps de route est vraisemblable (entre 2 h 30 et 4 h 30)", 150 <= paris_angers <= 270)
    duree = time.monotonic() - debut
    print(f"       (premier ajout de ville : {duree:.1f} s)")

    # 3. Le cache évite de redemander.
    verifier("4. Le fichier cache_api.json est créé", os.path.exists(api.FICHIER_CACHE), api.FICHIER_CACHE)
    debut = time.monotonic()
    api.ajouter_ville("Angers", dict(temps_trajet), dict(pays_des_villes), {}, 540, coordonnees_villes)
    verifier("5. Le deuxième ajout vient du cache (moins d'une demi-seconde)",
             time.monotonic() - debut < 0.5, f"{time.monotonic() - debut:.2f} s")

    # 4. Une ville d'un pays qui n'est plus dans le champ du projet (Italie).
    verifier("6. « Roma » (Italie, hors du champ) est refusée", api.ajouter_ville(
        "Roma", dict(temps_trajet), dict(pays_des_villes), {}, 540, coordonnees_villes) is None)

    # 5. Une ville hors des zones de la démonstration.
    verifier("7. Berlin (hors zones) est refusée sans planter",
             api.ajouter_ville("Berlin", dict(temps_trajet), dict(pays_des_villes), {}, 540,
                               coordonnees_villes) is None)

    print(f"\nRésultat : {sum(resultats)} vérification(s) réussie(s) sur {len(resultats)}.")
    print("Dernier essai à faire à la main : couper le wifi, lancer « python -m roadtrip », activer la recherche "
          "en ligne (choix 8) et taper Angers. Le message « service en ligne indisponible » doit s'afficher.")


if __name__ == "__main__":
    main()
