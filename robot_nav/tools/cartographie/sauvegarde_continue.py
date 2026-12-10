#!/usr/bin/env python3
"""Sauvegarde la cartographie en continu, pour pouvoir la reprendre apres une coupure du Pi.

A lancer pendant que cartographie.launch.py tourne (cartographier.sh le fait) :
    python3 sauvegarde_continue.py etage2

Tout va dans ~/maps/<nom>_reprise/ :
  - position.json   position du robot sur la carte, toutes les 0,5 s. Quand le Pi se coupe,
                    les moteurs s'arretent : le robot est encore la ou dit ce fichier.
  - slam_a / slam_b etat complet du SLAM (.posegraph + .data), toutes les 20 s, en alternance :
                    si le Pi se coupe pendant une ecriture, l'autre copie reste bonne.
  - etat.json       quelle copie (a ou b) est la derniere complete.
  - carte_a / carte_b  image de la carte (.pgm + .yaml), toutes les 60 s, pour la regarder.
Reprendre apres une coupure : reprendre_cartographie.py (ou cartographier.sh <nom> --reprendre).
"""
import json
import math
import os
import signal
import subprocess
import sys
import time

import rclpy
from rclpy.node import Node
from slam_toolbox.srv import SerializePoseGraph
from tf2_ros import Buffer, TransformListener

PERIODE_POSITION = 0.5   # s
PERIODE_SLAM = 20.0      # s
PERIODE_IMAGE = 60.0     # s

continuer = True


def arreter(*_):
    global continuer
    continuer = False


def ecrire_json(chemin, donnees):
    """Ecriture sure : fichier temporaire, vidage sur la carte SD, puis renommage."""
    tmp = chemin + '.tmp'
    with open(tmp, 'w') as f:
        json.dump(donnees, f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, chemin)


def log(texte):
    print(time.strftime('%H:%M:%S ') + texte, flush=True)


class Sauvegarde(Node):
    def __init__(self, dossier):
        super().__init__('sauvegarde_continue')
        self.dossier = dossier
        self.tf = Buffer()
        TransformListener(self.tf, self)
        self.client = self.create_client(SerializePoseGraph, '/slam_toolbox/serialize_map')
        etat = os.path.join(dossier, 'etat.json')
        # Continuer l'alternance : ecrire d'abord dans la copie qui N'EST PAS la derniere bonne
        self.slot = 'a'
        if os.path.exists(etat):
            with open(etat) as f:
                self.slot = 'b' if json.load(f).get('slot') == 'a' else 'a'
        self.image_slot = 'a'
        self.image_proc = None

    def position(self):
        try:
            t = self.tf.lookup_transform('map', 'base_link', rclpy.time.Time()).transform
        except Exception:
            return None
        q = t.rotation
        cap = math.atan2(2 * (q.w * q.z + q.x * q.y), 1 - 2 * (q.y * q.y + q.z * q.z))
        return {'x': t.translation.x, 'y': t.translation.y, 'theta': cap, 'heure': time.time()}

    def sauver_position(self):
        p = self.position()
        if p:
            ecrire_json(os.path.join(self.dossier, 'position.json'), p)
        return p

    def sauver_slam(self):
        if not self.client.service_is_ready():
            log('slam_toolbox pas pret, sauvegarde du SLAM reportee')
            return
        base = os.path.join(self.dossier, f'slam_{self.slot}')
        futur = self.client.call_async(SerializePoseGraph.Request(filename=base))
        fin = time.time() + 15
        while continuer and not futur.done() and time.time() < fin:
            rclpy.spin_once(self, timeout_sec=0.1)
        ok = (futur.done() and futur.result() is not None
              and futur.result().result == SerializePoseGraph.Response.RESULT_SUCCESS
              and os.path.exists(base + '.posegraph') and os.path.exists(base + '.data'))
        if not ok:
            log(f'ECHEC sauvegarde du SLAM ({self.slot})')
            return
        os.sync()  # tout ecrire sur la carte SD avant de designer cette copie comme la bonne
        ecrire_json(os.path.join(self.dossier, 'etat.json'),
                    {'slot': self.slot, 'heure': time.strftime('%H:%M:%S')})
        log(f'SLAM sauvegarde (copie {self.slot})')
        self.slot = 'b' if self.slot == 'a' else 'a'

    def sauver_image(self):
        if self.image_proc and self.image_proc.poll() is None:
            return  # la precedente n'est pas finie
        base = os.path.join(self.dossier, f'carte_{self.image_slot}')
        self.image_proc = subprocess.Popen(
            ['ros2', 'run', 'nav2_map_server', 'map_saver_cli', '-f', base,
             '--ros-args', '-p', 'save_map_timeout:=20.0'],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.image_slot = 'b' if self.image_slot == 'a' else 'a'


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    dossier = os.path.expanduser(f'~/maps/{sys.argv[1]}_reprise')
    os.makedirs(dossier, exist_ok=True)
    signal.signal(signal.SIGTERM, arreter)
    signal.signal(signal.SIGINT, arreter)

    rclpy.init()
    n = Sauvegarde(dossier)
    log(f'Sauvegarde continue dans {dossier}')
    t_slam = t_image = time.time()
    t_pos = 0.0
    position_vue = False
    while continuer:
        rclpy.spin_once(n, timeout_sec=0.05)
        now = time.time()
        if now - t_pos >= PERIODE_POSITION:
            t_pos = now
            if n.sauver_position() and not position_vue:
                position_vue = True
                log('Position du robot recue, enregistree toutes les 0,5 s')
        if now - t_slam >= PERIODE_SLAM:
            t_slam = now
            n.sauver_slam()
        if now - t_image >= PERIODE_IMAGE:
            t_image = now
            n.sauver_image()
    log('Arret de la sauvegarde continue')
    n.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()
