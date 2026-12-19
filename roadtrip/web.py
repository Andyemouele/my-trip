"""Couche web : le lien entre la page HTML « My Trip » et l'assistant, sans recopier sa logique.

- La page envoie le voyage (formulaire) et la liste des réponses déjà données.
- Le dialogue du ``Terminal`` est rejoué avec ces réponses (lecture et affichage lui sont
  passés en paramètres : rien n'est remplacé dans Python). S'il faut une nouvelle réponse
  (trajet trop long, autre mode, attente au check-in, informations d'une ville étape),
  la question est renvoyée à la page, qui l'affiche avec des boutons.
- Sinon, le résultat est renvoyé en données JSON pour les onglets de la page.

La page ne garde donc aucun état côté Python : le calcul est déterministe, rejouer les
mêmes réponses redonne le même voyage. Fonctionne avec Python et dans le navigateur
(Pyodide) : bibliothèque standard seulement.
"""

from __future__ import annotations

import copy
import json
import re
from datetime import date, timedelta
from typing import Any, Optional
from urllib.parse import quote_plus

from . import affichage
from .config import NUITS_MAX_PAR_VILLE, PREFERENCES_PAR_DEFAUT, TEMPS_EN_PLUS, VEHICULES
from .donnees import charger_json, coordonnees_villes, pays_des_villes, regions_villes, villes_connues
from .export import agenda_ics, rappels
from .modeles import Billet, Destination, EtapePlanning, Preferences, Resultat, Transport, Voyage
from .moteur import nouvelles_decisions
from .saisie import lire_duree_heures, normaliser_heure, normaliser_ville, sans_accents, ville_proche
from .saisons import MOIS, avertissements_meteo, meteo
from .scenarios import (
    ajouter_hotel,
    carte,
    cartes,
    figer_ordre,
    garder_ordre_saisi,
    sejour_sans_hotel,
    trajets_sans_liaison,
    villes_du_voyage,
)
from .suggestions import GOUTS, nuits_conseillees, pays_proposables, proposer_villes, raison, remplacant
from .temps import formater_minutes, heure_en_minutes, heure_seule, minutes_en_jour_heure, nom_du_jour, numero_jour
from .terminal import Terminal
from .transports import alternatives, cle_paire, libelle_mode, message_sans_liaison, modes_disponibles

NOMS_PREFERENCES = {
    "vehicule": "Véhicule", "duree_securite": "Durée de sécurité", "conduite_nuit": "Conduite de nuit",
    "nb_pauses": "Pauses", "duree_pause": "Durée d'une pause", "proposer_mode": "Proposer un autre mode",
    "attente": "Attente de plus de 3 h",
}


class QuestionPosee(Exception):
    """L'assistant attend une réponse que la page n'a pas encore donnée."""

    def __init__(self, question: dict[str, Any]) -> None:
        """Garde la question à renvoyer à la page."""
        super().__init__(question)
        self.question = question



def donnees_formulaire() -> str:
    """Villes par pays, véhicules et préférences par défaut, pour construire le formulaire."""
    zones: dict[str, list[str]] = {}
    for ville in villes_connues():
        zones.setdefault(pays_des_villes.get(ville, "Autres"), []).append(ville)
    preferences = {k: v for k, v in PREFERENCES_PAR_DEFAUT.items() if k != "recherche_en_ligne"}
    villes = villes_connues()
    # Les modes de chaque trajet sont demandés au moteur (``{"modes": [[a, b], …]}``) : avec les
    # correspondances, la liste de toutes les paires de villes serait trop lourde pour la page.
    return json.dumps({"zones": zones, "vehicules": list(VEHICULES), "preferences": preferences,
                       "regions": regions_villes, "coords": coordonnees_villes, "lieux": charger_json("lieux.json"),
                       "nuits_conseillees": {v: nuits_conseillees(v) for v in villes},
                       "pays_proposables": pays_proposables(), "gouts": GOUTS}, ensure_ascii=False)


def proposition_en_donnees(demande: dict[str, Any]) -> dict[str, Any]:
    """Mode « je connais seulement le pays » : les villes proposées et leurs nuits."""
    pays, nuits = demande.get("pays"), int(demande.get("nuits") or 0)
    if pays not in pays_proposables():
        return {"etat": "erreurs", "erreurs": ["Choisissez un pays."]}
    if not 1 <= nuits <= 60:
        return {"etat": "erreurs", "erreurs": ["Indiquez un nombre de nuits entre 1 et 60."]}
    gouts = demande.get("gouts", [])
    p = proposer_villes(pays, nuits, demande.get("rythme", "équilibré"), gouts)
    mois = int(demande.get("mois") or 0)
    remarques = []
    if len(p.villes) <= 1:
        remarques.append(f"Avec {nuits} nuit{'s' if nuits > 1 else ''}, l'assistant ne propose que la ville "
                         "d'arrivée : ajoutez des nuits pour visiter plusieurs villes.")
    elif nuits / len(p.villes) > 2 * max(nuits_conseillees(v) for v, _ in p.villes):
        remarques.append(f"{pays} n'a que {len(p.villes)} villes dans My Trip : environ {nuits // len(p.villes)} "
                         "nuits par ville. Réduisez la durée ou ajoutez des villes d'un pays voisin.")
    return {"etat": "proposition", "pays": p.pays, "ville_depart": p.ville_depart, "remarques": remarques,
            "mois": MOIS[mois - 1] if 1 <= mois <= 12 else None,
            "villes": [ville_proposee(v, n, gouts, mois) for v, n in p.villes]}


def ville_proposee(ville: str, nuits: int, gouts: list[str], mois: int) -> dict[str, Any]:
    """Une ville proposée : ses nuits, pourquoi elle est proposée, la météo du mois (si connue)."""
    return {"ville": ville, "nuits": nuits, "raison": raison(ville, gouts),
            "meteo": meteo(ville, mois) if 1 <= mois <= 12 else None}


def remplacement_en_donnees(demande: dict[str, Any]) -> dict[str, Any]:
    """« Remplacer » une ville proposée : la meilleure autre ville du pays pour ces goûts."""
    pays, ville = demande.get("pays"), demande.get("ville")
    if pays not in pays_proposables():
        return {"etat": "erreurs", "erreurs": ["Choisissez un pays."]}
    gouts, mois = demande.get("gouts", []), int(demande.get("mois") or 0)
    autre = remplacant(pays, list(demande.get("villes", [])), str(ville), gouts)
    if autre is None:
        return {"etat": "erreurs", "erreurs": [f"Pas d'autre ville connue en {pays}."]}
    return {"etat": "remplacement", **ville_proposee(autre, 0, gouts, mois)}



def lire_preferences(donnees: dict[str, Any]) -> Preferences:
    """Préférences du formulaire, complétées par les valeurs par défaut."""
    p: dict[str, Any] = dict(PREFERENCES_PAR_DEFAUT)
    p.update(donnees.get("preferences", {}))
    p.update(donnees.get("conduite", {}))                # réglages de conduite (seulement s'il y a de la voiture)
    if "vehicule" in p:                                  # nom du champ dans la page
        p["mode"] = p.pop("vehicule")
    p["attente"] = "plus tard"                           # la question de l'attente vient avec les hôtels
    p["recherche_en_ligne"] = False                     # pas d'accès aux services en ligne depuis la page
    for cle in ("duree_securite", "nb_pauses", "duree_pause"):
        p[cle] = int(p[cle])
    preferences: Preferences = Preferences(**p)  # type: ignore[typeddict-item]
    return preferences


LIEUX: dict[str, Any] = charger_json("lieux.json")


def aide_ville(texte: str) -> str:
    """Pourquoi une ville n'est pas reconnue, et quoi faire : excursion, hors champ, faute de frappe."""
    cle = sans_accents(" ".join(texte.split()))
    if not cle:
        return "choisissez une ville."
    excursion = LIEUX["excursions"].get(cle)
    if excursion:
        return (f"{excursion['nom']} se visite en excursion d'une journée depuis {excursion['depuis']} "
                f"({excursion['trajet']}) : ajoutez {excursion['depuis']}.")
    pays = LIEUX["hors_zone"].get(cle)
    if pays:
        return (f"« {texte} » ({pays}) n'est pas couvert : My Trip couvre la France, l'Asie du Sud-Est "
                "et l'Asie de l'Est.")
    proche = ville_proche(texte)
    if proche:
        return f"« {texte} » est inconnue : vouliez-vous dire {proche} ?"
    return f"« {texte} » n'est pas encore dans My Trip : choisissez la grande ville la plus proche dans la liste."


def ville_saisie(texte: Any) -> Any:
    """Le nom tapé, ramené au nom connu s'il en est un (alias, accents, majuscules)."""
    return normaliser_ville(texte) if isinstance(texte, str) and texte.strip() else texte


def lire_depart(depart: dict[str, Any], erreurs: list[str],
                aujourd_hui: Optional[date] = None) -> tuple[Any, Optional[date], Optional[str]]:
    """Ville, date et heure de départ ; les erreurs sont ajoutées à ``erreurs``."""
    ville_depart = ville_saisie(depart.get("ville"))
    if ville_depart not in villes_connues():
        erreurs.append("Ville de départ : " + aide_ville(str(ville_depart or "")))
    date_depart: Optional[date]
    try:
        date_depart = date.fromisoformat(depart.get("date", ""))
    except ValueError:
        date_depart = None
        erreurs.append("Indiquez la date de départ.")
    if date_depart is not None and date_depart < (aujourd_hui or date.today()):
        erreurs.append(f"La date de départ ({date_depart:%d/%m/%Y}) est déjà passée : choisissez une date à venir.")
    heure = normaliser_heure(depart.get("heure", ""))
    if heure is None:
        erreurs.append("Indiquez l'heure de départ.")
    return ville_depart, date_depart, heure


def lire_destination(ville: str, d: dict[str, Any]) -> tuple[Optional[Destination], Optional[str]]:
    """Une étape du formulaire (ville et nuits ; l'hôtel vient après) : (destination, None) ou (None, erreur)."""
    nuits = int(d.get("nuits") or 0)
    if nuits < 0 or nuits > NUITS_MAX_PAR_VILLE:
        return None, f"{ville} : le nombre de nuits doit être entre 0 et {NUITS_MAX_PAR_VILLE}."
    if nuits > 0:
        return sejour_sans_hotel(ville, nuits), None
    visite = lire_duree_heures(str(d.get("visite", "")))
    if visite is None or visite <= 0:
        return None, f"{ville} : indiquez la durée de la visite (simple passage)."
    return sejour_sans_hotel(ville, 0, visite), None


def lire_hotels(hotels: dict[str, dict[str, str]], voyage: Voyage, erreurs: list[str]) -> None:
    """Hôtels saisis après le choix de l'itinéraire ; un nom vide garde les horaires habituels."""
    etapes = {d["ville"]: d for d in voyage["destinations"]}
    for ville, h in hotels.items():
        nom = (h.get("hotel") or "").strip()
        if ville not in etapes or not nom:
            continue
        debut, fin, check_out = (normaliser_heure(h.get(cle) or "") for cle in ("ci_debut", "ci_fin", "check_out"))
        if debut is None or fin is None or check_out is None:
            erreurs.append(f"{ville} : indiquez le check-in (début et fin) et le check-out.")
        elif heure_en_minutes(fin) <= heure_en_minutes(debut):
            erreurs.append(f"{ville} : la fin du check-in doit être après son début.")
        else:
            ajouter_hotel(etapes[ville], nom, debut, fin, check_out)


def lire_destinations(etapes: list[dict[str, Any]], ville_depart: Any, erreurs: list[str],
                      retour: bool = False) -> list[Destination]:
    """Étapes du formulaire : villes connues, sans doublon, informations complètes.

    Pour un voyage qui revient au départ, la ville de départ peut être la dernière étape
    (des nuits à la fin du voyage, comme le propose le mode « je connais seulement le pays »).
    """
    destinations: list[Destination] = []
    vues = {ville_depart}
    for numero, d in enumerate(etapes, start=1):
        ville = ville_saisie(d.get("ville"))
        derniere_au_depart = retour and ville == ville_depart and numero == len(etapes)
        if ville not in villes_connues():
            erreurs.append(f"Étape {numero} : " + aide_ville(str(ville or "")))
        elif ville in vues and not derniere_au_depart:
            erreurs.append(f"Étape {numero} : {ville} est déjà dans le voyage.")
        else:
            vues.add(ville)
            destination, erreur = lire_destination(ville, d)
            if destination is not None:
                destinations.append(destination)
            else:
                erreurs.append(str(erreur))
    if not destinations and not erreurs:
        erreurs.append("Ajoutez au moins une étape.")
    return destinations


def lire_fin(fin: str, ville_depart: Any, erreurs: list[str]) -> Optional[str]:
    """Retour à la ville de départ (« boucle »), « peu importe », ou une ville de fin choisie."""
    if fin == "boucle":
        return ville_depart  # type: ignore[no-any-return]
    if fin == "peu importe":
        return None
    if fin not in villes_connues():
        erreurs.append("Choisissez la ville de fin du voyage.")
    return fin


def lire_transports(donnees: dict[str, Any], voyage: Voyage, erreurs: list[str]) -> None:
    """Modes choisis entre deux lignes du formulaire (départ, étapes dans l'ordre tapé, fin).

    « Pas défini » (vide) : l'assistant choisit l'ordre et propose le meilleur mode.
    Un mode choisi entre A et B : B reste juste après A, et ce mode est utilisé.
    """
    lignes = [(d.get("ville"), d.get("transport") or "", d.get("reserve") or {})
              for d in donnees.get("destinations", [])]
    fin = voyage["fin"]
    if fin is not None and fin not in [ville for ville, _, _ in lignes]:
        lignes.append((fin, donnees.get("fin_transport") or "", donnees.get("fin_reserve") or {}))
    decisions, precedente = voyage["decisions"], voyage["ville_depart"]
    for ville, mode, reserve in lignes:
        if mode and ville in villes_connues() and precedente in villes_connues():
            if mode not in modes_disponibles(precedente, ville):
                erreurs.append(f"{precedente} → {ville} : pas de trajet en {mode} dans les données.")
            else:
                decisions["liens"].append((precedente, ville))
                cle = cle_paire(precedente, ville)
                if mode == "vehicule":
                    decisions["refus"].add(cle)              # le voyageur garde son véhicule
                else:
                    deja = decisions["modes"].get(cle)
                    transport: Transport = Transport(**deja) if deja is not None and deja["mode"] == mode else \
                        Transport(**next(a for a in alternatives(precedente, ville) if a["mode"] == mode))
                    billet = billet_reserve(transport, reserve, f"{precedente} → {ville}", erreurs)
                    if billet is not None:
                        transport["billets"] = {**transport.get("billets", {}), f"{precedente}|{ville}": billet}
                    decisions["modes"][cle] = transport
        precedente = ville


def billet_reserve(transport: Transport, reserve: dict[str, str], trajet: str, erreurs: list[str]) -> Optional[Billet]:
    """Billet déjà réservé (heures de départ et d'arrivée, date facultative) : horaire et durée fixés.

    Le départ « porte à porte » est avancé du temps d'accès (gare, aéroport, port), comme pour
    un train réel. Sans heure de départ, le mode reste celui des données (durée moyenne).
    """
    depart, arrivee = normaliser_heure(reserve.get("depart", "")), normaliser_heure(reserve.get("arrivee", ""))
    if not reserve.get("depart") and not reserve.get("arrivee"):
        return None
    if depart is None or arrivee is None:
        erreurs.append(f"{trajet} : billet réservé, indiquez l'heure de départ et l'heure d'arrivée.")
        return None
    duree = (heure_en_minutes(arrivee) - heure_en_minutes(depart)) % (24 * 60) or 24 * 60
    # Heures locales : un vol entre deux pays peut sembler plus court ou plus long de 1 à 2 h (fuseaux).
    # Pour un trajet avec correspondance, le billet ne couvre souvent qu'une partie : pas de minimum.
    habituel = transport["duree"]
    minimum = 0 if transport.get("via") else habituel / 2 - 150
    if duree > max(3 * habituel, habituel + 8 * 60) + 120 or duree < minimum:
        erreurs.append(f"{trajet} : votre billet dure {formater_minutes(duree)} ({depart} → {arrivee}), alors que ce "
                       f"trajet dure habituellement {formater_minutes(habituel)}. Vérifiez les heures de départ "
                       "et d'arrivée.")
        return None
    billet: Billet = {"duree": duree,
                      "depart": (heure_en_minutes(depart) - TEMPS_EN_PLUS[transport["mode"]]) % (24 * 60)}
    if reserve.get("date"):
        billet["date"] = reserve["date"]
    return billet


def construire_voyage(donnees: dict[str, Any]) -> tuple[Voyage, list[str]]:
    """Voyage construit depuis le formulaire, et la liste des erreurs de saisie."""
    erreurs: list[str] = []
    ville_depart, date_depart, heure = lire_depart(donnees.get("depart", {}), erreurs)
    destinations = lire_destinations(donnees.get("destinations", []), ville_depart, erreurs,
                                     retour=donnees.get("fin", "boucle") == "boucle")
    voyage: Voyage = {"ville_depart": ville_depart, "date": date_depart, "heure": heure,  # type: ignore[typeddict-item]
                      "destinations": destinations, "preferences": lire_preferences(donnees),
                      "fin": lire_fin(donnees.get("fin", "boucle"), ville_depart, erreurs),
                      "decisions": nouvelles_decisions()}
    lire_transports(donnees, voyage, erreurs)
    deja = {d["ville"]: d for d in donnees.get("destinations", []) if (d.get("hotel") or "").strip()}
    lire_hotels(deja, voyage, erreurs)                    # hôtels déjà réservés, saisis tout de suite
    if donnees.get("ordre_fixe") and not erreurs:
        erreur = garder_ordre_saisi(voyage)
        erreurs += [erreur] if erreur else trajets_sans_liaison(voyage)
    return voyage, erreurs


def lire_question(lignes: list[str], invite: str) -> dict[str, Any]:
    """Question pour la page : texte affiché, invite et options (boutons)."""
    options = []
    for ligne in lignes:
        morceaux = re.match(r"\s*(\d+|[AB])\. (.+)", ligne)
        if morceaux:
            options.append({"valeur": morceaux.group(1), "texte": morceaux.group(2)})
    if "(o/n)" in invite:
        options = [{"valeur": "o", "texte": "Oui"}, {"valeur": "n", "texte": "Non"}]
    texte = "\n".join(lignes).splitlines()
    contexte = [ligne for ligne in texte if ligne.strip() and not re.match(r"\s*(\d+|[AB])\. ", ligne)]
    return {"contexte": "\n".join(contexte).strip(), "invite": invite.strip(), "options": options}


class Dialogue:
    """Le Terminal, rejoué avec les réponses déjà données par la page (lecture et affichage injectés)."""

    def __init__(self, reponses: list[str]) -> None:
        """Réponses à donner dans l'ordre ; le texte affiché depuis la dernière réponse est gardé."""
        self.a_donner = list(reponses)
        self.texte: list[str] = []
        self.terminal = Terminal(entree=self.lire, sortie=self.texte.append, recherche_en_ligne=False)

    def lire(self, invite: str) -> str:
        """Réponse suivante, ou question renvoyée à la page s'il n'y en a plus."""
        if not self.a_donner:
            raise QuestionPosee(lire_question(self.texte, invite))
        self.texte.clear()
        return self.a_donner.pop(0)


def rejouer(voyage: Voyage, reponses: list[str], hotels: Optional[dict[str, dict[str, str]]] = None,
            attente: str = "demander", billets: Optional[dict[str, dict[str, str]]] = None
            ) -> tuple[Optional[Resultat], list[str]]:
    """Itinéraire de la carte choisie ; puis, avec les hôtels ou les billets, le même ordre recalculé."""
    dialogue = Dialogue(reponses)
    resultat = dialogue.terminal.organiser(voyage)
    if resultat is None or (hotels is None and not billets):
        return resultat, dialogue.texte
    erreurs: list[str] = []
    lire_hotels(hotels or {}, voyage, erreurs)
    lire_billets(billets or {}, voyage, resultat.solution.planning, erreurs)
    if erreurs:
        raise ErreursHotels(erreurs)
    if hotels is not None:
        voyage["preferences"]["attente"] = attente if attente in ("demander", "plus tard", "plus tôt") else "demander"
    figer_ordre(voyage, resultat.solution)
    return dialogue.terminal.organiser(voyage), dialogue.texte


def lire_billets(billets: dict[str, dict[str, str]], voyage: Voyage, planning: list[EtapePlanning],
                 erreurs: list[str]) -> None:
    """Billets saisis après l'itinéraire (« Mes billets ») : chaque trajet réservé garde son mode et ses horaires."""
    decisions = voyage["decisions"]
    for etape in planning[1:]:
        a, b, mode = etape["ville_precedente"], etape["ville"], etape["mode"]
        saisi = billets.get(f"{a}|{b}")
        if not saisi or mode in VEHICULES:
            continue
        cle = cle_paire(a, b)
        deja = decisions["modes"].get(cle)
        connu = next((x for x in alternatives(a, b) if x["mode"] == mode), None)
        base = Transport(**deja) if deja is not None and deja["mode"] == mode else \
            Transport(**connu) if connu is not None else Transport(mode=mode, duree=etape["info"]["a_bord"])
        billet = billet_reserve(base, saisi, f"{a} → {b}", erreurs)
        if billet is not None:
            base["billets"] = {**base.get("billets", {}), f"{a}|{b}": billet}
            decisions["modes"][cle] = base


def statut_trajet(etape: EtapePlanning) -> str:
    """D'où vient l'horaire d'un trajet : billet réservé, horaire SNCF, route, ou durée estimée."""
    if etape["info"].get("reserve"):
        return "billet réservé"
    if etape["info"].get("train"):
        return "horaire SNCF"
    if etape["mode"] in VEHICULES:
        return "route estimée" if etape["info"].get("estimation") else "route"
    return "durée estimée"


def lien_recherche(a: str, b: str, mode: str, jour: date) -> str:
    """Où chercher ce billet : Google Vols pour l'avion, une recherche web pour le reste."""
    if mode == "avion":
        return f"https://www.google.com/travel/flights?q={quote_plus(f'Vols {a} {b} {jour.isoformat()}')}"
    return f"https://www.google.com/search?q={quote_plus(f'billet {mode} {a} {b} {jour:%d/%m/%Y}')}"


def trajets_billets(planning: list[EtapePlanning], jour_1: Optional[date]) -> list[dict[str, Any]]:
    """Trajets en train, bus, avion ou bateau, pour la section « Mes billets »."""
    liste = []
    for etape in planning[1:]:
        mode = etape["mode"]
        if mode in VEHICULES:
            continue
        embarquement = etape["heure_depart_trajet"] + TEMPS_EN_PLUS[mode]
        jour = jour_1 + timedelta(days=numero_jour(embarquement)) if jour_1 else None
        a, b = etape["ville_precedente"], etape["ville"]
        liste.append({"cle": f"{a}|{b}", "de": a, "vers": b, "mode": mode, "statut": statut_trajet(etape),
                      "date": jour.isoformat() if jour else "", "depart": heure_seule(embarquement),
                      "arrivee": heure_seule(embarquement + etape["info"]["a_bord"]),
                      "recherche": lien_recherche(a, b, mode, jour) if jour else None})
    return liste


class ErreursHotels(Exception):
    """Horaires d'hôtel incomplets ou incohérents."""

    def __init__(self, erreurs: list[str]) -> None:
        """Garde les messages à afficher."""
        super().__init__(erreurs)
        self.erreurs = erreurs


def modes_choisis(voyage: Voyage) -> list[str]:
    """Rappel des modes choisis dans le formulaire (et de l'ordre qu'ils imposent)."""
    points = []
    for a, b in voyage["decisions"]["liens"]:
        transport = voyage["decisions"]["modes"].get(cle_paire(a, b))
        if transport is not None:                 # seuls les modes vraiment choisis par le voyageur
            mode = " + ".join(transport.get("modes") or [transport["mode"]])
            points.append(f"{a} → {b} : {mode}, choisi par vous.")
    return points


def quartier(ville: str, arrivee: EtapePlanning, suivante: Optional[EtapePlanning]) -> dict[str, str]:
    """Où loger, d'après le trajet qui part de la ville (sinon celui qui y arrive) : texte et recherche.

    Départ en train : près de la gare ; en bateau : près de l'embarcadère ; vol avant 9 h :
    près de l'aéroport ; en bus : près de la gare routière ; en voiture ou sans départ : le centre.
    """
    en_france = pays_des_villes.get(ville) == "France"
    lieux = {
        "gare": ("près de la gare", f"Gare de {ville}" if en_france else f"{ville} railway station"),
        "port": ("près de l'embarcadère", f"Port de {ville}" if en_france else f"{ville} pier"),
        "aeroport": ("près de l'aéroport (vol tôt le matin)",
                     f"Aéroport de {ville}" if en_france else f"{ville} airport"),
        "bus": ("près de la gare routière", f"Gare routière de {ville}" if en_france else f"{ville} bus station"),
        "centre": ("dans le centre, pour tout faire à pied", f"{ville} centre"),
    }
    mode_depart = suivante["mode"] if suivante else None
    raisons = {"train": "gare", "train de nuit": "gare", "bateau": "port", "bus": "bus", "bus de nuit": "bus"}
    cle = raisons.get(mode_depart or "") or ("port" if arrivee["mode"] == "bateau" else None)
    if cle is None and mode_depart == "avion" and suivante is not None \
            and (suivante["heure_depart_trajet"] + TEMPS_EN_PLUS["avion"]) % (24 * 60) < 9 * 60:
        cle = "aeroport"
    texte, recherche = lieux[cle or "centre"]
    pourquoi = {"gare": "vous repartez en train", "port": "vous prenez le bateau", "bus": "vous repartez en bus",
                "aeroport": "votre vol part tôt", "centre": "pas de départ tôt à prévoir"}[cle or "centre"]
    return {"texte": f"Logez {texte} : {pourquoi}.", "recherche": recherche}


def villes_hotel(voyage: Voyage, planning: list[EtapePlanning]) -> list[dict[str, Any]]:
    """Villes où l'on dort, dans l'ordre de l'itinéraire, avec les dates du séjour (formulaire des hôtels)."""
    jour_1 = voyage["date"]
    villes = []
    for k, etape in enumerate(planning[1:], start=1):
        if etape["nuits_hotel"] == 0 or etape["heure_check_in"] is None:
            continue
        d = next(x for x in voyage["destinations"] if x["ville"] == etape["ville"])
        dates = {}
        if jour_1 is not None:
            dates = {"arrivee": (jour_1 + timedelta(days=numero_jour(etape["heure_check_in"]))).isoformat(),
                     "depart": (jour_1 + timedelta(days=numero_jour(etape["fin_etape"]))).isoformat()}
        suivante = planning[k + 1] if k + 1 < len(planning) else None
        villes.append({"ville": d["ville"], "nuits": d["nuits"], **dates,
                       "quartier": quartier(d["ville"], etape, suivante),
                       "hotel": "" if d.get("horaires_habituels") else d["hotel"],
                       "ci_debut": d["check_in_debut"], "ci_fin": d["check_in_fin"], "check_out": d["check_out"]})
    return villes


def controle_billets(voyage: Voyage, planning: list[EtapePlanning]) -> list[str]:
    """Billets réservés avec une date : l'itinéraire les prend-il ce jour-là ?"""
    jour_1, messages = voyage["date"], list[str]()
    if jour_1 is None:
        return messages
    for etape in planning[1:]:
        if not etape["info"].get("reserve"):
            continue
        transport = voyage["decisions"]["modes"].get(cle_paire(etape["ville_precedente"], etape["ville"]), {})
        billet = transport.get("billets", {}).get(f"{etape['ville_precedente']}|{etape['ville']}", {})
        if not billet.get("date"):
            continue
        embarquement = etape["heure_depart_trajet"] + TEMPS_EN_PLUS[etape["mode"]]
        prevu = jour_1 + timedelta(days=numero_jour(embarquement))
        if prevu.isoformat() != billet["date"]:
            messages.append(f"Billet {etape['ville_precedente']} → {etape['ville']} : réservé le "
                            f"{date.fromisoformat(billet['date']):%d/%m}, mais l'itinéraire le prend le "
                            f"{prevu:%d/%m}. Vérifiez vos nuits avant ce trajet (ou la date du billet).")
    return messages


def controle_reservations(voyage: Voyage, planning: list[EtapePlanning]) -> list[str]:
    """Ordre gardé : les nuits saisies donnent les dates des réservations ; l'arrivée tombe-t-elle ce jour-là ?"""
    jour_1, messages, jour_prevu = voyage["date"], list[str](), 0
    if jour_1 is None:
        return messages
    for etape in planning[1:]:
        if etape["nuits_hotel"] > 0 and etape["heure_check_in"] is not None and etape["hotel"]:
            d = next(x for x in voyage["destinations"] if x["ville"] == etape["ville"])
            arrive = numero_jour(etape["heure_check_in"])
            if not d.get("horaires_habituels") and arrive != jour_prevu:
                prevu, reel = jour_1 + timedelta(days=jour_prevu), jour_1 + timedelta(days=arrive)
                messages.append(f"{etape['ville']} : d'après vos nuits, votre réservation commence le "
                                f"{prevu:%d/%m}, mais vous arrivez le {reel:%d/%m}"
                                + (" (une nuit payée non utilisée ?)." if arrive > jour_prevu else "."))
            jour_prevu = max(jour_prevu, arrive) + etape["nuits_hotel"]
        elif etape["nuits_hotel"] > 0:
            jour_prevu += etape["nuits_hotel"]
    return messages


def points_du_resultat(voyage: Voyage, planning: list[EtapePlanning], ordre_fixe: bool) -> list[str]:
    """« À savoir » : billets et réservations décalés, modes choisis, horaires, météo du mois."""
    jour_1 = voyage["date"]
    meteo_des_sejours = avertissements_meteo(
        [(e["ville"], jour_1 + timedelta(days=numero_jour(e["heure_check_in"])))
         for e in planning[1:] if e["nuits_hotel"] > 0 and e["heure_check_in"] is not None]) if jour_1 else []
    return (controle_billets(voyage, planning) + (controle_reservations(voyage, planning) if ordre_fixe else [])
            + modes_choisis(voyage) + affichage.points_a_savoir(planning) + meteo_des_sejours)


def jours_du_programme(planning: list[EtapePlanning], evenements: list[Any], nuits: dict[int, tuple],
                       jour_1: Optional[date]) -> list[dict[str, Any]]:
    """Le programme jour par jour : événements, journée libre, nuit (texte, type, ville)."""
    jours: list[dict[str, Any]] = []
    ville_actuelle = planning[0]["ville"]
    for jour in range(numero_jour(planning[-1]["fin_etape"]) + 1):
        du_jour = [{"heure": heure_seule(m), "texte": t} for m, t in evenements if numero_jour(m) == jour]
        if not du_jour:
            du_jour = [{"heure": "", "texte": f"Journée libre à {ville_actuelle}"}]
        nuit: Optional[dict[str, str]] = None
        if jour in nuits:
            ville, texte, type_nuit = nuits[jour]
            nuit = {"texte": texte, "type": type_nuit, "ville": ville}
            if ville is not None:
                ville_actuelle = ville
        jours.append({"titre": nom_du_jour(jour, jour_1).capitalize(), "evenements": du_jour, "nuit": nuit})
    return jours


def resultat_en_donnees(voyage: Voyage, resultat: Resultat, ordre_fixe: bool = False) -> dict[str, Any]:
    """Le résultat en données pour les onglets : résumé, séjours, programme, détails."""
    solution, sans_imprevu, jour_1 = resultat.solution, resultat.sans_imprevu, voyage["date"]
    route, planning, temps, fin = solution.route, solution.planning, solution.temps, solution.fin
    evenements, nuits = affichage.rassembler(planning)
    types = [type_nuit for _, _, type_nuit in nuits.values()]

    ordre: list[dict[str, Any]] = [{"ville": route[0]["ville"], "mode": None}]
    for etape in planning[1:]:
        ordre.append({"ville": etape["ville"], "statut": statut_trajet(etape),
                      "mode": None if etape["mode"] in VEHICULES else libelle_mode(etape["info"])})

    sejours: list[dict[str, Any]] = []
    for etape in planning[1:]:
        if etape["nuits_hotel"] > 0:
            sejours.append({"ville": etape["ville"], "nuits": etape["nuits_hotel"], "hotel": etape["hotel"],
                            "du": nom_du_jour(numero_jour(etape["heure_check_in"]), jour_1),
                            "au": nom_du_jour(numero_jour(etape["fin_etape"]), jour_1)})

    jours = jours_du_programme(planning, evenements, nuits, jour_1)

    texte_details = "\n".join(affichage.details(planning, jour_1))
    details = [bloc.strip() for bloc in texte_details.split("\n\n")[1:] if bloc.strip()]
    return {
        "etat": "resultat",
        "ordre": ordre,
        "temps": formater_minutes(temps),
        "fin": minutes_en_jour_heure(fin, jour_1),
        "nuits": {"réservées": types.count("réservée"), "avec_hotel": affichage.nuits_avec_hotel(planning),
                  "supplémentaires": types.count("supplémentaire"),
                  "à trouver": types.count("à trouver"), "en transport": types.count("transport")},
        "points": points_du_resultat(voyage, planning, ordre_fixe),
        "nuits_a_prevoir": [{"jour": nom_du_jour(j, jour_1), "ville": v, "texte": t}
                            for j, (v, t, type_nuit) in sorted(nuits.items())
                            if type_nuit in ("à trouver", "supplémentaire")],
        "imprevus": [ligne.strip() for ligne in affichage.message_imprevus(solution, sans_imprevu) if ligne.strip()],
        "sejours": sejours,
        "villes_hotel": villes_hotel(voyage, planning),
        "agenda": agenda_ics(planning, jour_1) if jour_1 else None,
        "rappels": [{"moment": minutes_en_jour_heure(planning[r.trajet]["heure_depart_trajet"] - r.avance, jour_1),
                     "texte": r.texte} for r in rappels(planning)],
        "billets": trajets_billets(planning, jour_1),
        "voiture": any(etape["mode"] in VEHICULES for etape in planning[1:]),
        "jours": jours,
        "details": details,
    }



def cartes_en_donnees(voyage: Voyage) -> dict[str, Any]:
    """Les itinéraires proposés, pour les cartes de la page."""
    possibles = [c for c in cartes(voyage) if c.solution is not None]
    if not possibles:
        return {"etat": "impossible", "message": "Impossible de calculer une route avec les données disponibles. "
                + message_sans_liaison(villes_du_voyage(voyage))}
    return {"etat": "cartes", "cartes": [{"scenario": c.scenario, **affichage.resume_carte(c, voyage["date"])}
                                         for c in possibles]}


def avec_depart(donnees: dict[str, Any], ville: str) -> dict[str, Any]:
    """Le formulaire avec ``ville`` comme départ : son étape (ses nuits) passe à la fin du voyage."""
    d = copy.deepcopy(donnees)
    d["depart"] = {**d.get("depart", {}), "ville": ville, "auto": False}
    etapes = d.get("destinations", [])
    a_la_fin = [e for e in etapes if e.get("ville") == ville]
    d["destinations"] = [e for e in etapes if e.get("ville") != ville] + [{**e, "transport": ""} for e in a_la_fin]
    d["fin"] = "boucle"
    return d


def choisir_depart_auto(donnees: dict[str, Any]) -> tuple[Optional[str], list[str]]:
    """« Peu importe » : parmi les villes où l'on dort, celle qui donne le voyage le plus rapide."""
    if donnees.get("fin", "boucle") not in ("boucle", "peu importe"):
        return None, ["« Départ peu importe » : choisissez « Retour à la ville de départ » pour la fin du voyage."]
    candidates = [e.get("ville") for e in donnees.get("destinations", [])
                  if e.get("ville") in villes_connues() and int(e.get("nuits") or 0) > 0]
    meilleure, meilleur_temps = None, None
    for ville in candidates:
        voyage, erreurs = construire_voyage(avec_depart(donnees, str(ville)))
        solution = None if erreurs else carte(voyage, "rapide", "").solution
        if solution is not None and (meilleur_temps is None or solution.temps < meilleur_temps):
            meilleure, meilleur_temps = ville, solution.temps
    if meilleure is None:
        return None, ["« Départ peu importe » : ajoutez au moins une étape avec des nuits."]
    return meilleure, []


def calculer(texte_json: str) -> str:
    """Point d'entrée appelé par la page : JSON du formulaire et des réponses, JSON en retour.

    Sans « carte » : les itinéraires proposés. Avec « carte » : les questions puis le résultat de
    cet itinéraire. Avec « hotels » en plus : le même ordre, avec les horaires des hôtels.
    """
    donnees = json.loads(texte_json)
    if donnees.get("proposer"):
        return json.dumps(proposition_en_donnees(donnees["proposer"]), ensure_ascii=False)
    if donnees.get("modes"):
        return json.dumps({"etat": "modes", "modes": {f"{a}|{b}": modes_disponibles(a, b)
                                                      for a, b in donnees["modes"]}}, ensure_ascii=False)
    if donnees.get("remplacer"):
        return json.dumps(remplacement_en_donnees(donnees["remplacer"]), ensure_ascii=False)
    depart_choisi = None
    if donnees.get("depart", {}).get("auto"):
        depart_choisi, erreurs = choisir_depart_auto(donnees)
        if erreurs:
            return json.dumps({"etat": "erreurs", "erreurs": erreurs}, ensure_ascii=False)
        donnees = avec_depart(donnees, str(depart_choisi))
    voyage, erreurs = construire_voyage(donnees)
    if erreurs:
        return json.dumps({"etat": "erreurs", "erreurs": erreurs}, ensure_ascii=False)
    if not donnees.get("carte"):
        return json.dumps({**cartes_en_donnees(voyage), "depart_choisi": depart_choisi}, ensure_ascii=False)
    voyage["scenario"] = donnees["carte"]
    try:
        resultat, reste = rejouer(voyage, donnees.get("reponses", []), donnees.get("hotels"),
                                  donnees.get("attente", "demander"), donnees.get("billets"))
    except QuestionPosee as q:
        return json.dumps({"etat": "question", **q.question}, ensure_ascii=False)
    except ErreursHotels as e:
        return json.dumps({"etat": "erreurs", "erreurs": e.erreurs}, ensure_ascii=False)
    if resultat is None:
        message = " ".join(ligne.strip() for ligne in "\n".join(reste).splitlines() if ligne.strip())
        return json.dumps({"etat": "impossible", "message": message or "Aucun voyage possible."},
                          ensure_ascii=False)
    fixe = bool(donnees.get("ordre_fixe"))
    return json.dumps({**resultat_en_donnees(voyage, resultat, fixe), "hotels": donnees.get("hotels") is not None},
                      ensure_ascii=False)
