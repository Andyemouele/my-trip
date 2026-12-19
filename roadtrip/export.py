"""Export du programme au format agenda (iCalendar, .ics), lisible par Google Agenda, Outlook, Apple Calendrier.

Un événement par trajet (heure de départ et d'arrivée) et un événement « journée entière »
par séjour à l'hôtel. Les heures sont locales (sans fuseau horaire) : celles du programme.

Les rappels (``rappels()``) sont ajoutés aux trajets sous forme d'alarmes : le téléphone les
affiche comme des notifications, même sans connexion :

- la veille d'un train, d'un bus, d'un bateau ou d'un vol (pour un vol : enregistrement en ligne) ;
- une heure avant le check-out de l'hôtel, le jour où l'on repart ;
- 30 minutes avant de partir (vers la gare, l'aéroport, le port, ou en voiture).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta

from .config import TEMPS_EN_PLUS, VEHICULES
from .modeles import EtapePlanning
from .temps import heure_en_minutes, heure_seule

LIEU_DE_DEPART = {"avion": "l'aéroport", "train": "la gare", "train de nuit": "la gare", "bus": "la gare routière",
                  "bus de nuit": "la gare routière", "bateau": "l'embarcadère"}


@dataclass
class Rappel:
    """Une notification : combien de minutes avant le départ du trajet, et son texte."""

    trajet: int          # numéro de l'étape du planning (1 = premier trajet)
    avance: int          # minutes avant le départ porte à porte du trajet
    texte: str


def texte_ics(texte: str) -> str:
    """Échappe un texte pour iCalendar (virgules, points-virgules, retours à la ligne)."""
    return texte.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def moment(jour_1: date, minutes: int) -> datetime:
    """Date et heure réelles d'un moment du voyage (minutes depuis le jour 1 à minuit)."""
    return datetime(jour_1.year, jour_1.month, jour_1.day) + timedelta(minutes=minutes)


def rappels_du_trajet(numero: int, etape: EtapePlanning) -> list[Rappel]:
    """Les rappels d'un trajet : la veille (transports), le check-out, 30 min avant de partir."""
    a, b, mode = etape["ville_precedente"], etape["ville"], etape["mode"]
    depart = etape["heure_depart_trajet"]
    liste = []
    if mode not in VEHICULES:
        embarquement = heure_seule(depart + TEMPS_EN_PLUS[mode])
        texte = f"Demain : {mode} {a} → {b} à {embarquement}, soyez à {LIEU_DE_DEPART[mode]} à {heure_seule(depart)}."
        if mode == "avion":
            texte += " Pensez à l'enregistrement en ligne."
        liste.append(Rappel(numero, 24 * 60, texte))
        liste.append(Rappel(numero, 30, f"Dans 30 min : partez pour {LIEU_DE_DEPART[mode]} ({mode} {a} → {b} "
                                        f"à {embarquement})."))
    else:
        liste.append(Rappel(numero, 30, f"Dans 30 min : départ en voiture de {a} vers {b}."))
    return liste


def rappel_check_out(numero: int, etape: EtapePlanning, precedente: EtapePlanning) -> list[Rappel]:
    """Une heure avant le check-out de l'hôtel quitté par ce trajet (s'il a lieu avant le départ)."""
    if not precedente.get("hotel") or not precedente.get("check_out") or precedente.get("depart"):
        return []
    depart = etape["heure_depart_trajet"]
    check_out = depart - depart % (24 * 60) + heure_en_minutes(precedente["check_out"])
    avance = depart - check_out + 60
    if check_out > depart or avance <= 30:
        return []
    return [Rappel(numero, avance, f"Check-out avant {precedente['check_out']} : {precedente['hotel']}.")]


def rappels(planning: list[EtapePlanning]) -> list[Rappel]:
    """Tous les rappels du voyage, dans l'ordre des trajets."""
    liste: list[Rappel] = []
    for numero, etape in enumerate(planning[1:], start=1):
        liste += rappel_check_out(numero, etape, planning[numero - 1]) + rappels_du_trajet(numero, etape)
    return liste


def alarme(rappel: Rappel) -> list[str]:
    """Une alarme iCalendar (notification) avant le début de l'événement."""
    return ["BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:{texte_ics(rappel.texte)}",
            f"TRIGGER:-PT{rappel.avance}M", "END:VALARM"]


def agenda_ics(planning: list[EtapePlanning], jour_1: date) -> str:
    """Le programme au format .ics : trajets (avec leurs rappels) et séjours."""
    lignes = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//My Trip//Assistant roadtrip//FR", "CALSCALE:GREGORIAN",
              "X-WR-CALNAME:My Trip"]
    tous = rappels(planning)
    for numero, etape in enumerate(planning[1:], start=1):
        mode = "voiture" if etape["mode"] in VEHICULES else etape["mode"]
        lignes += ["BEGIN:VEVENT", f"UID:trajet-{numero}-{jour_1.isoformat()}@mytrip",
                   f"DTSTAMP:{jour_1.strftime('%Y%m%d')}T000000Z",
                   f"DTSTART:{moment(jour_1, etape['heure_depart_trajet']).strftime('%Y%m%dT%H%M%S')}",
                   f"DTEND:{moment(jour_1, etape['heure_arrivee']).strftime('%Y%m%dT%H%M%S')}",
                   f"SUMMARY:{texte_ics(etape['ville_precedente'] + ' → ' + etape['ville'] + ' (' + mode + ')')}"]
        for rappel in (r for r in tous if r.trajet == numero):
            lignes += alarme(rappel)
        lignes.append("END:VEVENT")
        if etape["nuits_hotel"] > 0 and etape["heure_check_in"] is not None:
            arrivee = moment(jour_1, etape["heure_check_in"]).date()
            depart = moment(jour_1, etape["fin_etape"]).date()
            lignes += ["BEGIN:VEVENT", f"UID:sejour-{numero}-{jour_1.isoformat()}@mytrip",
                       f"DTSTAMP:{jour_1.strftime('%Y%m%d')}T000000Z",
                       f"DTSTART;VALUE=DATE:{arrivee.strftime('%Y%m%d')}",
                       f"DTEND;VALUE=DATE:{depart.strftime('%Y%m%d')}",
                       f"SUMMARY:{texte_ics(etape['ville'] + ' : ' + str(etape['hotel']))}", "END:VEVENT"]
    return "\r\n".join(lignes + ["END:VCALENDAR"]) + "\r\n"
