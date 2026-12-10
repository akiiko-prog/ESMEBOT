"""Lieux nommes sur la carte, et trajets de lieu en lieu avec Nav2.
    python3 lieux.py ajouter accueil      -> enregistre la position ACTUELLE du robot sous ce nom
    python3 lieux.py liste                -> affiche les lieux enregistres
    python3 lieux.py retirer accueil      -> oublie un lieu
    python3 lieux.py aller salle_101      -> va au lieu
    python3 lieux.py aller accueil salle_101
                                          -> va a accueil puis a salle_101 ("de la a la") ;
                                             un lieu ou le robot est deja (< 0,5 m) est saute
Option --carte NOM (defaut hall) : les lieux sont dans ~/maps/NOM_lieux.yaml.
Les lieux ne valent que pour la carte sur laquelle ils ont ete enregistres.
Le robot ne bouge que si le terminal clavier est en mode AUTO (touche a). Ctrl-C annule.
"""
import math
import os
import sys
import time

import rclpy
import tf2_ros
import yaml
from geometry_msgs.msg import PoseStamped
from nav2_msgs.action import NavigateToPose
from rclpy.action import ActionClient

DEJA_LA = 0.5  # m : un lieu plus proche que ca est considere comme atteint
STATUS = {4: 'ARRIVE', 5: 'ANNULE', 6: 'ECHEC (chemin impossible ou robot bloque)'}


def yaw_of(q):
    return math.atan2(2 * (q.w * q.z + q.x * q.y), 1 - 2 * (q.y * q.y + q.z * q.z))


def fichier(carte):
    return os.path.expanduser(f'~/maps/{carte}_lieux.yaml')


def charger(carte):
    try:
        with open(fichier(carte)) as f:
            return yaml.safe_load(f) or {}
    except OSError:
        return {}


def sauver(carte, lieux):
    with open(fichier(carte), 'w') as f:
        yaml.safe_dump(lieux, f, sort_keys=True)


def position(n, attente=10.0):
    buf = tf2_ros.Buffer()
    tf2_ros.TransformListener(buf, n)
    t = time.time()
    while time.time() - t < attente:
        rclpy.spin_once(n, timeout_sec=0.1)
        try:
            p = buf.lookup_transform('map', 'base_link', rclpy.time.Time()).transform
            return p.translation.x, p.translation.y, yaw_of(p.rotation)
        except Exception:
            pass
    return None


def aller_a(n, ac, nom, x, y, th):
    goal = NavigateToPose.Goal()
    goal.pose = PoseStamped()
    goal.pose.header.frame_id = 'map'
    goal.pose.header.stamp = n.get_clock().now().to_msg()
    goal.pose.pose.position.x, goal.pose.pose.position.y = x, y
    goal.pose.pose.orientation.z, goal.pose.pose.orientation.w = math.sin(th / 2), math.cos(th / 2)
    last = [-2]

    def fb(m):
        f = m.feedback
        if f.navigation_time.sec - last[0] >= 2:
            last[0] = f.navigation_time.sec
            print(f'  {f.navigation_time.sec:3d} s   reste {f.distance_remaining:5.2f} m   '
                  f'recuperations {f.number_of_recoveries}')
    fut = ac.send_goal_async(goal, feedback_callback=fb)
    rclpy.spin_until_future_complete(n, fut)
    h = fut.result()
    if h is None or not h.accepted:
        print(f'{nom} : but refuse par Nav2.')
        return False
    print(f'-> {nom} (x={x:.2f} y={y:.2f}) : en route. Ctrl-C pour annuler.')
    res = h.get_result_async()
    try:
        rclpy.spin_until_future_complete(n, res)
    except KeyboardInterrupt:
        rclpy.spin_until_future_complete(n, h.cancel_goal_async(), timeout_sec=3)
        print('\nTrajet annule.')
        return False
    r = res.result()
    status = r.status if r is not None else None
    print(f'{nom} :', STATUS.get(status, status))
    return status == 4


def main():
    a = sys.argv[1:]
    carte = 'hall'
    if '--carte' in a:
        i = a.index('--carte')
        carte = a[i + 1]
        del a[i:i + 2]
    if not a or a[0] not in ('ajouter', 'liste', 'retirer', 'aller') \
            or (a[0] in ('ajouter', 'retirer') and len(a) != 2) or (a[0] == 'aller' and len(a) < 2):
        print(__doc__)
        sys.exit(1)
    lieux = charger(carte)

    if a[0] == 'liste':
        if not lieux:
            print(f'Aucun lieu enregistre ({fichier(carte)}).')
        for nom, p in sorted(lieux.items()):
            print(f'  {nom:20s} x={p["x"]:6.2f}  y={p["y"]:6.2f}  cap={p["cap"]:4.0f} deg')
        return
    if a[0] == 'retirer':
        if a[1] not in lieux:
            print(f'Lieu inconnu : {a[1]}')
            sys.exit(1)
        del lieux[a[1]]
        sauver(carte, lieux)
        print(f'{a[1]} retire.')
        return
    if a[0] == 'aller':
        inconnus = [nom for nom in a[1:] if nom not in lieux]
        if inconnus:
            print('Lieu(x) inconnu(s) :', ', '.join(inconnus), '| connus :', ', '.join(sorted(lieux)))
            sys.exit(1)

    rclpy.init()
    n = rclpy.create_node('lieux')
    pose = position(n)
    if pose is None:
        print('Position du robot inconnue (map -> base_link) : Nav2 ou la cartographie tourne-t-il ?')
        sys.exit(1)
    rx, ry, rth = pose

    if a[0] == 'ajouter':
        lieux[a[1]] = {'x': round(rx, 3), 'y': round(ry, 3), 'cap': round(math.degrees(rth), 1)}
        sauver(carte, lieux)
        print(f'{a[1]} enregistre : x={rx:.2f} y={ry:.2f} cap={math.degrees(rth):.0f} deg '
              f'-> {fichier(carte)}')
    else:
        ac = ActionClient(n, NavigateToPose, 'navigate_to_pose')
        if not ac.wait_for_server(timeout_sec=10):
            print('Nav2 ne repond pas (navigate_to_pose).')
            sys.exit(1)
        for nom in a[1:]:
            p = lieux[nom]
            if math.hypot(p['x'] - rx, p['y'] - ry) < DEJA_LA:
                print(f'{nom} : deja la, on passe.')
                continue
            if not aller_a(n, ac, nom, p['x'], p['y'], math.radians(p['cap'])):
                break
            rx, ry = p['x'], p['y']
    n.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()
