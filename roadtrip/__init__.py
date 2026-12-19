"""My Trip — assistant d'organisation de roadtrip (France et Asie).

Organisation du paquet :

- ``modeles``, ``config``, ``donnees`` : types, constantes, données (fichiers JSON) ;
- ``saisie``, ``temps``, ``horaires``, ``transports`` : fonctions de base ;
- ``planning``, ``optimisation`` : calcul du programme et du meilleur ordre ;
- ``moteur`` : décisions du voyageur, sans clavier ni écran ;
- ``affichage``, ``terminal``, ``web`` : interfaces ; ``api`` : recherche en ligne (facultatif).

Lancer : ``python main.py`` (à la racine du projet) ou ``python -m roadtrip``.
"""

__version__ = "9.11"
