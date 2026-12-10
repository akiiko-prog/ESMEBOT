# ESMEBOT – lot « Se repérer »

Robot autonome « mascotte de l'école ». Cette branche contient tout ce qui permet au robot de savoir où il est :
- le lidar et l'IMU ;
- l'odométrie sans encodeurs ;
- la cartographie (SLAM) ;
- la localisation automatique sur la carte.

Les autres morceaux :
- `Deplacer` : firmware ESP32 et pilote des moteurs. Il contient aussi `scan_normalizer`, utilisé ici.
- `autonome` : navigation Nav2, lieux, interface téléphone, démarrage automatique.

![Le robot localisé sur la carte du hall](images/hall_localise.png)

*La carte du hall (noir), ce que voit le lidar en direct (rouge) et le robot (bleu). Quand le rouge tombe sur le noir, le robot sait où il est.*

## Plan du dépôt

```
maps/                         les cartes (une carte = un .pgm + un .yaml)
├── hall_propre.*             le hall nettoyé : celle qu'utilise la navigation
├── hall.*                    le hall avant nettoyage
└── anciennes/carte_fusion.*  ancienne carte d'une salle (novembre)
robot_nav/                    le paquet ROS 2 (noms imposés par ROS : ne pas renommer)
├── config/                   ekf.yaml (fusion), mapper_params_online_async.yaml (SLAM)
├── launch/                   fusion.launch.py, cartographie.launch.py
└── tools/
    ├── localiser.py          localisation automatique (ne pas déplacer, voir plus bas)
    ├── localisation/voir_carte_en_direct.py
    ├── cartographie/nettoyer_carte.py
    └── reglages/mesurer_inclinaison_imu.py
images/                       les images de ce README
archives/fusion_novembre/     première version de la fusion, gardée pour l'historique
```

Sur le Pi, les trois branches réunies donnent `~/robot_ws/src/robot_base` et `~/robot_ws/src/robot_nav`.

## Les capteurs

| Capteur | Topic | Où il est |
|---|---|---|
| Lidar LDROBOT STL-19P (profil LD19), 360°, 10 Hz | `/scan` | Sur la tête : 10 cm devant l'essieu, 1 cm à gauche, **1,17 m de haut**, tourné de −90° (son 0° regarde la droite du robot) |
| IMU MPU-6050 (GY-521), en I2C | `/imu` (50 Hz) | Fixée au châssis, presque à l'envers (≈ 173°) |

Les deux sont lancés au démarrage du Pi par les services `ldlidar` et `imu`.

La position du lidar est déclarée dans le driver, sur le Pi : `~/ldlidar_ros2_ws/src/ldlidar_stl_ros2/launch/ld19.launch.py`. Le TF `base_link → base_laser` vaut `0.10 0.01 1.17 -1.5708 0 0`. Après une modification, il faut recompiler ce paquet et relancer `sudo systemctl restart ldlidar`.

L'inclinaison de l'IMU est mesurée par `tools/reglages/mesurer_inclinaison_imu.py` (robot immobile), puis reportée dans `launch/fusion.launch.py`.

## L'odométrie sans encodeurs

Les moteurs n'ont pas d'encodeurs. Le mouvement du robot vient donc de deux sources :
- **rf2o** compare deux balayages lidar successifs et en déduit le déplacement ;
- le **gyroscope de l'IMU** donne la vitesse de rotation.

Un filtre de Kalman (`robot_localization`, config `robot_nav/config/ekf.yaml`) fusionne les deux et publie `/odometry/filtered` et le repère `odom → base_link`.

Deux pièges qu'on a mis du temps à trouver :
1. **rf2o suppose un balayage de −180° à +180°**, alors que notre lidar donne 0° à 360°. Résultat : l'avance était comptée à l'envers, et au premier essai de navigation le robot a roulé 3 m à l'aveugle. On lui donne maintenant un balayage recentré, `/scan_rf2o`, produit par `scan_normalizer` avec `centrer: true`.
2. **La vitesse publiée par rf2o est dans l'axe du lidar**, tourné de 90°, donc fausse pour le robot. Le filtre utilise la **position** de rf2o en mode différentiel et en déduit lui-même la vitesse.

Résultat mesuré : 2,0 m parcourus en vrai = 2,0 m dans l'odométrie.

## Faire une carte

Le SLAM (`slam_toolbox`) exige un nombre de points fixe par tour, alors que le lidar en envoie 500 à 502. `scan_normalizer` publie donc `/scan_norm` avec exactement 500 points.

```bash
source ~/robot_env.sh
ros2 launch robot_nav cartographie.launch.py
```

On promène ensuite le robot au clavier : lentement, en longeant les murs, et en revenant au point de départ à la fin pour que la carte « se referme ». Il faut éviter que des gens suivent le robot, car le lidar les dessine.

Pour sauvegarder pendant que le SLAM tourne (le délai par défaut de 2 s est trop court) :

```bash
ros2 run nav2_map_server map_saver_cli -f ~/maps/hall --ros-args -p save_map_timeout:=20.0
```

Puis nettoyer les petites taches laissées par les gens :

```bash
python3 tools/cartographie/nettoyer_carte.py ~/maps/hall.yaml ~/maps/hall_propre
```

Sur notre première carte, ces taches rendaient 78 % de la carte infranchissable pour Nav2.

![Carte brute et carte nettoyée](images/hall_brute_et_nettoyee.png)

## Les cartes (`maps/`)

| Carte | Contenu |
|---|---|
| `hall_propre` | **le hall entier, nettoyé : c'est celle qu'utilise la navigation** (07/12) |
| `hall` | la même avant nettoyage |
| `anciennes/carte_fusion` | ancienne carte d'une salle (novembre) |

## Se localiser

`tools/localiser.py` compare ce que voit le lidar à **toute** la carte : positions tous les 20 cm, orientations tous les 3°, puis il affine les 8 meilleures. Il donne ensuite la position trouvée à AMCL, la localisation de Nav2.

Il affiche un score : 1 correspond à un accord parfait, au-dessus de 0,5 c'est bon. Dans le hall, on obtient 0,8 à 0,95 en 10 à 15 s. Le robot doit être **immobile** pendant ce temps.

## Outils (`robot_nav/tools/`)

| Outil | Rôle |
|---|---|
| `localiser.py` | localisation automatique sur la carte (reste à la racine de `tools/` : le démarrage auto et le bouton Relocaliser de la branche `autonome` le cherchent là) |
| `localisation/voir_carte_en_direct.py [image.png]` | image de la carte + lidar en direct + robot, pour vérifier la localisation |
| `cartographie/nettoyer_carte.py src.yaml dst` | enlève les petites taches d'une carte |
| `reglages/mesurer_inclinaison_imu.py` | mesure l'inclinaison de l'IMU |

## Anciens fichiers

Le dossier `archives/fusion_novembre/` (ancien `config/`) contient la première version de la fusion et du SLAM (lancée depuis `~/fusion/` sur le Pi). Elle est remplacée par le paquet `robot_nav/` : IMU et lidar à leur vraie position, balayage recentré pour rf2o, position rf2o en mode différentiel. On l'a gardée pour l'historique.

## Limites

- Le lidar est à 1,17 m : il ne voit ni les tables, ni les chaises, ni les enfants plus petits que ça.
- Dans un long couloir sans repères, rf2o peut se tromper sur la distance parcourue.
- Ne pas lancer `ros2 topic echo` ou `hz` depuis un autre ordinateur : la découverte ROS est limitée au Pi (`ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST`).
