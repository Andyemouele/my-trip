# My Trip — assistant d'organisation de roadtrip

*Votre compagnon préféré pour tous vos roadtrips, spécialiste de la France et de l'Asie.*

Projet Python d'Andy Emouele — master 2 Stratégie économique numérique et données (CNAM), décembre 2026.

## Objectif

**Le problème.** Organiser un roadtrip de plusieurs villes ou pays demande de croiser des informations que les outils existants séparent : l'ordre des villes, le mode de transport entre chacune (voiture, train, bus, avion, bateau), les horaires des hôtels (check-in, check-out) et les billets déjà pris.
Une erreur dans l'organisation peut coûter cher : on arrive après la fermeture de la réception, on paie une nuit pour rien, on conduit 10 heures d'affilée, on rate un bateau…

**Le service rendu.** Le voyageur dit où il en est :

1. il a son itinéraire et ses hôtels → l'assistant vérifie tout et calcule les horaires ; en cas d'anomalie, le voyageur est prévenu ;
2. il ne connaît que le pays → l'assistant propose des villes selon ses goûts et répartit les nuits ;
3. il connaît ses villes → l'assistant propose le meilleur ordre, sous trois formes
   (le plus rapide, en voiture, sans voiture) ;
4. il a son itinéraire sans hôtels → l'assistant garde son ordre et conseille la zone où il vaut mieux loger dans chaque ville.

Il obtient un programme jour par jour : heures de départ calées sur les check-in, trajets trop
longs en voiture remplacés par une étape ou un autre mode, nuits à prévoir, météo du mois.
Il enregistre ensuite ses billets (l'itinéraire se recale sur leurs horaires) et active des
rappels dans l'agenda de son téléphone (la veille d'un vol, le check-out, 30 min avant de partir).

**Les données** (167 villes dans 13 pays : France et Asie du Sud-Est et de l'Est ; le détail réel / estimé de chaque type de trajet est dans `docs/METHODE.md`, tableau « Qualité des données ») :

| Donnée | Source | Réelle ou estimée |
|---|---|---|
| Horaires des trains en France | open data SNCF (GTFS, transport.data.gouv.fr) | **réelle** |
| Temps de route | API OSRM (OpenStreetMap), les 17 et 18/12/2026 | **réelle** : les 3 998 trajets entre villes reliées par la route (commande `python outils/completer_donnees.py voiture`) |
| Vols directs Paris – Asie | programmes publiés par les compagnies (Air France, Vietnam Airlines, Malaysia Airlines, EVA Air…) | **réelle** : 15 liaisons, durée moyenne aller et retour |
| Villes ajoutées par le voyageur | API Nominatim + OSRM (OpenStreetMap) | **réelle** (essai du 17/12/2026 : 7 vérifications sur 7) |
| Billets du voyageur | saisis par le voyageur | **réelle** : ils remplacent les estimations |
| Trains d'Asie, bus, bateaux | durées publiées par les compagnies | indicative |
| Autres vols | distance et vitesse moyenne, seulement entre aéroports qui ont vraiment des vols de ce type ; 7 liaisons courtes reprises des horaires publiés | estimée (pas d'API de vols gratuite) |
| Trajets avec correspondance | calculés par le programme (deux liaisons connues + 2 h pour changer) | estimée |
| Goûts des villes, météo, nuits conseillées | guides de voyage | avis éditorial |

**Pourquoi la France et l'Asie ?** Le projet étant conséquent, il fallait concentrer les données sur
une zone précise.
La France a été gardée pour deux raisons : c'est le point de départ des vols vers
l'Asie, et elle permet d'utiliser l'assistant pour des voyages plus simples qu'un roadtrip en Asie,
sans exclure une grande partie des utilisateurs. Le choix de l'Asie est un choix personnel : il m'a
permis de tester l'assistant sur mes propres voyages, passés et à venir, ainsi qu'auprès de proches.

## Installation

Python 3.10 ou plus. Le programme n'utilise que la bibliothèque standard ; seuls les tests
demandent `pytest`.

Récupérer le projet, au choix :

- depuis GitHub : `git clone https://github.com/Andyemouele/my-trip.git`, puis `cd my-trip` ;
- depuis le zip : décompresser « projet python IA - rendu final.zip » dans un dossier vide, puis
  ouvrir un terminal dans le dossier « projet python IA » (sous Windows : taper `cmd` dans la
  barre d'adresse de l'explorateur).

Puis installer la dépendance des tests :

```bash
pip install -r requirements.txt
```

Facultatif : une clé openrouteservice se met dans un fichier `.env` (copie de `.env.example`,
ignoré par git). Sans clé, le programme utilise OSRM, gratuit et sans clé.

## Lancement

```bash
python main.py
```

Un menu propose :

1. **l'assistant dans le terminal** (fonctionne sans internet) ;
2. **la page web My Trip** dans le navigateur (choix par défaut) : `main.py` la sert depuis cet
   ordinateur et l'ouvre. Le moteur Python tourne dans la page grâce à Pyodide, téléchargé
   une fois : il faut une connexion internet. Laisser la fenêtre du terminal ouverte ; Ctrl+C pour arrêter.

Raccourcis : `python main.py terminal`, `python main.py web`.

Commandes complémentaires (connexion internet requise) :

```bash
python outils/essai_api.py                    # essai réel des API OpenStreetMap (Nominatim, OSRM)
python outils/completer_donnees.py voiture    # met à jour les temps de route réels (OSRM), faite les 17 et 18/12/2026
python outils/simulation.py                   # 1 000 voyageurs virtuels (sans internet)
python outils/verifier_itineraires.py         # 674 itinéraires dans les grandes destinations (sans internet)
python outils/qualite_donnees.py              # tableau : combien de trajets réels, publiés ou estimés
python outils/nettoyer_donnees.py             # (déjà fait) retire le hors-champ, les doublons, ajoute sources et qualité
python outils/ajouter_destinations.py         # (déjà fait) destinations ajoutées le 17/12/2026
python outils/vols_et_trains_asie.py          # (déjà fait) vols, trains et bateaux d'Asie, vols Paris - Asie
```

## Architecture

```
main.py                 point d'entrée : menu terminal ou page web
requirements.txt        dépendance des tests (pytest)
.env.example            modèle du fichier .env (clé d'API facultative)
roadtrip/               le paquet Python : toute la logique
  modeles.py            structures de données (voyage, étape, trajet, billet…)
  config.py             règles du voyage et réglages par défaut (durée de sécurité, check-in…) ; lecture du .env
  donnees.py            chargement des données JSON
  donnees/              villes, routes, trains SNCF, autres transports, saisons, alias de noms
  saisie.py, temps.py   lecture des saisies, conversions d'heures et de dates
  horaires.py           heure de départ selon le check-in de l'hôtel suivant
  transports.py         modes de transport, trains SNCF réels, trajets trop longs
  planning.py           programme d'un ordre de visite (départs, trajets, nuits, événements)
  optimisation.py       meilleur ordre : exact jusqu'à 8 étapes, puis recherche rapide (2-opt, or-opt)
  scenarios.py          les trois itinéraires (le plus rapide, en voiture, sans voiture)
  suggestions.py        « je connais seulement le pays » : villes selon les goûts, nuits
  saisons.py            saison des pluies et hiver froid du mois du séjour
  (donnees.py)          trajets avec correspondance quand deux villes ne sont pas reliées directement
  moteur.py             décisions du voyageur (autre mode, étape, attente), sans clavier ni écran
  affichage.py          mise en forme du résultat (texte)
  export.py             agenda .ics avec les rappels
  terminal.py           interface en mode texte
  web.py                lien entre la page web et le moteur (JSON)
  api.py                API OpenStreetMap : ajouter une ville inconnue (Nominatim, OSRM), avec cache
web/index.html          page My Trip (HTML, CSS, JavaScript) ; le paquet Python y tourne avec Pyodide
web/paquet_roadtrip.json le paquet rassemblé pour la page (créé par outils/construire_web.py)
outils/                 essai des API, données (OSRM, GTFS, Transitous), simulation, construction de la page
tests/                  tests pytest
docs/METHODE.md         méthode, règles, données et limites en détail
docs/HISTORIQUE.md      versions successives
docs/captures/          captures d'écran
```

Principe : le **moteur** (`moteur.py`, `planning.py`, `optimisation.py`) ne lit pas le clavier
et n'affiche rien. Les interfaces (`terminal.py`, `web.py`) lui passent les saisies et
affichent le résultat ; le calcul est donc le même dans le terminal et dans la page.

## Tests

```bash
pytest
```

237 tests : règles d'horaires, optimisation, scénarios, propositions de villes, billets,
rappels, page web (protocole JSON), API (simulée, sans internet), point d'entrée `main.py`.
Le code est aussi vérifié par `mypy` (types) et `ruff` (style et documentation) :
`pip install mypy ruff`, puis `mypy` et `ruff check roadtrip tests`.

Au-delà des tests : `python outils/simulation.py` fait voyager 1 000 voyageurs virtuels
(fautes de frappe, réponses au hasard ; France, Malaisie, Thaïlande, Japon) : 0 plantage, 0 erreur
silencieuse, note moyenne 9,6/10.
`python outils/verifier_itineraires.py` calcule 674 itinéraires dans les grandes destinations de
France et d'Asie (chaque ville depuis Paris, circuits par pays, plusieurs pays) : 674 sur 674.

## Choix et limites

**Choix**

- **Raisonner en nuits** plutôt qu'en jours, et compter la ville d'arrivée dans l'optimisation.
- **Sécurité d'abord** : un trajet en voiture ne dépasse pas la durée de sécurité (8 h par défaut) ;
  sinon l'assistant propose une ville étape ou un autre mode. Un autre mode est **proposé, jamais imposé**.
- **L'itinéraire avant les hôtels** : on choisit l'ordre, puis on ajoute les hôtels ; sans hôtel,
  l'assistant compte avec des horaires habituels (check-in 15:00-22:00, check-out 11:00).
- **Estimer pour choisir, puis les billets font foi** : les durées estimées servent à comparer
  les itinéraires ; une fois les billets pris, le voyageur les enregistre et le programme se
  recale sur eux. La donnée réelle vient alors du voyageur, sans API de vols payante.
- **Données dans des fichiers JSON** plutôt que des appels d'API à chaque calcul : coût nul,
  fonctionnement hors ligne, respect des limites d'usage des services gratuits
  (une requête par seconde pour Nominatim, cache des réponses).
- **Une seule logique pour deux interfaces** : la page web exécute le même paquet Python (Pyodide)
  que le terminal.
- **Optimisation** : recherche exacte jusqu'à 8 étapes (8! = 40 320 ordres), au-delà heuristique
  (plusieurs points de départ, puis 2-opt et déplacement d'une ville), car le nombre d'ordres explose.

**Mesure de l'erreur des estimations.** Avant de récupérer les vrais temps de route, le programme
les estimait d'après la distance à vol d'oiseau. Comparaison sur les 2 772 trajets qui étaient
estimés : écart médian de **12,5 %** (55 min), écart moyen de 15 % ; 62 % des estimations à
moins de 15 % du temps réel ; les estimations étaient trop courtes en moyenne (84 min).
L'écart est faible au Japon et en Corée (7 %), plus fort à Taïwan (34 %, routes de montagne)
et à Lombok (petites distances, routes lentes). Conclusion : une estimation d'après la distance
suffit pour comparer des itinéraires, pas pour fixer une heure de départ ; d'où le choix de
récupérer les vrais temps, puis de caler le programme sur les billets du voyageur.
Seconde mesure le 18/12/2026 sur les 1 154 trajets des 40 destinations ajoutées, estimés en passant
par la ville mesurée la plus proche : écart médian de 14,8 %, mais estimations trop longues en moyenne
(161 min), car ce détour allonge le trajet. La méthode par la distance seule était plus juste.

**Limites**

- Vols, bus, bateaux et trains d'Asie : durées **estimées ou indicatives** tant que le voyageur
  n'a pas enregistré son billet ; il n'existe pas d'API gratuite d'horaires de vols, et peu de
  données ouvertes de transport en Asie.
- Goûts des villes, nuits conseillées et météo : **avis éditorial** d'après les guides, pas une mesure.
- Rappels : sans serveur, la page ne peut ni envoyer de notification ni mettre à jour le calendrier ;
  elle produit un fichier agenda et prévient si l'itinéraire a changé.
  Perspective : synchronisation avec l'API Google Calendar ou abonnement à un calendrier hébergé.
- La page web a besoin d'internet au premier chargement (Pyodide, environ 10 Mo).
- 167 villes : les grandes destinations de France et d'Asie du Sud-Est et de l'Est. Une excursion
  d'une journée (Jiufen, Kamakura, Miyajima…) renvoie vers la ville d'où on la visite ; l'Inde, le
  Népal, le Sri Lanka, les Maldives, la Birmanie (et hors d'Asie : Italie, Espagne, États-Unis…)
  ne sont pas couverts, et la page le dit. Une ville
  inconnue peut être ajoutée en ligne dans la version terminal.
- **Précision limitée par le choix de services gratuits** : l'application pourrait être plus précise
  avec des API payantes (horaires et durées réels des vols, trains et bateaux d'Asie, prix des billets,
  disponibilité des hôtels). Ce choix a été fait pour garder un projet sans coût, utilisable par tous.
- **Données figées** : les villes, les liaisons et les durées sont enregistrées dans des fichiers au
  moment du projet (décembre 2026). Une nouvelle ligne de bateau, un vol supprimé ou un changement
  d'horaire ne sont pas pris en compte tant que les données ne sont pas mises à jour.
- **Pas de prix** : l'assistant compare les itinéraires sur la durée et les horaires, jamais sur le
  coût. Le voyageur doit comparer lui-même le prix des billets et des hôtels.
- **Voyage gardé dans le navigateur** : il n'y a pas de compte utilisateur. Le voyage en cours est
  enregistré dans le navigateur utilisé ; il n'est pas retrouvé sur un autre appareil et disparaît
  si l'on vide les données du navigateur.
- **Un projet déjà important, mais pas complet** : l'application couvre l'essentiel d'un roadtrip,
  mais répondre pleinement à tous les besoins des voyageurs demanderait, même sans API payantes,
  beaucoup plus de temps de développement et de gros volumes de données (plus de pays et de villes,
  horaires de tous les transports, mises à jour régulières, retours de vrais utilisateurs).
- Une durée de vol ne dépend pas du sens dans les données (moyenne aller-retour), alors que le vol vers
  l'est est plus court : le billet enregistré donne ensuite les vraies heures.

## Utilisation de l'IA

**Modèles utilisés** :

- ChatGPT (OpenAI), au tout début, pour poser les premières bases : idée de l'assistant,
  premières approches du problème (comment représenter un itinéraire, quelles données réunir).
- Claude (Anthropic), dans l'application claude.ai, pour la suite du projet
  (conception, code, tests, données, documentation).

**Ma façon de travailler** : Après une première maquette simple réalisée avec ChatGPT, j'ai
rédigé une demande de départ pour construire le projet avec Claude. Je l'ai ensuite fait avancer
étape par étape : à chaque version, je testais l'application comme un voyageur, je précisais le
cadre du projet (pays couverts, données réelles ou estimées), ses limites et les améliorations à
faire, et l'IA proposait puis écrivait le code correspondant. Les règles
métier sont des décisions que j'ai prises et validées une à une : raisonner en nuits, durée
de sécurité en voiture, autre mode proposé et jamais imposé, hôtels choisis après
l'itinéraire, mode de transport entre chaque étape du formulaire, quatre situations de
voyageur, goûts du voyageur, billets enregistrés puis rappels.

**Ce qui a bien marché**

- Structurer le projet en paquet testé (modules séparés, types, tests, outils de vérification).
- Faire analyser l'application « dans le rôle » de chaque type de voyageur, puis d'un professeur,
  pour trouver ce qui manquait.
- La simulation de 1 000 voyageurs virtuels, qui a trouvé des cas que je n'aurais pas testés à la main.

**Principaux prompts de vérification**

1. « Tu es 1 000 voyageurs qui testent l'application : note-la et fais un rapport général. »
2. « Fais vérifier par l'équipe de développement web, avant de finaliser, s'il y a d'autres améliorations
   à faire, que ce soit au niveau des données ou au niveau de l'interface. »

**Ce qu'il a fallu corriger** (trouvé en testant moi-même)

- Le train et le bus n'apparaissaient pas dans la liste des modes de transport.
- Bali, Lombok et Koh Samui ne pouvaient pas être saisis.
- La saisie des hôtels était obligatoire avant même de connaître l'itinéraire.
- Ajouter les hôtels changeait l'ordre de l'itinéraire déjà choisi.
- Un billet réservé pour l'aller s'appliquait aussi au retour.
- Le premier essai réel de l'API a échoué (4,55 s au lieu d'une demi-seconde) : les lieux
  introuvables n'étaient pas gardés en cache. Et le script d'essai testait une ville déjà connue,
  donc n'appelait pas vraiment OSRM.
- Paris → Bangkok était déclaré impossible : il manquait les vols directs entre la France et l'Asie.
- Des destinations connues d'Asie étaient refusées : il a fallu en ajouter 40 et vérifier
  674 itinéraires pour s'assurer qu'un voyageur ne tombe pas sur une ville inconnue.
- Le pays se choisissait dans une liste déroulante, alors que les villes se tapent : je l'ai fait
  changer pour que le formulaire soit cohérent.
- Avant de rendre le projet, j'ai fait relire la page et les données par deux relecteurs (IA dans le
  rôle d'une équipe web et d'une équipe données) : ils ont trouvé des vols qui n'existent pas, des
  doublons et des problèmes d'accessibilité, tous corrigés.
- L'IA a parfois affirmé des choses à vérifier (par exemple qu'un calendrier remplace les anciens
  événements à la réimportation) : il a fallu les nuancer.

**Ce que j'en retiens** : l'IA écrit vite beaucoup de code, mais elle ne sait pas seule ce dont un
voyageur a besoin, ni si ses données correspondent à la réalité. Les erreurs les plus importantes
(Paris → Bangkok impossible, destinations refusées, hôtels demandés trop tôt) ont été trouvées en
utilisant l'application comme un vrai voyageur. J'ai appris à décrire précisément une règle, à faire
vérifier le code par des tests, et à toujours indiquer si une donnée est réelle ou estimée.

## Captures d'écran

Accueil : le voyageur choisit sa situation.

![Accueil](docs/captures/1-accueil.png)

« Je sais seulement dans quel pays aller » : goûts, villes proposées avec leur raison et la météo.

![Pays et goûts](docs/captures/2-pays-et-gouts.png)

Les trois itinéraires proposés et leur comparaison.

![Itinéraires proposés](docs/captures/3-itineraires-proposes.png)

L'itinéraire choisi, sa carte et ses chiffres.

![Résultat](docs/captures/4-resultat-carte.png)

Le programme jour par jour.

![Programme](docs/captures/5-programme.png)

Les rappels à ajouter à l'agenda, puis la section « Mes billets ».

![Rappels et billets](docs/captures/6-rappels-et-billets.png)

---

Données routières : © les contributeurs d'OpenStreetMap (Nominatim, OSRM). Horaires de trains : open data SNCF.
