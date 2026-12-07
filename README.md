# ESMEBOT

Robot autonome « mascotte de l'école », fait par une équipe d'étudiants de l'ESME. Pendant les journées portes ouvertes, il guide les visiteurs jusqu'à la salle qu'ils ont choisie sur leur téléphone.

Il mesure 1,20 m et roule sur deux moteurs de fauteuil roulant récupérés, montés sur un cadre en bois. Un lidar sur sa tête lui permet de se repérer dans le hall.

## Comment il marche

- Un **Raspberry Pi 5** (Ubuntu 24.04, ROS 2 Jazzy) est le cerveau du robot.
- Un **ESP32** pilote les deux moteurs (variateurs BTS7960) et les servos des bras.
- Un **lidar 360°** et une **IMU** donnent au robot sa position. Les moteurs n'ont pas d'encodeurs : c'est le lidar qui mesure le déplacement.
- **Nav2** calcule le chemin jusqu'à la salle et évite les personnes.
- Une **page web** sur le Pi, ouverte en scannant un QR code, sert à choisir la salle, démarrer et arrêter le robot.

## Organisation du dépôt

Le travail est découpé en lots, un par branche :

| Branche | Lot | Contenu |
|---|---|---|
| `Deplacer` | Se déplacer | firmware ESP32, pilote des moteurs asservi en vitesse, pilotage au clavier |
| `reperer` | Se repérer | lidar, IMU, odométrie sans encodeurs, cartographie, localisation |
| `autonome` | Être autonome | navigation, salles enregistrées, interface téléphone, démarrage automatique |
| `presenter` | Se présenter | à venir |

`main` ne contient que ce README et les outils communs de l'équipe (`.claude/skills/`).

Chaque branche a son propre README qui explique son lot en détail.

## Où on en est (décembre 2026)

- Le robot roule, se localise seul dans le hall et va de salle en salle (trajets de 6 à 14 m, arrivée à environ 20 cm près).
- Il se pilote depuis un téléphone et démarre tout seul quand on le branche.
- À faire :
  - un capteur bas, car le lidar ne voit pas les tables ni les enfants ;
  - un vrai arrêt d'urgence ;
  - l'alimentation du Pi sur batterie ;
  - l'ajout des autres salles.
