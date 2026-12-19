"""Tests de l'assistant (calcul, planning, saisie, moteur). Lancer : ``pytest``."""

import json
import random
import unittest
from datetime import date

from roadtrip.affichage import points_a_savoir
from roadtrip.config import MINUTES_PAR_JOUR, PREFERENCES_PAR_DEFAUT, TEMPS_EN_PLUS
from roadtrip.donnees import DOSSIER, pays_des_villes, temps_trajet, trains_reels
from roadtrip.horaires import calculer_horaires, statut_arrivee
from roadtrip.moteur import appliquer, nouvelles_decisions, question_autre_mode
from roadtrip.optimisation import etape_vide, optimiser_route
from roadtrip.planning import construire_planning
from roadtrip.saisie import (
    lire_date,
    lire_duree_heures,
    lire_minutes,
    lire_nuits,
    normaliser_heure,
    normaliser_ville,
    ville_proche,
)
from roadtrip.temps import formater_minutes, heure_en_minutes, heure_seule, numero_jour
from roadtrip.terminal import Terminal, main

# Temps de route réels (OSRM) : les tests les lisent dans les données au lieu de les recopier.
PARIS_LYON = temps_trajet[("Paris", "Lyon")]
PARIS_DIJON = temps_trajet[("Paris", "Dijon")]
PARIS_MARSEILLE = temps_trajet[("Paris", "Marseille")]

from roadtrip.transports import (  # noqa: E402
    alternatives,
    choisir_train,
    cle_paire,
    decrire_mode,
    infos_trajet,
    limite_conduite,
    trajet_trop_long,
    villes_etapes_possibles,
)

JOUR = MINUTES_PAR_JOUR


def h(heure, jour=1):
    # Raccourci : h("07:00", 2) = jour 2 à 07:00, en minutes.
    return (jour - 1) * JOUR + heure_en_minutes(heure)


def prefs(**changements):
    p = dict(PREFERENCES_PAR_DEFAUT)
    p.update(changements)
    return p


def depart(nom):
    return etape_vide(nom)


def sejour(nom, nuits=1, debut="14:00", fin="22:00", check_out="11:00", hotel="H"):
    return {
        "ville": nom,
        "nuits": nuits,
        "temps_visite": 0,
        "hotel": hotel,
        "check_in_debut": debut,
        "check_in_fin": fin,
        "check_out": check_out,
    }


def passage(nom, heures=1):
    etape = etape_vide(nom)
    etape["temps_visite"] = heures
    return etape


def silencieux(saisies, methode, *arguments):
    """Appelle une méthode du Terminal avec des saisies simulées ; renvoie (résultat, texte affiché)."""
    a_donner, lignes = list(saisies), []
    terminal = Terminal(entree=lambda invite: (lignes.append(invite), a_donner.pop(0))[1], sortie=lignes.append)
    resultat = getattr(terminal, methode)(*arguments) if isinstance(methode, str) else methode(terminal, *arguments)
    return resultat, "\n".join(lignes)


class TestCalculerHoraires(unittest.TestCase):
    """calculer_horaires() seule (inchangée depuis la version 4)."""

    def test_exemple_du_sujet(self):
        r = calculer_horaires(h("06:00"), 300, "12:00", "15:00", h("06:00"))
        self.assertEqual(
            (r["statut_initial"], r["depart_recommande"], r["arrivee_prevue"]), ("trop tôt", h("07:00"), h("12:00"))
        )

    def test_conforme(self):
        r = calculer_horaires(h("08:00"), 300, "12:00", "15:00", h("08:00"))
        self.assertEqual(r["depart_recommande"], h("08:00"))

    def test_en_avance_et_limite_30_min(self):
        o, f = h("12:00"), h("15:00")
        self.assertEqual(statut_arrivee(h("11:30"), o, f), "en avance")
        self.assertEqual(statut_arrivee(h("11:29"), o, f), "trop tôt")

    def test_trop_tard(self):
        r = calculer_horaires(h("13:00"), 300, "12:00", "15:00", h("06:00"))
        self.assertEqual(r["depart_recommande"], h("07:00"))

    def test_impossible_avec_solution(self):
        r = calculer_horaires(h("13:00"), 300, "12:00", "15:00", h("11:00"))
        self.assertIsNone(r["depart_recommande"])
        self.assertEqual(r["solution_lendemain"], h("07:00", jour=2))

    def test_passage_de_minuit(self):
        r = calculer_horaires(h("22:00"), 300, "12:00", "15:00", h("22:00"))
        self.assertEqual(r["depart_recommande"], h("07:00", jour=2))


class TestSaisie(unittest.TestCase):
    """Saisie élargie (version 6) : on comprend plus, on ne devine jamais."""

    def test_bug_1h30_corrige(self):
        self.assertEqual(lire_duree_heures("1h30"), 1.5)  # et non plus 130 heures
        self.assertEqual(silencieux(["1h30"], "duree")[0], 1.5)

    def test_durees(self):
        exemples = {
            "2": 2,
            "2h": 2,
            "1,5": 1.5,
            "1h 30": 1.5,
            "90 min": 1.5,
            "0h45": 0.75,
            "trois heures": 3,
            "1h et demie": 1.5,
            "2.5h": 2.5,
        }
        for texte, attendu in exemples.items():
            self.assertAlmostEqual(lire_duree_heures(texte), attendu, msg=texte)
        for texte in ["1h75", "abc"]:
            self.assertIsNone(lire_duree_heures(texte), texte)

    def test_heures(self):
        exemples = {
            "15h": "15:00",
            "15h30": "15:30",
            "15 heures": "15:00",
            "14.30": "14:30",
            "8h du matin": "08:00",
            "midi": "12:00",
            "minuit": "00:00",
            "2pm": "14:00",
            "8am": "08:00",
            "12am": "00:00",
            "8:30pm": "20:30",
            "14h00": "14:00",
        }
        for texte, attendu in exemples.items():
            self.assertEqual(normaliser_heure(texte), attendu, texte)
        for texte in ["25h", "12h60", "13pm", "abc", ""]:
            self.assertIsNone(normaliser_heure(texte), texte)

    def test_nuits(self):
        for texte, attendu in [("2", 2), ("2 nuits", 2), ("deux", 2), ("trois nuits", 3), ("une nuit", 1)]:
            self.assertEqual(lire_nuits(texte), attendu, texte)
        for texte in ["3 jours", "2 soirs", "une journée"]:
            self.assertEqual(lire_nuits(texte), "jours", texte)

    def test_jours_jamais_devines(self):
        nuits, sortie = silencieux(["3 jours", "2"], "nombre_nuits", "Lyon")
        self.assertEqual(nuits, 2)
        self.assertIn("3 jours du vendredi au dimanche = 2 nuits", sortie)

    def test_dates(self):
        reference = date(2026, 12, 3)
        self.assertEqual(lire_date("14 mars", reference), date(2027, 3, 14))  # passé -> année suivante
        self.assertEqual(lire_date("le 25 décembre", reference), date(2026, 12, 25))
        self.assertEqual(lire_date("14 mars 2027", reference), date(2027, 3, 14))
        self.assertEqual(lire_date("2027-03-14", reference), date(2027, 3, 14))
        self.assertEqual(lire_date("14/03/27", reference), date(2027, 3, 14))
        self.assertIsNone(lire_date("31 février", reference))

    def test_minutes_de_pause(self):
        for texte, attendu in [("20", 20), ("20 min", 20), ("0h20", 20), ("vingt", 20), ("1h", 60)]:
            self.assertEqual(lire_minutes(texte), attendu, texte)

    def test_noms_de_villes(self):
        self.assertEqual(normaliser_ville("penang"), "George Town")
        self.assertEqual(normaliser_ville("MARSEILLES"), "Marseille")
        self.assertEqual(normaliser_ville("  kuala   lumpur "), "Kuala Lumpur")
        self.assertEqual(ville_proche("Bangok"), "Bangkok")
        self.assertEqual(ville_proche("Marseile"), "Marseille")
        self.assertIsNone(ville_proche("Oslo"))
        self.assertEqual(normaliser_ville("Melaka"), "Malacca")
        self.assertEqual(normaliser_ville("Sevilla"), "Sevilla")         # Espagne : hors du champ du projet

    def test_suggestion_confirmee_ou_refusee(self):
        ville, _ = silencieux(["Bangok", "o"], "ville", "? ", [])
        self.assertEqual(ville, "Bangkok")
        ville, _ = silencieux(["Bangok", "n", "Lyon"], "ville", "? ", [])
        self.assertEqual(ville, "Lyon")

    def test_hotel_ajoute_apres_l_itineraire(self):
        etape, _ = silencieux(["2 nuits"], "infos_destination", "Lyon")          # plus d'hôtel à la saisie
        self.assertTrue(etape["horaires_habituels"])
        self.assertEqual((etape["check_in_debut"], etape["check_out"]), ("15:00", "11:00"))
        silencieux(["Hôtel", "14h", "22h", "11h30"], "hotel", etape)
        self.assertEqual((etape["hotel"], etape["check_out"], etape["horaires_habituels"]), ("Hôtel", "11:30", False))
        silencieux(["Autre hôtel", "", "", ""], "hotel", etape)                 # Entrée : horaires habituels
        self.assertEqual(etape["check_in_debut"], "15:00")
        silencieux([""], "hotel", etape)                                       # Entrée : plus tard
        self.assertEqual(etape["hotel"], "Autre hôtel")

    def test_ecran_de_preferences(self):
        p = dict(PREFERENCES_PAR_DEFAUT)
        _, texte = silencieux(["3", "o", "4", "2", "5", "15 min", ""], "preferences", p)
        self.assertEqual((p["conduite_nuit"], p["nb_pauses"], p["duree_pause"]), (True, 2, 15))
        self.assertIn("Réglages de conduite", texte)
        self.assertNotIn("check-in", texte)                       # l'attente est demandée avec les hôtels

class TestTransport(unittest.TestCase):
    """Durée de sécurité, autres modes, villes étapes, frontières."""

    def test_trajet_voiture_trop_long_exclu(self):
        meilleur, _ = optimiser_route("Kuala Lumpur", [sejour("Bangkok")], None, "08:00", prefs())
        self.assertIsNone(meilleur)

    def test_avion_choisi_rend_le_voyage_possible(self):
        modes = {cle_paire("Kuala Lumpur", "Bangkok"): alternatives("Kuala Lumpur", "Bangkok")[0]}
        meilleur, _ = optimiser_route("Kuala Lumpur", [sejour("Bangkok")], None, "08:00", prefs(), modes)
        self.assertEqual(meilleur.planning[1]["trajet"], 135 + TEMPS_EN_PLUS["avion"])

    def test_ville_etape_proposee(self):
        self.assertIn("Hat Yai", villes_etapes_possibles("Kuala Lumpur", "Phuket", prefs(), []))

    def test_train_de_nuit(self):
        train = [a for a in alternatives("Bangkok", "Chiang Mai") if a["mode"] == "train de nuit"][0]
        planning = construire_planning(
            [depart("Bangkok"), sejour("Chiang Mai", 1, "14:00", "20:00")],
            "09:00",
            prefs(),
            {cle_paire("Bangkok", "Chiang Mai"): train},
        )
        etape = planning[1]
        self.assertEqual(etape["heure_depart_trajet"], h("20:00"))
        self.assertEqual(etape["statut"], "trop tôt")  # visite avant le check-in
        self.assertIn((0, None, "dans le train de nuit Bangkok → Chiang Mai", "transport"), etape["nuits"])

    def test_mode_plus_adapte_propose_et_accepte(self):
        voyage = {"preferences": prefs(), "decisions": nouvelles_decisions()}
        route = [depart("Paris"), sejour("Marseille")]
        question = question_autre_mode(route, voyage)
        self.assertIsNotNone(question)
        appliquer(voyage, question, question.options[0])  # « Oui »
        self.assertEqual(voyage["decisions"]["modes"][cle_paire("Paris", "Marseille")]["mode"], "train")

    def test_mode_refuse_pas_redemande(self):
        voyage = {"preferences": prefs(), "decisions": nouvelles_decisions()}
        route = [depart("Paris"), sejour("Marseille")]
        question = question_autre_mode(route, voyage)
        appliquer(voyage, question, question.options[1])  # « Non »
        self.assertIsNone(question_autre_mode(route, voyage))

    def test_frontiere_seulement_par_la_route(self):
        planning = construire_planning(
            [depart("George Town"), sejour("Phuket", 1, "14:00", "23:00")], "08:00", prefs(), {}
        )
        self.assertTrue(planning[1]["frontiere"])
        avion = {cle_paire("Kuala Lumpur", "Bangkok"): alternatives("Kuala Lumpur", "Bangkok")[0]}
        planning = construire_planning([depart("Kuala Lumpur"), sejour("Bangkok")], "08:00", prefs(), avion)
        self.assertFalse(planning[1]["frontiere"])


class TestPlanning(unittest.TestCase):
    """Préférences, check-out, attente, pauses, arrivée serrée, ville d'arrivée, nuits."""

    def test_exemple_paris_lyon(self):
        etape = construire_planning([depart("Paris"), sejour("Lyon", 1, "12:00", "15:00")], "06:00", prefs())[1]
        self.assertEqual((etape["heure_depart_trajet"], etape["heure_arrivee"]), (h("12:00") - PARIS_LYON, h("12:00")))

    def test_attente_plus_de_3h_deux_options(self):
        route = [depart("Paris"), sejour("Dijon", 1, "18:00", "22:00")]
        tard = construire_planning(route, "07:00", prefs())[1]
        self.assertIsNotNone(tard["attente"])
        self.assertEqual(tard["heure_depart_trajet"], h("18:00") - PARIS_DIJON)  # A : partir plus tard
        tot = construire_planning(route, "07:00", prefs(attente="plus tôt"))[1]
        self.assertEqual(tot["heure_depart_trajet"], h("07:00"))  # B : arriver plus tôt
        self.assertEqual(tot["statut"], "trop tôt")

    def test_check_out_et_temps_libre(self):
        route = [
            depart("Paris"),
            sejour("Dijon", 1, "14:00", "22:00", check_out="11:00"),
            sejour("Lyon", 1, "18:00", "22:00"),
        ]
        etape = construire_planning(route, "08:00", prefs(attente="plus tard"))[2]
        textes = [texte for minute, texte in etape["evenements"]]
        self.assertIn("Check-out : H", textes)
        self.assertTrue(any(t.startswith("Temps libre à Dijon") for t in textes))

    def test_pauses_ajoutees_au_trajet(self):
        etape = construire_planning([depart("Paris"), sejour("Lyon")], "08:00", prefs(nb_pauses=2, duree_pause=20))[1]
        self.assertEqual(etape["trajet"], PARIS_LYON + 40)
        self.assertEqual(sum(1 for m, t in etape["evenements"] if t.startswith("Pause")), 2)

    def test_aucune_pause_par_defaut(self):
        etape = construire_planning([depart("Paris"), sejour("Lyon")], "08:00", prefs())[1]
        self.assertEqual(etape["trajet"], PARIS_LYON)

    def test_arrivee_serree(self):
        etape = construire_planning([depart("Paris"), sejour("Marseille", 1, "10:00", "17:20")], "09:00", prefs())[1]
        self.assertTrue(etape["serree"])
        self.assertIn(heure_seule(h("17:20") - 30 - PARIS_MARSEILLE), etape["conseil_serree"])  # 30 min de marge

    def test_conduite_de_nuit(self):
        route = [depart("Kuala Lumpur"), sejour("George Town", 1, "00:00", "23:59")]
        nuit = construire_planning(route, "21:00", prefs(conduite_nuit=True))[1]
        self.assertEqual(nuit["heure_depart_trajet"], h("21:00"))
        self.assertTrue(nuit["conduite_de_nuit"])
        jour = construire_planning(route, "21:00", prefs())[1]
        self.assertGreaterEqual(jour["heure_depart_trajet"], h("06:00", jour=2))

    def test_boucle_comptee_dans_l_optimisation(self):
        destinations = [sejour("Lyon", 1, "08:00", "23:00"), sejour("Marseille", 1, "08:00", "23:00")]
        meilleur, _ = optimiser_route("Paris", destinations, "Paris", "08:00", prefs(proposer_mode=False))
        villes = [e["ville"] for e in meilleur.route]
        self.assertEqual((villes[0], villes[-1]), ("Paris", "Paris"))
        t = temps_trajet
        boucle = min(t[("Paris", "Lyon")] + t[("Lyon", "Marseille")] + t[("Marseille", "Paris")],
                     t[("Paris", "Marseille")] + t[("Marseille", "Lyon")] + t[("Lyon", "Paris")])
        self.assertEqual(meilleur.temps, boucle)  # le retour est compté

    def test_ville_d_arrivee_etape_placee_en_dernier(self):
        destinations = [sejour("Marseille", 1, "08:00", "23:00"), sejour("Dijon", 1, "08:00", "23:00")]
        meilleur, _ = optimiser_route("Paris", destinations, "Marseille", "08:00", prefs())
        self.assertEqual(meilleur.route[-1]["ville"], "Marseille")

    def test_chaque_nuit_a_un_hebergement_200_voyages(self):
        random.seed(1)
        groupes = [
            ["Paris", "Lyon", "Dijon", "Marseille"],
            ["Kuala Lumpur", "George Town", "Malacca", "Bangkok", "Chiang Mai", "Phuket"],
        ]
        for _ in range(200):
            noms = random.sample(random.choice(groupes), random.randint(2, 4))
            destinations = []
            for nom in noms[1:]:
                if random.random() < 0.3:
                    destinations.append(passage(nom, random.choice([0, 1, 3])))
                else:
                    debut = random.randint(6, 20)
                    destinations.append(
                        sejour(nom, random.randint(1, 3), f"{debut:02d}:00", f"{random.randint(debut + 1, 23):02d}:00")
                    )
            p = prefs(conduite_nuit=random.random() < 0.3, nb_pauses=random.choice([0, 0, 2]))
            modes = {}
            for a, b in [(x, y) for x in noms for y in noms if x < y]:
                if alternatives(a, b) and random.random() < 0.5:
                    modes[cle_paire(a, b)] = random.choice(alternatives(a, b))
            fin = random.choice([None, noms[0], noms[-1]])
            meilleur, _ = optimiser_route(noms[0], destinations, fin, f"{random.randint(0, 23):02d}:30", p, modes)
            if meilleur is None:
                continue
            planning = meilleur.planning
            jours = [n[0] for etape in planning for n in etape["nuits"]]
            self.assertEqual(len(jours), len(set(jours)))  # une seule nuit par date
            self.assertEqual(sorted(jours), list(range(numero_jour(planning[-1]["fin_etape"]))))
            for etape in planning[1:]:
                self.assertFalse(trajet_trop_long(etape["info"], p))  # durée de sécurité respectée
                if etape["horaires"] and (
                    etape["horaires"]["possible"] or etape["horaires"]["solution_lendemain"] is not None
                ):
                    self.assertTrue(etape["check_in_ok"])

    def test_programme_complet(self):
        saisies = ["", "Paris", "05/06/2027", "6h", "Lyon", "1", "stop", "3", "",   # profil 3, itinéraire
                   "2", "",                                                       # carte « En voiture », conduite
                   "o", "Hôtel Lyon", "12h", "15h", "11h", "",                    # hôtels, attente
                   "n"]
        _, texte = silencieux(saisies, lambda terminal: main(terminal))
        self.assertIn("1. Le plus rapide (identique sans voiture) : Paris → Lyon (train)", texte)  # cartes réunies
        self.assertIn("2. En voiture : Paris → Lyon", texte)
        self.assertIn(f"Départ de Paris vers Lyon — voiture ({formater_minutes(PARIS_LYON)} de trajet)", texte)
        self.assertIn("Samedi 5 juin", texte)
        self.assertIn(heure_seule(h("12:00") - PARIS_LYON), texte)        # arrivée à l'ouverture du check-in
        self.assertIn("Lyon : 1 nuit, du samedi 5 juin au dimanche 6 juin — Hôtel Lyon", texte)

    def test_ordre_garde_apres_les_hotels(self):
        saisies = ["3", "Paris", "12/01/2027", "8h", "Lyon", "2", "Marseille", "2", "Dijon", "1", "stop", "1", "",
                   "2", "", "o", "Hôtel L", "", "", "", "Hôtel M", "", "", "", "Hôtel D", "20h", "23h", "", "2", "n"]
        _, texte = silencieux(saisies, lambda terminal: main(terminal))
        ordres = [ligne for ligne in texte.splitlines() if ligne.startswith("Ordre conseillé")]
        self.assertEqual(len(ordres), 2)
        self.assertEqual(ordres[0], ordres[1])                     # les hôtels ne changent pas l'ordre

class TestDonneesV7(unittest.TestCase):
    def test_zones_completes(self):
        routes = json.loads((DOSSIER / "routes.json").read_text(encoding="utf-8"))
        self.assertEqual(len(routes["zones"]), 35)
        for zone in routes["zones"]:  # toutes les paires d'une zone sont renseignées
            for a in zone["villes"]:
                for b in zone["villes"]:
                    if a != b:
                        self.assertIn((a, b), temps_trajet, (zone["nom"], a, b))
        self.assertEqual(len(pays_des_villes), 167)

    def test_chaque_trajet_trop_long_a_une_solution(self):
        # Limite connue : deux petites villes sans aéroport à plus de 19 h de route (Malacca - Sapa)
        # demandent deux étapes ; l'assistant propose alors de retirer une ville. Avec les temps
        # OSRM réels (décembre 2026), il y en a 21, toutes en Asie du Sud-Est.
        p = prefs()
        sans_solution = []
        for (a, b), minutes in temps_trajet.items():
            if a < b and minutes > limite_conduite(p):
                if not (alternatives(a, b) or villes_etapes_possibles(a, b, p, [])):
                    sans_solution.append(minutes)
        self.assertLessEqual(len(sans_solution), 25)
        self.assertTrue(all(minutes > 19 * 60 for minutes in sans_solution))

    def test_ile_rejointe_en_avion(self):
        info = infos_trajet("Manille", "Cebu", prefs(), {})  # pas de route : le plus rapide
        self.assertEqual(info["mode"], "avion")

    def test_etape_combinee_avec_un_vol(self):
        etapes = villes_etapes_possibles("Malacca", "Bangkok", prefs(), [])
        self.assertEqual(etapes[0], "Kuala Lumpur")  # Malacca -> KL en voiture, puis avion
        self.assertTrue(villes_etapes_possibles("Ha Long", "Kanchanaburi", prefs(), []))

    def test_voyage_au_japon_avec_le_train(self):
        destinations = [sejour("Kyoto", 2), sejour("Hiroshima", 2)]
        modes = {
            cle_paire("Tokyo", "Kyoto"): alternatives("Tokyo", "Kyoto")[0],
            cle_paire("Kyoto", "Hiroshima"): alternatives("Kyoto", "Hiroshima")[0],
        }
        meilleur, _ = optimiser_route("Tokyo", destinations, None, "09:00", prefs(), modes)
        self.assertIsNotNone(meilleur)
        self.assertTrue(all(not trajet_trop_long(e["info"], prefs()) for e in meilleur.planning[1:]))


class TestTrainsReels(unittest.TestCase):
    def test_horaires_sncf_charges(self):
        self.assertGreater(len(trains_reels), 300)  # trains directs entre les 40 villes
        depart, duree, type_train = trains_reels[("Paris", "Lyon")][0]
        self.assertTrue(60 <= duree <= 200 and type_train)

    def test_choix_du_train(self):
        # Libre à 09:00, check-in à 15:00 : pas de train qui arrive plus de 3 h avant le check-in.
        train = choisir_train("Paris", "Lyon", 9 * 60, "15:00")
        self.assertGreaterEqual(train["depart"] + train["duree"], 12 * 60)
        self.assertGreaterEqual(train["depart"] - 30, 9 * 60)
        # Plus de train ce soir : le premier du lendemain.
        train = choisir_train("Paris", "Lyon", 23 * 60, None)
        self.assertGreaterEqual(train["depart"], MINUTES_PAR_JOUR)

    def test_train_du_lendemain_signale(self):
        # Paris -> Lyon en simple passage tard le soir : plus de train, on prévient le voyageur.
        p = prefs()
        modes = {cle_paire("Paris", "Lyon"): alternatives("Paris", "Lyon")[0]}
        planning = construire_planning([etape_vide("Paris"), sejour("Lyon", 1)], "22:30", p, modes)
        points = points_a_savoir(planning)
        self.assertTrue(
            any("plus de train direct ce jour-là" in x and "Départ le lendemain avec le" in x for x in points), points
        )
        self.assertTrue(any("une nuit de plus à Paris" in x for x in points))

    def test_train_reel_dans_le_programme(self):
        p = prefs()
        modes = {cle_paire("Paris", "Lyon"): alternatives("Paris", "Lyon")[0]}
        planning = construire_planning([etape_vide("Paris"), sejour("Lyon", 1)], "08:00", p, modes)
        self.assertIn("horaires SNCF", decrire_mode(planning[1]["info"]))


if __name__ == "__main__":
    unittest.main()


class TestProfils(unittest.TestCase):
    """Les quatre situations du voyageur au démarrage."""

    def test_profil_1_hotels_et_ordre(self):
        saisies = ["1", "Paris", "12/01/2027", "8h",
                   "Marseille", "2", "Vieux-Port", "14h", "23h", "11h", "Lyon", "1", "", "stop", "1", "",
                   "2", "", "o", "", "", "", "n"]
        _, texte = silencieux(saisies, lambda terminal: main(terminal))
        self.assertIn("Ordre : gardé tel quel", texte)
        self.assertIn("2. En voiture : Paris → Marseille → Lyon → Paris", texte)
        self.assertIn("Marseille : 2 nuits, du mardi 12 janvier au jeudi 14 janvier — Vieux-Port", texte)

    def test_profil_2_pays_seulement(self):
        saisies = ["2", "vietnam", "10", "", "", "12/01/2027", "9h", "", "1", "", "n", "n"]
        _, texte = silencieux(saisies, lambda terminal: main(terminal))
        self.assertIn("Proposition pour Vietnam (10 nuits, rythme équilibré) : arrivée et retour à Hanoï", texte)
        self.assertIn("ITINÉRAIRES PROPOSÉS", texte)
        self.assertIn("1 = plages et îles", texte)
        self.assertIn("Ordre conseillé : Hanoï", texte)

    def test_profil_4_ordre_garde(self):
        # Ordre tapé peu logique (Marseille, Dijon, Lyon) : il est gardé tel quel.
        saisies = ["4", "Paris", "12/01/2027", "8h", "Marseille", "1", "Dijon", "1", "Lyon", "1", "stop", "1", "",
                   "2", "", "n", "n"]
        _, texte = silencieux(saisies, lambda terminal: main(terminal))
        self.assertIn("2. En voiture : Paris → Marseille → Dijon → Lyon → Paris", texte)

    def test_g_rend_l_ordre_a_l_assistant(self):
        saisies = ["4", "Paris", "12/01/2027", "8h", "Marseille", "1", "Dijon", "1", "Lyon", "1", "stop", "1", "g", "",
                   "2", "", "n", "n"]
        _, texte = silencieux(saisies, lambda terminal: main(terminal))
        self.assertIn("Ordre : optimisé par l'assistant (g = garder mon ordre)", texte)
        self.assertNotIn("2. En voiture : Paris → Marseille → Dijon → Lyon → Paris", texte)
