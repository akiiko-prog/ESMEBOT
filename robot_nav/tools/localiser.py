"""Retrouve la position du robot sur la carte en comparant le lidar aux murs,
puis la donne a AMCL (/initialpose). A lancer quand Nav2 tourne :
    python3 ~/robot_ws/src/robot_nav/tools/localiser.py
Recherche sur toute la zone libre de la carte, toutes orientations.
"""
import math
import sys
import time

import numpy as np
import rclpy
import tf2_ros
from geometry_msgs.msg import PoseWithCovarianceStamped
from nav_msgs.msg import OccupancyGrid
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, QoSProfile, ReliabilityPolicy, qos_profile_sensor_data
from sensor_msgs.msg import LaserScan


def yaw_of(q):
    return math.atan2(2 * (q.w * q.z + q.x * q.y), 1 - 2 * (q.y * q.y + q.z * q.z))


def likelihood_field(occ, res, sigma=0.08, rmax=5):
    """1.0 sur les murs, decroissance gaussienne autour (jusqu'a rmax cellules)."""
    f = occ.astype(np.float32)
    cur = occ.copy()
    for r in range(1, rmax + 1):
        dil = cur.copy()
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                dil |= np.roll(np.roll(cur, dy, 0), dx, 1)
        cur = dil
        f = np.maximum(f, cur * math.exp(-((r * res) ** 2) / (2 * sigma ** 2)))
    return f


def score(field, pts, cands, th, ox, oy, res):
    c, s = math.cos(th), math.sin(th)
    px = c * pts[0] - s * pts[1]
    py = s * pts[0] + c * pts[1]
    i = ((cands[:, 0:1] + px[None, :] - ox) / res).astype(np.int32)
    j = ((cands[:, 1:2] + py[None, :] - oy) / res).astype(np.int32)
    h, w = field.shape
    ok = (i >= 0) & (i < w) & (j >= 0) & (j < h)
    v = np.zeros(i.shape, np.float32)
    v[ok] = field[j[ok], i[ok]]
    return v.mean(axis=1)


def main():
    rclpy.init()
    n = Node('localiser')
    st = {}
    q = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL,
                   reliability=ReliabilityPolicy.RELIABLE)
    n.create_subscription(OccupancyGrid, '/map', lambda m: st.__setitem__('map', m), q)
    n.create_subscription(LaserScan, '/scan', lambda m: st.__setitem__('scan', m), qos_profile_sensor_data)
    pub = n.create_publisher(PoseWithCovarianceStamped, '/initialpose', 10)
    buf = tf2_ros.Buffer()
    tf2_ros.TransformListener(buf, n)

    t0 = time.time()
    laser = None
    while time.time() - t0 < 15 and (laser is None or 'map' not in st or 'scan' not in st):
        rclpy.spin_once(n, timeout_sec=0.1)
        if laser is None:
            try:
                laser = buf.lookup_transform('base_link', 'base_laser', rclpy.time.Time())
            except Exception:
                pass
    if 'map' not in st or 'scan' not in st or laser is None:
        print('Il manque /map, /scan ou le repere du lidar : Nav2 tourne-t-il ?')
        sys.exit(1)

    m = st['map']
    res, ox, oy = m.info.resolution, m.info.origin.position.x, m.info.origin.position.y
    grid = np.array(m.data, dtype=np.int16).reshape(m.info.height, m.info.width)
    field = likelihood_field(grid > 65, res)

    # Points lidar dans le repere du robot
    s = st['scan']
    lt, lth = laser.transform.translation, yaw_of(laser.transform.rotation)
    a = s.angle_min + np.arange(len(s.ranges)) * s.angle_increment
    r = np.array(s.ranges, dtype=np.float32)
    keep = np.isfinite(r) & (r > 0.15) & (r < 10.0)
    lx, ly = r[keep] * np.cos(a[keep]), r[keep] * np.sin(a[keep])
    pts = np.vstack([lt.x + math.cos(lth) * lx - math.sin(lth) * ly,
                     lt.y + math.sin(lth) * lx + math.cos(lth) * ly])

    # 1) Recherche grossiere : cellules libres tous les 20 cm, 3 deg, 1 point sur 2
    free_j, free_i = np.nonzero((grid >= 0) & (grid < 20))
    step = max(1, int(round(0.2 / res)))
    sel = (free_i % step == 0) & (free_j % step == 0)
    cands = np.stack([ox + (free_i[sel] + 0.5) * res, oy + (free_j[sel] + 0.5) * res], axis=1)
    coarse = pts[:, ::2]
    best = []
    for th in np.radians(np.arange(0, 360, 3)):
        sc = score(field, coarse, cands, th, ox, oy, res)
        k = int(np.argmax(sc))
        best.append((sc[k], cands[k, 0], cands[k, 1], th))
    best.sort(reverse=True)

    # 2) Affinage des 8 meilleurs : +-25 cm tous les 5 cm, +-4 deg tous les 1 deg, tous les points
    top = None
    for _, x0, y0, th0 in best[:8]:
        g = np.arange(-0.25, 0.2501, 0.05)
        cands = np.array([(x0 + dx, y0 + dy) for dx in g for dy in g])
        for th in th0 + np.radians(np.arange(-4, 4.01, 1)):
            sc = score(field, pts, cands, th, ox, oy, res)
            k = int(np.argmax(sc))
            if top is None or sc[k] > top[0]:
                top = (float(sc[k]), cands[k, 0], cands[k, 1], float(th))

    sc, x, y, th = top
    second = best[1][0] if len(best) > 1 else 0
    print(f'Position trouvee : x={x:.2f} m  y={y:.2f} m  cap={math.degrees(th) % 360:.0f} deg'
          f'   (score {sc:.2f}, 1.0 = parfait ; >0.5 = bon)')
    if sc < 0.35:
        print('Score faible : la position est douteuse (carte ou environnement trop differents).')

    msg = PoseWithCovarianceStamped()
    msg.header.frame_id = 'map'
    msg.header.stamp = n.get_clock().now().to_msg()
    msg.pose.pose.position.x, msg.pose.pose.position.y = float(x), float(y)
    msg.pose.pose.orientation.z, msg.pose.pose.orientation.w = math.sin(th / 2), math.cos(th / 2)
    cov = [0.0] * 36
    cov[0] = cov[7] = 0.15 ** 2
    cov[35] = math.radians(6) ** 2
    msg.pose.covariance = cov
    for _ in range(3):
        pub.publish(msg)
        rclpy.spin_once(n, timeout_sec=0.2)
    print('Position envoyee a AMCL (/initialpose).')
    n.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()
