"""Comprendre ce que tape le voyageur.

Chaque fonction transforme un texte en valeur, ou renvoie ``None`` si le texte n'est
pas compris : le programme ne devine jamais en silence. Ces fonctions ne posent
aucune question : elles servent au terminal comme à la page web.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime
from difflib import get_close_matches
from typing import Optional, Union

from .config import MOIS, NOMBRES_EN_LETTRES
from .donnees import alias_villes, villes_connues


def sans_accents(texte: str) -> str:
    """Texte en minuscules sans accents ("Fès" -> "fes"), pour comparer des noms."""
    decompose = unicodedata.normalize("NFD", texte.lower())
    return "".join(c for c in decompose if unicodedata.category(c) != "Mn")


def lire_nombre(texte: str) -> Optional[int]:
    """Nombre écrit en chiffres ou en lettres ("2" ou "deux" -> 2), ou None."""
    texte = texte.strip().lower()
    if texte.isdigit():
        return int(texte)
    return NOMBRES_EN_LETTRES.get(texte)


def normaliser_ville(texte: str) -> str:
    """Espaces en trop, noms alternatifs, accents, majuscules."""
    texte = " ".join(texte.split())
    cle = sans_accents(texte)
    if cle in alias_villes:
        return alias_villes[cle]
    for ville in villes_connues():              # "fes" -> "Fès", "MARSEILLE" -> "Marseille"
        if sans_accents(ville) == cle:
            return ville
    return texte.title()


def ville_proche(texte: str) -> Optional[str]:
    """Ville connue la plus ressemblante (faute de frappe), ou None."""
    cles = {sans_accents(v): v for v in villes_connues()}
    trouvees = get_close_matches(sans_accents(texte), list(cles), n=1, cutoff=0.75)
    return cles[trouvees[0]] if trouvees else None


def normaliser_heure(texte: str) -> Optional[str]:
    """Heure au format "HH:MM", ou None si elle n'est pas comprise.

    Formes acceptées : 15:00, 15h, 15h30, 15H30, 9h, 15, « 15 heures », 14.30,
    « 8h du matin », midi, minuit, 2pm, 8am, 8:30pm.
    """
    texte = texte.strip().lower()
    texte = texte.replace("du matin", "").replace("heures", "h").replace("heure", "h")
    texte = texte.replace("midi", "12h").replace("minuit", "0h")
    texte = texte.replace(" ", "").replace(".", ":")

    morceaux = re.fullmatch(r"(\d{1,2})(?::(\d{2}))?(am|pm)", texte)   # 2pm, 8:30am
    if morceaux:
        heures, minutes = int(morceaux.group(1)), int(morceaux.group(2) or 0)
        if not 1 <= heures <= 12 or minutes > 59:
            return None
        heures = heures % 12 + (12 if morceaux.group(3) == "pm" else 0)
        return f"{heures:02d}:{minutes:02d}"

    morceaux = re.fullmatch(r"(\d{1,2})(?:[h:](\d{2})?)?", texte)       # 15h30, 15:30, 15
    if morceaux is None:
        return None
    heures, minutes = int(morceaux.group(1)), int(morceaux.group(2) or 0)
    if heures > 23 or minutes > 59:
        return None
    return f"{heures:02d}:{minutes:02d}"


def heure_valide(texte: str) -> bool:
    """Vrai si le texte est une heure comprise."""
    return normaliser_heure(texte) is not None


def lire_nuits(texte: str) -> Union[int, str, None]:
    """Nombre de nuits ("2", "2 nuits", "deux").


    Renvoie "jours" pour "3 jours" ou "2 soirs" : c'est ambigu, il faut redemander en nuits.
    """
    texte = texte.strip().lower()
    if re.search(r"jour|soir|journ", texte):
        return "jours"
    texte = re.sub(r"\s*nuits?$", "", texte)
    return lire_nombre(texte)


def lire_duree_heures(texte: str) -> Optional[float]:
    """Nombre d'heures, ou None si la durée n'est pas comprise.

    Formes acceptées : "2", "2h", "1,5", "1h30", "1h 30", "90 min", "0h45",
    "trois heures", "1h et demie".
    """
    texte = texte.strip().lower().replace(",", ".")
    texte = texte.replace("heures", "h").replace("heure", "h").replace("minutes", "min")
    texte = texte.replace(" et demie", "h30").replace("hh", "h")

    morceaux = re.fullmatch(r"(\d+)\s*min", texte)                       # 90 min
    if morceaux:
        return int(morceaux.group(1)) / 60
    morceaux = re.fullmatch(r"([\w.]+)\s*h\s*(\d{1,2})?", texte)        # 1h30, 2h, 2.5h, trois h
    if morceaux:
        heures: Optional[float] = lire_nombre(morceaux.group(1))
        if heures is None and re.fullmatch(r"\d+(\.\d+)?", morceaux.group(1)):
            heures = float(morceaux.group(1))
        minutes = int(morceaux.group(2) or 0)
        if heures is None or minutes > 59:
            return None
        return heures + minutes / 60
    try:
        return float(texte)                                             # 2, 1.5
    except ValueError:
        nombre = lire_nombre(texte)
        return None if nombre is None else float(nombre)


def lire_minutes(texte: str) -> Optional[int]:
    """Durée courte en minutes : "20", "20 min", "0h20", "1h" -> minutes, ou None."""
    texte = texte.strip().lower()
    morceaux = re.fullmatch(r"(\w+)\s*(?:min|minutes?)?", texte)
    if morceaux and lire_nombre(morceaux.group(1)) is not None:
        return lire_nombre(morceaux.group(1))
    heures = lire_duree_heures(texte)
    return None if heures is None else round(heures * 60)


def lire_date(texte: str, aujourd_hui: Optional[date] = None) -> Optional[date]:
    """Date écrite 14/03/2027, 14/03/27, 2027-03-14, "14 mars" ou "le 14 mars 2027".


    Sans année : l'année en cours, ou la suivante si la date est déjà passée.
    """
    aujourd_hui = aujourd_hui or date.today()
    texte = texte.strip().lower()
    if texte.startswith("le "):
        texte = texte[3:]
    for format_date in ("%d/%m/%Y", "%d/%m/%y", "%d-%m-%Y", "%d.%m.%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(texte, format_date).date()
        except ValueError:
            pass
    morceaux = re.fullmatch(r"(\d{1,2})\s+([a-zéû]+)(?:\s+(\d{4}))?", texte)
    if morceaux and morceaux.group(2) in MOIS:
        jour, mois = int(morceaux.group(1)), MOIS.index(morceaux.group(2)) + 1
        annee = int(morceaux.group(3)) if morceaux.group(3) else aujourd_hui.year
        try:
            resultat = date(annee, mois, jour)
        except ValueError:
            return None
        if morceaux.group(3) is None and resultat < aujourd_hui:
            resultat = date(annee + 1, mois, jour)
        return resultat
    return None


def annee_indiquee(texte: str) -> bool:
    """Vrai si la date tapée contient l'année (14/03/2027 : oui ; "14 mars" : non)."""
    texte = texte.strip()
    return bool(re.search(r"\d{4}", texte) or re.fullmatch(r"\d{1,2}[/.-]\d{1,2}[/.-]\d{2}", texte))
