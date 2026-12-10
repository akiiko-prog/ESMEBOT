"""Demo : un parcours d'environ 5 m avec des virages doux, a partir de la position actuelle.
    python3 demo_parcours.py verifier [image.png]   -> choisit le parcours, le dessine, n'envoie RIEN
    python3 demo_parcours.py go                     -> envoie le dernier parcours verifie a Nav2
Le parcours est une suite de troncons (distance, virage). Plusieurs variantes sont essayees
sur le costmap de Nav2 ; on garde celle qui passe le plus loin des obstacles.
Le robot ne bouge que si le clavier est en mode AUTO (touche a). Ctrl-C annule.
"""
import json
import math
import struct
import sys
import time
import zlib

import rclpy
import tf2_ros
from geometry_msgs.msg import PoseStamped
from nav2_msgs.action import NavigateThroughPoses
from nav_msgs.msg import OccupancyGrid
from rclpy.action import ActionClient
from rclpy.qos import DurabilityPolicy, QoSProfile, ReliabilityPolicy

ROUTE_FILE = '/tmp/demo_parcours.json'
VIRAGE_MAX = 40.0  # degres
# Variantes : (distance m, virage deg avant le troncon). Total ~5 m.
VARIANTES = {
    'tout droit': [(5.0, 0)],
    'gauche puis droite': [(1.5, 0), (1.7, 35), (1.8, -35)],
    'droite puis gauche': [(1.5, 0), (1.7, -35), (1.8, 35)],
    'gauche douce': [(1.5, 0), (1.7, 30), (1.8, 30)],
    'droite douce': [(1.5, 0), (1.7, -30), (1.8, -30)],
    'S large': [(1.0, 0), (1.3, 35), (1.4, -35), (1.3, -35)],
    'S large inverse': [(1.0, 0), (1.3, -35), (1.4, 35), (1.3, 35)],
}


def yaw_of(q):
    return math.atan2(2 * (q.w * q.z + q.x * q.y), 1 - 2 * (q.y * q.y + q.z * q.z))


def construire(x, y, th, troncons):
    pts = [(x, y, th)]
    for d, v in troncons:
        assert abs(v) <= VIRAGE_MAX
        th += math.radians(v)
        x, y = x + d * math.cos(th), y + d * math.sin(th)
        pts.append((x, y, th))
    return pts


def cout_max(cm, pts):
    W, H, r = cm.info.width, cm.info.height, cm.info.resolution
    ox, oy = cm.info.origin.position.x, cm.info.origin.position.y
    worst = 0
    for (x0, y0, _), (x1, y1, _) in zip(pts, pts[1:]):
        n = max(1, int(math.hypot(x1 - x0, y1 - y0) / 0.05))
        for k in range(n + 1):
            x, y = x0 + (x1 - x0) * k / n, y0 + (y1 - y0) * k / n
            i, j = int((x - ox) / r), int((y - oy) / r)
            if not (0 <= i < W and 0 <= j < H):
                return 255
            c = cm.data[j * W + i]
            worst = max(worst, 255 if c < 0 else c)
    return worst


def dessiner(cm, pts, out):
    W, H, r = cm.info.width, cm.info.height, cm.info.resolution
    ox, oy = cm.info.origin.position.x, cm.info.origin.position.y

    def col(v):
        if v < 0:
            return (205, 205, 205)
        if v >= 99:
            return (60, 60, 60) if v >= 100 else (150, 120, 190)
        return (255, 255 - 2 * v, 255 - 2 * v) if v else (255, 255, 255)
    pix = [[col(cm.data[(H - 1 - y) * W + x]) for x in range(W)] for y in range(H)]

    def put(x, y, c, rad=1):
        i, j = int((x - ox) / r), H - 1 - int((y - oy) / r)
        for dx in range(-rad, rad + 1):
            for dy in range(-rad, rad + 1):
                if 0 <= i + dx < W and 0 <= j + dy < H:
                    pix[j + dy][i + dx] = c
    for (x0, y0, _), (x1, y1, _) in zip(pts, pts[1:]):
        n = max(1, int(math.hypot(x1 - x0, y1 - y0) / 0.03))
        for k in range(n + 1):
            put(x0 + (x1 - x0) * k / n, y0 + (y1 - y0) * k / n, (0, 170, 0))
    for x, y, _ in pts[1:]:
        put(x, y, (0, 120, 0), 3)
    x, y, th = pts[0]
    for d in range(14):
        put(x + d * 0.05 * math.cos(th), y + d * 0.05 * math.sin(th), (0, 90, 255))
    put(x, y, (0, 90, 255), 4)
    ys = [j for j in range(H) if any(p != (205, 205, 205) for p in pix[j])]
    xs = [i for i in range(W) if any(pix[j][i] != (205, 205, 205) for j in ys)]
    y0, y1, x0, x1 = max(0, ys[0] - 5), min(H, ys[-1] + 6), max(0, xs[0] - 5), min(W, xs[-1] + 6)
    sc = 2
    raw = b''.join(b'\x00' + b''.join(bytes(pix[j][i]) * sc for i in range(x0, x1))
                   for j in range(y0, y1) for _ in range(sc))

    def ch(t, d):
        return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    with open(out, 'wb') as f:
        f.write(b'\x89PNG\r\n\x1a\n'
                + ch(b'IHDR', struct.pack('>IIBBBBB', (x1 - x0) * sc, (y1 - y0) * sc, 8, 2, 0, 0, 0))
                + ch(b'IDAT', zlib.compress(raw)) + ch(b'IEND', b''))


def verifier(n, out):
    st = {}
    q = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL,
                   reliability=ReliabilityPolicy.RELIABLE)
    n.create_subscription(OccupancyGrid, '/global_costmap/costmap', lambda m: st.__setitem__('c', m), q)
    buf = tf2_ros.Buffer()
    tf2_ros.TransformListener(buf, n)
    pose, t = None, time.time()
    while time.time() - t < 15 and (pose is None or 'c' not in st):
        rclpy.spin_once(n, timeout_sec=0.1)
        try:
            pose = buf.lookup_transform('map', 'base_link', rclpy.time.Time()).transform
        except Exception:
            pass
    if pose is None or 'c' not in st:
        print('Pas de position ou de costmap : Nav2 tourne-t-il ?')
        sys.exit(1)
    x, y, th = pose.translation.x, pose.translation.y, yaw_of(pose.rotation)
    print(f'Robot : x={x:.2f} y={y:.2f} cap={math.degrees(th):.0f} deg')
    res = []
    for nom, tr in VARIANTES.items():
        pts = construire(x, y, th, tr)
        c = cout_max(st['c'], pts)
        res.append((c, nom, pts))
        print(f'  {nom:20s} cout max {c:3d}  ' + ('LIBRE' if c < 99 else 'bloque'))
    # A egalite, on prefere une variante AVEC virages (c'est une demo), dans l'ordre du dict
    ordre = list(VARIANTES)
    res.sort(key=lambda r: (r[0], r[1] == 'tout droit', ordre.index(r[1])))
    c, nom, pts = res[0]
    if c >= 99:
        print('Aucune variante libre ici : deplace le robot vers un endroit plus degage.')
        sys.exit(1)
    dessiner(st['c'], pts, out)
    with open(ROUTE_FILE, 'w') as f:
        json.dump({'nom': nom, 'points': pts[1:], 'depart': pts[0], 'stamp': time.time()}, f)
    print(f'Parcours retenu : {nom} (cout max {c}) -> image {out}')


def go(n):
    try:
        r = json.load(open(ROUTE_FILE))
    except OSError:
        print('Lance d\'abord : demo_parcours.py verifier')
        sys.exit(1)
    if time.time() - r['stamp'] > 600:
        print('Parcours verifie il y a plus de 10 min : relance verifier.')
        sys.exit(1)
    buf = tf2_ros.Buffer()
    tf2_ros.TransformListener(buf, n)
    pose, t = None, time.time()
    while time.time() - t < 10 and pose is None:
        rclpy.spin_once(n, timeout_sec=0.1)
        try:
            pose = buf.lookup_transform('map', 'base_link', rclpy.time.Time()).transform
        except Exception:
            pass
    x0, y0, _ = r['depart']
    if pose is None or math.hypot(pose.translation.x - x0, pose.translation.y - y0) > 0.3:
        print('Le robot a bouge depuis la verification : relance verifier.')
        sys.exit(1)
    goal = NavigateThroughPoses.Goal()
    for x, y, th in r['points']:
        p = PoseStamped()
        p.header.frame_id = 'map'
        p.header.stamp = n.get_clock().now().to_msg()
        p.pose.position.x, p.pose.position.y = x, y
        p.pose.orientation.z, p.pose.orientation.w = math.sin(th / 2), math.cos(th / 2)
        goal.poses.append(p)
    ac = ActionClient(n, NavigateThroughPoses, 'navigate_through_poses')
    if not ac.wait_for_server(timeout_sec=10):
        print('Nav2 ne repond pas (navigate_through_poses).')
        sys.exit(1)
    last = [-2]

    def fb(m):
        f = m.feedback
        if f.navigation_time.sec - last[0] >= 2:
            last[0] = f.navigation_time.sec
            print(f'  {f.navigation_time.sec:3d} s  reste {f.distance_remaining:5.2f} m  '
                  f'points restants {f.number_of_poses_remaining}  recuperations {f.number_of_recoveries}')
    fut = ac.send_goal_async(goal, feedback_callback=fb)
    rclpy.spin_until_future_complete(n, fut)
    h = fut.result()
    if not h.accepted:
        print('Parcours refuse par Nav2.')
        sys.exit(1)
    print(f"Parcours '{r['nom']}' accepte. Ctrl-C pour annuler.")
    res = h.get_result_async()
    try:
        rclpy.spin_until_future_complete(n, res)
        print('Resultat :', {4: 'ARRIVE', 5: 'ANNULE', 6: 'ECHEC'}.get(res.result().status, res.result().status))
    except KeyboardInterrupt:
        rclpy.spin_until_future_complete(n, h.cancel_goal_async(), timeout_sec=3)
        print('\nParcours annule.')


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in ('verifier', 'go'):
        print(__doc__)
        sys.exit(1)
    rclpy.init()
    n = rclpy.create_node('demo_parcours')
    if sys.argv[1] == 'verifier':
        verifier(n, sys.argv[2] if len(sys.argv) > 2 else '/tmp/demo_parcours.png')
    else:
        go(n)
    n.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()
