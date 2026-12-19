# My Trip — Assistant IA Roadtrip (Python) — version 9 (paquet structuré, typé et testé)

## Données estimées, puis billets du voyageur (v9.11)

Principe : les durées estimées servent à **choisir** l'itinéraire avant de réserver. Une fois
les billets pris, ce sont eux qui font foi : le voyageur les enregistre dans « Mes billets »
et le programme se recale sur leurs horaires. Chaque trajet porte une étiquette qui dit d'où
vient son horaire : billet réservé, horaire SNCF, route, route estimée ou durée estimée.
Ainsi la donnée réelle vient de l'utilisateur, sans API de vols payante.

Rappels : le fichier agenda (.ics) contient des alarmes (la veille d'un transport, avec
l'enregistrement en ligne pour un vol ; une heure avant le check-out ; 30 min avant chaque
départ). Limite : sans serveur, la page ne peut pas envoyer de notification ni mettre à jour
le calendrier ; elle retient le fichier exporté et prévient si l'itinéraire a changé.
Perspective : synchronisation par l'API Google Calendar (connexion Google, vérification de
l'application par Google) ou abonnement à un calendrier hébergé sur un serveur.

## Grandes destinations d'Asie et trajets avec correspondance (17/12/2026)

Contrôle : sur 146 destinations parmi les plus connues d'Asie, le programme n'en reconnaissait
que 84. Ajout de 40 destinations (`outils/ajouter_destinations.py`) : Koh Phi Phi, Koh Lanta, Pai,
Phu Quoc, Nusa Penida, les Gili, Labuan Bajo, Langkawi, Boracay, Coron, Siargao, Okinawa,
Kawaguchiko… avec leurs liaisons (`outils/vols_et_trains_asie.py`) : bateaux aux durées publiées
par les compagnies, trains, vols, et 15 vols directs Paris – Asie (programmes des compagnies).

Quand deux villes ne sont reliées par aucun transport direct (Paris et Koh Phi Phi), ou seulement
par plus de 9 h de route, le programme calcule au chargement un trajet avec correspondance : la
ville intermédiaire qui donne le trajet le plus court, plus 2 h pour changer (deux correspondances
au plus : Lyon → Paris → Phuket → Koh Phi Phi). Ces trajets sont marqués « durée estimée ».
Les excursions d'une journée (Jiufen, Kamakura…) et les pays non couverts (Inde, Népal…) sont dans
`donnees/lieux.json` : la page explique quoi faire au lieu d'un simple « ville inconnue ».

## Vérification sur les grandes destinations (17/12/2026)

`python outils/verifier_itineraires.py` calcule 674 itinéraires jusqu'au programme jour par jour :
chaque ville en aller-retour depuis Paris, des circuits dans chaque pays depuis sa ville
d'arrivée, Paris → un pays d'Asie → Paris, plusieurs pays d'Asie dans le même voyage, et huit
autres villes de France vers l'Asie. Résultat : **674 sur 674**, aucun plantage.

Le premier passage a trouvé des détours irréalistes (Cebu → Siargao par Manille, Jeju → Busan
par Séoul) : les aéroports de Cebu, Busan et Phuket étaient notés régionaux alors qu'ils sont
internationaux ; c'est corrigé. Il reste quelques détours par Manille entre îles des Philippines,
réalistes (la plupart des vols intérieurs y passent), et des trajets de 30 à 32 h porte à porte
entre une ville de France sans vol long-courrier et une île d'Asie, avec deux correspondances.

## Vrais temps de route et mesure de l'erreur (17 et 18/12/2026)

`python outils/completer_donnees.py voiture` (Windows, connexion internet) : temps réels OSRM pour
les 10 groupes de villes reliées par la route, sans aucun trajet manquant. Sur les 2 772 trajets
qui étaient estimés d'après la distance à vol d'oiseau :

| Mesure | Valeur |
|---|---|
| écart médian | 12,5 % (55 min) |
| écart moyen | 15,0 % (95 min) |
| estimations à moins de 15 % | 62 % |
| biais (estimé − réel) | −84 min : estimations trop courtes |

Par groupe (écart médian) : Japon 7 %, Corée du Sud 7 %, Indonésie (Java-Bali) 9 %, France 12 %,
Asie du Sud-Est 13 %, Philippines 14 %, Chine 15 %, Taïwan 34 %, Lombok 107 % (6 trajets courts).
Les tests qui utilisaient des temps de route lisent maintenant les valeurs dans les données.

Le 18/12/2026, la commande a été relancée pour les 40 destinations ajoutées la veille : tous les
groupes sont maintenant mesurés (3 998 trajets en voiture, aucun estimé). Sur les 1 154 trajets
qui avaient été estimés en passant par la ville mesurée la plus proche : écart médian 14,8 %,
écart moyen 26,6 %, 50 % à moins de 15 %, biais +161 min (estimations trop longues, à cause du
détour par la ville voisine). Après mise à jour : 237 tests réussis, 674 itinéraires sur 674,
simulation 9,6/10 sans plantage.

## Essai réel des API (17/12/2026)

`python outils/essai_api.py`, lancé sur un ordinateur Windows connecté à internet :
**7 vérifications réussies sur 7**. Nominatim trouve Angers (ville absente des données),
OSRM calcule Paris → Angers en 3 h 13 de route (vraisemblable), le cache est créé et le
deuxième ajout en vient (0,02 s), « Roma » est ramenée à Rome, Berlin (hors zones) est
refusée sans planter. Un premier essai avait révélé un défaut, corrigé : les lieux
introuvables n'étaient pas gardés en cache et étaient redemandés.

## Billets réservés, météo, quartiers (v9.9)

- Billet réservé : heures de départ et d'arrivée données par le voyageur, pour un sens du
  trajet ; le départ porte à porte est avancé du temps d'accès (30 min en train, 3 h en
  avion). Si la date du billet ne tombe pas le jour où l'itinéraire prend ce trajet, un
  message le signale. Avec « garder mon ordre », les nuits saisies donnent les dates des
  réservations d'hôtel : une arrivée décalée est signalée.
- Météo : saison des pluies et hiver froid par pays, ou par ville quand la région diffère
  (îles du golfe de Thaïlande, nord et centre du Vietnam…), dans `donnees/saisons.json`.
  C'est une indication générale, pas une prévision.
- Quartier conseillé : d'après le trajet qui suit (train : la gare ; bateau : l'embarcadère ;
  vol avant 9 h : l'aéroport ; bus : la gare routière ; sinon le centre).
- Départ « peu importe » : chaque ville où l'on dort est essayée comme départ (ses nuits à la
  fin) ; on garde celle qui donne l'itinéraire le plus rapide.

## Goûts du voyageur (profil 2)

Chaque ville porte des étiquettes (plage, culture, nature, gastronomie, fête, ville, calme,
famille), un avis éditorial comme les nuits conseillées. Les villes sont choisies une à une
par la meilleure note : 3 points par goût partagé, plus la popularité, moins 1 point par
tranche de 800 km jusqu'à la ville déjà choisie la plus proche. Une ville qui ne partage
aucun goût n'est pas proposée : les nuits restantes vont aux villes retenues.

## Objectif
Créer un assistant qui organise un roadtrip : il compare tous les ordres de visite, calcule les heures de départ et d'arrivée selon les horaires des hôtels (check-in et check-out), propose un mode de transport plus adapté quand il en existe un, et produit un programme jour par jour avec l'hébergement de chaque nuit.

## Lancer le programme
1. Installer Python 3.10 ou plus récent (aucune bibliothèque externe pour le programme).
2. Ouvrir un terminal dans le dossier du projet.
3. Lancer l'assistant : `python -m roadtrip`
   (ou, après `pip install -e .`, simplement `roadtrip`).
4. Outils de développement (facultatifs) : `pip install -e ".[dev]"`, puis
   - tests : `pytest` (avec la couverture : `pytest --cov=roadtrip`) ;
   - vérification des types : `mypy` ; style et documentation : `ruff check roadtrip tests` ;
   - simulation de 1 000 voyageurs : `python outils/simulation.py` ;
   - essai réel du module API (connexion internet) : `python outils/essai_api.py` ;
   - version web : `python outils/construire_web.py`, puis ouvrir `web/index.html` par un serveur
     (`python -m http.server -d web`).
5. Villes disponibles : **167 villes dans 13 pays** (`roadtrip/donnees/villes.json`) :
   - **France, 40 villes** (Paris, Lyon, Marseille, Bordeaux, Lille, Strasbourg, Nice, Annecy, Chamonix, Saint-Malo, Mont-Saint-Michel, Biarritz, Carcassonne, Sarlat-la-Canéda…) ;
   - **Asie du Sud-Est** : Thaïlande, Vietnam, Cambodge, Laos, Malaisie, Singapour, Indonésie, Philippines (îles comprises : Koh Phi Phi, Phu Quoc, les Gili, Boracay…) ;
   - **Asie de l'Est** : Japon, Corée du Sud, Taïwan, Chine.
   Les villes d'Italie, d'Espagne, de l'Ouest des États-Unis, du Maroc et d'Australie (versions 7 à 9) ont été retirées
   le 17/12/2026 : hors du champ du projet, elles n'étaient reliées à rien ; la page dit qu'elles ne sont pas couvertes.

   Noms alternatifs acceptés : Saigon, Hanoi, Hue, Halong, Singapore, Seoul, Beijing, Guangzhou, Bali, Jogja, Sarlat, KL, Penang, Pulau Pinang, Georgetown, Melaka, BKK, Krung Thep, Chiangmai, Marseilles, Lyons, Phi Phi, Lanta, Ao Nang, Gili, Komodo, Naha, mont Fuji, 4000 îles… (`donnees/alias.json`).
6. **Recherche en ligne (facultative)** : dans les préférences (choix 8), le voyageur peut autoriser la recherche d'une ville inconnue sur OpenStreetMap (module `roadtrip/api.py`). Il faut une connexion internet ; sans elle, ou si le service ne répond pas, le programme continue avec ses propres données. Les accents et les majuscules ne comptent pas, et une faute de frappe déclenche une suggestion (« Vouliez-vous dire Bangkok ? »).

## Architecture (version 9)
La version 8 tenait dans un seul fichier de 1 628 lignes. La version 9 la découpe en un **paquet** dont
chaque module a un seul rôle. Les dépendances vont toujours dans le même sens : les modules de calcul
n'importent jamais les interfaces.

| Module | Rôle |
|---|---|
| `modeles.py` | Types : `TypedDict` pour les données (`Destination`, `Preferences`, `Voyage`…), `dataclass` pour les résultats (`Solution`, `Resultat`, `Question`, `Option`, `Impossible`) |
| `config.py` | Constantes nommées (heures de réveil et de coucher, pénalités, 8 étapes max en recherche exacte…) |
| `donnees.py` + `donnees/*.json` | Données de démonstration **séparées du code** : temps de route (matrices par zone), pays, autres transports, horaires SNCF, alias de villes |
| `saisie.py` | Comprendre ce que tape le voyageur (heures, durées, dates, nuits, noms de villes) |
| `temps.py`, `horaires.py`, `transports.py` | Conversions d'heures, `calculer_horaires()`, modes de transport et trains réels |
| `planning.py` | `construire_planning()` découpée en 9 fonctions courtes (une par étape du calcul) |
| `optimisation.py` | Recherche exacte (≤ 8 étapes) ou rapide (au-delà) du meilleur ordre |
| `moteur.py` | Les décisions du voyageur, **sans clavier ni écran** |
| `suggestions.py` | Mode « je connais seulement le pays » : villes conseillées et nuits réparties |
| `export.py` | Programme au format agenda (.ics) |
| `scenarios.py` | Les trois itinéraires proposés (le plus rapide, en voiture, sans voiture) et les hôtels ajoutés après le choix |
| `affichage.py` | Le résultat mis en forme : des fonctions qui **renvoient** du texte |
| `terminal.py` | Toutes les saisies et tout l'affichage (classe `Terminal`) |
| `web.py` | Le lien avec la page HTML (même moteur que le terminal) |
| `api.py` | Recherche en ligne facultative (OpenStreetMap) |

**Le moteur de décisions.** `prochaine_etape(voyage)` renvoie une `Question` (trajet trop long, autre
mode, attente au check-in), un `Resultat` ou `Impossible`. L'interface affiche la question, enregistre la
réponse avec `appliquer()` et rappelle `prochaine_etape()`. Les décisions sont gardées dans
`voyage["decisions"]` (modes choisis, refus, choix d'attente, villes retirées) : plus aucune variable
globale. Le terminal et la page web utilisent exactement ce moteur.

**Entrées et sorties injectées.** La classe `Terminal` reçoit sa fonction de lecture et sa fonction
d'affichage (`input` et `print` par défaut). Les tests, la simulation et la page web lui donnent les
leurs : on ne remplace plus `builtins.input` comme en version 8.

**Recherche rapide au-delà de 8 étapes.** Tester tous les ordres coûte n! évaluations (8! = 40 320,
mais 11! = 39,9 millions). Au-delà de 8 étapes, l'assistant part de l'ordre « ville la plus proche
d'abord », puis l'améliore en inversant des morceaux de l'ordre tant que le score baisse (méthode 2-opt).
Mesure sur 180 voyages où la solution exacte est calculable : la recherche rapide trouve l'ordre optimal
dans **87 %** des cas, avec un écart moyen de **0,66 %** sur le score. Un voyage de 11 étapes est calculé
en moins d'une seconde. Le résultat le signale : « ordre trouvé par recherche rapide ».

**Non-régression.** La restructuration ne devait rien changer pour le voyageur. Trois vérifications :
les 58 tests de la version 8 passent, la simulation des 1 000 voyageurs (graine 2027) redonne
**exactement les mêmes voyages, voyageur par voyageur** (note 9,43), et la couche web renvoie les mêmes
réponses JSON que la version 8 sur 6 voyages types.

## Choix de périmètre (validés)
- Le projet est centré sur **l'optimisation du trajet du roadtrip et la gestion des hôtels** (check-in et check-out).
- Le programme raisonne en **nuits** : c'est l'unité de l'hôtellerie (le chiffre de la confirmation de réservation) et c'est ce qui fixe le jour du départ et l'hôtel de chaque soir. Si le voyageur tape des jours, le programme ne devine pas : il redemande en nuits.
- Le voyageur choisit **où se termine son voyage** (retour au départ, autre ville, ou peu importe). Ce choix est pris en compte dans l'optimisation.
- **Choix de simplification : un trajet en voiture ne dépasse pas une journée de route** (la durée de sécurité). Au-delà, l'assistant propose une étape intermédiaire ou un autre mode de transport. Cela évite les nuits en route sans hébergement et correspond à la façon dont un roadtrip se construit réellement, étape par étape. Un train, un bus ou un avion peuvent durer plus longtemps.
- Un mode de transport plus adapté est **proposé, jamais imposé**. Il en va de même pour les pauses repos et pour la conduite de nuit, qui dépendent des préférences du voyageur.
- Le temps de passage de frontière ne peut être qu'estimé : il est **signalé**, pas ajouté au calcul.

## Quatre situations de voyageur (écran « Où en êtes-vous ? »)
| Situation | Ce que fait l'assistant |
|---|---|
| 1. J'ai mon itinéraire et mes hôtels | Garde l'ordre tapé ; les hôtels se saisissent dans chaque étape ; il vérifie les horaires (check-in, trajets trop longs) et calcule le programme |
| 2. Je sais seulement dans quel pays aller | Pays, nuits au total et rythme (tranquille, équilibré, intense) : il propose les villes les plus conseillées et répartit les nuits (`roadtrip/suggestions.py`) ; le voyage part de la grande ville d'arrivée et y revient |
| 3. Je sais quelles villes visiter | Propose le meilleur ordre et trois façons de voyager |
| 4. J'ai mon itinéraire, pas encore les hôtels | Garde l'ordre tapé ; après le choix de l'itinéraire, un lien par ville ouvre une recherche d'hôtel aux bonnes dates |

Pour tous : un bouton « Répartir » distribue un nombre total de nuits entre les villes (selon les nuits conseillées), « Garder l'ordre de mes étapes » se coche ou se décoche à tout moment (`g` dans le terminal), une carte dessine le trajet à partir des coordonnées des villes, et le programme s'exporte dans un agenda (`.ics`, `roadtrip/export.py`). Si l'ordre gardé contient un trajet qu'aucun mode connu ne relie (Chiang Mai → Koh Samui), l'assistant le dit et propose une ville étape du même pays (Bangkok).

Données ajoutées à `villes.json` : `popularite` (1 incontournable, 2 conseillée, 3 autre) et `nuits_conseillees`, d'après les guides de voyage courants (avis éditorial, à ajuster).

## Déroulement pour le voyageur
1. **Itinéraire** (après le choix de la situation) : ville, date et heure de départ ; pour chaque étape, la ville et le nombre de nuits (ou la durée de visite pour un simple passage) ; entre deux étapes, le mode de transport (« Pas défini » : l'assistant propose) ; la fin du voyage. **Aucun hôtel n'est demandé à ce moment.**
2. **Récapitulatif modifiable** : `m2` modifier l'étape 2, `s2` la supprimer, `a` ajouter, `d` départ, `f` fin du voyage, Entrée = calculer.
3. **Trois itinéraires proposés** (`roadtrip/scenarios.py`), avec leur temps de trajet, leur date de fin et les modes utilisés :
   - **Le plus rapide** : le mode le plus court porte à porte pour chaque trajet (la voiture seulement si elle respecte la durée de sécurité) ;
   - **En voiture** : le véhicule du voyageur partout où il y a une route (bateau ou avion pour les îles) ;
   - **Sans voiture** : train, bus ou bateau ; l'avion seulement s'il n'y a rien d'autre.
   Les modes choisis dans le formulaire sont gardés dans les trois. Le voyageur choisit un itinéraire.
4. **Réglages de conduite** (véhicule, durée de sécurité, conduite de nuit, pauses) : seulement si l'itinéraire choisi a des trajets en voiture.
5. **Questions éventuelles** : trajet trop long (étape, autre mode ou retrait). Il n'y a plus de question « prendre le train ? » : les cartes montrent déjà les autres modes.
6. **Résultat**, avec des hôtels « à choisir » et les horaires habituels (check-in 15:00–22:00, check-out 11:00).
7. **Hôtels** (facultatifs) : nom, check-in et check-out de chaque ville, et le choix en cas d'attente de plus de 3 h avant le check-in. **L'ordre de l'itinéraire ne change plus** (`figer_ordre()` : chaque ville reste juste après la précédente) ; seuls les horaires sont recalculés, avec des alertes si un check-in est difficile à tenir.

## Méthode de construction

### Étape 0 — Règles et préférences
En haut du fichier, des constantes en MAJUSCULES fixent les règles (modifiables sur une seule ligne) : `HEURE_REVEIL` (06:00), `HEURE_COUCHER` (22:00), `MARGE_FIN_TRAJET` (1 h), `HEURE_DEPART_HOTEL` (09:00, si le check-out le permet), `HEURE_DEBUT_VISITE` et `HEURE_FIN_VISITE` (09:00–19:00), `AVANCE_TOLEREE` (30 min), `MARGE_SECURITE_CHECK_IN` (30 min), `ATTENTE_MAX` (3 h), `GAIN_MIN_AUTRE_MODE` (2 h), `PENALITE_IMPREVU` (3 h), `TEMPS_EN_PLUS` (temps porte à porte : 3 h pour l'avion, 30 min pour le train, valeurs du comparateur Omio). `PREFERENCES_PAR_DEFAUT` regroupe les réglages du voyageur.

### Étape 1 — Données
**Choix pour la démonstration :** une base de données saisie et vérifiée, séparée du code (`roadtrip/donnees/*.json`). L'itinéraire n'est pas imposé : l'algorithme teste les ordres possibles. Une API ne change que la source des données, pas la logique (voir l'étape 7). Chaque donnée indique d'où elle vient, et une durée estimée est toujours affichée « durée estimée ».

Qualité des données (recalculée par `python outils/qualite_donnees.py --ecrire`) :

<!-- qualite-debut -->
167 villes dans 13 pays, 35 groupes de villes reliées par la route.

| Mode | Trajets | Mesurés | Publiés | Estimés |
|---|---|---|---|---|
| Voiture (sens compris) | 3998 | 3998 (OSRM) | 0 | 0 |
| train | 466 | 392 | 74 | 0 |
| train de nuit | 5 | 0 | 5 | 0 |
| bus | 3 | 3 | 0 | 0 |
| avion | 533 | 0 | 26 | 507 |
| bateau | 78 | 0 | 5 | 73 |

Mesuré : horaires SNCF (GTFS) et temps de route OSRM. Publié : durée habituelle annoncée par les compagnies (source indiquée pour chaque trajet). Estimé : calculé d'après la distance (vols, bus, transferts jusqu'aux ports). S'y ajoutent au chargement les bus estimés d'après la route et les trajets avec correspondance, toujours affichés « durée estimée ».
<!-- qualite-fin -->

| Mode | Source | Fiabilité |
|---|---|---|
| Voiture | OSRM (OpenStreetMap), mesuré les 17 et 18/12/2026 | réelle |
| Train en France | Fichier officiel « Horaires SNCF » (GTFS, SNCF Voyageurs) : 392 trajets directs entre les 40 villes, horaires réels du 12 janvier 2027 | réelle |
| Train en Asie | Shinkansen, KTX, THSR, trains chinois, Réunification au Vietnam, Laos-Chine, KAI, SRT, trains de nuit : durées habituelles publiées par les compagnies | indicative |
| Avion | 15 vols directs Paris – Asie et quelques vols réels (programmes des compagnies) ; les autres sont **estimés** (30 min au sol + vol à 750 km/h) selon des règles prudentes : vols intérieurs vers un aéroport international, vols internationaux seulement entre aéroports internationaux dont une grande plateforme (Bangkok, Singapour, Tokyo…) | publiée / estimée (aucune API de vols n'est gratuite) |
| Bateau | Ferries et bateaux rapides : golfe de Thaïlande, mer d'Andaman (Phi Phi, Lanta, Lipe), Koh Chang, Phu Quoc, Koh Rong, Bali – Nusa Penida – Gili – Lombok, Langkawi, Perhentian, Tioman, El Nido – Coron, Cebu – Bohol, Busan – Fukuoka ; traversées publiées, transferts jusqu'aux ports estimés (« bus + bateau » quand ils sont longs) | indicative / estimée |
| Bus | Estimé d'après la route (25 % plus lent, + 15 min), si la route fait 14 h au plus ; au-delà de 8 h, **bus de nuit** | estimée |

Règles ajoutées avec ces données :
- la recherche de ville reconnaît les îles et régions (« bali » propose Denpasar, Ubud, Canggu et Uluwatu ; « lombok » propose Mataram, Senggigi et Kuta Lombok) ;
- les trajets courts (moins de 100 km) en Asie du Sud-Est sont estimés à 35 km/h de moyenne ;
- une ville sans route (une île : Cebu, Jeju, Sapporo) est rejointe par le transport le plus rapide connu ;
- les autres modes sont classés trains et avions d'abord, puis bus (moins reposant, durée estimée) ;
- une ville étape peut se rejoindre par deux trajets sans voiture si c'est un grand aéroport (Chiang Rai → Bangkok → Krabi) ; les étapes du même pays passent avant celles d'un autre pays.

Fichiers : `routes.json` (temps de route par groupe), `transports.json` (autres modes, avec leur source), `trains_sncf.json` (horaires réels), `villes.json` (coordonnées, pays, groupe, aéroport), `pays.json`, `alias.json`.

### Étape 2 — Comprendre la saisie sans deviner
Chaque fonction `lire_…` transforme un texte en valeur, ou renvoie `None` :
- `normaliser_heure()` : 15h, 15h30, « 15 heures », 14.30, « 8h du matin », midi, minuit, 2pm, 8:30pm ;
- `lire_duree_heures()` : 2, 2h, 1,5, **1h30 (1,5 h, et non plus 130 h)**, 90 min, 0h45, « trois heures », « 1h et demie » ;
- `lire_nuits()` : 2, « 2 nuits », « deux » ; « 3 jours » renvoie `"jours"` pour faire préciser ;
- `lire_date()` : 14/03/2027, 14/03/27, 2027-03-14, « 14 mars », « le 14 mars 2027 » ;
- `normaliser_ville()` et `ville_proche()` (module `difflib`) : alias, accents, fautes de frappe avec confirmation.

La fonction générique `demander(message, lire, erreur)` pose une question jusqu'à obtenir une valeur comprise : elle évite de répéter la même boucle pour chaque type de saisie.

### Étape 3 — Modes de transport et durée de sécurité
- `infos_trajet()` décrit chaque trajet avec le mode retenu : durée à bord, durée totale (avec les pauses ou le temps porte à porte), temps de conduite, horaire fixe d'un train de nuit.
- `trajet_trop_long()` : un trajet conduit ne peut pas dépasser la durée de sécurité (+ 1 h de marge).
- `temps_de_visite_perdu()` : critère de comparaison des modes. Un trajet de nuit ne fait perdre aucune journée de visite ; sinon, c'est la durée porte à porte.
- `villes_etapes_possibles()` : villes connues où couper un trajet trop long. Chaque moitié se fait par la route dans la durée de sécurité, **ou** l'une des deux se fait en avion ou en train (version 7 : Malacca → Kuala Lumpur en voiture, puis Kuala Lumpur → Bangkok en avion). La ville doit être sur le chemin (détour de 30 % au plus en temps de route) ; deux vols ne forment pas une étape ; une ville retirée par le voyageur n'est jamais reproposée ; 3 villes au plus, les plus directes d'abord.

### Étape 4 — Calculer les horaires d'une étape : `calculer_horaires()`

#### Le principe en une phrase
On calcule l'arrivée avec le départ souhaité ; si elle tombe avant l'ouverture du check-in, on part plus tard ; si elle tombe après la fermeture, on part plus tôt ; si c'est impossible, on avertit et on propose une solution.

#### Deux petites fonctions réutilisées (pour éviter les répétitions)
```python
def fenetre_check_in(moment, debut_check_in, fin_check_in):
    jour = debut_du_jour(moment)
    return jour + heure_en_minutes(debut_check_in), jour + heure_en_minutes(fin_check_in)
```
- Toutes les heures sont en **minutes depuis minuit du jour 1** (jour 2 à 01:00 = 1500). C'est ce qui permet de gérer les trajets qui dépassent minuit.
- `debut_du_jour(moment)` donne minuit du jour concerné ; on y ajoute l'heure d'ouverture et l'heure de fermeture. On obtient la plage de check-in **le jour de l'arrivée**.

```python
def statut_arrivee(arrivee, ouverture, fermeture):
    if arrivee < ouverture - AVANCE_TOLEREE:
        return "trop tôt"
    if arrivee < ouverture:
        return "en avance"
    if arrivee <= fermeture:
        return "conforme"
    return "trop tard"
```
- Compare l'arrivée à la plage. Avec un check-in de 12:00 à 15:00 :
  - avant 11:30 → « trop tôt » (le départ est recalculé) ;
  - de 11:30 à 11:59 → « en avance » : accepté, le départ ne change pas, on attend au plus 30 min et le planning affiche « vous arrivez en avance » ;
  - de 12:00 à 15:00 (inclus) → « conforme » ;
  - après 15:00 → « trop tard ».
- Cette fonction sert deux fois : dans `calculer_horaires()` et pour le statut final du planning.

#### La fonction ligne par ligne
```python
def calculer_horaires(depart_souhaite, duree_trajet, debut_check_in, fin_check_in,
                      depart_au_plus_tot):
```
- 5 informations en entrée : le départ souhaité, la durée du trajet (en minutes, prise dans `temps_trajet`, jamais inventée), l'ouverture et la fermeture du check-in (« HH:MM »), et le **départ au plus tôt** : on ne proposera jamais de partir avant ce moment (avant 06:00, ou avant la fin de la visite précédente).

```python
    arrivee_initiale = depart_souhaite + duree_trajet
```
- Point 5 du cahier des charges : arrivée = départ + durée. Comme on compte en minutes depuis le jour 1, 22:00 + 5 h donne automatiquement 03:00 le jour 2.

```python
    ouverture, fermeture = fenetre_check_in(arrivee_initiale, debut_check_in, fin_check_in)
    statut_initial = statut_arrivee(arrivee_initiale, ouverture, fermeture)
```
- Point 6 : on récupère la plage de check-in du jour d'arrivée et on vérifie l'arrivée.

```python
    if statut_initial in ("conforme", "en avance"):
        depart_recommande = depart_souhaite
```
- L'arrivée convient (ou n'a que 30 min d'avance au plus) : on ne change rien.

```python
    elif statut_initial == "trop tôt":
        depart_recommande = ouverture - duree_trajet
```
- Point 7 : pour arriver pile à l'ouverture, on part à « ouverture − durée ». Exemple : 12:00 − 5 h = 07:00.

```python
    else:
        depart_recommande = max(ouverture - duree_trajet, depart_au_plus_tot)
```
- Point 8 : on veut partir plus tôt, idéalement pour arriver à l'ouverture. `max()` empêche de proposer un départ avant le départ au plus tôt.

```python
    arrivee_prevue = depart_recommande + duree_trajet
    if arrivee_prevue <= fermeture:
        return {"possible": True, ...}
```
- On recalcule l'arrivée avec le départ recommandé. Si elle est avant la fermeture, la solution est valable et on la renvoie dans un dictionnaire.

```python
    lendemain_reveil = debut_du_jour(ouverture) + MINUTES_PAR_JOUR + HEURE_REVEIL
    depart_lendemain = max(ouverture + MINUTES_PAR_JOUR - duree_trajet, lendemain_reveil)
    if depart_lendemain + duree_trajet > fermeture + MINUTES_PAR_JOUR:
        depart_lendemain = None
    return {"possible": False, "depart_recommande": None, ...}
```
- Aucun départ ne convient ce jour-là : la fonction ne renvoie **pas** d'horaire invalide (`depart_recommande` vaut `None`).
- Elle propose une solution : partir le lendemain pour arriver à l'ouverture (jamais avant 06:00). Si même cela ne marche pas, `solution_lendemain` vaut `None` et le programme conseille de prévenir l'hôtel.

#### Intégration dans le planning (`construire_planning()`)
Pour chaque trajet :
1. après un simple passage, s'il est trop tard pour repartir (et sans conduite de nuit), on dort sur place ;
2. `placer_dans_la_journee()` place le départ dans une plage possible : horaire fixe du train de nuit, tout de suite si la conduite de nuit est acceptée, sinon entre 06:00 et 22:00 (+ 1 h) ;
3. `calculer_horaires()` recalcule le départ selon le check-in ; si l'attente dépasse 3 h, le voyageur choisit **A (partir plus tard** : profiter de la ville précédente, de l'hôtel jusqu'au check-out, d'un repas ou d'une visite) ou **B (partir à l'heure** et visiter la ville suivante avant le check-in) ; si c'est impossible le jour même, la nuit supplémentaire est appliquée ;
4. le trajet est ajouté avec ses événements : check-out, temps libre, départ, rappel pour une voiture de location quand on change de mode, pauses, frontière, conduite de nuit ;
5. l'arrivée est contrôlée : en avance, conforme, **arrivée serrée** (moins de 30 min avant la fermeture, avec le conseil de partir plus tôt ou de prévenir l'hôtel), trop tard ;
6. chaque nuit reçoit un hébergement : hôtel réservé, nuit supplémentaire, train de nuit, trajet de nuit ou « à trouver ».

### Étape 5 — Choisir le meilleur ordre
`construire_routes()` génère tous les ordres, avec la ville de départ en premier et la ville d'arrivée en dernier si le voyageur l'a choisie (ajoutée comme trajet final, ou forcée en dernière étape si elle a un hôtel). `optimiser_route()` écarte les ordres qui contiennent un trajet en voiture trop long, puis garde le plus petit score :

**score = temps de trajet total (retour compris) + 3 h × nombre d'imprévus**

### Étape 6 — Les propositions au voyageur (`moteur.prochaine_etape()`)
1. Si aucun ordre ne respecte la durée de sécurité, le programme cherche l'ordre qui a le moins de trajets trop longs et affiche **un seul message** par trajet : ajouter une étape, prendre un autre mode ou retirer une ville.
2. Si un autre mode fait gagner au moins 2 h de visite (préférence activée), il est proposé (o/n). Un refus n'est pas redemandé.
3. Si une attente de plus de 3 h existe et que la préférence est « me demander », le choix A ou B est posé.
Après chaque réponse, l'optimisation est relancée.

### Étape 7 — Compléter les données avec des API gratuites (`outils/completer_donnees.py`)
- `voiture` : temps de route réels entre toutes les villes de chaque groupe, avec **OSRM** (sans clé, une seule requête par groupe) ou **openrouteservice** (clé gratuite : 500 matrices par jour, jusqu'à 3 500 trajets par matrice). Remplace les estimations ; plan B : les estimations restent.
- `gtfs FICHIER.zip --date AAAAMMJJ` : trains et cars directs entre les villes, lus dans un fichier d'horaires GTFS. Les fichiers français (SNCF, FlixBus, BlaBlaCar Bus, cars régionaux) sont publiés gratuitement sur transport.data.gouv.fr. Chaque arrêt est rattaché à la ville la plus proche (15 km au plus) et, pour chaque train, on garde la gare la plus proche du centre.
- `verifier VILLE_A VILLE_B` : un trajet en transports en commun calculé par **Transitous** (gratuit, bénévole, monde entier), pour vérifier une durée d'Asie à la main. Transitous interdit les requêtes en masse (plus de 720 par jour sans accord) : il sert à vérifier, pas à remplir.
- `outils/vols_et_trains_asie.py` : ajoute les trains d'Asie (durées publiées) et les vols estimés, selon des règles écrites dans le script.

### Étape 7 bis — Module API facultatif (`roadtrip/api.py`)
Quand le voyageur tape une ville inconnue et a autorisé la recherche en ligne :
1. **Nominatim** (OpenStreetMap) trouve la ville, ses coordonnées et son pays ;
2. le programme vérifie que le pays fait partie du champ du projet (France, Asie du Sud-Est et de l'Est) ;
3. **OSRM** calcule en une seule requête (`/table`) les temps de route entre la nouvelle ville et les villes connues de la zone ; avec une clé gratuite openrouteservice (variable `ORS_API_KEY`), c'est openrouteservice qui répond ;
4. si la route dépasse la durée de sécurité et que les villes sont à plus de 500 km, un **vol estimé** est ajouté (30 min au sol + distance à 750 km/h), affiché comme « durée estimée ». Comparée aux vols réels de la base, l'estimation se trompe de 5 à 10 min (Paris–Marseille 85 min contre 80, Kuala Lumpur–Bangkok 125 contre 135, Melbourne–Brisbane 140 contre 135).

Règles d'usage respectées : une requête par seconde au plus vers Nominatim, identification de l'application, mention « © les contributeurs d'OpenStreetMap », **cache** dans `cache_api.json` (une ville n'est demandée qu'une fois). **Plan B** : si un service ne répond pas, la fonction renvoie `None` et la maquette continue avec ses données. Un nom local d'une ville déjà connue (« Roma ») est ramené à la ville connue (« Rome »).

### Étape 8 — Affichage
`affichage.resultat()` : ordre (avec le mode s'il n'est pas le véhicule), temps de trajet, date de fin, nuits par type, séjours avec leurs dates, points à savoir, puis `affichage.programme()` jour par jour. `affichage.details()` n'est affiché que si le voyageur le demande (dans la page web : un onglet dédié). Ces fonctions renvoient des lignes de texte : c'est le terminal qui les affiche.

#### Exemple d'exécution
Départ de Kuala Lumpur, 2 nuits à George Town, 2 à Bangkok, 2 à Chiang Mai. George Town → Bangkok dépasse la durée de sécurité (13 h 47) : le voyageur choisit l'avion. Bangkok → Chiang Mai : le train de nuit est proposé et accepté.
```
Ordre conseillé : Kuala Lumpur → George Town → Bangkok (avion) → Chiang Mai (train de nuit)

Jeudi 18 mars
  12:00  Check-out : Mandarin
  12:00  Temps libre à Bangkok (repas, visite) jusqu'au départ
  20:00  Départ de Bangkok vers Chiang Mai — train de nuit (12 h 40 à bord, départ vers 20:00) : aucune journée de visite perdue
  Nuit : dans le train de nuit Bangkok → Chiang Mai

Vendredi 19 mars
  09:10  Arrivée à Chiang Mai
  09:10  Visite de Chiang Mai avant le check-in (dépôt des bagages à l'hôtel si possible)
  14:00  Check-in : Rachamankha
```

### Étape 9 — Version web (`roadtrip/web.py` + page HTML)
La version web fait tourner **le même paquet Python** dans le navigateur, avec Pyodide (Python compilé pour le web) : la logique n'est pas recopiée en JavaScript.
1. La page affiche un formulaire : départ (ville, date, heure), étapes (ville, nuits, hôtel, check-in, check-out ou durée de visite), fin du voyage et préférences. **Entre deux lignes** (départ, chaque étape, fin du voyage), une ligne « Mode de transport » : « Pas défini » laisse l'assistant choisir l'ordre et proposer le meilleur mode ; sinon le voyageur choisit parmi les modes connus pour ce trajet (son véhicule, avion, train, train de nuit). Un mode choisi entre A et B garde B juste après A (`decisions["liens"]`) : l'assistant optimise le reste, et le rappelle dans « À savoir ». Le bus n'est pas proposé : il n'existe pas dans les données. Les villes se choisissent dans une liste par zone : plus de faute de frappe possible.
2. `web.construire_voyage()` vérifie la saisie avec les fonctions de la maquette (`normaliser_heure()`, `lire_duree_heures()`) et renvoie la liste des erreurs à corriger.
3. `web.rejouer()` fait tourner un `Terminal` dont la fonction de lecture donne les réponses de la page : les réponses déjà données sont rejouées dans l'ordre ; à la première question sans réponse, le programme s'arrête et renvoie la question à la page (contexte, invite, options). La page l'affiche avec des boutons (options numérotées, A ou B, oui ou non) ou un champ (nuits, hôtel, heures). Comme le calcul est déterministe, rejouer depuis le début redonne exactement le même état.
4. Quand il n'y a plus de question, `resultat_en_donnees()` renvoie le résultat en JSON pour quatre onglets : **Résumé** (ordre, temps total, nuits, points à savoir, imprévus), **Séjours**, **Programme** jour par jour et **Détail des trajets** (l'onglet prévu dans les améliorations).

La page télécharge le paquet en un seul fichier (`paquet_roadtrip.json`, 150 Ko, préparé par `outils/construire_web.py`) et le recrée dans le disque virtuel de Pyodide. Le chargement a été vérifié dans Pyodide 0.26.4 (Python 3.12). La recherche en ligne des villes inconnues n'est pas disponible dans la page (elle reste dans la version terminal).

## Tests réalisés
**215 tests au total**, lancés avec `pytest` (couverture du code : **91 %**) :
- les **58 tests de la version 8**, adaptés au paquet : 43 dans `tests/test_roadtrip.py`, 9 dans `tests/test_api.py`, 6 dans `tests/test_web.py` ;
- `tests/test_moteur.py` (9) : résultat sans question, voyage impossible, trajet trop long puis ville étape, ville retirée jamais reproposée, attente de plus de 3 h (A et B, test paramétré), affichage qui renvoie du texte ;
- `tests/test_optimisation.py` (5) : écart entre recherche rapide et exacte (3, 4 et 5 étapes, paramétré), ville d'arrivée gardée en dernier, voyage de 11 étapes sur une zone fictive (l'ordre trouvé est bien le tour du cercle) ;
- `tests/test_transports_choisis.py` (8) : modes disponibles par trajet, ordre gardé et mode utilisé, dernier trajet (retour), véhicule choisi qui n'est plus proposé autrement, mode inconnu refusé ;
- `tests/test_completer.py` (5) : script de complétion sans internet (réponses OSRM simulées, plan B, mini fichier GTFS avec un train et un car) ;
- `tests/test_scenarios.py` (8) : trois cartes, mode par scénario, île en voiture, mode choisi gardé partout, ordre gardé quand les hôtels sont ajoutés ;
- `tests/test_suggestions.py` et les tests des profils (`TestProfils`, `test_web.py`) : villes proposées par pays, nuits exactes, rythme, ville d'arrivée à la fin, les quatre situations de bout en bout, ordre gardé, trajet impossible signalé, agenda ;
- `tests/test_qualite.py` : chaque module et chaque fonction a une docstring et des annotations de type, aucune fonction de plus de 50 lignes (hors docstring), aucun `print` ni `input` dans les modules de calcul, aucune variable globale modifiée.

Vérifications automatiques : `mypy` (mode strict sur les définitions : 0 erreur sur 16 fichiers) et `ruff` (style, ordre des imports, docstrings : 0 remarque).

Essai réel de l'API : le script `outils/essai_api.py` fait 7 vérifications (Nominatim, OSRM, temps vraisemblable, cache créé, cache utilisé, nom local, pays hors zone) et affiche OK ou ERREUR pour chacune.

Version 7 (`test_roadtrip.py`, 4 tests ajoutés) : 9 zones complètes (toutes les paires renseignées), chaque trajet trop long a une solution, étape combinée avec un vol (Malacca → Kuala Lumpur → Bangkok ; San Francisco → Las Vegas → Grand Canyon), voyage en Australie désormais possible.

`test_api.py` (9 tests, **sans connexion internet** : les réponses de Nominatim et d'OSRM sont simulées au bon format) : ville ajoutée puis lue dans le cache sans nouvelle requête, service indisponible (plan B), erreur réseau, nom local (« Roma » → Rome), pays hors des zones, vol estimé, correspondance des pays, recherche depuis la maquette, maquette inchangée si la recherche en ligne est désactivée. Les vrais services n'ont pas pu être appelés depuis l'environnement de développement (accès internet filtré) : un essai réel reste à faire sur un ordinateur connecté.

Tests de la version 6, toujours valides :
- `calculer_horaires()` (6) : exemple du sujet, conforme, en avance et limite des 30 min, trop tard, impossible avec solution, passage de minuit.
- Saisie (11) : bug « 1h30 » corrigé, 9 formats de durée, 12 formats d'heure, nuits (et jours refusés sans deviner), dates (dont « 14 mars » et 31 février refusé), minutes de pause, noms de villes et fautes de frappe, suggestion confirmée ou refusée, check-out demandé, écran de préférences.
- Transports (7) : trajet trop long écarté, avion qui rend le voyage possible, ville étape proposée, train de nuit (départ 20:00, nuit dans le train, visite avant le check-in), mode proposé puis accepté, refus non redemandé, frontière seulement par la route.
- Planning (11) : exemple Paris → Lyon, attente de plus de 3 h (options A et B), check-out et temps libre, pauses (et aucune par défaut), arrivée serrée, conduite de nuit, boucle comptée dans l'optimisation, ville d'arrivée forcée en dernier, 200 voyages aléatoires (chaque nuit a exactement un hébergement, durée de sécurité respectée), programme complet.

**Simulation de 1 000 voyageurs virtuels** (mêmes profils et mêmes façons de taper que pour la version 5, 9 pays) : note moyenne **8,9/10 contre 8,1** (fourchette 8,5 à 9,3 selon le poids des critères) ; 0 plantage ; saisies refusées 43 % des voyageurs contre 92 % ; attentes de plus de 3 h subies 1 % contre 53 % ; nuits « à trouver » 13 % contre 34 %. Recul en Australie (5,3 contre 6,6) : 31 voyages sur 90 deviennent impossibles, faute d'autre transport ou de ville étape dans les données pour des trajets de plus de 9 h.

**Simulation de la version 7** (mêmes 1 000 voyageurs, deux échantillons) : note moyenne **9,4/10** (9,41 et 9,42) contre 8,9 ; 0 plantage ; voyages impossibles 0,1 % contre 4 % ; villes retirées 2,5 % contre 11,6 % ; Australie 9,2 contre 5,3 ; Ouest des États-Unis 9,1 contre 8,6. Les autres modes de transport sont choisis dans 505 trajets contre 191.

## Historique des corrections
**Relecture du 17/12/2026 (deux relecteurs : développement web et données)**
- Données : vols qui n'existent pas retirés (un vol n'est gardé qu'entre aéroports qui en ont vraiment de ce type) ; 7 vols réels courts ajoutés ; doublons supprimés ; chaque trajet porte sa source et sa qualité (mesurée, publiée, estimée) ; données hors du champ (Italie, Espagne, États-Unis, Maroc, Australie) retirées ; tableau de qualité généré par `outils/qualite_donnees.py`.
- Trajets combinés affichés tels quels (« bus + bateau », « train + avion ») et dans le bon sens.
- Ordre des villes : recherche rapide améliorée (déplacement d'une ville en plus de l'inversion d'un morceau, plusieurs points de départ).
- Page : case « je n'ai pas de ville de départ » cachée hors du profil 3 ; plus de « Votre voiture » pour un voyage en avion ; nuit avant le départ expliquée ; billet d'un vol avec décalage horaire accepté ; carte qui cadre l'Asie quand le voyage part de Paris ; titres de cartes justes quand aucune route n'est possible.
- Accessibilité : contraste, focus après chaque calcul, erreurs visibles et annoncées, onglets au clavier, annonces pour lecteur d'écran ; questions déjà répondues reprises automatiquement après « Enregistrer mes billets ».
- Simulation limitée aux pays du champ : 0 plantage, 0 erreur silencieuse, 9,6/10 ; 674 itinéraires sur 674.

**Version 9 (structure du code, demandée après la revue d'un professeur de Python)**
- Un paquet de 14 modules au lieu d'un fichier unique ; données dans des fichiers JSON.
- Annotations de type partout (`TypedDict`, `dataclass`), vérifiées par mypy ; docstrings partout.
- Plus de variables globales ni de `print`/`input` dans le calcul ; moteur de décisions séparé de l'interface.
- Fonctions de 50 lignes au plus (`construire_planning()` passait de 189 lignes à 52).
- Recherche rapide au-delà de 8 étapes ; tests sous pytest ; `pyproject.toml` ; dépôt git avec l'historique v1 à v9.

**Version 8 (version web et trains réels)**
- Horaires réels SNCF pour les trains entre Paris, Lyon, Dijon et Marseille (open data GTFS) : le programme choisit un vrai train et affiche son heure.
- Page web qui fait tourner la maquette Python dans le navigateur (Pyodide) : formulaire, questions en boutons, onglets Résumé, Séjours, Programme et Détail des trajets.
- Couche `web_roadtrip.py` qui rejoue les questions de la maquette sans recopier sa logique.
- `points_a_savoir()` et `message_imprevus()` séparées de l'affichage.
- Script `essai_api.py` pour l'essai réel de l'API ; 58 tests.

**Version 7**
- 6 zones ajoutées à la maquette (Italie, Espagne, Ouest des États-Unis, Japon, Maroc, Australie), avec leurs temps de route OSRM : 9 zones complètes, 46 villes.
- 18 trajets en avion ou en train ajoutés et sourcés (26 au total).
- Étape intermédiaire combinée avec un autre mode, sur le chemin seulement ; une ville retirée n'est plus reproposée.
- Module facultatif `api_trajets.py` : recherche en ligne d'une ville inconnue (Nominatim, OSRM ou openrouteservice), cache, plan B, vol estimé.
- Villes disponibles affichées par zone ; préférence n° 8 « chercher en ligne les villes inconnues ».
- 48 tests ; simulation de 1 000 voyageurs refaite (9,4/10).

**Version 6**
- Écran de préférences au début (véhicule, durée de sécurité, conduite de nuit, pauses, mode plus adapté, attente).
- Ville d'arrivée du voyage (boucle, autre ville, peu importe) prise en compte dans l'optimisation.
- Trajets en voiture limités à la durée de sécurité ; au-delà : étape intermédiaire, autre mode ou retrait.
- Modes de transport : avion, train, train de nuit, comparés selon le temps de visite perdu, proposés et jamais imposés ; rappel pour la voiture de location.
- Check-out demandé pour chaque hôtel ; attente de plus de 3 h : choix A (partir plus tard) ou B (arriver plus tôt et visiter).
- Arrivées serrées signalées avec un conseil ; passage de frontière signalé (estimation) ; conduite de nuit sur option, avec un rappel de prudence.
- Pauses repos choisies par le voyageur (nombre et durée), aucune par défaut.
- Saisie élargie : heures, durées (bug « 1h30 » corrigé), nuits, dates (« 14 mars » avec confirmation), noms locaux, accents, suggestions en cas de faute de frappe.
- Détail des trajets affiché seulement sur demande ; résumé des séjours avec leurs dates.
- 35 tests ; simulation de 1 000 voyageurs refaite.

**Version 2**
- Villes en minuscules reconnues, doublons refusés, plage de check-in vérifiée.
- Une erreur de saisie ne fait plus recommencer toute la ville.
- Ville de départ au choix, sans check-in.
- Passage à minuit géré (Jour 1, Jour 2…).

**Version 5**
- Heures saisies naturellement : 15h, 15h30, 9h ou 15:30 (`normaliser_heure()`).
- Séjours en **nuits** (« 2 nuits ») ; 0 nuit = simple passage, avec une durée de visite en heures.
- Ville de départ saisie à part, sans hôtel ni check-in ; vraie date de départ.
- Récapitulatif modifiable avant le calcul (modifier, supprimer, ajouter une étape, changer le départ).
- Solution « nuit supplémentaire » appliquée automatiquement au planning.
- Hébergement affiché pour chaque nuit (hôtel réservé, nuit supplémentaire, nuit en route ou à trouver).
- Visites des simples passages entre 09:00 et 19:00 seulement.
- Dates réelles (« samedi 5 juin ») et programme jour par jour.
- Départ demandé en pleine nuit : reporté au lendemain et signalé.
- Le score compte les « imprévus » : alertes de check-in et nuits supplémentaires.
- 33 tests ; un bug trouvé par le test aléatoire (fausse « reprise de la route » vers un simple passage) a été corrigé.

**Version 4.2**
- Tolérance d'arrivée en avance portée à 30 min.

**Version 4.1**
- Arrivée acceptée jusqu'à 15 min avant l'ouverture du check-in (constante `AVANCE_TOLEREE`), avec le message « vous arrivez en avance ».
- 3 tests ajoutés (23 au total).

**Version 4**
- Nouvelle fonction `calculer_horaires()` : arrivée initiale, départ recommandé, arrivée calculée et statut pour chaque étape.
- Arrivée trop tôt : on part plus tard au lieu d'attendre sur place.
- Arrivée trop tard : on propose de partir plus tôt ; si c'est impossible, avertissement et solution (partir le lendemain ou prévenir l'hôtel), jamais d'horaire invalide.
- Fonctions réutilisées `fenetre_check_in()`, `statut_arrivee()` et `afficher_etape()`.
- Réveil à 06:00 au lieu de 08:00 ; durée de visite 0 autorisée (simple passage).
- Fichier de tests `test_roadtrip.py`.

**Version 3**
- Nuits de sommeil : route et visites seulement entre 08:00 et 22:00, 8 h de route max par jour, nuits en route affichées.
- Compromis détour / retard : une alerte « coûte » 3 h de route ; le programme n'accepte plus 8 h de détour pour éviter un petit retard, et il explique son choix.
- Marge d'1 h pour terminer un trajet presque fini.
- Ajout de 6 villes de Malaisie et de Thaïlande avec des temps de route réels (OSRM).
- Noms alternatifs (KL, Penang, Melaka, BKK…) et refus immédiat d'une ville inconnue.
- Le retard est affiché en heures et minutes.

## Limites de cette version
- 12 trajets de plus de 19 h entre deux petites villes sans aéroport (Malacca – Sapa) demandent deux étapes : l'assistant propose alors de retirer une ville.
- Le module API a été essayé sur les vrais services le 17/12/2026 (7 vérifications sur 7). Il ne relie une nouvelle ville qu'aux villes de la même zone, et ses vols sont estimés.
- La page web charge le moteur Python (environ 10 Mo) au premier affichage : quelques secondes d'attente. Son chargement depuis internet n'a pas pu être vérifié dans l'environnement de développement ; la page a été vérifiée avec des réponses calculées par le vrai programme.
- Les horaires réels des trains ne sont connus qu'en France, pour un jour de semaine type (pas les week-ends ni les jours fériés) ; les vols sont estimés d'après la distance et leurs horaires ne sont pas connus : le programme suppose qu'un vol part à l'heure voulue, et que le train de nuit part vers 20:00.
- Le temps porte à porte (3 h pour l'avion, 30 min pour le train) est une moyenne.
- Des journées de 7 à 9 h de route restent possibles avec la durée de sécurité par défaut (8 h + 1 h de marge) ; le voyageur peut la réduire dans ses préférences.
- Au-delà de 8 étapes, l'ordre est trouvé par recherche rapide : très bon (0,66 % d'écart moyen mesuré) mais pas garanti optimal.

## Améliorations futures
1. Essayer le module API sur un ordinateur connecté, puis l'étendre à de nouveaux pays (créer une zone à partir de plusieurs villes cherchées en ligne).
2. Horaires réels des trains (données ouvertes SNCF en GTFS) ; vols réels (service payant) ; villes étapes comme Hat Yai.
3. Version web : ajouter une carte de l'itinéraire et un calendrier ; recherche en ligne depuis la page.

## Le projet en résumé
- Problème : un roadtrip mal organisé entraîne des détours, des journées épuisantes, des attentes et des arrivées incompatibles avec les horaires d'hôtel.
- Solution : un assistant qui compare tous les ordres de visite, respecte check-in et check-out, et propose sans imposer des alternatives (autre mode, étape, départ plus tard ou plus tôt).
- Données : temps de route OSRM, durées de vol et de train sourcées.
- Algorithme : simulation de chaque ordre puis choix du meilleur compromis (temps de trajet et imprévus), avec la durée de sécurité comme règle de simplification.
- Validation : 131 tests automatiques, vérification des types et une simulation de 1 000 voyageurs (note passée de 2,7 en version 1 à 9,4 en version 7, inchangée en version 9).
- Limites et perspectives : module API à essayer en conditions réelles.
