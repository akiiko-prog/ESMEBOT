# CLAUDE.md — Robot ESME, partie « Se repérer » (perception)

Instructions pour Claude Code sur ce projet.

## Plan du dépôt (rangé le 10/12)
Voir « Plan du dépôt » dans `README.md`. Outils : `tools/localiser.py` (ne pas déplacer : `autonome` le cherche là),
`tools/localisation/voir_carte_en_direct.py` (ex `vue_nav.py`), `tools/cartographie/nettoyer_carte.py`,
`tools/reglages/mesurer_inclinaison_imu.py` (ex `mesure_imu.py`). Ancien `config/` → `archives/fusion_novembre/`,
`docs/` → `images/`, `maps/carte_fusion.*` → `maps/anciennes/`. Ne pas renommer `robot_nav`, les launch, les yaml de config,
`hall_propre`, `~/maps`.

## Contexte
- Robot autonome qui guide les familles aux portes ouvertes de l'ESME (bouton → destination). Équipe de 7.
- Cette branche couvre la **perception** : LiDAR + IMU, et leur fusion pour le SLAM.
- L'utilisateur débute avec Git, Linux et ROS : **rester pédagogique**, une étape à la fois.
- Dépôt partagé : `akiiko-prog/ESMEBOT` (remote `origin`).
- Branche de travail : `reperer`.

## Règles Git
- Toujours travailler sur la branche `reperer`.
- `main` ne sert **qu'aux skills** (`.claude/skills/`). Ne jamais y pousser sans l'accord explicite de l'utilisateur, demandé **à chaque fois**, et uniquement des fichiers de `.claude/skills/`.
- Ne jamais utiliser `git push --force`, `git reset --hard` ni supprimer une branche (locale ou distante) sans demander l'accord explicite de l'utilisateur au préalable.
- Expliquer chaque commande Git en une phrase avant ou en même temps que son exécution.
- Sur cette branche, seul le dossier `maps/` est propre au lot (cartes SLAM). Les skills viennent de `main` (`.claude/skills/`).
- Ne jamais committer de secrets (.env, clés) ni `build/`, `install/`, `log/` de ROS 2.
- En fin de séance : lancer `/fin-de-seance` (met à jour « Où on en est » ci-dessous, commit, push).

## Architecture du robot
- Claude Code tourne sur le **PC** (Ubuntu 24.04 dans WSL), dans ce dépôt cloné.
- Le robot = une **structure à roues motorisées** (montée par un autre membre de l'équipe, hors de cette branche) + :
  - **Raspberry Pi 5 (4 Go)** = cerveau embarqué : Ubuntu Server 24.04 arm64, **ROS 2 Jazzy (ros-base)**, capteurs LiDAR + IMU, SLAM, plus tard Nav2.
  - **ESP32 + contrôleurs moteurs** = pilotage des roues (lot d'un coéquipier, pas encore branché). Liaison ESP32 ↔ Pi : à préciser par l'équipe.
- Interface prévue entre les deux : le Pi publie des ordres de vitesse sur **`/cmd_vel`**, la partie ESP32/moteurs les exécute.
- **Ne pas modifier le code moteurs/ESP32** depuis cette branche, sauf demande explicite.

## Raspberry Pi
- Le Pi est joignable via : `ssh ruben@robotpi.local` (sinon IP en `172.20.10.x`, partage de connexion iPhone).
- Test de connexion : `ssh ruben@robotpi.local "echo ok"` (doit afficher `ok`).
- **Rien n'est installé côté Claude sur le Pi.** Toute commande ROS s'y exécute via SSH, par exemple :
  `ssh ruben@robotpi.local "source /opt/ros/jazzy/setup.bash && ros2 topic hz /imu"`
- Le code s'écrit **ici, en local** (versionné dans ce dépôt). **Pas de dépôt Git sur le Pi, pas de scp.** Envoi d'un fichier **par SSH uniquement** : `ssh ruben@robotpi.local "cat > ~/<chemin>" < <fichier_local>`, puis `colcon build` sur le Pi si c'est un paquet ROS.
- WSL **ne voit pas** les topics ROS du Pi (isolement réseau) : toujours passer par SSH. Visualisation = Foxglove (`ws://<IP_Pi>:8765`).

## Règles de travail sur le Pi
- **Ne jamais lancer de commande `sudo` via SSH** : l'utilisateur la tape lui-même. Proposer la commande, ne pas l'exécuter.
- Avant tout test manuel d'un capteur, arrêter son service (`sudo systemctl stop imu` / `ldlidar`) — sinon conflit d'accès au capteur.
- Installation de paquets sur le Pi : conflits fréquents (« held broken packages ») → `sudo aptitude install <paquet>`, accepter la solution **« Downgrade »**, refuser toute solution qui n'installe pas le paquet ou supprime `ros-jazzy-ros-base`.
- **Jamais** de gros copier-coller de fichiers dans un terminal SSH (caractères parasites `[200~`) : envoyer le fichier par `ssh ... "cat > ..." < fichier`.

## Capteurs (en place et fonctionnels)
| Capteur | Topic | Repère | Fréquence | Service au boot |
|---|---|---|---|---|
| LiDAR LDROBOT STL-19P (profil LD19), USB via CP2102, `/dev/ttyUSB0`, 230400 bauds | `/scan` | `base_laser` | 10 Hz | `ldlidar.service` |
| IMU GY-521 (MPU-6050, 6 axes, sans magnéto), I2C adresse `0x68` | `/imu` | `imu_link` | 50 Hz | `imu.service` |

- Driver LiDAR : `~/ldlidar_ros2_ws` (paquet `ldlidar_stl_ros2`, launch `ld19.launch.py`). Deux correctifs pour Jazzy : `#include <pthread.h>` en tête de `ldlidar_driver/src/logger/log_module.cpp`, et `target_link_libraries(ldlidar_stl_ros2_node pthread)` **après** (pas dans) `ament_target_dependencies(...)`.
- **Orientation du LiDAR** : son 0° (flèche sur le capteur) pointe vers la **droite** du robot (vérifié par mesure le 2026-11-17 : objet devant → +86°, à gauche → +173° dans `base_laser`). Corrigé dans `launch/ld19.launch.py` : `static_transform_publisher` `base_link → base_laser` = `'0','0','0.18','-1.5708','0','0'` (ordre x y z yaw pitch roll), puis `colcon build --packages-select ldlidar_stl_ros2` et relance de `ldlidar`.
- Nœud IMU : `~/imu_ws` (paquet Python `imu_publisher`, exécutable `imu_node`). Calibre le biais du gyro pendant 2 s au démarrage → **capteur immobile au boot**. Gyro en rad/s, accéléro en m/s², `orientation_covariance[0] = -1`.
- IMU montée à plat, axe Z vers le haut (`linear_acceleration.z ≈ +8,6` mesuré : accéléro non calibré, ~12 % sous 9,8). Biais gyro propre au capteur ≈ y −4,3 °/s, z −3,0 °/s, compensé par la calibration au démarrage.
- Pièges connus : si le LiDAR est branché **après** le boot, le driver meurt mais `ldlidar.service` reste « active » (le TF statique tourne) → pas de `/scan`, relancer le service. Erreurs I2C `Errno 121` (faux contact) → `imu_node` plante ou se fige sans publier : vérifier le câblage puis relancer `imu`.

## Fusion et SLAM
- Paquets sur le Pi : `slam_toolbox` (2.8.5, nœud à cycle de vie → lancé via son `online_async_launch.py`), `nav2_map_server`, `robot_localization` (apt), `foxglove_bridge`, et `rf2o_laser_odometry` compilé depuis les sources dans `~/rf2o_ws` (branche `ros2` de MAPIRlab, pas de paquet apt pour Jazzy).
- (Ancienne version, aujourd'hui dans `archives/fusion_novembre/`.) Fichiers versionnés dans `config/`, copiés sur le Pi dans `~/fusion/` (par `ssh ... "cat > ..."`) :
  - `ekf.yaml` : EKF `robot_localization` en 2D. **vx, vy** depuis `/odom_rf2o`, **vyaw** depuis `/imu`, sans recouvrement, car rf2o et `imu_node` publient des covariances nulles (« mesure parfaite »). Publie `odom → base_link` et `/odometry/filtered` (30 Hz).
  - `fusion.launch.py` : rf2o (`publish_tf: false`) + EKF + `base_link → imu_link` (**provisoire** : identité).
  - `slam.launch.py` : fusion + slam_toolbox + foxglove_bridge (port 8765).
  - `mapper_params_online_async.yaml` : `base_frame: base_link`.
- Arbre des repères : `map` (slam_toolbox) → `odom` (EKF) → `base_link` → `base_laser` (ldlidar, z = 0,18 m, yaw −90°) / `imu_link`. Plus de faux `odom`.
- Lancer : `source /opt/ros/jazzy/setup.bash && source ~/rf2o_ws/install/setup.bash && ros2 launch ~/fusion/slam.launch.py`
- Sauvegarde de carte (pendant que slam_toolbox tourne) : `ros2 run nav2_map_server map_saver_cli -f ~/<nom> --ros-args -p save_map_timeout:=10.0` (avec le délai par défaut de 2 s → « Failed to spin map subscription »). Les cartes du dépôt vont dans `maps/`.

## Décisions d'équipe
- **Pas d'encodeurs de roues** (les roues sont motorisées, mais sans mesure de leur rotation). Source de mouvement = **IMU (gyro) + scan matching du LiDAR**.
  Limite connue : l'IMU ne mesure pas la distance → risque de dérive dans les longs couloirs uniformes.
- Nav2 : plus tard (robot roulant + carte de l'école nécessaires).

## Où on en est
_Dernière mise à jour : 2026-12-07_

**Fait depuis la dernière séance (04/12 → 07/12) :**
- Fusion et SLAM déplacés dans le paquet ROS `robot_nav/` (remplace `config/` et `~/fusion/`) : position réelle du lidar (0,10 / 0,01 / 1,17 m) et de l'IMU fixée au châssis (mesurée par `tools/reglages/mesurer_inclinaison_imu.py`), balayage recentré `/scan_rf2o` pour rf2o (il comptait l'avance à l'envers), EKF sur la position rf2o en mode différentiel. Mesuré : 2,0 m réels = 2,0 m odométrie.
- Carte du hall entier : `maps/hall` et `maps/hall_propre` (nettoyée, utilisée par Nav2).
- Localisation automatique `tools/localiser.py` : score 0,8–0,95 dans le hall.
- Le robot roule et navigue seul (voir les branches `Deplacer` et `autonome`). Accès au Pi par le Wi-Fi IONIS désormais (adresse dans le récap de l'équipe, volontairement pas dans ce dépôt public).
- ⚠ Les sections « Capteurs » et « Fusion et SLAM » ci-dessus décrivent l'ancienne version (lidar à 0,18 m, IMU à plat, vx/vy de rf2o) : se fier au `README.md` de la branche.

**Prochaine étape :**
- Cartographier les couloirs en haut et en bas à gauche du hall (vus seulement de loin) avant d'y mettre des salles.
- Obstacles bas (tables, chaises, enfants) invisibles pour le lidar à 1,17 m : 2e capteur bas ou zones interdites sur la carte.
