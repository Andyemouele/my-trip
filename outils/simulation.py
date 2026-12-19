"""Simulation de 1 000 voyageurs virtuels (saisie et questions comprises).

Mêmes profils, mêmes façons de taper et même graine (2027) que pour les versions
précédentes : c'est le test de non-régression de la restructuration (v8 et v9 doivent
donner exactement les mêmes voyages). Lancer : python outils/simulation.py
"""
import sys, io, json, random, re, statistics
from contextlib import redirect_stdout
from datetime import date, timedelta
from unittest.mock import patch
from pathlib import Path
ICI = Path(__file__).resolve().parent
sys.path.insert(0, str(ICI.parent))
sys.path.insert(0, str(ICI))
from roadtrip import donnees, terminal as term
from roadtrip.affichage import rassembler
from roadtrip.config import MINUTES_PAR_JOUR
from roadtrip.saisie import sans_accents
from roadtrip.temps import formater_date, numero_jour
import donnees_pays as dp

class rt:  # mêmes noms qu'avant pour le reste du script
    rassembler = staticmethod(rassembler); formater_date = staticmethod(formater_date)
    numero_jour = staticmethod(numero_jour)
    from roadtrip.config import MOIS

donnees.temps_trajet.update(dp.temps_supplementaires())
for pays, (villes, _) in dp.M.items():
    for v in villes:
        donnees.pays_des_villes[v] = pays
for ville, variante in dp.VARIANTES.items():
    donnees.alias_villes.setdefault(sans_accents(variante), ville)
J = MINUTES_PAR_JOUR

PERSONAS = {
 "famille":            (0.25, (2, 4), 0.10, (8, 10), 0.25, 1.5),
 "couple":             (0.30, (1, 3), 0.15, (8, 10), 0.20, 1.0),
 "voyageur solo":      (0.20, (1, 2), 0.30, (7, 9),  0.30, 0.7),
 "retraités":          (0.15, (2, 4), 0.10, (9, 11), 0.35, 1.5),
 "road-trip intensif": (0.10, (1, 1), 0.45, (6, 8),  0.20, 0.5),
}
# Seulement les pays du champ du projet (France, Asie du Sud-Est et de l'Est).
PAYS = {"France": 0.35, "Malaisie": 0.15, "Thaïlande": 0.15, "Malaisie + Thaïlande": 0.15, "Japon": 0.20}
HOTELS = [("chaîne d'hôtels", "14:00", "23:00", "12:00", 0.35), ("hôtel indépendant", "15:00", "22:00", "11:00", 0.30),
          ("maison d'hôtes", "16:00", "19:00", "11:00", 0.20), ("resort", "15:00", "21:00", "12:00", 0.15)]
HOTELS_JAPON = [("ryokan", "15:00", "18:00", "10:00", 0.5), ("hôtel", "15:00", "23:00", "11:00", 0.5)]


def choix_pondere(options):
    return random.choices(list(options), weights=list(options.values()))[0]


def heure_tapee(hhmm, fautif):
    h, m = map(int, hhmm.split(":"))
    if fautif:
        mm = f" {m:02d}" if m else ""
        ampm = f"{h % 12 or 12}{':%02d' % m if m else ''}{'pm' if h >= 12 else 'am'}"
        return random.choice([f"{h} heures{mm}", f"{h}.{m:02d}", ampm,
                              "midi" if (h, m) == (12, 0) else f"{h}h{m:02d} du matin" if m else f"{h}h du matin"])
    return random.choice([hhmm, f"{h}h" if m == 0 else f"{h}h{m:02d}", f"{h}h{m:02d}", f"{h}:{m:02d}"])


def date_tapee(d, fautif):
    mois = rt.MOIS
    if fautif:
        return random.choice([f"{d.day} {mois[d.month-1]}", f"{d.day} {mois[d.month-1]} {d.year}", d.isoformat()])
    return random.choice([d.strftime("%d/%m/%Y"), d.strftime("%d/%m/%y"), f"{d.day}/{d.month}/{d.year}", d.strftime("%d-%m-%Y")])


def nuits_tapees(n, fautif):
    noms = ["zéro", "une", "deux", "trois", "quatre"]
    if fautif:
        return random.choice([noms[n] if n < 5 else str(n), f"{n} jours", f"{n} soirs"])
    return random.choice([str(n), f"{n} nuit{'s' if n > 1 else ''}"])


def duree_tapee(heures, fautif):
    entier = int(heures); minutes = round((heures - entier) * 60)
    if fautif:
        return random.choice([f"{entier}h{minutes:02d}" if minutes else f"{entier} heures",
                              f"{entier}h et demie" if minutes == 30 else ("une heure" if heures == 1 else f"{entier} heures")])
    return random.choice([str(heures).replace(".", ","), f"{heures:g}h" if minutes == 0 else str(heures)])


def ville_tapee(ville, fautif):
    if ville in dp.VARIANTES and random.random() < (0.6 if fautif else 0.25):
        return dp.VARIANTES[ville]
    return random.choice([ville, ville.lower(), ville.upper()]) if random.random() < 0.5 else ville


def sejour_type(ville, pays, nmin, nmax):
    famille = HOTELS_JAPON if pays == "Japon" else HOTELS
    nom, ci, cf, co, _ = random.choices(famille, weights=[x[-1] for x in famille])[0]
    return {"ville": ville, "nuits": random.randint(nmin, nmax), "visite": 0, "hotel": f"{nom} {ville}",
            "ci": ci, "cf": cf, "co": co}


class Voyageur:
    def __init__(self, numero):
        self.numero = numero
        self.persona = choix_pondere({p: v[0] for p, v in PERSONAS.items()})
        poids, (self.nmin, self.nmax), p_passage, (hmin, hmax), self.p_faute, self.fatigue = PERSONAS[self.persona]
        self.pays = choix_pondere(PAYS)
        villes = dp.VILLES[self.pays][:]
        nb = random.randint(2, min(len(villes), 5 if self.persona != "road-trip intensif" else 6))
        choisies = random.sample(villes, nb)
        self.depart = choisies[0]
        self.etapes = []
        for v in choisies[1:]:
            if random.random() < p_passage:
                self.etapes.append({"ville": v, "nuits": 0, "visite": random.choice([1, 1.5, 2, 3, 4]), "hotel": None})
            else:
                self.etapes.append(sejour_type(v, self.pays, self.nmin, self.nmax))
        if all(e["nuits"] == 0 for e in self.etapes):
            e = self.etapes[-1]; e.update(sejour_type(e["ville"], self.pays, self.nmax, self.nmax))
        self.date = date(2027, 1, 1) + timedelta(days=random.randint(0, 364))
        h = random.randint(13, 20) if random.random() < 0.15 else random.randint(hmin, hmax)
        self.heure = f"{h:02d}:{random.choice([0, 0, 15, 30]):02d}"
        self.veut_boucle = random.random() < 0.35
        self.modifie = random.random() < 0.3
        # Préférences (écran du début), selon le profil.
        self.prefs = []
        if self.persona in ("famille", "retraités") and random.random() < 0.5:
            self.prefs += ["4", "2", "5", "20 min"]
        if self.persona == "retraités" and random.random() < 0.4:
            self.prefs += ["2", "6h"]
        if self.persona == "road-trip intensif" and random.random() < 0.4:
            self.prefs += ["3", "o"]
        self.attente_pref = random.choice(["2", "3"]) if random.random() < 0.2 else ""   # demandé avec les hôtels
        self.prefs.append("")
        # Itinéraire choisi parmi les cartes : en voiture surtout, selon le profil.
        voiture = 0.7 if self.persona in ("road-trip intensif", "famille") else 0.5
        self.carte_voulue = "En voiture" if random.random() < voiture else random.choice(["Le plus rapide", "Sans voiture"])
        self.frictions, self.abandons, self.questions = [], [], 0
        self.choix = {"mode accepté": 0, "mode refusé": 0, "A": 0, "B": 0, "étape ajoutée": 0,
                      "autre mode (trajet trop long)": 0, "ville retirée": 0, "suggestion acceptée": 0}
        self.tentatives, self.premiere = {}, {}
        self.voeux = [(ville_tapee(e["ville"], self.f()), e["ville"]) for e in self.etapes]
        self.i_voeu, self.attente_dest = 0, None
        self.depart_tape = ville_tapee(self.depart, self.f())
        self.phase, self.courante = "saisie", None
        if self.modifie:
            k = random.randrange(len(self.etapes)) + 1
            self.commandes = (["modifier " + str(k)] if random.random() < self.p_faute else []) + [f"m{k}", ""]
            self.etape_modifiee = self.etapes[k - 1]
        else:
            self.commandes, self.etape_modifiee = [""], None
        self.sortie = None        # texte affiché par le programme (pour lire les options proposées)

    def f(self):
        return random.random() < self.p_faute

    def champ(self, cle, tape, canon):
        n = self.tentatives.get(cle, 0); self.tentatives[cle] = n + 1
        if n == 0:
            self.premiere[cle] = tape
            return tape
        if n == 1:
            self.frictions.append((cle[0], self.premiere[cle]))
            return canon
        raise RuntimeError(f"saisie canonique refusée : {cle} {canon}")

    def etape(self, ville):
        for e in self.etapes:
            if e["ville"] == ville:
                return e
        e = sejour_type(ville, self.pays, 1, 1)          # ville étape ajoutée en cours de route
        self.etapes.append(e)
        return e

    def input(self, prompt):
        p = prompt.strip()
        texte = self.sortie.getvalue()
        if p.startswith("Numéro à modifier"):
            return self.prefs.pop(0) if self.prefs else ""
        if p.startswith("Nombre de pauses"):
            return self.prefs.pop(0)
        if p.startswith("Durée d'une pause") or p.startswith("Durée de sécurité"):
            return self.prefs.pop(0)
        if p.startswith("Accepter de rouler la nuit"):
            return self.prefs.pop(0)
        if "1 = me demander" in p:
            return self.attente_pref
        if p.startswith("Votre situation"):
            return ""                                     # profil 3 : villes connues, ordre optimisé
        if p.startswith("Itinéraire choisi"):
            bloc = texte[texte.rfind("ITINÉRAIRES PROPOSÉS"):]
            cartes = {re.match(r"(\d+)\. ([^:]+) :", l).group(2): re.match(r"(\d+)\.", l).group(1)
                      for l in bloc.splitlines() if re.match(r"\d+\. [^:]+ :", l)}
            self.choix[self.carte_voulue] = self.choix.get(self.carte_voulue, 0) + 1
            return cartes.get(self.carte_voulue, "1")
        if p.startswith("Ajouter vos hôtels"):
            return "o"
        if p.startswith("Ville de départ du roadtrip"):
            return self.champ(("ville", "départ"), self.depart_tape, self.depart)
        if p.startswith("Date comprise"):
            compris = p[len("Date comprise : "):].split(". Est-ce")[0]
            return "o" if compris == rt.formater_date(self.date) else "n"
        if p.startswith("Date de départ"):
            return self.champ(("date",), date_tapee(self.date, self.f()), self.date.strftime("%d/%m/%Y"))
        if p.startswith("Heure de départ"):
            return self.champ(("heure",), heure_tapee(self.heure, self.f()), self.heure)
        if "Vouliez-vous dire" in p:
            propose = re.search(r"Vouliez-vous dire (.+) \?", p).group(1)
            tape, canon = self.voeux[self.attente_dest]
            self.choix["suggestion acceptée"] += propose == canon
            return "o" if propose == canon else "n"
        if p.startswith("Destination"):
            if self.attente_dest is not None:
                tape, canon = self.voeux[self.attente_dest]
                if tape != canon:
                    self.frictions.append(("ville", tape))
                    self.voeux[self.attente_dest] = (canon, canon)
                    return canon
                self.i_voeu += 1; self.attente_dest = None
            if self.i_voeu >= len(self.voeux):
                return "stop"
            self.attente_dest = self.i_voeu
            return self.voeux[self.i_voeu][0]
        if p.startswith("Combien de nuits dormez-vous à"):
            ville = p[len("Combien de nuits dormez-vous à "):].split(" ?")[0]
            self.courante = self.etape(ville)
            if self.attente_dest is not None:
                self.i_voeu += 1; self.attente_dest = None
            n = self.courante["nuits"]
            if self.phase == "recap" and self.courante is self.etape_modifiee:
                n = self.courante["nuits_modifiees"]
            return self.champ(("nuits", ville, self.phase), nuits_tapees(n, self.f()), str(n))
        if p.startswith("Durée de la visite"):
            e = self.courante
            return self.champ(("visite", e["ville"], self.phase), duree_tapee(e["visite"], self.f()),
                              str(e["visite"]).replace(".", ","))
        if p.startswith("Nom de l'hôtel"):
            ville = p[len("Nom de l'hôtel à "):].split(" (Entrée")[0]
            self.courante = self.etape(ville)
            return self.courante["hotel"]
        if p.startswith("Début du check-in"):
            e = self.courante
            return self.champ(("ci", e["ville"], self.phase), heure_tapee(e["ci"], self.f()), e["ci"])
        if p.startswith("Fin du check-in"):
            e = self.courante
            return self.champ(("cf", e["ville"], self.phase), heure_tapee(e["cf"], self.f()), e["cf"])
        if p.startswith("Heure limite du check-out"):
            e = self.courante
            return self.champ(("co", e["ville"], self.phase), heure_tapee(e["co"], self.f()), e["co"])
        if p.startswith("Votre choix (1, 2 ou 3)"):
            if self.veut_boucle:
                self.fin = self.depart; return "1"
            if random.random() < 0.25:
                self.fin = "autre"; return "2"
            self.fin = None; return "3"
        if p.startswith("Ville d'arrivée"):
            e = random.choice(self.etapes)
            return e["ville"]
        if p.startswith("Entrée = calculer"):
            if self.phase == "saisie" and self.modifie:
                e = self.etape_modifiee
                if e["nuits"] == 0:
                    e.update(nuits_modifiees=1, hotel=f"hôtel {e['ville']}", ci="15:00", cf="22:00", co="11:00")
                else:
                    e["nuits_modifiees"] = e["nuits"] + 1
            self.phase = "recap"
            c = self.commandes.pop(0)
            if c.startswith("modifier"):
                self.frictions.append(("récapitulatif", c))
            return c
        if p.startswith("Votre choix (A ou B)"):
            self.questions += 1
            r = random.choice(["A", "B"]); self.choix[r] += 1
            return r
        if p.startswith("Votre choix") or p.startswith("Quelle ville"):
            # Trajet trop long : lire les options affichées.
            self.questions += 1
            bloc = texte[texte.rfind("au-delà"):] if p.startswith("Votre choix") else texte[texte.rfind("Ajouter une étape"):]
            lignes = [l for l in bloc.splitlines() if re.match(r"\d+\. ", l)]
            options = {int(l.split(".")[0]): l for l in lignes}
            if p.startswith("Quelle ville"):
                return str(min(options))
            prendre = [k for k, l in options.items() if "Prendre" in l]
            etape = [k for k, l in options.items() if "Ajouter une étape" in l]
            retirer = [k for k, l in options.items() if "Retirer" in l]
            if prendre and random.random() < 0.7:
                self.choix["autre mode (trajet trop long)"] += 1
                return str(prendre[0])
            if etape:
                self.choix["étape ajoutée"] += 1
                return str(etape[0])
            if prendre:
                self.choix["autre mode (trajet trop long)"] += 1
                return str(prendre[0])
            self.choix["ville retirée"] += 1
            ville = re.search(r"Retirer (.+) du voyage", options[retirer[0]]).group(1)
            self.abandons.append(ville)
            return str(retirer[0])
        if "pour ce trajet ? (o/n)" in p:
            self.questions += 1
            r = "o" if random.random() < 0.6 else "n"
            self.choix["mode accepté" if r == "o" else "mode refusé"] += 1
            return r
        if p.startswith("Afficher le détail"):
            return "n"
        raise RuntimeError("question inconnue : " + p)

    def intention(self):
        res = {}
        for e in self.etapes:
            if e["ville"] in self.abandons:
                continue
            n = e.get("nuits_modifiees", e["nuits"]) if e is self.etape_modifiee else e["nuits"]
            res[e["ville"]] = (n, 0 if n else e["visite"], e.get("ci") if n else None,
                               e.get("cf") if n else None, e.get("co") if n else None)
        return res


def evaluer(v, meilleur):
    route, planning = meilleur.route, meilleur.planning
    _, nuits = rt.rassembler(planning)
    ind = {"retards": 0, "nuits sup": 0, "nuits à trouver": 0, "arrivées serrées": 0,
           "journées > 7 h de route": 0, "attentes > 3 h subies": 0, "arrivées après 21 h": 0}
    ind["nuits à trouver"] = sum(1 for _, _, t in nuits.values() if t == "à trouver")
    conduite = {}
    for etape in planning[1:]:
        ind["retards"] += etape["statut"] == "trop tard"
        ind["nuits sup"] += etape["nuit_supplementaire"]
        ind["arrivées serrées"] += etape["serree"]
        if etape["attente"] is None and etape["heure_depart_trajet"] - etape["depart_souhaite"] >= 180:
            ind["attentes > 3 h subies"] += 1
        ind["arrivées après 21 h"] += etape["heure_arrivee"] % J >= 21 * 60
        jour = rt.numero_jour(etape["heure_depart_trajet"])
        conduite[jour] = conduite.get(jour, 0) + etape["info"]["conduite"]
    ind["journées > 7 h de route"] = sum(1 for m in conduite.values() if m > 7 * 60)
    ind["saisies refusées"] = len(v.frictions)
    ind["villes abandonnées"] = len(v.abandons)
    ind["questions en plus"] = v.questions
    boucle_ok = v.veut_boucle and route[-1]["ville"] == v.depart
    retraits = {
        "retards": 1.5 * ind["retards"],
        "nuits sup": 1.0 * ind["nuits sup"],
        "nuits à trouver": (0.4 if v.persona in ("voyageur solo", "road-trip intensif") else 0.8) * ind["nuits à trouver"],
        "arrivées serrées": 0.5 * ind["arrivées serrées"],
        "journées > 7 h de route": 0.5 * v.fatigue * ind["journées > 7 h de route"],
        "attentes > 3 h": 0.5 * ind["attentes > 3 h subies"],
        "arrivées après 21 h": 0.25 * v.fatigue * ind["arrivées après 21 h"],
        "saisies refusées": min(1.5, 0.25 * ind["saisies refusées"]),
        "villes abandonnées": 1.0 * ind["villes abandonnées"],
        "questions en plus": min(0.5, 0.1 * ind["questions en plus"]),
        "pas de retour au départ": 0.5 if v.veut_boucle and not boucle_ok else 0,
        "saisie mal comprise": 0,
    }
    note = max(1.0, min(10.0, 10 - sum(retraits.values())))
    return round(note, 1), ind, retraits


def simuler(n, graine=2027):
    random.seed(graine)
    resultats, plantages, silencieuses, impossibles = [], [], [], []
    for i in range(n):
        v = Voyageur(i)
        sortie = io.StringIO(); v.sortie = sortie
        try:
            t = term.Terminal(entree=v.input, sortie=lambda l: print(l, file=sortie))
            voyage = t.saisir_voyage(t.profil())
            t.verifier_et_modifier(voyage)
            resultat, r = None, None
            choisie = term.choisir_carte(t, voyage)                  # même parcours que main()
            if choisie is not None:
                voyage["scenario"] = choisie.scenario
                if any(e["mode"] in term.VEHICULES for e in choisie.solution.planning[1:]):
                    t.preferences(voyage["preferences"])
                r = t.organiser(voyage)
            if r is not None:
                t.afficher_resultat(r, voyage)
                r = term.ajouter_hotels(t, voyage, r)
            if r is not None:
                t.afficher_resultat(r, voyage)
                resultat = (r.solution, r.sans_imprevu)
            obtenu = {d["ville"]: (d["nuits"], d["temps_visite"], d["check_in_debut"], d["check_in_fin"], d["check_out"])
                      for d in voyage["destinations"]}
            voulu = v.intention()
            erreur = {k: (voulu.get(k), obtenu.get(k)) for k in set(voulu) | set(obtenu)
                      if voulu.get(k) != obtenu.get(k) and not (voulu.get(k) is None and obtenu[k][0] == 1)}
            if erreur or voyage["heure"] != v.heure or voyage["date"] != v.date:
                silencieuses.append((i, v.persona, v.pays, erreur))
            if resultat is None:
                impossibles.append((i, v.pays, v.persona))
                resultats.append({"pays": v.pays, "persona": v.persona, "note": 1.0, "impossible": True,
                                  "frictions": v.frictions, "retraits": {}, "ind": {}, "choix": v.choix,
                                  "etapes": len(v.etapes), "veut_boucle": v.veut_boucle})
                continue
            note, ind, retraits = evaluer(v, resultat[0])
            resultats.append({"pays": v.pays, "persona": v.persona, "note": note, "impossible": False,
                              "ind": ind, "retraits": retraits, "frictions": v.frictions,
                              "modes": [e["mode"] for e in resultat[0].planning[1:]],
                              "jours": rt.numero_jour(resultat[0].fin) + 1, "choix": v.choix,
                              "etapes": len(v.etapes), "veut_boucle": v.veut_boucle,
                              "nuits_types": [t for _, _, t in rt.rassembler(resultat[0].planning)[1].values()],
                              "attente_options": sum(1 for e in resultat[0].planning[1:] if e["attente"]),
                              "serrees": sum(1 for e in resultat[0].planning[1:] if e["serree"]),
                              "frontieres": sum(1 for e in resultat[0].planning[1:] if e["frontiere"]),
                              "nuit_conduite": sum(1 for e in resultat[0].planning[1:] if e["conduite_de_nuit"]),
                              "fin": resultat[0].route[-1]["ville"], "depart": resultat[0].route[0]["ville"]})
        except Exception as exc:
            plantages.append((i, v.persona, v.pays, repr(exc)))
    return resultats, plantages, silencieuses, impossibles


if __name__ == "__main__":
    graine = int(sys.argv[1]) if len(sys.argv) > 1 else 2027
    fichier = sys.argv[2] if len(sys.argv) > 2 else str(ICI / "resultats_simulation.json")
    res, plant, sil, imp = simuler(1000, graine)
    json.dump({"res": res, "plantages": plant, "silencieuses": sil, "impossibles": imp},
              open(fichier, "w"), ensure_ascii=False, default=str)
    notes = [r["note"] for r in res]
    print(len(res), "voyageurs | plantages :", len(plant), "| erreurs silencieuses :", len(sil),
          "| voyages impossibles :", len(imp))
    print("note moyenne", round(statistics.mean(notes), 2), "médiane", statistics.median(notes))
    for p in plant[:6]: print("PLANTAGE", p)
    for s in sil[:6]: print("SILENCIEUSE", s)
