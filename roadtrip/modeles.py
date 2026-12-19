"""Structures de données de l'assistant.

Les dictionnaires qui circulent dans le programme sont décrits par des ``TypedDict`` :
leurs clés sont connues et vérifiées par ``mypy``. Les résultats et les questions
posées au voyageur sont des ``dataclass`` : on écrit ``solution.planning`` au lieu
de ``meilleur[4]``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any, Literal, Optional, TypedDict, Union

#: Une heure écrite "HH:MM".
Heure = str


class Preferences(TypedDict):
    """Réglages du voyageur (écran de préférences)."""

    mode: str                  # véhicule conduit : voiture, van ou moto
    duree_securite: int        # durée maximale d'un trajet en voiture (minutes)
    conduite_nuit: bool        # accepter de rouler la nuit ?
    nb_pauses: int             # pauses repos par trajet en voiture
    duree_pause: int           # durée d'une pause (minutes)
    proposer_mode: bool        # proposer un mode de transport plus adapté ?
    attente: str               # attente de plus de 3 h : "demander", "plus tard" ou "plus tôt"
    recherche_en_ligne: bool   # chercher en ligne une ville inconnue ?


class Destination(TypedDict, total=False):
    """Une étape du voyage telle que le voyageur la saisit."""

    ville: str
    nuits: int                       # 0 = simple passage
    temps_visite: float              # heures (simple passage seulement)
    hotel: Optional[str]
    check_in_debut: Optional[Heure]
    check_in_fin: Optional[Heure]
    check_out: Optional[Heure]
    fin: bool                        # ville d'arrivée du voyage ajoutée à la fin
    horaires_habituels: bool         # hôtel pas encore choisi : horaires habituels, à confirmer


class Billet(TypedDict, total=False):
    """Billet déjà réservé par le voyageur pour un sens du trajet."""

    depart: int             # départ porte à porte (minutes depuis minuit, temps d'accès déduit)
    duree: int              # minutes à bord
    date: str               # AAAA-MM-JJ, si le voyageur l'a donnée


class Transport(TypedDict, total=False):
    """Un autre mode de transport possible pour un trajet."""

    mode: str               # "avion", "train" ou "train de nuit"
    duree: int              # minutes à bord
    depart: int             # heure de départ fixe (minutes depuis minuit), train de nuit
    estimation: bool        # durée estimée d'après la distance (module API)
    billets: dict[str, Billet]   # billets déjà réservés, par sens du trajet ("Paris|Lyon")
    via: str                # trajet avec correspondance : la ville où l'on change (Phuket)
    modes: list[str]        # trajet en plusieurs modes, dans l'ordre (["avion", "bateau"])
    sens: str               # ville de départ pour lire ``modes`` dans l'ordre
    qualite: str            # « mesurée », « publiée » ou « estimée »


class Train(TypedDict):
    """Un train réel choisi dans les horaires SNCF."""

    depart: int             # minutes depuis le début du voyage
    duree: int
    type: str
    lendemain: bool         # plus de train ce jour-là : premier train possible du lendemain
    dernier: int            # heure du dernier train de la journée (minutes depuis minuit)


class InfoTrajet(TypedDict, total=False):
    """Description d'un trajet avec le mode retenu."""

    mode: str
    a_bord: int             # minutes dans le véhicule, le train ou l'avion
    duree: int              # minutes porte à porte (avec pauses ou temps d'accès)
    conduite: int           # minutes conduites par le voyageur (0 hors voiture)
    nb_pauses: int
    depart_fixe: Optional[int]
    de_nuit: bool
    estimation: bool
    reserve: bool           # billet déjà réservé : ni train réel, ni changement d'heure
    via: str                # correspondance dans cette ville (trajet en deux parties)
    modes: list[str]        # modes successifs d'un trajet combiné (["avion", "bateau"])
    train: Train


#: Une étape du planning calculé (nombreuses clés : voir ``planning.construire_planning``).
EtapePlanning = dict[str, Any]
#: Une nuit : (numéro du jour, ville ou None, texte, type de nuit).
Nuit = tuple[int, Optional[str], str, str]
#: Un événement du programme : (minute depuis le début du voyage, texte).
Evenement = tuple[int, str]


class Decisions(TypedDict):
    """Choix déjà faits par le voyageur pendant le calcul."""

    modes: dict[tuple[str, str], Transport]   # autre mode accepté, par paire de villes
    refus: set[tuple[str, str]]               # autre mode proposé puis refusé
    attente: dict[tuple[str, str], str]       # "plus tard" ou "plus tôt", par paire de villes
    retirees: list[str]                       # villes retirées (jamais reproposées)
    liens: list[tuple[str, str]]              # (A, B) : B juste après A (mode choisi dans le formulaire)


class _VoyageObligatoire(TypedDict):
    """Champs toujours présents d'un voyage."""

    ville_depart: str
    date: Optional[date]
    heure: Heure
    destinations: list[Destination]
    preferences: Preferences
    fin: Optional[str]
    decisions: Decisions


class Voyage(_VoyageObligatoire, total=False):
    """Tout ce que le voyageur a saisi, plus ses décisions (et l'itinéraire choisi parmi les cartes)."""

    scenario: str                     # "rapide", "voiture" ou "sans_voiture"
    ordre_fixe: bool                  # « garder mon ordre » : le voyageur a déjà son itinéraire


@dataclass
class Solution:
    """Un ordre de visite évalué."""

    score: int                      # temps de trajet + pénalités d'imprévus
    fin: int                        # fin du voyage (minutes depuis le début)
    route: list[Destination]
    temps: int                      # temps de trajet total (minutes)
    planning: list[EtapePlanning]


@dataclass
class Resultat:
    """Le voyage organisé, prêt à afficher."""

    solution: Solution
    sans_imprevu: Optional[Solution]
    approche: bool = False          # True : recherche rapide (plus de 8 étapes)


@dataclass
class Option:
    """Un choix proposé au voyageur."""

    texte: str
    action: Literal["etape", "mode", "retirer", "oui", "non", "plus tard", "plus tôt"]
    valeur: Any = None              # villes possibles, transport ou ville à retirer


@dataclass
class Question:
    """Une question du moteur, que l'interface (terminal ou web) affiche."""

    type: Literal["trajet_trop_long", "autre_mode", "attente"]
    lignes: list[str]               # texte à afficher avant les options
    invite: str                     # texte de la demande ("Votre choix : "…)
    options: list[Option]
    cle: tuple[str, str]            # paire de villes concernée
    details: dict[str, Any] = field(default_factory=dict)


@dataclass
class Impossible:
    """Aucun voyage possible avec les données."""

    lignes: list[str]


Etape = Union[Question, Resultat, Impossible]
