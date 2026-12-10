# ESMEBOT – lot « Se déplacer »

Robot autonome « mascotte de l'école ». Cette branche contient tout ce qui fait rouler le robot : le firmware de l'ESP32 et le nœud ROS 2 qui pilote les moteurs depuis le Raspberry Pi.

Les autres morceaux sont sur les autres branches :
- `reperer` : lidar, IMU, fusion, cartographie et localisation ;
- `autonome` : navigation Nav2, lieux nommés, interface web sur téléphone, démarrage automatique.

Pour avoir le robot complet sur le Pi, il faut les fichiers des trois branches dans `~/robot_ws/src/`.

## Plan du dépôt

```
firmware_esp32/               le programme de l'ESP32 (projet PlatformIO)
└── src/main.cpp
robot_base/                   le paquet ROS 2 qui pilote les moteurs (nom imposé par ROS : ne pas renommer)
└── robot_base/               base_node.py, teleop_clavier.py, scan_normalizer.py
robot_nav/tools/moteurs/      outils de réglage des roues
├── mesurer_seuil_roues.py
└── tester_ligne_droite.py
installation_pi/              à copier dans ~/ sur le Pi
├── robot_env.sh              l'environnement ROS (ne pas renommer : le démarrage auto le charge)
└── wifi_ionis.sh             connexion au Wi-Fi de l'école
```

## Le matériel

- 2 moteurs de fauteuil roulant 24 V, **sans encodeurs**, roues de 33 cm écartées de 55 cm ;
- 2 variateurs BTS7960 ;
- un ESP32 (DevKit, puce USB CH340), branché en USB sur le Pi ;
- 2 servos pour les bras ;
- 3 capteurs à ultrasons HC-SR04 à l'avant (gauche, centre, droite), pour les obstacles que le lidar ne voit pas.

### Câblage ESP32

| | Gauche | Droit |
|---|---|---|
| RPWM (avant) | D25 | D32 |
| LPWM (arrière) | D26 | D33 |
| R_EN + L_EN reliés | D27 | D13 |
| Servo du bras | D18 | D19 |

- VCC des BTS7960 sur le 3V3 de l'ESP32, toutes les masses reliées.
- B+/B− des BTS7960 sur le 24 V, avec un fusible de 15–20 A et un arrêt d'urgence.
- Les servos sont alimentés en 5 V par le convertisseur, jamais par l'ESP32, avec un condensateur de 1000–2200 µF près des servos.

### Câblage des ultrasons HC-SR04

| HC-SR04 | Gauche | Centre | Droite |
|---|---|---|---|
| Trig | D21 | D22 | D23 |
| Echo (par le pont diviseur) | D34 | D35 | D36 (VP) |
| VCC | 5 V | 5 V | 5 V |
| GND | GND | GND | GND |

- **Echo sort du 5 V et l'ESP32 n'accepte que 3,3 V** : pont diviseur obligatoire sur chaque Echo. Echo → résistance 1 kΩ → broche de l'ESP32, et broche de l'ESP32 → résistance 2 kΩ → GND (5 V × 2/3 = 3,3 V).
- Trig se branche en direct : le HC-SR04 comprend le 3,3 V de l'ESP32.
- 5 V : la broche VIN/5V de l'ESP32 (le 5 V de l'USB du Pi) suffit, les 3 capteurs consomment environ 45 mA. Pas le 5 V des servos, trop parasité.
- Les fils des capteurs passent loin des câbles des moteurs. Un condensateur de 100 nF entre VCC et GND au dos de chaque capteur évite les fausses mesures.
- Position : gauche et droite vers 25 cm de haut, tournés de 30° vers l'extérieur ; centre vers 65 cm pour voir le bord des tables. Capteurs bien horizontaux, sinon ils voient le sol. Les positions sont à reporter dans `navigation.launch.py` (branche `autonome`).

## Le firmware (`firmware_esp32/`)

Projet PlatformIO. Sur le Pi, le dossier est copié dans `~/esp32_base` (son ancien nom). Pour compiler et flasher depuis le Pi :

```bash
cd ~/esp32_base && ~/pio-venv/bin/pio run -t upload
```

Le Pi lui parle en série (115200 bauds), une commande par ligne :

| Commande | Effet |
|---|---|
| `M <g> <d>` | vitesse gauche / droite, de −1000 à 1000 (‰ de PWM) |
| `X` | arrêt immédiat |
| `B 0` / `B 1` | balancement des bras arrêté / en marche |
| `S <i> <deg>` | angle d'un servo |
| `U 0` / `U 1` | filet de sécurité des ultrasons coupé / actif (actif au démarrage) |
| `P` | ping |

L'ESP32 envoie aussi, environ 11 fois par seconde, `U <g> <c> <d>` : les distances des trois ultrasons en mm (0 = rien vu). Il les mesure l'un après l'autre, pour qu'un capteur n'entende pas l'écho d'un autre.

Sécurité : si l'ESP32 ne reçoit plus de commande pendant 0,3 s, il arrête les moteurs. La vitesse monte progressivement (0 à 100 % en 0,7 s).

Filet de sécurité des ultrasons : si un capteur voit un obstacle à moins de 30 cm deux fois de suite, l'ESP32 refuse d'avancer (il écrit `US BLOCK`). Le robot peut toujours tourner pour se dégager. C'est Nav2 qui contourne les obstacles ; ce filet ne sert que si Nav2 n'a pas réagi à temps.

Ouvrir le port série redémarre l'ESP32 : c'est normal, il est prêt en une demi-seconde.

## Le pilote ROS 2 (`robot_base/`)

| Nœud | Rôle |
|---|---|
| `base_node` | reçoit `/cmd_vel` (Nav2) et `/cmd_vel_teleop` (clavier) et envoie les consignes à l'ESP32 ; publie les ultrasons sur `/ultrasons/gauche`, `/ultrasons/centre`, `/ultrasons/droite` |
| `teleop_clavier` | pilotage au clavier |
| `scan_normalizer` | remet le balayage du lidar à un nombre de points fixe (utilisé par le lot `reperer`) |

### Asservissement en vitesse

Sans encodeurs, `base_node` mesure la vitesse réelle avec l'odométrie du lot `reperer` (`/odometry/filtered`, lidar + IMU). Il compare cette vitesse à celle demandée et corrige la puissance de chaque roue (anticipation + correcteur PI).

On en a eu besoin parce que la roue gauche est plus dure : elle demande environ 25 % de puissance pour démarrer, contre 15 % pour la droite. Sans correction, le robot tournait tout seul. Avec l'asservissement, 0,25 m/s demandés donnent 0,24 à 0,27 m/s mesurés.

Les réglages principaux :
- puissance plafonnée à 60 % ;
- seuil de démarrage par roue : 200 ‰ à gauche, 125 ‰ à droite ;
- en rotation sur place, vitesse minimale de 0,25 rad/s, sinon les roues saccadent ;
- jamais de marche arrière pour freiner.

Tout se règle en roulant, par exemple :

```bash
ros2 param set /robot_base kp_v 0.3
ros2 param set /robot_base closed_loop false   # retour en boucle ouverte
```

### Priorités et verrou

- Le clavier en mode MANUEL passe toujours avant Nav2.
- Les ordres de Nav2 ne sont suivis que si le robot est sur **ON** (topic `/robot_actif`). Le robot démarre toujours bloqué. L'interface web du lot `autonome` envoie ON et STOP. À la main :

```bash
ros2 topic pub --once /robot_actif std_msgs/msg/Bool "data: true"
```

### Piloter au clavier

```bash
source ~/robot_env.sh
ros2 run robot_base base_node        # dans un premier terminal
ros2 run robot_base teleop_clavier   # dans un second
```

Touches :
- `z` / `s` : avancer / reculer ;
- `q` / `d` : tourner ;
- espace : stop et reprendre la main ;
- `a` : rendre la main à Nav2 ;
- `b` : bras ;
- `x` : quitter.

## Outils de réglage (`robot_nav/tools/moteurs/`)

- `mesurer_seuil_roues.py gauche|droite` mesure la puissance à partir de laquelle une roue démarre (à lancer avec `closed_loop false`).
- `tester_ligne_droite.py` roule 8 s tout droit à 0,15 m/s et mesure la dérive.

## Mise en route du Pi (`installation_pi/`)

- `robot_env.sh`, à copier dans `~/` : charge tout l'environnement ROS (`source ~/robot_env.sh`). Il limite aussi la découverte ROS au Pi, pour ne pas polluer le Wi-Fi de l'école.
- `wifi_ionis.sh` : connecte le Pi au Wi-Fi IONIS (WPA2-Entreprise). Le script demande l'identifiant et le mot de passe, et ne stocke que le hash du mot de passe, lisible seulement par root.

## Problèmes connus

- La roue gauche reste plus dure que la droite (frein ou transmission ?) : à vérifier mécaniquement.
- Le Pi doit être alimenté en USB-C. Par les broches GPIO avec le convertisseur du robot, il redémarre au pic de courant.
