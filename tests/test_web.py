"""Tests de la couche web : formulaire, cartes d'itinéraires, questions rejouées, hôtels, résultat."""

import json

from roadtrip import web


def voyage(**autres):
    donnees = {"depart": {"ville": "Paris", "date": "2027-03-10", "heure": "08:00"},
               "destinations": [{"ville": "Lyon", "nuits": 2}], "fin": "peu importe", "reponses": []}
    donnees.update(autres)
    return donnees


def calculer(donnees):
    return json.loads(web.calculer(json.dumps(donnees)))


def jusqu_au_resultat(donnees):
    """Répond à chaque question par la première option (ou « 1 » pour une saisie libre)."""
    r = calculer(donnees)
    while r["etat"] == "question":
        donnees["reponses"].append(r["options"][0]["valeur"] if r["options"] else "1")
        r = calculer(donnees)
    return r


def test_formulaire():
    infos = json.loads(web.donnees_formulaire())
    assert len(infos["zones"]) == 13          # France et 12 pays d'Asie
    assert "recherche_en_ligne" not in infos["preferences"]


def test_etape_sans_hotel_et_erreurs():
    r = calculer(voyage(destinations=[{"ville": "Lyon", "nuits": 0, "visite": ""}]))
    assert r == {"etat": "erreurs", "erreurs": ["Lyon : indiquez la durée de la visite (simple passage)."]}


def test_trois_cartes_puis_resultat():
    r = calculer(voyage())
    assert r["etat"] == "cartes"
    assert [c["titre"] for c in r["cartes"]] == ["Le plus rapide (identique sans voiture)", "En voiture"]
    assert r["cartes"][0]["ordre"] == "Paris → Lyon (train)"
    r = jusqu_au_resultat(voyage(carte="voiture"))
    assert [e["ville"] for e in r["ordre"]] == ["Paris", "Lyon"]
    assert r["voiture"] and r["sejours"][0]["hotel"].startswith("hôtel à choisir")
    assert r["villes_hotel"] == [{"ville": "Lyon", "nuits": 2, "arrivee": "2027-03-10", "depart": "2027-03-12",
                                  "quartier": {"texte": "Logez dans le centre, pour tout faire à pied : pas de départ "
                                               "tôt à prévoir.", "recherche": "Lyon centre"},
                                  "hotel": "", "ci_debut": "15:00", "ci_fin": "22:00", "check_out": "11:00"}]
    assert r["agenda"].startswith("BEGIN:VCALENDAR") and "SUMMARY:Paris → Lyon (voiture)" in r["agenda"]


def test_question_trajet_trop_long():
    r = calculer(voyage(depart={"ville": "Malacca", "date": "2027-03-10", "heure": "08:00"},
                        destinations=[{"ville": "Bangkok", "nuits": 2}], carte="voiture"))
    assert r["etat"] == "question" and "Malacca → Bangkok" in r["contexte"]
    assert any("Kuala Lumpur" in o["texte"] for o in r["options"])


def test_fin_du_voyage():
    assert jusqu_au_resultat(voyage(fin="boucle", carte="voiture"))["ordre"][-1]["ville"] == "Paris"
    assert jusqu_au_resultat(voyage(fin="Marseille", carte="voiture"))["ordre"][-1]["ville"] == "Marseille"


def test_train_reel_dans_la_carte_la_plus_rapide():
    r = jusqu_au_resultat(voyage(carte="rapide"))
    assert r["ordre"][1]["mode"] == "train"
    assert "TGV inOui" in r["details"][0] and "horaires SNCF" in r["details"][0]


def test_hotels_ajoutes_ensuite():
    hotels = {"Lyon": {"hotel": "Hôtel A", "ci_debut": "17:00", "ci_fin": "22:00", "check_out": "10:00"}}
    r = jusqu_au_resultat(voyage(carte="voiture", hotels=hotels, attente="plus tard"))
    assert r["hotels"] and r["sejours"][0]["hotel"] == "Hôtel A"
    assert r["villes_hotel"][0]["ci_debut"] == "17:00"
    erreur = {"Lyon": {"hotel": "Hôtel A", "ci_debut": "22:00", "ci_fin": "15:00", "check_out": "10:00"}}
    assert calculer(voyage(carte="voiture", hotels=erreur))["etat"] == "erreurs"


def test_profil_hotels_deja_reserves_et_ordre_garde():
    """Profil 1 : itinéraire et hôtels connus ; l'ordre tapé est gardé dans les trois cartes."""
    etapes = [{"ville": "Marseille", "nuits": 2, "hotel": "Vieux-Port", "ci_debut": "14:00", "ci_fin": "23:00",
               "check_out": "11:00"}, {"ville": "Lyon", "nuits": 1}, {"ville": "Dijon", "nuits": 1}]
    r = calculer(voyage(destinations=etapes, fin="boucle", ordre_fixe=True))
    assert all(c["ordre"].replace(" (train)", "").replace(" (avion)", "").replace(" (bus)", "")
               == "Paris → Marseille → Lyon → Dijon → Paris" for c in r["cartes"])
    r = jusqu_au_resultat(voyage(destinations=etapes, fin="boucle", ordre_fixe=True, carte="voiture"))
    assert r["sejours"][0]["hotel"] == "Vieux-Port"


def test_ordre_garde_et_fin_incoherente():
    r = calculer(voyage(destinations=[{"ville": "Lyon", "nuits": 1}, {"ville": "Dijon", "nuits": 1}],
                        fin="Lyon", ordre_fixe=True))
    assert r["etat"] == "erreurs" and "dernière étape" in r["erreurs"][0]


def test_profil_pays_seulement():
    """Profil 2 : le pays et les nuits suffisent ; la ville d'arrivée garde ses nuits pour la fin."""
    r = calculer({"proposer": {"pays": "Vietnam", "nuits": 14, "rythme": "équilibré"}})
    assert r["etat"] == "proposition" and r["ville_depart"] == "Hanoï"
    assert sum(v["nuits"] for v in r["villes"]) == 14 and r["villes"][-1]["ville"] == "Hanoï"
    donnees = voyage(depart={"ville": "Hanoï", "date": "2027-03-10", "heure": "10:00"}, fin="boucle",
                     destinations=r["villes"], carte="rapide")
    resultat = jusqu_au_resultat(donnees)
    assert resultat["etat"] == "resultat" and resultat["ordre"][-1]["ville"] == "Hanoï"
    assert calculer({"proposer": {"pays": "Atlantide", "nuits": 5}})["etat"] == "erreurs"
    plage = calculer({"proposer": {"pays": "Thaïlande", "nuits": 10, "gouts": ["plage"]}})
    assert "Koh Samui" in [v["ville"] for v in plage["villes"]]


def test_formulaire_coordonnees_et_pays():
    infos = json.loads(web.donnees_formulaire())
    assert infos["coords"]["Paris"] == [48.8566, 2.3522] and "Vietnam" in infos["pays_proposables"]
    assert infos["nuits_conseillees"]["Tokyo"] == 4


def test_ordre_garde_avec_correspondance():
    """Profil 4 : Chiang Mai → Koh Phi Phi n'a pas de liaison directe : trajet avec correspondance."""
    etapes = [{"ville": "Chiang Mai", "nuits": 4}, {"ville": "Koh Phi Phi", "nuits": 3}]
    r = jusqu_au_resultat(voyage(depart={"ville": "Bangkok", "date": "2027-01-12", "heure": "08:00"}, fin="boucle",
                                 destinations=etapes,
                                 ordre_fixe=True, carte="rapide"))
    textes = [e["texte"] for j in r["jours"] for e in j["evenements"] if e["texte"].startswith("Départ de Chiang Mai")]
    assert "correspondance à" in textes[0]


def test_ordre_garde_avec_trajet_impossible():
    """Profil 4 : un trajet sans aucune liaison connue est signalé."""
    r = calculer(voyage(depart={"ville": "Paris", "date": "2027-01-12", "heure": "08:00"}, fin="boucle",
                        destinations=[{"ville": "Rome", "nuits": 2}], ordre_fixe=True))
    assert r["etat"] == "erreurs" and "(Italie) n'est pas couvert" in r["erreurs"][0]


def test_raisons_meteo_et_remplacement():
    r = calculer({"proposer": {"pays": "Thaïlande", "nuits": 10, "gouts": ["plage"], "mois": 11}})
    samui = next(v for v in r["villes"] if v["ville"] == "Koh Samui")
    assert samui["raison"] == "plages et îles" and samui["meteo"].startswith("saison des pluies")
    autre = calculer({"remplacer": {"pays": "Thaïlande", "villes": [v["ville"] for v in r["villes"]],
                                    "ville": "Koh Samui", "gouts": ["plage"]}})
    assert autre["etat"] == "remplacement" and autre["ville"] not in [v["ville"] for v in r["villes"]]


def test_billet_reserve_et_date():
    trajet = {"ville": "Lyon", "nuits": 2, "transport": "train",
              "reserve": {"depart": "14:04", "arrivee": "16:00", "date": "2027-03-11"}}
    r = jusqu_au_resultat(voyage(destinations=[trajet], carte="rapide", fin="boucle"))
    depart = [e["texte"] for j in r["jours"] for e in j["evenements"] if e["texte"].startswith("Départ de Paris")]
    assert "train de 14:04, arrivée 16:00 (billet réservé" in depart[0]
    assert sum("réservé le 11/03" in p for p in r["points"]) == 1        # l'aller seulement, pas le retour
    retour = [e["texte"] for j in r["jours"] for e in j["evenements"] if e["texte"].startswith("Départ de Lyon")]
    assert "billet réservé" not in retour[0]
    incomplet = calculer(voyage(destinations=[{**trajet, "reserve": {"depart": "14:04"}}]))
    assert incomplet["etat"] == "erreurs"


def test_depart_peu_importe():
    r = calculer(voyage(depart={"ville": "", "date": "2027-03-10", "heure": "08:00", "auto": True},
                        destinations=[{"ville": "Lyon", "nuits": 2}, {"ville": "Marseille", "nuits": 2}]))
    assert r["etat"] == "cartes" and r["depart_choisi"] in ("Lyon", "Marseille")
    autre = calculer(voyage(depart={"ville": "", "date": "2027-03-10", "heure": "08:00", "auto": True},
                            fin="Marseille"))
    assert autre["etat"] == "erreurs"


def test_quartier():
    from roadtrip.web import quartier
    assert quartier("Krabi", {"mode": "avion"}, {"mode": "bateau"})["recherche"] == "Krabi pier"
    assert quartier("Bordeaux", {"mode": "train"}, {"mode": "train"})["recherche"] == "Gare de Bordeaux"
    tot = {"mode": "avion", "heure_depart_trajet": 4 * 60}
    assert "aéroport" in quartier("Bangkok", {"mode": "bus"}, tot)["texte"]


def test_reservation_decalee_avec_ordre_garde():
    from roadtrip.web import controle_reservations
    voyage_ = {"date": __import__("datetime").date(2027, 3, 10),
               "destinations": [{"ville": "Lyon", "horaires_habituels": False}]}
    planning = [{}, {"ville": "Lyon", "nuits_hotel": 2, "heure_check_in": 24 * 60 + 600, "hotel": "H"}]
    assert "commence le 10/03, mais vous arrivez le 11/03" in controle_reservations(voyage_, planning)[0]


def test_mes_billets_apres_l_itineraire_et_rappels():
    base = voyage(depart={"ville": "Bangkok", "date": "2027-01-12", "heure": "08:00"},
                  destinations=[{"ville": "Krabi", "nuits": 3}], fin="boucle", carte="rapide")
    r = jusqu_au_resultat(base)
    trajets = {t["cle"]: t for t in r["billets"]}
    assert set(trajets) == {"Bangkok|Krabi", "Krabi|Bangkok"}
    aller = trajets["Bangkok|Krabi"]
    assert aller["statut"] == "durée estimée" and aller["recherche"].startswith("https://www.google.com/travel/flights")
    assert any(x["texte"].startswith("Demain : avion Bangkok → Krabi") for x in r["rappels"])
    assert "BEGIN:VALARM" in r["agenda"] and "TRIGGER:-PT1440M" in r["agenda"]
    # Le voyageur enregistre son billet aller : horaires fixés, étiquette « billet réservé ».
    r2 = jusqu_au_resultat({**base, "billets": {"Bangkok|Krabi": {"depart": "13:05", "arrivee": "14:25",
                                                                  "date": aller["date"]}}})
    trajets2 = {t["cle"]: t for t in r2["billets"]}
    assert trajets2["Bangkok|Krabi"]["statut"] == "billet réservé"
    assert trajets2["Bangkok|Krabi"]["depart"] == "13:05" and trajets2["Bangkok|Krabi"]["arrivee"] == "14:25"
    assert trajets2["Krabi|Bangkok"]["statut"] == "durée estimée"
    assert r2["ordre"][1]["statut"] == "billet réservé"
    assert any("à 13:05" in x["texte"] for x in r2["rappels"])
    incomplet = calculer({**base, "billets": {"Bangkok|Krabi": {"depart": "13:05"}}})
    assert incomplet["etat"] == "erreurs"


def test_rappel_check_out():
    from roadtrip.export import rappel_check_out
    etape = {"heure_depart_trajet": 3 * 24 * 60 + 14 * 60}
    hotel = {"hotel": "Riverside", "check_out": "11:00"}
    assert rappel_check_out(2, etape, hotel)[0].avance == 4 * 60
    assert rappel_check_out(2, {"heure_depart_trajet": 3 * 24 * 60 + 10 * 60 + 15}, hotel) == []


def test_aide_pour_une_ville_non_reconnue():
    r = calculer(voyage(destinations=[{"ville": "Jiufen", "nuits": 1}, {"ville": "Delhi", "nuits": 1},
                                      {"ville": "pariss", "nuits": 1}]))
    assert r["etat"] == "erreurs"
    assert any("depuis Taipei" in e for e in r["erreurs"])
    assert any("(Inde) n'est pas couvert" in e for e in r["erreurs"])
    assert any("vouliez-vous dire Paris" in e for e in r["erreurs"])


def test_date_passee():
    r = calculer(voyage(depart={"ville": "Paris", "date": "2020-01-01", "heure": "08:00"}))
    assert any("déjà passée" in e for e in r["erreurs"])


def test_nouvelles_destinations_et_vol_paris_asie():
    r = jusqu_au_resultat(voyage(depart={"ville": "Paris", "date": "2027-01-12", "heure": "08:00"}, fin="boucle",
                                 destinations=[{"ville": "Bangkok", "nuits": 3}, {"ville": "Koh Phi Phi", "nuits": 3},
                                               {"ville": "phu quoc", "nuits": 3}], carte="rapide"))
    assert [e["ville"] for e in r["ordre"]][0] == "Paris" and "Koh Phi Phi" in [e["ville"] for e in r["ordre"]]
    assert "Phu Quoc" in [e["ville"] for e in r["ordre"]]
