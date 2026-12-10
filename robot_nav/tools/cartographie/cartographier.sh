#!/bin/bash
# Lance une cartographie avec sauvegarde continue (reprise possible apres une coupure du Pi).
#   bash cartographier.sh etage2               # nouvelle carte
#   bash cartographier.sh etage2 --reprendre   # apres une coupure : robot IMMOBILE la ou il s'est arrete
# Arret : pkill -TERM -f '[c]artographie.launch' ; pkill -TERM -f '[s]auvegarde_continue.py'
# Journaux : /tmp/carto.log, /tmp/sauvegarde_continue.log
NOM=${1:?nom de la carte, ex. etage2}
ICI=$(dirname "$(readlink -f "$0")")
source ~/robot_env.sh

systemctl --user stop robot   # sinon noeuds en double (le service redemarre avec le Pi)
pkill -TERM -f '[s]auvegarde_continue.py'
# Arreter TOUT le groupe de l'ancienne cartographie (un pkill du seul "ros2 launch" laisse
# parfois base_node / scan_normalizer orphelins : deux base_node se disputent alors l'ESP32)
for p in $(pgrep -f '[c]artographie.launch'); do kill -INT -- -"$(ps -o pgid= -p "$p" | tr -d ' ')" 2>/dev/null; done
NOEUDS='lib/[s]lam_toolbox/|robot_base/[b]ase_node|robot_base/[s]can_normalizer|lib/robot_localization/[e]kf_node|[r]f2o_laser_odometry_node|lib/foxglove_bridge/[f]oxglove_bridge'
for i in $(seq 1 15); do pgrep -f "$NOEUDS" > /dev/null || break; sleep 1; done
pkill -KILL -f "$NOEUDS" 2>/dev/null; sleep 1

nohup setsid ros2 launch robot_nav cartographie.launch.py > /tmp/carto.log 2>&1 < /dev/null &
echo "Cartographie lancee, attente de slam_toolbox..."
for i in $(seq 1 60); do grep -q "Registering sensor" /tmp/carto.log && break; sleep 1; done

if [ "$2" = "--reprendre" ]; then
    python3 "$ICI/reprendre_cartographie.py" "$NOM" || exit 1
elif [ -d ~/maps/${NOM}_reprise ]; then
    # Nouvelle carte : on met l'ancienne sauvegarde de cote, sans l'effacer
    mv ~/maps/${NOM}_reprise ~/maps/${NOM}_reprise_$(date +%H%M%S)
fi

nohup setsid python3 -u "$ICI/sauvegarde_continue.py" "$NOM" > /tmp/sauvegarde_continue.log 2>&1 < /dev/null &
echo "Sauvegarde continue lancee (~/maps/${NOM}_reprise)."
