"""Tests du script outils/completer_donnees.py, SANS internet (réponses simulées)."""

import json
import shutil
import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "outils"))
import completer_donnees as cd  # noqa: E402


@pytest.fixture
def donnees(tmp_path, monkeypatch):
    """Copie des fichiers de données : le script écrit dedans, pas dans les vrais."""
    for fichier in cd.DONNEES.glob("*.json"):
        shutil.copy(fichier, tmp_path / fichier.name)
    monkeypatch.setattr(cd, "DONNEES", tmp_path)
    monkeypatch.setattr(cd.time, "sleep", lambda s: None)
    return tmp_path


def test_voiture_remplace_les_estimations(donnees, monkeypatch):
    def osrm(url, *args, **kwargs):
        n = len(url.split("/")[-1].split("?")[0].split(";"))
        return {"durations": [[0 if i == j else 3600 + 60 * (i + j) for j in range(n)] for i in range(n)]}

    monkeypatch.setattr(cd, "appeler", osrm)
    routes = json.loads((donnees / "routes.json").read_text())
    for zone in routes["zones"]:                  # on repart de temps estimés pour la France
        if zone["nom"] == "France":
            zone["villes_mesurees"] = zone["villes"][:4]
    (donnees / "routes.json").write_text(json.dumps(routes))
    cd.main(["voiture", "--groupe", "France"])
    zone = next(z for z in json.loads((donnees / "routes.json").read_text())["zones"] if z["nom"] == "France")
    assert zone["villes_mesurees"] == zone["villes"]
    assert zone["minutes"][0][1] == 61
    assert zone["source"].startswith("OSRM")


def test_voiture_plan_b(donnees, monkeypatch):
    avant = (donnees / "routes.json").read_text()
    monkeypatch.setattr(cd, "appeler", lambda *a, **k: None)
    cd.main(["voiture", "--groupe", "Chine"])
    assert json.loads((donnees / "routes.json").read_text()) == json.loads(avant)


def gtfs_miniature(chemin):
    """Un train Paris -> Lyon (2 h) et un car Lyon -> Grenoble (1 h 30), le mardi 12/01/2027."""
    fichiers = {
        "stops.txt": "stop_id,stop_name,stop_lat,stop_lon,location_type,parent_station\n"
        "P,Paris Gare de Lyon,48.8443,2.3744,1,\nL,Lyon Part-Dieu,45.7606,4.8593,1,\n"
        "G,Grenoble,45.1914,5.7146,1,\nX,Ailleurs,40.0,0.0,1,\n",
        "routes.txt": "route_id,route_type\nT,2\nC,3\n",
        "trips.txt": "route_id,service_id,trip_id\nT,S,t1\nC,S,c1\n",
        "calendar_dates.txt": "service_id,date,exception_type\nS,20270112,1\n",
        "stop_times.txt": "trip_id,arrival_time,departure_time,stop_id,stop_sequence,pickup_type,drop_off_type\n"
        "t1,08:00:00,08:00:00,P,1,0,0\nt1,10:00:00,10:00:00,L,2,0,0\n"
        "c1,11:00:00,11:00:00,L,1,0,0\nc1,12:30:00,12:30:00,G,2,0,0\n",
    }
    with zipfile.ZipFile(chemin, "w") as archive:
        for nom, texte in fichiers.items():
            archive.writestr(nom, texte)


def test_gtfs_trains_et_cars(donnees, tmp_path):
    gtfs_miniature(tmp_path / "mini.zip")
    cd.main(["gtfs", str(tmp_path / "mini.zip"), "--date", "20270112", "--source", "Essai"])
    trajets = json.loads((donnees / "transports.json").read_text())["trajets"]
    assert {"de": "Paris", "a": "Lyon", "mode": "train", "duree": 120} in [
        {k: t[k] for k in ("de", "a", "mode", "duree")} for t in trajets
    ]
    car = next(t for t in trajets if (t["de"], t["a"], t["mode"]) == ("Lyon", "Grenoble", "bus"))
    assert car["duree"] == 90 and car["source"].startswith("Essai")
    horaires = json.loads((donnees / "trains_sncf.json").read_text())["trains"]
    assert horaires["Paris|Lyon"] == [[480, 120, "train"]]


def test_jour_hors_service(donnees, tmp_path):
    gtfs_miniature(tmp_path / "mini.zip")
    with zipfile.ZipFile(tmp_path / "mini.zip") as archive:
        assert cd.services_du_jour(archive, "20270113") == set()


def test_minutes_apres_minuit():
    assert cd.minutes("25:10:00") == 1510
