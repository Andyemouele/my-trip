"""Tests du moteur de décisions (sans clavier ni écran) et de l'affichage."""

import pytest

from roadtrip import affichage
from roadtrip.config import PREFERENCES_PAR_DEFAUT
from roadtrip.modeles import Impossible, Question, Resultat
from roadtrip.moteur import ajouter_etape, appliquer, nouvelles_decisions, prochaine_etape
from roadtrip.optimisation import etape_vide


def prefs(**changements):
    return {**PREFERENCES_PAR_DEFAUT, **changements}


def sejour(nom, nuits=1, debut="15:00", fin="22:00"):
    return {"ville": nom, "nuits": nuits, "temps_visite": 0, "hotel": "H " + nom, "check_in_debut": debut,
            "check_in_fin": fin, "check_out": "11:00"}


def voyage(depart, destinations, fin=None, heure="08:00", **preferences):
    return {"ville_depart": depart, "date": None, "heure": heure, "destinations": destinations,
            "preferences": prefs(**preferences), "fin": fin, "decisions": nouvelles_decisions()}


def test_resultat_direct_sans_question():
    etape = prochaine_etape(voyage("Paris", [sejour("Lyon")], proposer_mode=False))
    assert isinstance(etape, Resultat)
    assert [d["ville"] for d in etape.solution.route] == ["Paris", "Lyon"]
    assert etape.approche is False


def test_vol_direct_paris_asie():
    etape = prochaine_etape(voyage("Paris", [sejour("Bangkok")]))
    assert not isinstance(etape, Impossible)


def test_message_qui_nomme_la_ville_isolee(monkeypatch):
    import roadtrip.transports as t
    monkeypatch.setattr(t, "alternatives", lambda a, b: [] if "Lyon" in (a, b) else [{"mode": "avion", "duree": 60}])
    monkeypatch.setattr(t, "temps_trajet", {})
    assert t.message_sans_liaison(["Paris", "Lyon", "Nice"]).startswith("Aucun trajet connu ne relie Lyon")


def test_trajet_trop_long_puis_etape_ajoutee():
    v = voyage("Malacca", [sejour("Bangkok", 2)], proposer_mode=False)
    question = prochaine_etape(v)
    assert isinstance(question, Question) and question.type == "trajet_trop_long"
    option = next(o for o in question.options if o.action == "etape")
    ajouter_etape(v, sejour(option.valeur[0]))
    resultat = prochaine_etape(v)
    while isinstance(resultat, Question):          # répondre à la première option jusqu'au bout
        if resultat.options[0].action == "etape":
            ajouter_etape(v, sejour(resultat.options[0].valeur[0]))
        else:
            appliquer(v, resultat, resultat.options[0])
        resultat = prochaine_etape(v)
    assert isinstance(resultat, Resultat)
    assert option.valeur[0] in [d["ville"] for d in resultat.solution.route]


def test_ville_retiree_jamais_reproposee():
    v = voyage("Malacca", [sejour("Bangkok", 2), sejour("George Town")], proposer_mode=False)
    question = prochaine_etape(v)
    retrait = next(o for o in question.options if o.action == "retirer")
    appliquer(v, question, retrait)
    assert retrait.valeur in v["decisions"]["retirees"]
    assert retrait.valeur not in [d["ville"] for d in v["destinations"]]


@pytest.mark.parametrize("reponse, attendu", [(0, "plus tard"), (1, "plus tôt")])
def test_attente_de_plus_de_3_h(reponse, attendu):
    v = voyage("Paris", [sejour("Lyon", 1, "18:00", "23:00")], heure="07:00", proposer_mode=False,
               attente="demander")
    question = prochaine_etape(v)
    assert isinstance(question, Question) and question.type == "attente"
    appliquer(v, question, question.options[reponse])
    resultat = prochaine_etape(v)
    assert isinstance(resultat, Resultat)
    assert resultat.solution.planning[1]["attente"]["choix"] == attendu


def test_une_ville_etape_ne_peut_pas_s_appliquer_comme_un_choix():
    v = voyage("Malacca", [sejour("Bangkok", 2)], proposer_mode=False)
    question = prochaine_etape(v)
    option = next(o for o in question.options if o.action == "etape")
    with pytest.raises(ValueError):
        appliquer(v, question, option)


def test_affichage_renvoie_du_texte():
    resultat = prochaine_etape(voyage("Paris", [sejour("Lyon")], proposer_mode=False))
    lignes = affichage.resultat(resultat.solution, resultat.sans_imprevu)
    assert all(isinstance(ligne, str) for ligne in lignes)
    assert any("Ordre conseillé : Paris → Lyon" in ligne for ligne in lignes)
    assert "--- DÉTAIL DES TRAJETS ---" in "\n".join(affichage.details(resultat.solution.planning))


def test_etape_vide():
    assert etape_vide("Lyon", fin=True)["fin"] is True
