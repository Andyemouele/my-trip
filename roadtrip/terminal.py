"""Interface en mode texte : toutes les saisies au clavier et tout l'affichage sont ici.

La classe ``Terminal`` reçoit ses fonctions de lecture et d'écriture (``input`` et ``print``
par défaut) : les tests et la simulation lui donnent les leurs, sans rien remplacer
dans Python. Le calcul est délégué au ``moteur`` ; aucune variable globale.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from types import ModuleType
from typing import Callable, Optional, TypeVar

from . import affichage
from .config import HORAIRES_HABITUELS, NUITS_MAX_PAR_VILLE, PREFERENCES_PAR_DEFAUT, VEHICULES
from .donnees import autres_transports, coordonnees_villes, pays_des_villes, temps_trajet, villes_connues
from .modeles import Destination, Impossible, Preferences, Question, Resultat, Voyage
from .moteur import ajouter_etape, appliquer, nouvelles_decisions, prochaine_etape
from .saisie import (
    annee_indiquee,
    lire_date,
    lire_duree_heures,
    lire_minutes,
    lire_nombre,
    lire_nuits,
    normaliser_heure,
    normaliser_ville,
    sans_accents,
    ville_proche,
)
from .scenarios import (
    Carte,
    ajouter_hotel,
    cartes,
    figer_ordre,
    garder_ordre_saisi,
    sejour_sans_hotel,
    trajets_sans_liaison,
    villes_du_voyage,
)
from .suggestions import GOUTS, pays_proposables, proposer_villes
from .temps import formater_date, formater_duree, formater_minutes, heure_en_minutes
from .transports import limite_conduite, message_sans_liaison

try:
    from . import api as module_api
    api: Optional[ModuleType] = module_api
except ImportError:              # module facultatif : l'assistant fonctionne sans lui
    api = None

T = TypeVar("T")
PROFILS = {"1": "J'ai mon itinéraire et mes hôtels (l'assistant vérifie et calcule les horaires)",
           "2": "Je sais seulement dans quel pays aller (l'assistant propose les villes)",
           "3": "Je sais quelles villes visiter (l'assistant propose l'ordre)",
           "4": "J'ai mon itinéraire, pas encore les hôtels"}
NOMBRE_REGLAGES_CONDUITE = 5      # véhicule, durée de sécurité, conduite de nuit, pauses, durée d'une pause


def decrire_preferences(p: Preferences) -> list[tuple[str, str]]:
    """Préférences en clair : (nom, valeur) dans l'ordre des numéros de l'écran."""
    attentes = {"demander": "me demander", "plus tard": "toujours partir plus tard",
                "plus tôt": "toujours arriver plus tôt"}
    return [
        ("Véhicule principal", p["mode"]),
        ("Durée de sécurité d'un trajet en voiture", formater_minutes(p["duree_securite"])),
        ("Accepter de rouler la nuit", "oui" if p["conduite_nuit"] else "non"),
        ("Pauses repos par trajet en voiture", str(p["nb_pauses"])),
        ("Durée d'une pause", f"{p['duree_pause']} min"),
        ("Proposer un mode plus adapté (avion, train)", "oui" if p["proposer_mode"] else "non"),
        ("Si l'attente du check-in dépasse 3 h", attentes[p["attente"]]),
        ("Chercher en ligne les villes inconnues", "oui" if p["recherche_en_ligne"] else "non"),
    ]


def decrire_destination(destination: Destination) -> str:
    """Une ligne du récapitulatif."""
    if destination["nuits"] == 0:
        return (f"{destination['ville']} — simple passage "
                f"(visite {formater_duree(destination['temps_visite'])})")
    pluriel = "s" if destination["nuits"] > 1 else ""
    if destination.get("horaires_habituels"):
        return f"{destination['ville']} — {destination['nuits']} nuit{pluriel} (hôtel à choisir après l'itinéraire)"
    return (f"{destination['ville']} — {destination['nuits']} nuit{pluriel} — {destination['hotel']} "
            f"(check-in {destination['check_in_debut']}–{destination['check_in_fin']}, "
            f"check-out avant {destination['check_out']})")


@dataclass
class Terminal:
    """Dialogue avec le voyageur. ``entree`` lit une réponse, ``sortie`` affiche une ligne."""

    entree: Callable[[str], str] = input
    sortie: Callable[[str], None] = print
    recherche_en_ligne: bool = False
    historique: list[str] = field(default_factory=list)

    # ---------- questions de base ----------

    def afficher(self, *lignes: str) -> None:
        """Affiche des lignes."""
        for ligne in lignes:
            self.sortie(ligne)

    def demander(self, message: str, lire: Callable[[str], Optional[T]], erreur: str) -> T:
        """Redemande jusqu'à obtenir une valeur comprise par ``lire``."""
        while True:
            valeur = lire(self.entree(message))
            if valeur is not None:
                return valeur
            self.afficher(erreur)

    def oui_non(self, message: str) -> bool:
        """Question fermée (o/n)."""
        reponses = {"o": True, "oui": True, "n": False, "non": False}
        return self.demander(message + " (o/n) : ", lambda t: reponses.get(t.strip().lower()),
                             "Répondez par o (oui) ou n (non).")

    def heure(self, message: str) -> str:
        """Heure au format HH:MM (15h, 15h30, 3pm… sont acceptés)."""
        return self.demander(message, normaliser_heure,
                             "Heure non comprise. Exemples acceptés : 15h, 15h30, 15:30, 3pm.")

    def numero(self, message: str, maximum: int) -> int:
        """Numéro entre 1 et ``maximum``."""
        return self.demander(message, lambda t: int(t) if t.strip().isdigit() and 1 <= int(t) <= maximum
                             else None, f"Tapez un numéro entre 1 et {maximum}.")

    def plage_check_in(self) -> tuple[str, str]:
        """Début et fin du check-in (la fin doit être après le début)."""
        while True:
            debut = self.heure("Début du check-in (ex. 14h) : ")
            fin = self.heure("Fin du check-in (ex. 22h) : ")
            if heure_en_minutes(fin) > heure_en_minutes(debut):
                return debut, fin
            self.afficher("L'heure de fin doit être après l'heure de début. Recommencez.")

    def duree(self, message: str = "Durée de la visite (ex. 2h, 1h30, 90 min ; 0 = sans arrêt) : ") -> float:
        """Durée en heures, positive."""
        while True:
            duree = self.demander(message, lire_duree_heures,
                                  "Durée non comprise. Exemples : 2, 2h, 1h30, 1,5 ou 90 min.")
            if duree >= 0:
                return duree
            self.afficher("La durée ne peut pas être négative.")

    def nombre_nuits(self, ville: str) -> int:
        """Nombre de nuits (on raisonne en nuits, comme les réservations d'hôtel)."""
        while True:
            nuits = lire_nuits(self.entree(f"Combien de nuits dormez-vous à {ville} ? (0 = simple passage) : "))
            if nuits == "jours":
                self.afficher("Le programme compte en nuits, comme les réservations d'hôtel.",
                              "Exemple : 3 jours du vendredi au dimanche = 2 nuits.")
            elif nuits is None or isinstance(nuits, str):
                self.afficher("Entrez un nombre de nuits, par exemple 2, « 2 nuits » ou « deux ».")
            elif nuits > NUITS_MAX_PAR_VILLE:
                self.afficher(f"{NUITS_MAX_PAR_VILLE} nuits maximum par ville.")
            else:
                return nuits

    def date_depart(self) -> date:
        """Date de départ ; sans année, la date comprise est confirmée."""
        while True:
            texte = self.entree("Date de départ (ex. 14/03/2027 ou 14 mars) : ")
            jour = lire_date(texte)
            if jour is None:
                self.afficher("Date non comprise. Exemples : 14/03/2027, 14 mars, 2027-03-14.")
                continue
            if annee_indiquee(texte) or self.oui_non(f"Date comprise : {formater_date(jour)}. Est-ce correct ?"):
                return jour
            self.afficher("Précisez l'année, par exemple 14/03/2028.")

    # ---------- villes ----------

    def villes_disponibles(self) -> None:
        """Liste des villes connues, par pays."""
        zones: dict[str, list[str]] = {}
        for ville in villes_connues():
            zones.setdefault(pays_des_villes.get(ville, "Autres"), []).append(ville)
        self.afficher("Villes disponibles :", *(f"  {pays} : {', '.join(v)}" for pays, v in zones.items()))

    def chercher_en_ligne(self, texte: str) -> Optional[str]:
        """Plan A : ville cherchée en ligne (OpenStreetMap). Plan B : None, données du projet."""
        if api is None or not self.recherche_en_ligne:
            return None
        if not self.oui_non(f"Chercher « {texte.strip()} » en ligne (OpenStreetMap) ?"):
            return None
        self.afficher("Recherche en cours…")
        ville = api.ajouter_ville(texte.strip(), temps_trajet, pays_des_villes, autres_transports,
                                  limite_conduite(PREFERENCES_PAR_DEFAUT), coordonnees_villes)
        if ville is None:
            self.afficher("Ville introuvable, hors du champ du projet (France, Asie du Sud-Est et de l'Est), "
                          "ou service en ligne indisponible.")
            return None
        self.afficher(f"{ville} ajoutée ({pays_des_villes[ville]}). {api.MENTION}")
        return str(ville)

    def ville_inconnue(self, texte: str, ville: str) -> Optional[str]:
        """Suggestion d'orthographe, puis recherche en ligne ; None si rien ne convient."""
        proche = ville_proche(texte)
        if proche and self.oui_non(f"{ville} est inconnue. Vouliez-vous dire {proche} ?"):
            return proche
        en_ligne = self.chercher_en_ligne(texte)
        if en_ligne is None:
            self.afficher(f"{ville} n'est pas encore dans les données de la maquette.")
            self.villes_disponibles()
            if api is not None and not self.recherche_en_ligne:
                self.afficher("(Astuce : activez la recherche en ligne dans les préférences, choix 8.)")
        return en_ligne

    def ville(self, message: str, interdites: list[str], ville_depart: Optional[str] = None,
              stop_autorise: bool = False) -> Optional[str]:
        """Une ville connue, qui n'est ni la ville de départ ni un doublon (None = « stop »)."""
        while True:
            texte = self.entree(message)
            ville: Optional[str] = normaliser_ville(texte)
            if stop_autorise and ville is not None and ville.lower() == "stop":
                return None
            if ville == "":
                self.afficher("Le nom de la ville ne peut pas être vide.")
                continue
            if ville not in villes_connues():
                ville = self.ville_inconnue(texte, str(ville))
                if ville is None:
                    continue
            if ville == ville_depart:
                self.afficher(f"{ville} est votre ville de départ.")
            elif ville in interdites:
                self.afficher(f"{ville} est déjà dans votre roadtrip.")
            else:
                return ville

    def ville_obligatoire(self, message: str, interdites: list[str], ville_depart: Optional[str] = None) -> str:
        """Comme ``ville``, sans « stop » possible."""
        ville = self.ville(message, interdites, ville_depart)
        assert ville is not None
        return ville

    # ---------- préférences ----------

    def modifier_preference(self, p: Preferences, numero: int) -> None:
        """Modifie la préférence numéro ``numero`` de l'écran."""
        if numero == 1:
            p["mode"] = self.demander(f"Véhicule ({', '.join(VEHICULES)}) : ",
                                      lambda t: t.strip().lower() if t.strip().lower() in VEHICULES else None,
                                      "Choisissez : " + ", ".join(VEHICULES))
        elif numero == 2:
            def securite(t: str) -> Optional[int]:
                """Durée entre 2 h et 12 h, en minutes."""
                h = lire_duree_heures(t)
                return round(h * 60) if h and 2 <= h <= 12 else None
            p["duree_securite"] = self.demander("Durée de sécurité (ex. 7h, 8h) : ", securite,
                                                "Entrez une durée entre 2 h et 12 h.")
        elif numero == 3:
            p["conduite_nuit"] = self.oui_non("Accepter de rouler la nuit ?")
        elif numero == 4:
            def pauses(t: str) -> Optional[int]:
                """Nombre entre 0 et 6."""
                n = lire_nombre(t)
                return n if n is not None and n <= 6 else None
            p["nb_pauses"] = self.demander("Nombre de pauses par trajet (0 = aucune) : ", pauses,
                                           "Entrez un nombre entre 0 et 6.")
        elif numero == 5:
            def pause(t: str) -> Optional[int]:
                """Durée entre 5 et 120 min."""
                m = lire_minutes(t)
                return m if m and 5 <= m <= 120 else None
            p["duree_pause"] = self.demander("Durée d'une pause (ex. 20 min) : ", pause,
                                             "Entrez une durée entre 5 et 120 min.")
        elif numero == 6:
            p["proposer_mode"] = self.oui_non("Proposer un mode de transport plus adapté ?")
        elif numero == 7:
            choix = {"1": "demander", "2": "plus tard", "3": "plus tôt"}
            p["attente"] = self.demander("1 = me demander, 2 = partir plus tard, 3 = arriver plus tôt : ",
                                         lambda t: choix.get(t.strip()), "Tapez 1, 2 ou 3.")
        elif numero == 8:
            if api is None:
                self.afficher("Le module api est absent : recherche en ligne indisponible.")
            else:
                p["recherche_en_ligne"] = self.oui_non("Chercher en ligne les villes inconnues ?")
        self.recherche_en_ligne = p["recherche_en_ligne"]

    def preferences(self, p: Preferences) -> Preferences:
        """Réglages de conduite (véhicule, sécurité, nuit, pauses) : Entrée garde les valeurs affichées."""
        while True:
            reglages = decrire_preferences(p)[:NOMBRE_REGLAGES_CONDUITE]
            self.afficher("\n--- Réglages de conduite (Entrée = garder ces valeurs) ---",
                          *(f"{n}. {nom} : {valeur}" for n, (nom, valeur) in enumerate(reglages, 1)))
            choix = self.entree("Numéro à modifier (Entrée = valider) : ").strip()
            if choix == "":
                return p
            if choix.isdigit() and 1 <= int(choix) <= len(reglages):
                self.modifier_preference(p, int(choix))
            else:
                self.afficher("Choix non compris.")

    # ---------- saisie du voyage ----------

    def infos_destination(self, ville: str) -> Destination:
        """Nuits (ou durée de visite pour un simple passage). L'hôtel se choisit plus tard."""
        nuits = self.nombre_nuits(ville)
        return sejour_sans_hotel(ville, nuits, self.duree() if nuits == 0 else 0)

    def heure_ou_defaut(self, message: str, defaut: str) -> str:
        """Heure, ou la valeur habituelle si le voyageur appuie sur Entrée."""
        return self.demander(message, lambda t: defaut if not t.strip() else normaliser_heure(t),
                             "Heure non comprise. Exemples acceptés : 15h, 15h30, 15:30, 3pm.")

    def hotel(self, destination: Destination) -> None:
        """Hôtel d'une étape : nom et horaires (Entrée = garder les horaires habituels)."""
        ville = destination["ville"]
        garder = "plus tard" if destination.get("horaires_habituels") else f"garder « {destination['hotel']} »"
        nom = self.entree(f"Nom de l'hôtel à {ville} (Entrée = {garder}) : ").strip()
        if not nom:
            return
        debut_defaut, fin_defaut, check_out_defaut = HORAIRES_HABITUELS
        while True:
            debut = self.heure_ou_defaut(f"Début du check-in (Entrée = {debut_defaut}) : ", debut_defaut)
            fin = self.heure_ou_defaut(f"Fin du check-in (Entrée = {fin_defaut}) : ", fin_defaut)
            if heure_en_minutes(fin) > heure_en_minutes(debut):
                break
            self.afficher("L'heure de fin doit être après l'heure de début. Recommencez.")
        check_out = self.heure_ou_defaut(f"Heure limite du check-out (Entrée = {check_out_defaut}) : ",
                                         check_out_defaut)
        ajouter_hotel(destination, nom, debut, fin, check_out)

    def depart(self, interdites: list[str]) -> tuple[str, date, str]:
        """Ville, date et heure de départ."""
        ville = self.ville_obligatoire("Ville de départ du roadtrip : ", interdites)
        jour = self.date_depart()
        heure = self.heure("Heure de départ (ex. 8h ou 08:30) : ")
        return ville, jour, heure

    def fin(self, voyage: Voyage) -> Optional[str]:
        """Où se termine le voyage (ce choix compte dans l'optimisation)."""
        self.afficher("\nOù se termine votre voyage ?",
                      f"1. À {voyage['ville_depart']} (retour au point de départ)",
                      "2. Dans une autre ville (aéroport du vol retour, agence de location…)",
                      "3. Peu importe (à la dernière étape)")
        choix = self.demander("Votre choix (1, 2 ou 3) : ",
                              lambda t: t.strip() if t.strip() in ("1", "2", "3") else None, "Tapez 1, 2 ou 3.")
        if choix == "1":
            return voyage["ville_depart"]
        if choix == "3":
            return None
        return self.ville_obligatoire("Ville d'arrivée : ", [])

    def profil(self) -> str:
        """Où en est le voyageur : le parcours s'adapte à sa situation."""
        self.afficher("\nOù en êtes-vous ?", *(f"{n}. {texte}" for n, texte in PROFILS.items()))
        return self.demander("Votre situation (1 à 4, Entrée = 3) : ",
                             lambda t: (t.strip() or "3") if (t.strip() or "3") in PROFILS else None,
                             "Tapez 1, 2, 3 ou 4.")

    def pays(self) -> Voyage:
        """Profil 2 : le pays, les nuits et le rythme suffisent ; l'assistant propose les villes."""
        proposables = pays_proposables()
        self.afficher("Pays proposés : " + ", ".join(proposables))
        noms = {sans_accents(p): p for p in proposables}
        pays = self.demander("Pays du voyage : ", lambda t: noms.get(sans_accents(t.strip())),
                             "Choisissez un pays de la liste.")
        nuits = self.demander("Nombre total de nuits : ",
                              lambda t: n if (n := lire_nombre(t)) and 1 <= n <= 60 else None,
                              "Entrez un nombre de nuits entre 1 et 60.")
        rythmes = {"1": "tranquille", "2": "équilibré", "3": "intense", "": "équilibré"}
        rythme = self.demander("Rythme (1 = tranquille, 2 = équilibré, 3 = intense ; Entrée = 2) : ",
                               lambda t: rythmes.get(t.strip()), "Tapez 1, 2 ou 3.")
        cles = list(GOUTS)
        self.afficher("Qu'aimez-vous en voyage ? " + " ; ".join(f"{n} = {GOUTS[c]}" for n, c in enumerate(cles, 1)))
        gouts = self.demander("Vos goûts (numéros séparés par des espaces, Entrée = aucun en particulier) : ",
                              lambda t: [cles[int(n) - 1] for n in t.split()]
                              if all(n.isdigit() and 1 <= int(n) <= len(cles) for n in t.split()) else None,
                              f"Tapez des numéros entre 1 et {len(cles)}, séparés par des espaces.")
        proposition = proposer_villes(pays, nuits, rythme, gouts)
        self.afficher(f"\nProposition pour {pays} ({nuits} nuits, rythme {rythme}) : arrivée et retour à "
                      f"{proposition.ville_depart}",
                      *(f"  {ville} : {n} nuit{'s' if n > 1 else ''}" for ville, n in proposition.villes),
                      "(vous pourrez modifier cette liste au récapitulatif)")
        self.afficher("\n--- Votre départ ---")
        jour = self.date_depart()
        heure = self.heure("Heure d'arrivée ou de départ (ex. 8h ou 08:30) : ")
        return {"ville_depart": proposition.ville_depart, "date": jour, "heure": heure,
                "destinations": [sejour_sans_hotel(ville, n) for ville, n in proposition.villes],
                "preferences": self.preferences_initiales(), "fin": proposition.ville_depart,
                "decisions": nouvelles_decisions()}

    def preferences_initiales(self) -> Preferences:
        """Préférences par défaut ; l'attente au check-in se décide avec les hôtels."""
        preferences = Preferences(**PREFERENCES_PAR_DEFAUT)
        preferences["attente"] = "plus tard"
        preferences["recherche_en_ligne"] = self.recherche_en_ligne
        return preferences

    def saisir_voyage(self, profil: str = "3") -> Voyage:
        """Départ, étapes et fin du voyage, selon le profil du voyageur (voir ``PROFILS``)."""
        if profil == "2":
            return self.pays()
        self.afficher("")
        self.villes_disponibles()
        self.afficher("Noms acceptés aussi : KL, Penang, Melaka, BKK, Saigon, Bali, Phi Phi, Komodo…")
        preferences = self.preferences_initiales()
        self.afficher("\n--- Votre départ ---")
        ville_depart, jour, heure = self.depart([])
        consigne = ("dans l'ordre de votre itinéraire : le nombre de nuits, puis l'hôtel (Entrée = plus tard)"
                    if profil == "1" else "le nombre de nuits (les hôtels viendront après l'itinéraire)")
        self.afficher("\n--- Vos étapes ---", f"Pour chaque ville, {consigne}. Tapez 'stop' pour terminer.")
        destinations: list[Destination] = []
        while True:
            ville = self.ville("\nDestination : ", [d["ville"] for d in destinations], ville_depart,
                               stop_autorise=True)
            if ville is None:
                if destinations:
                    break
                self.afficher("Ajoutez au moins une destination.")
                continue
            destinations.append(self.infos_destination(ville))
            if profil == "1" and destinations[-1]["nuits"] > 0:
                self.hotel(destinations[-1])                     # hôtel déjà réservé : saisi tout de suite
            self.afficher(f"{ville} a été ajoutée.")
        voyage: Voyage = {"ville_depart": ville_depart, "date": jour, "heure": heure, "destinations": destinations,
                          "preferences": preferences, "fin": None, "decisions": nouvelles_decisions(),
                          "ordre_fixe": profil in ("1", "4")}
        voyage["fin"] = self.fin(voyage)
        return voyage

    def recapitulatif(self, voyage: Voyage) -> None:
        """Affiche la saisie avant le calcul."""
        fin = voyage["fin"]
        self.afficher("\n--- Récapitulatif ---",
                      f"Départ : {voyage['ville_depart']}, {formater_date(voyage['date'])} à {voyage['heure']}",  # type: ignore[arg-type]
                      *(f"{n}. {decrire_destination(d)}" for n, d in enumerate(voyage["destinations"], 1)),
                      f"Fin du voyage : {fin if fin else 'peu importe (dernière étape)'}",
                      "Ordre : " + ("gardé tel quel (g = laisser l'assistant l'optimiser)" if voyage.get("ordre_fixe")
                                    else "optimisé par l'assistant (g = garder mon ordre)"),
                      "(l'assistant vous proposera plusieurs itinéraires)")

    def verifier_et_modifier(self, voyage: Voyage) -> None:
        """Le voyageur relit sa saisie et corrige ce qu'il veut avant le calcul."""
        while True:
            self.recapitulatif(voyage)
            choix = self.entree("\nEntrée = calculer | m2 = modifier l'étape 2 | s2 = supprimer | a = ajouter | "
                                "d = départ | f = fin du voyage : ").strip().lower()
            destinations = voyage["destinations"]
            noms = [d["ville"] for d in destinations]
            if choix == "":
                return
            if choix == "a":
                destinations.append(self.infos_destination(
                    self.ville_obligatoire("Destination : ", noms, voyage["ville_depart"])))
            elif choix == "d":
                voyage["ville_depart"], voyage["date"], voyage["heure"] = self.depart(noms)
            elif choix == "f":
                voyage["fin"] = self.fin(voyage)
            elif choix == "g":
                voyage["ordre_fixe"] = not voyage.get("ordre_fixe")
            else:
                self.modifier_etape(choix, destinations)

    def modifier_etape(self, choix: str, destinations: list[Destination]) -> None:
        """Commandes « m2 » (modifier l'étape 2) et « s2 » (la supprimer)."""
        commande = re.fullmatch(r"([ms])\s*(\d+)", choix)
        if commande is None or not 1 <= int(commande.group(2)) <= len(destinations):
            self.afficher("Choix non compris.")
            return
        i = int(commande.group(2)) - 1
        if commande.group(1) == "m":
            destinations[i] = self.infos_destination(destinations[i]["ville"])
        elif len(destinations) == 1:
            self.afficher("Il faut garder au moins une destination.")
        else:
            self.afficher(f"{destinations.pop(i)['ville']} a été supprimée.")

    # ---------- questions du moteur ----------

    def repondre(self, voyage: Voyage, question: Question) -> None:
        """Affiche une question du moteur, lit la réponse et l'applique."""
        self.afficher(*question.lignes)
        if question.type == "autre_mode":
            option = question.options[0 if self.oui_non(question.invite) else 1]
        elif question.type == "attente":
            self.afficher(*(f"{lettre}. {o.texte}" for lettre, o in zip("AB", question.options, strict=False)))
            lettre = self.demander(question.invite, lambda t: {"a": 0, "b": 1}.get(t.strip().lower()),
                                   "Tapez A ou B.")
            option = question.options[lettre]
        else:
            self.afficher(*(f"{n}. {o.texte}" for n, o in enumerate(question.options, 1)))
            option = question.options[self.numero(question.invite, len(question.options)) - 1]
        if option.action != "etape":
            appliquer(voyage, question, option)
            return
        villes: list[str] = option.valeur
        ville = villes[0]
        if len(villes) > 1:
            self.afficher(*(f"{n}. {nom}" for n, nom in enumerate(villes, 1)))
            ville = villes[self.numero("Quelle ville ? ", len(villes)) - 1]
        ajouter_etape(voyage, self.infos_destination(ville), question)

    def organiser(self, voyage: Voyage) -> Optional[Resultat]:
        """Pose les questions du moteur jusqu'au résultat (None si le voyage est impossible)."""
        voyage.setdefault("decisions", nouvelles_decisions())
        while True:
            etape = prochaine_etape(voyage)
            if isinstance(etape, Resultat):
                return etape
            if isinstance(etape, Impossible):
                self.afficher(*etape.lignes)
                return None
            self.repondre(voyage, etape)

    def afficher_resultat(self, resultat: Resultat, voyage: Voyage) -> None:
        """Affiche le voyage organisé."""
        self.afficher(*affichage.resultat(resultat.solution, resultat.sans_imprevu, voyage["date"],
                                          resultat.approche))


def choisir_carte(terminal: Terminal, voyage: Voyage) -> Optional[Carte]:
    """Affiche les itinéraires proposés et lit celui que le voyageur choisit."""
    possibles = [c for c in cartes(voyage) if c.solution is not None]
    if not possibles:
        terminal.afficher("\nImpossible de calculer une route avec les données disponibles.",
                          message_sans_liaison(villes_du_voyage(voyage)))
        return None
    terminal.afficher(*affichage.cartes(possibles, voyage["date"]))
    numero = terminal.numero(f"Itinéraire choisi (1 à {len(possibles)}) : ", len(possibles))
    return possibles[numero - 1]


def ajouter_hotels(terminal: Terminal, voyage: Voyage, resultat: Resultat) -> Optional[Resultat]:
    """Hôtels des étapes, dans l'ordre de l'itinéraire choisi (qui ne change plus), puis nouveau calcul."""
    etapes = {d["ville"]: d for d in voyage["destinations"] if d["nuits"] > 0}
    if not etapes or not terminal.oui_non("\nAjouter vos hôtels maintenant ?"):
        return resultat
    for ville in [d["ville"] for d in resultat.solution.route if d["ville"] in etapes]:
        terminal.hotel(etapes[ville])
    choix = {"": "demander", "1": "demander", "2": "plus tard", "3": "plus tôt"}
    voyage["preferences"]["attente"] = terminal.demander(
        "Si vous arrivez plus de 3 h avant le check-in : 1 = me demander, 2 = partir plus tard, "
        "3 = arriver plus tôt (Entrée = 1) : ", lambda t: choix.get(t.strip()), "Tapez 1, 2 ou 3.")
    figer_ordre(voyage, resultat.solution)
    return terminal.organiser(voyage)


def main(terminal: Optional[Terminal] = None) -> None:
    """Programme principal : itinéraire (villes et nuits), choix parmi les cartes, hôtels, résultat."""
    terminal = terminal or Terminal()
    terminal.afficher("Bienvenue dans l'assistant IA de roadtrip !")
    voyage = terminal.saisir_voyage(terminal.profil())
    terminal.verifier_et_modifier(voyage)
    while voyage.get("ordre_fixe"):                          # l'ordre gardé doit être faisable
        probleme = garder_ordre_saisi(voyage)
        messages = [probleme] if probleme else trajets_sans_liaison(voyage)
        if not messages:
            break
        terminal.afficher("", *messages, "Corrigez l'itinéraire (ou tapez g pour laisser l'assistant choisir l'ordre).")
        voyage["decisions"]["liens"] = []
        terminal.verifier_et_modifier(voyage)
    choisie = choisir_carte(terminal, voyage)
    if choisie is None or choisie.solution is None:
        return
    voyage["scenario"] = choisie.scenario
    if any(etape["mode"] in VEHICULES for etape in choisie.solution.planning[1:]):
        terminal.preferences(voyage["preferences"])          # seulement s'il y a des trajets en voiture
    resultat = terminal.organiser(voyage)
    if resultat is None:
        return
    terminal.afficher_resultat(resultat, voyage)
    avec_hotels = ajouter_hotels(terminal, voyage, resultat)
    if avec_hotels is None:
        return
    if avec_hotels is not resultat:
        resultat = avec_hotels
        terminal.afficher_resultat(resultat, voyage)
    if terminal.oui_non("\nAfficher le détail des trajets ?"):
        terminal.afficher(*affichage.details(resultat.solution.planning, voyage["date"]))


def lancer() -> None:
    """Point d'entrée de ``python -m roadtrip`` (``--en-ligne`` : chercher les villes inconnues en ligne)."""
    import sys
    try:
        main(Terminal(recherche_en_ligne="--en-ligne" in sys.argv and api is not None))
    except (EOFError, KeyboardInterrupt):
        print("\nSaisie interrompue. À bientôt !")
