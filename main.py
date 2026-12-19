"""My Trip — point d'entrée : ``python main.py``.

Deux façons d'utiliser l'assistant :

1. dans le terminal (aucune connexion nécessaire) ;
2. avec la page web « My Trip », ouverte dans le navigateur depuis cet ordinateur
   (le moteur Python y tourne grâce à Pyodide, téléchargé une fois : connexion internet requise).

Options : ``python main.py terminal`` ou ``python main.py web`` pour choisir sans menu,
``python main.py terminal --en-ligne`` pour chercher en ligne les villes inconnues.
"""

from __future__ import annotations

import functools
import http.server
import sys
import threading
import webbrowser
from pathlib import Path

RACINE = Path(__file__).resolve().parent          # chemins relatifs au projet, jamais en dur
DOSSIER_WEB = RACINE / "web"


def lancer_terminal() -> None:
    """L'assistant en mode texte."""
    from roadtrip.terminal import lancer
    lancer()


def lancer_web(ouvrir: bool = True) -> None:
    """Sert la page « My Trip » sur cet ordinateur et l'ouvre dans le navigateur (Ctrl+C pour arrêter)."""
    from outils.construire_web import construire
    construire()                                   # la page utilise toujours la dernière version du paquet
    gestionnaire = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(DOSSIER_WEB))
    serveur = http.server.ThreadingHTTPServer(("127.0.0.1", 0), gestionnaire)   # port libre choisi par le système
    adresse = f"http://127.0.0.1:{serveur.server_address[1]}/index.html"
    print(f"My Trip est ouvert à l'adresse {adresse}")
    print("Laissez cette fenêtre ouverte pendant l'utilisation ; Ctrl+C pour arrêter.")
    if ouvrir:
        threading.Timer(0.5, webbrowser.open, args=[adresse]).start()
    try:
        serveur.serve_forever()
    except KeyboardInterrupt:
        print("\nPage arrêtée. À bientôt !")
    finally:
        serveur.server_close()


def choisir() -> str:
    """Menu : 1 = terminal, 2 = page web."""
    print("My Trip — votre compagnon préféré pour tous vos roadtrips (France et Asie)\n")
    print("1. L'assistant dans le terminal")
    print("2. La page web My Trip dans le navigateur (connexion internet requise)")
    while True:
        try:
            choix = input("Votre choix (1 ou 2, Entrée = 2) : ").strip() or "2"
        except (EOFError, KeyboardInterrupt):
            print("\nÀ bientôt !")
            return ""
        if choix in ("1", "2"):
            return "terminal" if choix == "1" else "web"
        print("Tapez 1 ou 2.")


def main() -> None:
    """Lance le mode demandé en argument, sinon le menu."""
    sys.path.insert(0, str(RACINE))
    mode = next((a for a in sys.argv[1:] if a in ("terminal", "web")), None) or choisir()
    if mode == "terminal":
        lancer_terminal()
    elif mode == "web":
        lancer_web()


if __name__ == "__main__":
    main()
