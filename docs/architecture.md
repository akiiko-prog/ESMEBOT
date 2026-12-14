---
titre: Architecture du robot ESMEBOT
date: 2026-12-10
sources: récap équipe du 07/12, branches Deplacer / reperer / autonome (rangées le 10/12)
diffusion: sans IP, MAC, clé du QR code ni accès au Pi (document partageable)
---

# Architecture du robot ESMEBOT

ESMEBOT est un robot guide de 1,20 m qui accompagne les familles pendant les journées portes ouvertes : le visiteur scanne un QR code, choisit une salle sur son téléphone, et le robot l'emmène jusqu'à la porte. L'architecture se lit en trois couches : la couche **mécanique et puissance** (châssis, moteurs, alimentation), la couche **électronique et capteurs** (Raspberry Pi 5, ESP32, lidar, IMU) et la couche **logicielle** (ROS 2 Jazzy sur le Pi, firmware sur l'ESP32, interface web).

## 1. Vue d'ensemble

```mermaid
flowchart LR
    subgraph UTIL["Utilisateur"]
        TEL["Téléphone<br/>QR code, Wi-Fi école"]
    end
    subgraph PI["Raspberry Pi 5 — Ubuntu 24.04, ROS 2 Jazzy"]
        WEB["Interface web<br/>(port 8080)"]
        NAV["Nav2<br/>planification + évitement"]
        AMCL["AMCL<br/>localisation sur la carte"]
        RF2O["rf2o<br/>odométrie lidar"]
        EKF["EKF<br/>robot_localization"]
        BASE["base_node<br/>asservissement en vitesse"]
    end
    subgraph CAPT["Capteurs"]
        LIDAR["Lidar 360° LD19<br/>tête, 1,17 m"]
        IMU["IMU MPU-6050<br/>I2C"]
    end
    subgraph MCU["Commande moteurs"]
        ESP["ESP32"]
        BTS["2 × BTS7960"]
        MOT["2 moteurs 24 V<br/>(fauteuil roulant)"]
        SERVO["2 servos (bras)"]
    end
    TEL -- "HTTP : ON / STOP / destination" --> WEB
    WEB -- "action navigate_to_pose, /robot_actif" --> NAV
    LIDAR -- "/scan" --> AMCL
    LIDAR -- "/scan_rf2o" --> RF2O
    LIDAR -- "/scan (obstacles)" --> NAV
    RF2O -- "/odom_rf2o" --> EKF
    IMU -- "/imu" --> EKF
    EKF -- "/odometry/filtered" --> AMCL
    AMCL -- "position sur la carte" --> NAV
    NAV -- "/cmd_vel" --> BASE
    EKF -- "vitesse mesurée" --> BASE
    BASE -- "USB série 115 200 bauds" --> ESP
    ESP -- "PWM" --> BTS --> MOT
    ESP -- "PWM" --> SERVO
```

## 2. Couche mécanique et puissance

| Élément | Choix | Pourquoi |
|---|---|---|
| Châssis | Cadre en bois vissé, 91,5 × 84,5 cm (bras compris), 1,20 m de haut | Taille humaine, facile à usiner et modifier |
| Propulsion | 2 moteurs de fauteuil roulant 24 V récupérés, sans encodeurs | Couple suffisant pour un robot lourd, budget réduit |
| Roues | Motrices Ø 33 cm centrées (écart 55 cm), roues folles avant et arrière | Différentiel : le robot pivote sur place |
| Puissance moteurs | Batterie 24 V → fusible 15–20 A → arrêt d'urgence → 2 × BTS7960 | Variateurs en pont H 43 A, un par roue |
| Alimentation Pi | USB-C, alimentation officielle 27 W sur secteur | Sur les broches GPIO, le Pi se coupait au démarrage des moteurs |
| Servos | 5 V par le même abaisseur que le Pi (condensateur 1000–2200 µF conseillé, présence à vérifier) | Ne jamais alimenter les servos par l'ESP32 |

Toutes les masses sont reliées entre elles. Sur batterie, un abaisseur 24 V → 5 V / 5 A alimente à la fois le Pi et les servos. L'abaisseur reste à 5,25 V, mais le Pi mesure 4,5 V quand il tourne (LED verte) contre 5,2 V en veille (LED rouge) : la tension chute dans le câble et les connecteurs entre l'abaisseur et le Pi (environ 0,5 Ω), ce qui passe sous le seuil de sous-tension du Pi 5. Solution prévue : un câble court et épais (USB-A vers USB-C 5 A). Les servos partageant ce 5 V, leurs pics de courant peuvent aggraver la chute ; un convertisseur séparé pour les servos reste une piste. En attendant, le Pi reste sur USB-C secteur.

## 3. Couche électronique et capteurs

| Composant | Rôle | Liaison |
|---|---|---|
| Raspberry Pi 5 (8 Go) | Cerveau : perception, localisation, navigation, interface web | — |
| ESP32 (DevKit, CH340) | Génère les PWM moteurs et servos, sécurité bas niveau | USB série vers le Pi |
| 2 × BTS7960 | Variateurs de puissance des moteurs | RPWM/LPWM/EN depuis l'ESP32 (D25-D27 à gauche, D32/D33/D13 à droite) |
| Lidar LDROBOT STL-19P (LD19) | Balayage 360°, 10 Hz, ~500 points/tour. Sert à la carte, à la localisation, à l'odométrie et à l'évitement | USB (CP2102), monté sur la tête : 10 cm devant l'essieu, 1,17 m de haut, tourné de −90° |
| IMU MPU-6050 (GY-521) | Gyroscope : vitesse de rotation pour la fusion | I2C sur le Pi (broches 1, 3, 5, 9), fixée au châssis |
| 2 servos | Balancement des bras (mascotte) | Signal D18 / D19 de l'ESP32 |

Choix structurant : **le Pi décide, l'ESP32 exécute**. Le Pi envoie des consignes de puissance par roue, l'ESP32 les applique avec une rampe (0 → 100 % en 0,7 s) et coupe les moteurs s'il ne reçoit plus rien pendant 0,3 s.

## 4. Couche logicielle

### 4.1 Sur l'ESP32 (firmware PlatformIO)
Protocole texte, une commande par ligne : `M <g> <d>` (vitesse gauche/droite de −1000 à 1000), `X` (arrêt immédiat), `B 0|1` (balancement des bras), `S <i> <deg>` (angle d'un servo), `P` (ping).

### 4.2 Sur le Raspberry Pi (ROS 2 Jazzy)

| Nœud / paquet | Entrées → sorties | Rôle |
|---|---|---|
| `ldlidar` (service) | lidar USB → `/scan` | Pilote du lidar |
| `scan_normalizer` | `/scan` → balayage à nombre de points fixe | Exigé par slam_toolbox |
| `imu_publisher` (service) | I2C → `/imu` (50 Hz) | Gyro calibré au démarrage |
| `rf2o_laser_odometry` | `/scan_rf2o` → `/odom_rf2o` | Odométrie par comparaison de balayages (remplace les encodeurs) |
| `robot_localization` (EKF) | `/odom_rf2o` + `/imu` → `/odometry/filtered` | Fusion position lidar + rotation IMU |
| `slam_toolbox` | `/scan` + odométrie → carte | Cartographie (une fois, au clavier) |
| AMCL + `localiser.py` | `/scan` + carte → position `map` | Localisation automatique au démarrage |
| Nav2 (Regulated Pure Pursuit) | but + carte + `/scan` → `/cmd_vel` | Chemin, suivi, ralentissement, moniteur de collision |
| `base_node` | `/cmd_vel` + `/odometry/filtered` + `/robot_actif` → USB série | Asservissement en vitesse (anticipation + PI), verrou ON/STOP |
| `teleop_clavier` | clavier → commandes manuelles | Prioritaire sur Nav2 |
| `interface_web.py` | HTTP → ROS | Page téléphone, protégée par une clé dans le QR code |

Arbre des repères : `map` → `odom` → `base_link` → `base_laser` (x 0,10 / y 0,01 / z 1,17 m, yaw −90°) et `imu_link`.

### 4.3 Démarrage et exploitation
Un service utilisateur systemd `robot` lance au branchement Nav2 (sur la carte du hall nettoyée), l'interface web et la localisation automatique, et relance ce qui plante. Le robot démarre toujours **bloqué** : il faut appuyer sur ON. Les destinations restent grisées tant que la localisation n'est pas bonne.

## 5. Les trois modes de fonctionnement
1. **Cartographie** (une fois) : le robot est promené au clavier, slam_toolbox construit la carte, nettoyée ensuite des passants.
2. **Enregistrement des lieux** : le robot est placé devant chaque salle et sa position est enregistrée sous un nom (`lieux.py`). Le lieu apparaît seul sur la page web.
3. **Guidage** : le visiteur choisit une destination, Nav2 calcule et suit le chemin, AMCL corrige la position, `base_node` asservit chaque roue.

## 6. Organisation du code (un lot = une branche)

Les branches n'ont pas d'historique commun ; sur le Pi, elles sont réunies dans `~/robot_ws/src/robot_base` et `~/robot_ws/src/robot_nav`. Rangement par rôle du 10/12 :

| Branche | Lot | Dossiers |
|---|---|---|
| `Deplacer` | Se déplacer | `firmware_esp32/` (ESP32, PlatformIO), `robot_base/` (pilote moteurs, clavier, normalizer), `installation_pi/`, `robot_nav/tools/moteurs/` |
| `reperer` | Se repérer | `robot_nav/launch/` (fusion, cartographie), `robot_nav/config/` (EKF, SLAM), `maps/`, `robot_nav/tools/localiser.py`, `tools/localisation/`, `tools/cartographie/`, `tools/reglages/` |
| `autonome` | Être autonome | `robot_nav/launch/navigation.launch.py`, `config/nav2_params.yaml`, `maps/hall_lieux.yaml`, `tools/site_telephone/`, `tools/navigation/`, `tools/demarrage/` |
| `presenter` | Se présenter | À venir |
| `main` | — | README du projet, skills Claude Code |

## 7. Choix d'architecture et justifications

| Choix | Alternative écartée | Raison |
|---|---|---|
| Tout embarqué sur le Pi 5 | PC portable comme cerveau | Robot autonome sans PC, Pi 5 suffisant pour SLAM + Nav2 |
| Odométrie lidar (rf2o) + IMU | Encodeurs de roues | Moteurs récupérés sans encodeurs |
| USB série texte Pi ↔ ESP32 | micro-ROS | Plus simple à déboguer, suffisant pour 2 moteurs + 2 servos |
| ESP32 seul pour moteurs et servos | ESP32 + Arduino Nano | Une carte de moins, moins de câblage |
| Lidar sur la tête (1,17 m) | Lidar bas | Voit par-dessus la foule, mais pas les obstacles bas |
| Page web + QR code | Boutons physiques | Rien à installer, destinations ajoutées sans toucher au matériel |

## 8. Limites et évolutions prévues
- Lidar à 1,17 m : ne voit ni tables, ni chaises, ni enfants. Piste : capteur bas à l'avant ou zones interdites Nav2.
- STOP du téléphone passe par le Wi-Fi : ce n'est pas un arrêt d'urgence. Le robot a un arrêt d'urgence physique qui coupe toute l'alimentation.
- Pi sur secteur : passage sur batterie à faire.
- 84,5 cm de large : le robot guide jusqu'à la porte, sans la franchir.
- Odométrie sans encodeurs : risque de dérive dans les longs couloirs pauvres en repères.

## 9. Objectifs en cours (10/12)
Aujourd'hui seul le hall est cartographié et le Pi reste sur secteur. Prochaines étapes :
1. **Pi autonome sur batterie** : câble court et épais entre l'abaisseur 5 V / 5 A et le Pi (ou abaisseur USB-C PD dédié), voire convertisseur séparé pour les servos.
2. **Capteurs à ultrasons** à l'avant, à hauteur basse, pour détecter tables, chaises et enfants que le lidar (1,17 m) ne voit pas ; leurs mesures doivent alimenter la couche d'obstacles de Nav2.
3. **Carte complète du 2ᵉ étage** : nouvelle cartographie, nouveaux lieux, donc plus de destinations sur la page téléphone.

