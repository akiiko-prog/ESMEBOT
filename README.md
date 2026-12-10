# ESMEBOT – lot « Être autonome »

Robot autonome « mascotte de l'école ». Cette branche contient ce qui fait du robot un guide :
- la navigation (Nav2) ;
- les lieux enregistrés (salles) ;
- l'interface sur téléphone ;
- le démarrage automatique.

Elle s'appuie sur les deux autres lots :
- `Deplacer` : firmware ESP32 et pilote des moteurs (`robot_base`) ;
- `reperer` : lidar, IMU, fusion, carte du hall et localisation (le reste de `robot_nav`).

Sur le Pi, les trois branches réunies donnent `~/robot_ws/src/robot_base` et `~/robot_ws/src/robot_nav`.

## Plan du dépôt

```
maps/hall_lieux.yaml          les salles enregistrées sur la carte du hall
robot_nav/                    le paquet ROS 2 (noms imposés par ROS : ne pas renommer)
├── config/nav2_params.yaml   réglages de Nav2 (générés, voir plus bas)
├── launch/navigation.launch.py
└── tools/
    ├── site_telephone/       la page du QR code
    │   ├── page.html         la page (HTML + CSS + JS)
    │   ├── serveur.py        le serveur sur le Pi, qui pilote le robot
    │   ├── fabriquer_qr_code.py
    │   ├── logo_esme.png, KumbhSans.woff2
    │   └── apercu_pc/        faux robot pour tester la page sur un PC
    ├── navigation/
    │   ├── lieux.py          enregistrer les salles et y aller
    │   ├── aller_a_un_point.py
    │   ├── demo_parcours.py
    │   └── generer_reglages_nav2.py
    └── demarrage/
        ├── demarrer_robot.sh lancé au branchement du Pi
        └── robot.service     le service systemd qui lance le script
```

Sur le Pi, les outils des autres branches (`localiser.py`, `nettoyer_carte.py`… du lot
`reperer`) restent directement dans `robot_nav/tools/`.

## Ce que ça donne

1. On branche le robot dans le hall.
2. Il démarre tout seul et retrouve sa position sur la carte.
3. On scanne le QR code collé dessus avec un téléphone connecté au Wi-Fi IONIS.
4. On appuie sur **ON**, puis sur la salle : le robot y va en évitant les gens.

Trajets mesurés dans le hall :

| Trajet | Distance | Temps |
|---|---|---|
| Accueil → Parcours | 6,3 m | 24 s |
| Parcours → FabLab | 7,9 m | 30 s |
| FabLab → Parcours → Accueil | ~14 m | |

Aucun de ces trajets n'a eu besoin d'une manœuvre de secours. Le robot arrive à environ 20 cm du point enregistré.

## L'interface téléphone (`tools/site_telephone/`)

C'est un petit serveur web en Python sur le Pi (port 8080) : il n'y a rien à installer sur les téléphones.

| Bouton | Effet |
|---|---|
| **STOP** | annule le trajet et bloque les roues jusqu'au prochain ON |
| **ON** | autorise les déplacements (le robot démarre toujours bloqué) |
| une salle | le robot y va |
| **Bras** | balancement des bras |
| **Relocaliser** | relance la recherche de position si le robot est perdu |

Quelques règles qu'on a ajoutées après les essais :
- **Les salles restent grisées tant que le robot n'est pas localisé.** Au premier essai, une salle choisie pendant la localisation a envoyé le robot vers un pilier, parce qu'il partait d'une fausse position.
- **Le clavier garde la priorité.** S'il est resté en mode MANUEL, la page le signale, sinon Nav2 tourne dans le vide.
- **Une clé secrète est dans le lien du QR code** (fichier `~/.robot_web_cle` sur le Pi). Sans elle, on ne peut qu'appuyer sur STOP. Le Wi-Fi de l'école est partagé par tout le monde, et STOP doit rester accessible à tous.
- STOP passe par le Wi-Fi : **ce n'est pas un arrêt d'urgence.** Il faut garder un vrai bouton qui coupe les moteurs.

`tools/site_telephone/fabriquer_qr_code.py` fabrique l'image du QR code à imprimer. Il faut la refaire si l'adresse IP du Pi change.

## Les lieux (`tools/navigation/lieux.py`, `maps/hall_lieux.yaml`)

```bash
python3 lieux.py ajouter salle_101   # enregistre la position actuelle du robot
python3 lieux.py liste
python3 lieux.py aller FabLab Parcours   # va au FabLab, puis aux Parcours
```

Pour ajouter une salle : amener le robot au clavier devant la porte, **tourné comme il doit arriver**, puis `ajouter`. La nouvelle salle apparaît toute seule sur la page.

Le robot (84,5 cm de large) ne passe probablement pas les portes : il guide donc jusqu'à la porte.

Lieux actuels : `Accueil`, `FabLab`, `Parcours`, `Admissions` (dans cet ordre sur la page : voir `ORDRE` dans `site_telephone/page.html`). Ils ne valent que pour la carte `hall_propre`.

## La navigation (`launch/navigation.launch.py`, `config/nav2_params.yaml`)

Le lancement démarre la fusion (lot `reperer`), Nav2 avec AMCL sur la carte, `base_node` (lot `Deplacer`) et Foxglove.

Les paramètres Nav2 sont **générés** par `tools/navigation/generer_reglages_nav2.py` à partir des réglages par défaut de Nav2 : il faut modifier le script, pas le YAML.

Ce qui a été adapté au robot :
- **gabarit** : 94 × 86 cm (bras compris) ;
- **vitesse** : 0,4 m/s maximum, une marche lente ;
- **suivi de trajectoire** : Regulated Pure Pursuit, qui ralentit dans les virages et près des obstacles ;
- **arrivée** : tolérance de 30 cm et 34° ;
- **obstacles** : couche 2D alimentée par le lidar, plus un moniteur de collision qui freine si le gabarit va toucher quelque chose dans les 1,2 s ;
- **rotations** : accélération de 3 rad/s². Avec la valeur par défaut, Nav2 démarrait ses rotations trop doucement pour décoller les roues, et le robot tournait par à-coups.

## Démarrage automatique (`tools/demarrage/`)

Un service systemd **utilisateur** lance, à chaque branchement du Pi :
1. Nav2 sur `hall_propre` ;
2. l'interface web ;
3. la localisation automatique (3 essais).

Si Nav2 ou l'interface plante, tout est relancé.

Installation (une fois) :

```bash
cp tools/demarrage/robot.service ~/.config/systemd/user/
systemctl --user daemon-reload && systemctl --user enable --now robot
sudo loginctl enable-linger ruben   # pour qu'il démarre sans session ouverte
```

Le gérer, sans sudo :

```bash
systemctl --user status robot
systemctl --user stop robot      # obligatoire avant une cartographie ou un lancement à la main
journalctl --user -u robot -f
```

Si on lance Nav2 à la main sans arrêter le service, les nœuds tournent en double et la position du robot part dans tous les sens.

## Autres outils

| Outil | Rôle |
|---|---|
| `navigation/aller_a_un_point.py devant 1.5` / `aller_a_un_point.py x y [cap]` | envoie un but à Nav2 |
| `navigation/demo_parcours.py verifier` puis `go` | parcours de démo d'environ 5 m avec des virages doux, vérifié sur la carte avant d'être lancé |

## Limites et suite

- Le lidar est à 1,17 m : il voit les adultes, mais **pas les tables, les chaises, les sacs ni les enfants**. Il faut un capteur bas à l'avant ou des zones interdites sur la carte.
- Le QR code contient l'adresse IP du Pi : il faudrait une adresse réservée sur le réseau de l'école.
- Le Pi est encore alimenté sur secteur.
- À faire : ajouter les autres salles, et cartographier les couloirs autour du hall.
