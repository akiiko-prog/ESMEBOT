# CLAUDE.md — Robot ESME (tout le projet)

Instructions pour Claude Code sur ce dépôt. **On travaille sur tout le projet** (toutes les branches : `Deplacer`, `reperer`, `autonome`, `presenter`), pas seulement sur `reperer`. Ce fichier vit sur `reperer` mais vaut pour tout le robot ; seule la section « Ce lot » est propre à `reperer`. « Où on en est » résume l'avancement de **tout le projet**.

Description complète du robot (matériel, alimentation, nœuds ROS, choix techniques) : importée ci-dessous.
@docs/architecture.md

## Le projet en bref
- Robot « mascotte » de l'ESME (1,20 m) qui guide les familles aux journées portes ouvertes : le visiteur scanne un QR code, choisit une salle sur son téléphone, le robot l'emmène **jusqu'à la porte**. Équipe de 7 étudiants.
- **Robot complet et utilisable depuis le 07/12/2026**, mais **seulement dans le hall** (seule zone cartographiée).
- L'utilisateur (Ruben) gère **tout le robot**. Il apprend encore Git, Linux et ROS : **rester pédagogique, une étape à la fois, en français**.

## Objectifs actuels (10/12)
1. **Pi autonome sur batterie** : plus de câble secteur (voir l'alimentation dans `docs/architecture.md`).
2. **Capteurs à ultrasons** pour voir les petits obstacles que le lidar rate (tables, chaises, enfants).
3. **Cartographier tout le 2ᵉ étage**, pas seulement le hall (nouvelle carte, nouveaux lieux, plus de boutons sur la page).
Aussi : IP réservée pour le Pi (sinon le QR code devient faux), lot `presenter` à définir.

## Où tourne quoi
- **Claude Code tourne sur le PC**, dans Ubuntu 24.04 (WSL), dans ce clone.
- **Tout le robot tourne sur le Raspberry Pi 5** (8 Go, Ubuntu 24.04, ROS 2 Jazzy, hostname `robotpi`, utilisateur `ruben`). Rien n'est installé côté Claude sur le Pi : on y agit **par SSH**.

## Le dépôt : un lot = une branche
`akiiko-prog/ESMEBOT` (remote `origin`). Les branches **n'ont pas d'historique commun** : chacune ne contient que son lot. Rangées par rôle le 10/12 (plan détaillé dans le `README.md` de chaque branche, qui fait référence).

| Branche | Lot | Contenu principal |
|---|---|---|
| `Deplacer` | Se déplacer | `firmware_esp32/` (PlatformIO), `robot_base/` (`base_node`, `teleop_clavier`, `scan_normalizer`), `installation_pi/` (`robot_env.sh`, `wifi_ionis.sh`), `robot_nav/tools/moteurs/` (`mesurer_seuil_roues.py`, `tester_ligne_droite.py`) |
| `reperer` | Se repérer | `robot_nav/launch/{fusion,cartographie}.launch.py`, `robot_nav/config/{ekf,mapper_params_online_async}.yaml`, `maps/hall*`, `robot_nav/tools/` : `localiser.py`, `localisation/voir_carte_en_direct.py`, `cartographie/nettoyer_carte.py`, `reglages/mesurer_inclinaison_imu.py` |
| `autonome` | Être autonome | `robot_nav/launch/navigation.launch.py`, `config/nav2_params.yaml`, `maps/hall_lieux.yaml`, `robot_nav/tools/` : `site_telephone/` (`page.html`, `serveur.py`, `fabriquer_qr_code.py`, `apercu_pc/`), `navigation/` (`lieux.py`, `aller_a_un_point.py`, `demo_parcours.py`, `generer_reglages_nav2.py`), `demarrage/` (`demarrer_robot.sh`, `robot.service`) |
| `presenter` | Se présenter | à venir (vide) |
| `main` | — | README du projet, skills (`.claude/skills/`) |

- Ne pas renommer : `robot_nav`, `robot_base`, les launch, les yaml de config, `hall_propre`, `~/maps`, `robot_env.sh`. `tools/localiser.py` reste à la racine de `tools/` (le démarrage auto et le bouton Relocaliser le cherchent là).
- Lire un fichier d'une autre branche sans en changer : `git fetch origin` puis `git show origin/autonome:robot_nav/tools/navigation/lieux.py`. Lister : `git ls-tree -r --name-only origin/<branche>`.
- Sur le Pi, les trois branches réunies donnent `~/robot_ws/src/robot_base` et `~/robot_ws/src/robot_nav`. Si le Pi et le dépôt divergent, **le Pi fait foi** pour ce qui tourne : comparer avec `ssh robotpi "cat ~/robot_ws/src/..."` avant de modifier.
- ⚠ Après le rangement du 10/12, le Pi peut encore avoir les **anciens noms** (`interface_web.py`, `demarrage.sh`, `qr_code.py`, `vue_nav.py`…) tant qu'il n'a pas été mis à jour : vérifier avec `ssh robotpi "ls -R ~/robot_ws/src/robot_nav/tools"`. Mise à jour : recopier les fichiers, puis `cp tools/demarrage/robot.service ~/.config/systemd/user/`, `systemctl --user daemon-reload`, `systemctl --user restart robot`.

## Accès au Pi
- Wi-Fi **IONIS**, adresse DHCP (**elle peut changer**). Elle n'est **volontairement pas dans ce dépôt public** (récap de l'équipe).
- Alias `robotpi` dans `~/.ssh/config` de WSL (`HostName` = l'IP actuelle). Test : `ssh robotpi "echo ok"`. Si l'alias ne répond pas, **demander l'IP à l'utilisateur** ; ne jamais l'écrire dans un fichier versionné. `robotpi.local` ne marche pas sur IONIS.
- Secours : câble RJ45 direct en IPv6 lien-local (adresse dans le récap), puis `ip -br addr show wlan0`. Réseau de secours : partage de connexion « Test ».
- Depuis le PC : Foxglove `ws://<IP>:8765`, page web `http://<IP>:8080`. Les topics ROS se lisent **par SSH** (découverte ROS limitée au Pi).
- Environnement ROS sur le Pi : `source ~/robot_env.sh` devant chaque commande ROS lancée par SSH.

## Règles de travail sur le Pi
- **Jamais de `sudo` via SSH** : proposer la commande, l'utilisateur la tape (`ssh -t robotpi "sudo ..."`).
- **Avant toute cartographie ou tout lancement à la main : `ssh robotpi "systemctl --user stop robot"`** (sinon nœuds en double, l'EKF diverge). Le relancer ensuite (`start`).
- Pas de dépôt Git sur le Pi, pas de gros copier-coller dans un terminal SSH (caractères `[200~`). Envoyer un fichier : `ssh robotpi "cat > ~/robot_ws/src/<chemin>" < <fichier_local>`, puis `cd ~/robot_ws && colcon build --packages-select <paquet>` si c'est un paquet ROS (inutile pour un script de `tools/`).
- `pkill` toujours avec des crochets (`pkill -TERM -f '[n]avigation.launch'`), sinon la session SSH se tue elle-même.
- `ros2 topic hz/echo` par SSH ne voit parfois rien : vérifier avec un petit script Python ou dans Foxglove.
- Paquets apt en conflit : `sudo aptitude install <paquet>`, solution « Downgrade », refuser tout ce qui supprime `ros-jazzy-ros-base`.
- Ne jamais débrancher le Pi sans l'éteindre (`ssh -t robotpi "sudo shutdown now"`, attendre la LED rouge fixe).

## Sur le Pi
| Emplacement | Rôle |
|---|---|
| `~/ldlidar_ros2_ws` | Driver lidar, service système `ldlidar` → `/scan` (10 Hz). TF lidar dans `launch/ld19.launch.py` |
| `~/imu_ws` | Service système `imu` → `/imu` (50 Hz). Calibre le gyro 2 s au boot : robot immobile |
| `~/rf2o_ws` | rf2o → `/odom_rf2o` (lit `/scan_rf2o`, recentré −180..180°) |
| `~/robot_ws/src/robot_base`, `robot_nav` | Code des trois branches réunies |
| `~/maps/` | `hall_propre.yaml` (carte de Nav2), `hall.yaml` (brute), `hall_lieux.yaml` (lieux nommés) |
| `~/.config/systemd/user/robot.service` | Service utilisateur `robot` : au branchement, lance `tools/demarrage/demarrer_robot.sh` (Nav2 + page web + localisation). Logs `/tmp/nav_hall.log`, `/tmp/interface_web.log`, `/tmp/localisation.log` |
| `~/esp32_base` | Firmware ESP32 (= `firmware_esp32/` du dépôt) : `~/pio-venv/bin/pio run -t upload` |
| `~/.robot_web_cle` | Clé secrète de la page web : **ne jamais l'afficher, la copier ni la versionner** |
| `~/fusion/` | Ancienne version : ne plus l'utiliser |

## Commandes clés
- Service : `ssh robotpi "systemctl --user status|restart|stop robot"`.
- Lancement à la main (service arrêté) : `ssh robotpi "source ~/robot_env.sh; nohup setsid ros2 launch robot_nav navigation.launch.py base:=true map:=/home/ruben/maps/hall_propre.yaml > /tmp/nav_hall.log 2>&1 < /dev/null &"`, puis après ~30 s `python3 ~/robot_ws/src/robot_nav/tools/localiser.py`.
- Clavier (terminal de l'utilisateur) : `ssh -t robotpi "source ~/robot_env.sh; ros2 run robot_base teleop_clavier"` — z/s/q/d, **espace = stop + main au clavier**, **a = rendre la main à Nav2**, b bras, x quitter.
- Ajouter une salle (robot devant la porte, tourné comme à l'arrivée) : `python3 ~/robot_ws/src/robot_nav/tools/navigation/lieux.py ajouter NOM`.
- QR code si l'IP change : `python3 ~/robot_ws/src/robot_nav/tools/site_telephone/fabriquer_qr_code.py /tmp/qr_robot.png --ip <IP>`.
- Réglages moteurs en direct : `ros2 param set /robot_base kp_v 0.3`, `closed_loop false`.

## Pièges connus
- Clavier resté en MANUEL → Nav2 bloqué : touche `a`.
- Destinations grisées tant que la localisation n'est pas OK (score 0,8–0,95) : c'est voulu.
- Lidar à 1,17 m : ne voit ni tables, ni chaises, ni enfants → rouler lentement, quelqu'un à côté.
- Le STOP de la page passe par le Wi-Fi : ce n'est **pas** un arrêt d'urgence. Le vrai arrêt d'urgence est le bouton physique sur le robot (coupe tout).
- 84,5 cm de large : ne passe pas les portes → guide jusqu'à la porte.
- Pi sur batterie : il s'éteint au démarrage des moteurs (chute de tension dans le câble) → USB-C secteur en attendant.
- Lidar branché après le boot : service « active » sans `/scan` → `sudo systemctl restart ldlidar`, puis relancer.
- Horloge du Pi sans pile : le démarrage auto attend la synchro NTP avant de lancer ROS.
- Ouvrir le port série redémarre l'ESP32 (~0,5 s, normal). Scripts ROS avec leur propre boucle : gérer SIGTERM.

## Règles Git
- Chaque fichier se modifie et se commite sur **la branche de son lot** (tableau « Le dépôt »), jamais sur `main` (sauf skills, avec un accord explicite demandé **à chaque fois**).
- Les branches n'ont pas d'historique commun : pour modifier une autre branche, utiliser un **dossier par branche** (`git worktree add ../ESMEBOT-autonome autonome`, une fois), plutôt que `git switch` avec des changements en cours. `git worktree list` montre les dossiers.
- Jamais de `git push --force`, `git reset --hard` ni suppression de branche sans accord explicite.
- Expliquer chaque commande Git en une phrase. Ruben pousse lui-même.
- **Dépôt public** : jamais d'IP, de MAC, de mot de passe, de clé de la page web, de QR code, ni de `build/ install/ log/`.
- En fin de séance : `/fin-de-seance`.

## Ce lot : Se repérer (branche `reperer`)
- Référence : `README.md` de cette branche.
- `robot_nav` est **partagé avec `autonome`** : ne pas recréer ici ses fichiers, les lire avec `git show origin/autonome:<chemin>`.
- `archives/fusion_novembre/` et `maps/anciennes/` : anciens fichiers (avant le 07/12), gardés pour l'historique.

### Faire une carte (prochaine : le 2ᵉ étage)
1. `ssh robotpi "systemctl --user stop robot"` (obligatoire).
2. `ssh robotpi "source ~/robot_env.sh; nohup setsid ros2 launch robot_nav cartographie.launch.py > /tmp/carto.log 2>&1 < /dev/null &"`.
3. L'utilisateur promène le robot au clavier : lentement, le long des murs, retour au point de départ, sans gens qui suivent.
4. Sauvegarder pendant que le SLAM tourne : `ros2 run nav2_map_server map_saver_cli -f ~/maps/<nom> --ros-args -p save_map_timeout:=20.0`.
5. Nettoyer : `python3 ~/robot_ws/src/robot_nav/tools/cartographie/nettoyer_carte.py ~/maps/<nom>.yaml ~/maps/<nom>_propre`.
6. Copier la carte dans `maps/` du dépôt (`ssh robotpi "cat ~/maps/<fichier>" > maps/<fichier>`), arrêter la cartographie (`pkill -TERM -f '[c]artographie.launch'`), relancer le service `robot`.
7. **Toujours ajouter une version PNG** de chaque carte sauvegardée (brute et `_propre`), pour la voir directement sur GitHub : sur le PC, `python3 -c "from PIL import Image; Image.open('maps/<nom>.pgm').save('maps/<nom>.png')"`. Commiter ensemble le `.pgm`, le `.yaml` et le `.png`.
- Si la nouvelle carte remplace `hall_propre`, les lieux (`hall_lieux.yaml`, branche `autonome`) sont à refaire, et `demarrer_robot.sh` (variable `CARTE`) à adapter.
- Long couloir sans repères : rf2o peut se tromper sur la distance, aller lentement et refermer les boucles.

### Se localiser
- `tools/localiser.py` compare le lidar à toute la carte (pas 20 cm / 3°) et donne la position à AMCL. Score > 0,5 = bon ; 0,8–0,95 dans le hall en 10–15 s. Robot **immobile**.
- Après un changement de position du lidar ou de l'IMU : mettre à jour `fusion.launch.py` (`tools/reglages/mesurer_inclinaison_imu.py` pour l'IMU), puis relancer la fusion.

## Où on en est
_Dernière mise à jour : 2026-12-17_

**Fait pendant cette séance :**
- Nouveau câble USB-C pour le Pi sur batterie : **aucune sous-tension** (`0x0`) de toute la séance, 4,85 V au plus bas en roulant (contre ~4,80 V avec l'ancien), ~5,0 V au repos. Marge encore faible.
- Carte du 2ᵉ étage faite au clavier : **`esme_v1`** (brute + `_propre`, PNG) sur le Pi (`~/maps/`) et dans `maps/` (`reperer`). Provisoire : quelques passants restent en lignes noires. Sauvegarde SLAM dans `~/maps/esme_v1_reprise/`.
- ⚠ Incident : pendant une carto, le robot a continué seul et le clavier ne répondait plus (Pi injoignable en SSH, puis redémarré). Cause probable : `teleop_clavier` (sur le Pi) republie la dernière vitesse en boucle même sans touche reçue ; si le lien SSH/Wi-Fi gèle, le robot continue. Pas encore corrigé (choix de Ruben).
- Pi comparé à `autonome` (dd8cdb5) : il avait déjà le rangement de `tools/`, plus aucun ancien nom. Seule `site_telephone/page.html` était en retard → remplacée (boutons Professeurs et Projets Etudiants), service relancé, page OK (HTTP 200). Sauvegardes sur le Pi : `~/tools.avant`, `~/robot.service.avant`, `~/maps/hall_lieux.yaml.avant`.

**Prochaine étape :**
- Page et QR code vérifiés sur téléphone (OK) : supprimer les sauvegardes `.avant` du Pi. Enregistrer les lieux `Professeurs` et `Projets Etudiants` (`lieux.py ajouter`).
- Refaire la carte quand l'étage est vide : `cartographier.sh esme_v2`, puis tester `localiser.py` dessus, passer `CARTE` de `demarrer_robot.sh` sur la nouvelle carte et refaire les lieux (`lieux.py ajouter NOM`).
- En carto au clavier : rouler lentement, main près de l'arrêt d'urgence physique. Piste : arrêt auto du clavier sans touche depuis ~1 s (`teleop_clavier.py`, `Deplacer`).
- Ultrasons : brancher Trig (D21/D22/D23) en direct et Echo (D34/D35/D36) via un pont diviseur 1 kΩ / 2 kΩ, puis tester à 50 cm.
