"""Prépare la version web : rassemble le paquet ``roadtrip`` dans un seul fichier JSON.

La page télécharge ce fichier (un seul téléchargement au lieu d'une vingtaine), puis
recrée les fichiers dans le système de fichiers de Pyodide avant ``import roadtrip.web``.
Les données du formulaire (villes, modes, coordonnées) sont aussi recopiées dans la page,
pour qu'elle se remplisse avant la fin du chargement de Python.

    python outils/construire_web.py      (depuis le dossier du projet ; ``python main.py web`` le fait aussi)
"""

import json
import re
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
WEB = RACINE / "web"


def construire() -> str:
    """Écrit web/paquet_roadtrip.json et met à jour les données intégrées à web/index.html."""
    fichiers = {}
    for chemin in sorted((RACINE / "roadtrip").rglob("*")):
        if chemin.suffix in (".py", ".json") and "__pycache__" not in chemin.parts:
            fichiers[chemin.relative_to(RACINE).as_posix()] = chemin.read_text(encoding="utf-8")
    sortie = WEB / "paquet_roadtrip.json"
    contenu = json.dumps({"version": "9.11", "fichiers": fichiers}, ensure_ascii=False)
    if not sortie.exists() or sortie.read_text(encoding="utf-8") != contenu:
        sortie.write_text(contenu, encoding="utf-8")

    sys.path.insert(0, str(RACINE))
    from roadtrip.web import donnees_formulaire
    page = WEB / "index.html"
    texte = page.read_text(encoding="utf-8")
    nouveau = re.sub(r"let infos = \{.*?\};\n", lambda _: "let infos = " + donnees_formulaire() + ";\n",
                     texte, count=1, flags=re.S)
    if nouveau != texte:
        page.write_text(nouveau, encoding="utf-8")
    return f"{len(fichiers)} fichiers rassemblés dans {sortie.name} ({sortie.stat().st_size // 1024} Ko)"


def main() -> None:
    """Commande ``python outils/construire_web.py``."""
    print(construire())


if __name__ == "__main__":
    main()
