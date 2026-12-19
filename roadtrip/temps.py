"""Conversions d'heures et de dates.

Le programme compte en minutes depuis minuit du premier jour du voyage :
1500 minutes = jour 2 à 01:00. La date réelle du voyage n'est utilisée que pour
l'affichage (paramètre ``date_depart``), jamais dans le calcul.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Optional

from .config import HEURE_DEBUT_VISITE, HEURE_FIN_VISITE, HEURE_REVEIL, JOURS_SEMAINE, MINUTES_PAR_JOUR, MOIS


def heure_en_minutes(heure: str) -> int:
    """Convertit "15:30" en 930 minutes depuis minuit."""
    moment = datetime.strptime(heure, "%H:%M")
    return moment.hour * 60 + moment.minute


def numero_jour(minutes: int) -> int:
    """Numéro du jour (0 = premier jour) d'un moment du voyage."""
    return minutes // MINUTES_PAR_JOUR


def debut_du_jour(minutes: int) -> int:
    """Minuit du jour qui contient ce moment."""
    return numero_jour(minutes) * MINUTES_PAR_JOUR


def lendemain_matin(minutes: int) -> int:
    """Le lendemain à l'heure du réveil."""
    return debut_du_jour(minutes) + MINUTES_PAR_JOUR + HEURE_REVEIL


def nom_du_jour(numero: int, date_depart: Optional[date] = None) -> str:
    """Numéro 0 = 1er jour. Avec la date de départ : "samedi 14 mars", sinon "Jour 1"."""
    if date_depart is None:
        return f"Jour {numero + 1}"
    jour = date_depart + timedelta(days=numero)
    return f"{JOURS_SEMAINE[jour.weekday()]} {jour.day} {MOIS[jour.month - 1]}"


def heure_seule(minutes: int) -> str:
    """Heure "HH:MM" d'un moment, sans le jour."""
    reste = minutes % MINUTES_PAR_JOUR
    return f"{reste // 60:02d}:{reste % 60:02d}"


def minutes_en_jour_heure(minutes: int, date_depart: Optional[date] = None) -> str:
    """Moment écrit "samedi 14 mars à 15:30" (ou "Jour 1 à 15:30" sans date)."""
    return f"{nom_du_jour(numero_jour(minutes), date_depart)} à {heure_seule(minutes)}"


def formater_minutes(total: int) -> str:
    """Durée écrite en heures : 135 -> "2 h 15", 120 -> "2 h"."""
    h, m = total // 60, total % 60
    return f"{h} h {m:02d}" if m else f"{h} h"


def formater_duree(heures: float) -> str:
    """Durée en heures écrite comme formater_minutes : 1.5 -> "1 h 30"."""
    return formater_minutes(round(heures * 60))


def ramener_dans_plage(heure: int, debut: int, fin: int) -> int:
    """Si l'heure est hors de la plage [debut, fin[, on avance au prochain "debut"."""
    heure_dans_le_jour = heure % MINUTES_PAR_JOUR

    if heure_dans_le_jour < debut:
        return debut_du_jour(heure) + debut
    if heure_dans_le_jour >= fin:
        return debut_du_jour(heure) + MINUTES_PAR_JOUR + debut
    return heure


def faire_activite(heure: int, duree_minutes: int) -> int:
    """Heure de fin d'une visite faite seulement entre HEURE_DEBUT_VISITE et HEURE_FIN_VISITE.


    Si elle ne tient pas dans la journée, elle continue le lendemain.
    """
    reste = duree_minutes

    while reste > 0:
        heure = ramener_dans_plage(heure, HEURE_DEBUT_VISITE, HEURE_FIN_VISITE)
        fin_des_visites = debut_du_jour(heure) + HEURE_FIN_VISITE
        possible = min(reste, fin_des_visites - heure)
        heure += possible
        reste -= possible

    return heure


def formater_date(jour: date) -> str:
    """Date complète : "samedi 14 mars 2027"."""
    return f"{JOURS_SEMAINE[jour.weekday()]} {jour.day} {MOIS[jour.month - 1]} {jour.year}"
