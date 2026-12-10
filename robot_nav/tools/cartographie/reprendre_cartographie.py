#!/usr/bin/env python3
"""Reprend une cartographie apres une coupure du Pi, a partir de sauvegarde_continue.py.

A lancer juste apres cartographie.launch.py, ROBOT IMMOBILE la ou il s'est arrete
(cartographier.sh <nom> --reprendre le fait) :
    python3 reprendre_cartographie.py etage2

Recharge la derniere copie complete du SLAM (~/maps/<nom>_reprise/slam_a ou slam_b)
et y place le robot a sa derniere position connue (position.json).
"""
import json
import os
import sys
import time

import rclpy
from geometry_msgs.msg import Pose2D
from rclpy.node import Node
from slam_toolbox.srv import DeserializePoseGraph


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    dossier = os.path.expanduser(f'~/maps/{sys.argv[1]}_reprise')
    try:
        with open(os.path.join(dossier, 'etat.json')) as f:
            etat = json.load(f)
        with open(os.path.join(dossier, 'position.json')) as f:
            pos = json.load(f)
    except (OSError, ValueError) as e:
        print(f'Rien a reprendre dans {dossier} ({e})')
        sys.exit(1)
    base = os.path.join(dossier, f"slam_{etat['slot']}")
    age = time.time() - pos['heure']
    print(f"Copie du SLAM : {etat['slot']} (sauvegardee a {etat['heure']})")
    print(f"Derniere position : x={pos['x']:.2f} y={pos['y']:.2f} "
          f"cap={pos['theta'] * 57.2958:.0f} deg (il y a {age / 60:.0f} min)")

    rclpy.init()
    n = Node('reprendre_cartographie')
    client = n.create_client(DeserializePoseGraph, '/slam_toolbox/deserialize_map')
    if not client.wait_for_service(timeout_sec=30.0):
        print('slam_toolbox ne repond pas : cartographie.launch.py est-il lance ?')
        sys.exit(1)
    req = DeserializePoseGraph.Request()
    req.filename = base
    req.match_type = DeserializePoseGraph.Request.START_AT_GIVEN_POSE
    req.initial_pose = Pose2D(x=float(pos['x']), y=float(pos['y']), theta=float(pos['theta']))
    futur = client.call_async(req)
    rclpy.spin_until_future_complete(n, futur, timeout_sec=60.0)
    if futur.done() and futur.result() is not None:
        print('Cartographie reprise : verifier dans Foxglove que le lidar colle aux murs.')
    else:
        print('ECHEC de la reprise')
        sys.exit(1)
    n.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()
