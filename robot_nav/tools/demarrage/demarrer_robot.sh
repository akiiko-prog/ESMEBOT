#!/bin/bash
# Demarrage automatique du robot guide : lance par le service utilisateur robot.service
# (~/.config/systemd/user/robot.service), au branchement du Pi.
#   1. Nav2 sur la carte du 2e etage esme_v2 (+ fusion IMU/lidar, base_node, Foxglove)
#   2. l'interface web (QR code) sur le port 8080, avec les lieux de cette carte
#   3. la localisation automatique du robot sur la carte
# Le robot demarre BLOQUE : il ne roule qu'apres ON sur l'interface.
# Commandes (sans sudo) :
#   systemctl --user stop robot      # tout arreter (avant une carto, des tests a la main...)
#   systemctl --user start robot     # relancer
#   systemctl --user status robot    # etat
#   journalctl --user -u robot -f    # messages
# Logs : /tmp/nav_hall.log, /tmp/interface_web.log, /tmp/localisation.log
source /home/ruben/robot_env.sh
CARTE=${CARTE:-/home/ruben/maps/esme_v2_propre.yaml}
# Lieux de la carte : esme_v2_propre.yaml -> ~/maps/esme_v2_lieux.yaml (hall_propre -> hall_lieux)
NOM_CARTE=$(basename "$CARTE" .yaml)
NOM_CARTE=${NOM_CARTE%_propre}
OUTILS=/home/ruben/robot_ws/src/robot_nav/tools

# "en cours" des le debut : l'interface refuse les destinations tant que ce n'est pas fini
echo "Localisation..." > /tmp/localisation.log
python3 -u "$OUTILS/site_telephone/serveur.py" --carte "$NOM_CARTE" > /tmp/interface_web.log 2>&1 &
WEB=$!
NAV=
trap 'kill -TERM $NAV $WEB 2>/dev/null; wait; exit 0' TERM INT

# Attendre que l'horloge soit a l'heure (NTP) AVANT de lancer la navigation.
# Le Pi n'a pas de pile pour son horloge : il demarre avec quelques minutes de retard,
# puis l'heure saute d'un coup quand le Wi-Fi la corrige. Si ROS tourne deja, l'odometrie
# voit 4-5 min passer entre deux scans et la position part a des centaines de metres
# (08/12). 120 s maximum : sans reseau, on demarre quand meme.
for _ in $(seq 1 120); do
    [ "$(timedatectl show -p NTPSynchronized --value 2>/dev/null)" = "yes" ] && break
    sleep 1
done
echo "Horloge synchronisee : $(timedatectl show -p NTPSynchronized --value 2>/dev/null)"

ros2 launch robot_nav navigation.launch.py base:=true map:="$CARTE" > /tmp/nav_hall.log 2>&1 &
NAV=$!

# Attendre que Nav2 soit pret (AMCL actif), 90 s maximum
for _ in $(seq 1 90); do
    grep -q "lifecycle_manager_navigation.*Managed nodes are active" /tmp/nav_hall.log 2>/dev/null && break
    sleep 1
done
sleep 3
echo "Localisation..." > /tmp/localisation.log
for essai in 1 2 3; do
    if timeout 90 python3 -u "$OUTILS/localiser.py" > /tmp/localisation.tmp 2>&1 \
            && grep -q "Position envoyee" /tmp/localisation.tmp; then
        mv /tmp/localisation.tmp /tmp/localisation.log
        break
    fi
    echo "essai $essai rate" >> /tmp/localisation.log
    sleep 5
done
grep -q "Position envoyee" /tmp/localisation.log || echo "ECHEC de la localisation" >> /tmp/localisation.log
cat /tmp/localisation.log

# Si Nav2 ou l'interface s'arrete, on arrete tout : systemd relance l'ensemble
wait -n $NAV $WEB
echo "Un processus s'est arrete : relance complete"
kill -TERM $NAV $WEB 2>/dev/null
wait
exit 1
