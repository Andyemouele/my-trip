"""Tests du module api, SANS connexion internet : les réponses des services
(Nominatim, OSRM) sont simulées avec des exemples au bon format."""

import json
import os
import tempfile
import unittest
import urllib.error
import urllib.parse
from unittest.mock import patch

from roadtrip import api
from roadtrip.donnees import autres_transports, coordonnees_villes, pays_des_villes, temps_trajet, villes_connues
from roadtrip.terminal import Terminal

# Coordonnées approximatives des centres-villes (pour les réponses simulées).
LIEUX = {
    "bayonne": ("Bayonne", 43.49, -1.47, "France"),
    "nice": ("Nice", 43.70, 7.27, "France"),
    "paris": ("Paris", 48.86, 2.35, "France"),
    "lyon": ("Lyon", 45.76, 4.84, "France"),
    "dijon": ("Dijon", 47.32, 5.04, "France"),
    "marseille": ("Marseille", 43.30, 5.37, "France"),
    "roma": ("Rome", 41.89, 12.48, "Italie"),
    "berlin": ("Berlin", 52.52, 13.40, "Allemagne"),
    "kagoshima": ("Kagoshima", 31.60, 130.56, "Japon"),
    "krung thep": ("Bangkok", 13.75, 100.50, "Thaïlande"),
    "perth": ("Perth", -31.95, 115.86, "Australie"),
    "sydney": ("Sydney", -33.87, 151.21, "Australie"),
    "melbourne": ("Melbourne", -37.81, 144.96, "Australie"),
    "brisbane": ("Brisbane", -27.47, 153.03, "Australie"),
    "canberra": ("Canberra", -35.28, 149.13, "Australie"),
    "byron bay": ("Byron Bay", -28.64, 153.61, "Australie"),
    "gold coast": ("Gold Coast", -28.02, 153.40, "Australie"),
}


def reponse_nominatim(q):
    # Même structure qu'une vraie réponse Nominatim (format jsonv2, addressdetails=1).
    lieu = LIEUX.get(q.lower())
    if lieu is None:
        return []
    nom, lat, lon, pays = lieu
    return [
        {
            "lat": str(lat),
            "lon": str(lon),
            "name": nom,
            "category": "place",
            "type": "city",
            "address": {"city": nom, "country": pays},
        }
    ]


def reponse_osrm(url):
    # Même structure qu'une vraie réponse OSRM /table : durées en secondes.
    coords = urllib.parse.urlsplit(url).path.split("/")[-1].split(";")
    points = [tuple(map(float, c.split(","))) for c in coords]

    def secondes(a, b):  # ~ 1 min pour 1,1 km à vol d'oiseau, pour l'exemple
        return round(api.distance_km((a[1], a[0]), (b[1], b[0])) * 1.3 / 80 * 3600, 1)

    return {"code": "Ok", "durations": [[secondes(a, b) for b in points] for a in points]}


def service_simule(url, donnees=None, entetes=None):
    if url.startswith(api.URL_NOMINATIM):
        q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)["q"][0]
        return reponse_nominatim(q)
    if url.startswith(api.URL_OSRM):
        return reponse_osrm(url)
    return None


class TestApi(unittest.TestCase):
    def setUp(self):
        self.dossier = tempfile.TemporaryDirectory()
        self.reglages = [
            patch.object(api, "FICHIER_CACHE", os.path.join(self.dossier.name, "cache.json")),
            patch.object(api, "DELAI_NOMINATIM", 0),
            patch.dict(api.ETAT, {"cache": None}),
        ]
        for r in self.reglages:
            r.start()
        self.temps = dict(temps_trajet)
        self.pays = dict(pays_des_villes)
        self.autres = {k: list(v) for k, v in autres_transports.items()}

    def tearDown(self):
        for r in self.reglages:
            r.stop()
        self.dossier.cleanup()

    def ajouter(self, nom):
        return api.ajouter_ville(nom, self.temps, self.pays, self.autres, 9 * 60, coordonnees_villes)

    def test_ville_ajoutee_et_mise_en_cache(self):
        with patch.object(api, "lire_json", side_effect=service_simule) as appels:
            self.assertEqual(self.ajouter("Bayonne"), "Bayonne")
            nombre = appels.call_count
        self.assertEqual(self.pays["Bayonne"], "France")
        for ville in ("Paris", "Lyon", "Biarritz", "Marseille"):
            self.assertIn(("Bayonne", ville), self.temps)
            self.assertIn((ville, "Bayonne"), self.temps)
        with open(api.FICHIER_CACHE, encoding="utf-8") as f:
            self.assertIn("bayonne", json.load(f)["villes"])
        # Deuxième demande : tout vient du cache, aucune requête.
        temps = dict(temps_trajet)
        with patch.object(api, "lire_json", side_effect=AssertionError("requête inutile")):
            self.assertEqual(
                api.ajouter_ville("Bayonne", temps, dict(pays_des_villes), {}, 540, coordonnees_villes), "Bayonne"
            )
        self.assertEqual(nombre, 2)  # 1 géocodage (les 40 villes de France sont déjà connues) + 1 matrice

    def test_villes_sans_coordonnees_geocodees(self):
        with patch.object(api, "lire_json", side_effect=service_simule) as appels:
            self.assertEqual(
                api.ajouter_ville("Bayonne", dict(temps_trajet), dict(pays_des_villes), {}, 540), "Bayonne"
            )
        self.assertEqual(appels.call_count, 42)  # Bayonne + 40 villes de France + 1 matrice

    def test_service_indisponible_plan_b(self):
        with patch.object(api, "lire_json", return_value=None):
            self.assertIsNone(self.ajouter("Bayonne"))
        self.assertNotIn("Bayonne", self.pays)

    def test_erreur_reseau_renvoie_none(self):
        with patch("urllib.request.urlopen", side_effect=urllib.error.URLError("pas de réseau")):
            self.assertIsNone(api.lire_json("https://exemple.invalid"))

    def test_nom_local_d_une_ville_connue(self):
        with patch.object(api, "lire_json", side_effect=service_simule):
            self.assertEqual(self.ajouter("Krung Thep"), "Bangkok")             # nom local d'une ville connue
            self.assertIsNone(self.ajouter("Roma"))                             # Italie : hors du champ

    def test_pays_hors_des_zones(self):
        with patch.object(api, "lire_json", side_effect=service_simule):
            self.assertIsNone(self.ajouter("Berlin"))

    def test_vol_estime_si_route_trop_longue(self):
        with patch.object(api, "lire_json", side_effect=service_simule):
            self.assertEqual(self.ajouter("Kagoshima"), "Kagoshima")
        vol = self.autres[("Kagoshima", "Sapporo")][0]
        self.assertTrue(vol["estimation"])
        self.assertTrue(120 <= vol["duree"] <= 210)  # Kagoshima - Sapporo : environ 2 h 30 en vrai

    def test_zone_du_pays(self):
        zones = {"Corée du Sud", "France", "Thaïlande"}
        self.assertEqual(api.zone_du_pays("Corée du Sud", zones), "Corée du Sud")
        self.assertEqual(api.zone_du_pays("Thailande", zones), "Thaïlande")
        self.assertIsNone(api.zone_du_pays("Allemagne", zones))


class TestTerminalEnLigne(unittest.TestCase):
    def test_ville_inconnue_cherchee_en_ligne(self):
        sauvegarde = (dict(temps_trajet), dict(pays_des_villes))

        def ajouter(nom, temps, pays, autres, limite, coordonnees=None):
            temps[("Bayonne", "Lyon")] = temps[("Lyon", "Bayonne")] = 560
            pays["Bayonne"] = "France"
            return "Bayonne"

        saisies = ["Bayonne", "o"]
        terminal = Terminal(entree=lambda invite: saisies.pop(0), sortie=lambda ligne: None, recherche_en_ligne=True)
        try:
            with patch.object(api, "ajouter_ville", side_effect=ajouter):
                self.assertEqual(terminal.ville("? ", []), "Bayonne")
            self.assertIn("Bayonne", villes_connues())
        finally:
            temps_trajet.clear()
            temps_trajet.update(sauvegarde[0])
            pays_des_villes.clear()
            pays_des_villes.update(sauvegarde[1])

    def test_sans_recherche_en_ligne_rien_ne_change(self):
        saisies, lignes = ["Bayonne", "Lyon"], []
        terminal = Terminal(entree=lambda invite: saisies.pop(0), sortie=lignes.append)
        self.assertEqual(terminal.ville("? ", []), "Lyon")
        self.assertIn("activez la recherche en ligne", "\n".join(lignes))


class TestLieuInconnu(unittest.TestCase):
    """Un lieu introuvable est gardé dans le cache : Nominatim n'est pas redemandé."""

    def setUp(self):
        self.ancien = api.FICHIER_CACHE
        api.FICHIER_CACHE = os.path.join(tempfile.mkdtemp(), "cache.json")
        api.ETAT["cache"] = None

    def tearDown(self):
        api.FICHIER_CACHE = self.ancien
        api.ETAT["cache"] = None

    def test_introuvable_puis_cache(self):
        with patch.object(api, "lire_json", return_value=[]) as appels:
            self.assertIsNone(api.geocoder("Xyzville"))
            self.assertIsNone(api.geocoder("Xyzville"))
        self.assertEqual(appels.call_count, 1)

    def test_service_indisponible_pas_mis_en_cache(self):
        with patch.object(api, "lire_json", return_value=None) as appels:
            api.geocoder("Xyzville")
            api.geocoder("Xyzville")
        self.assertEqual(appels.call_count, 2)
