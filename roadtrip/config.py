"""Règles du voyage et réglages par défaut.

Toutes les valeurs modifiables du programme sont ici, en MAJUSCULES : on change
une règle sur une seule ligne, sans toucher au calcul.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

from .modeles import Preferences

MINUTES_PAR_JOUR = 24 * 60

# ------------------------------------------------------------
# 0. RÈGLES DU VOYAGE (modifiables)
# ------------------------------------------------------------
HEURE_REVEIL = 6 * 60          # sans conduite de nuit, la route commence à 06:00
HEURE_COUCHER = 22 * 60        # … et s'arrête à 22:00
MARGE_FIN_TRAJET = 60          # tolérance d'1 h pour terminer un trajet
HEURE_DERNIER_DEPART = 18 * 60 # après un simple passage, on ne repart pas après 18:00
HEURE_DEPART_HOTEL = 9 * 60    # départ prévu après une nuit à l'hôtel (si le check-out le permet)
HEURE_DEBUT_VISITE = 9 * 60    # les visites ont lieu entre 09:00…
HEURE_FIN_VISITE = 19 * 60     # … et 19:00
PENALITE_IMPREVU = 3 * 60      # une alerte ou une nuit imprévue "coûte" autant que 3 h de trajet
AVANCE_TOLEREE = 30            # arrivée acceptée jusqu'à 30 min avant l'ouverture du check-in
MARGE_SECURITE_CHECK_IN = 30   # en dessous de 30 min avant la fermeture : arrivée serrée
ATTENTE_MAX = 3 * 60           # au-delà de 3 h d'attente du check-in : on propose deux options
GAIN_MIN_AUTRE_MODE = 2 * 60   # on propose un autre mode s'il fait gagner au moins 2 h de visite
NUITS_MAX_PAR_VILLE = 30

# Temps « porte à porte » ajouté au temps de vol ou de train (aller à l'aéroport
# ou à la gare, contrôles, transferts). Valeurs utilisées par le comparateur Omio :
# environ 3 h pour un vol, 30 min pour un train ou un bus.
TEMPS_EN_PLUS = {"avion": 3 * 60, "train": 30, "train de nuit": 30, "bus": 30, "bus de nuit": 30, "bateau": 45}
HORAIRES_HABITUELS = ("15:00", "22:00", "11:00")   # hôtel pas encore choisi : check-in, check-out
BUS_MAX_ROUTE = 14 * 60       # bus estimé seulement si la route fait 14 h au plus
BUS_DE_NUIT_DES = 8 * 60       # au-delà de 8 h, le bus roule de nuit (bus-couchettes)
BUS_DEPART_NUIT = 21 * 60      # départ habituel d'un bus de nuit
BUS_LENTEUR = 1.25            # un bus met environ 25 % de plus que la voiture (+ 15 min d'arrêts)

# Passage de frontière : durée impossible à prévoir, affichée seulement à titre indicatif.
ESTIMATION_FRONTIERE = "de 30 min à 2 h de plus pour les formalités (estimation, selon l'affluence)"

# Préférences par défaut (modifiables par le voyageur sur l'écran de préférences).
PREFERENCES_PAR_DEFAUT: Preferences = {
    "mode": "voiture",           # véhicule conduit : voiture, van, moto
    "duree_securite": 8 * 60,    # durée maximale d'un trajet en voiture (minutes)
    "conduite_nuit": False,      # accepter de rouler la nuit ?
    "nb_pauses": 0,              # pauses repos par trajet en voiture
    "duree_pause": 20,           # durée d'une pause (minutes)
    "proposer_mode": True,       # proposer un mode de transport plus adapté ?
    "attente": "demander",       # si l'attente du check-in dépasse 3 h : demander / plus tard / plus tôt
    "recherche_en_ligne": False, # chercher en ligne (OpenStreetMap) une ville inconnue ?
}
VEHICULES = ["voiture", "van", "moto"]

JOURS_SEMAINE = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet",
        "août", "septembre", "octobre", "novembre", "décembre"]

NOMBRES_EN_LETTRES = {"zéro": 0, "zero": 0, "un": 1, "une": 1, "deux": 2, "trois": 3,
                      "quatre": 4, "cinq": 5, "six": 6, "sept": 7, "huit": 8, "neuf": 9,
                      "dix": 10, "onze": 11, "douze": 12, "quinze": 15, "vingt": 20,
                      "trente": 30, "quarante": 40, "quarante-cinq": 45}

ETAPES_MAX_PROPOSEES = 3       # villes étapes proposées au plus pour un trajet trop long
DESTINATIONS_MAX_EXACT = 8     # au-delà, recherche rapide (heuristique) au lieu de tous les ordres


# Trajet avec correspondance (deux villes sans liaison directe) : temps pour changer de transport.
CORRESPONDANCE = 120


def charger_env(fichier: Optional[Path] = None) -> None:
    """Lit le fichier ``.env`` à la racine du projet (s'il existe) : ``NOM=valeur`` par ligne.

    Les clés d'API n'apparaissent jamais dans le code : elles sont dans ``.env``, ignoré par git
    (modèle : ``.env.example``). Une variable déjà définie dans le système n'est pas remplacée.
    """
    fichier = fichier or Path(__file__).resolve().parent.parent / ".env"
    if not fichier.is_file():
        return
    for ligne in fichier.read_text(encoding="utf-8").splitlines():
        nom, egal, valeur = ligne.strip().partition("=")
        if egal and nom and not nom.startswith("#") and valeur.strip():
            os.environ.setdefault(nom.strip(), valeur.strip().strip('"').strip("'"))
