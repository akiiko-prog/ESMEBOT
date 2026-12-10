"""Dessine la carte de Nav2 avec le lidar en direct (rouge) et le robot (bleu).
    python3 ~/robot_ws/src/robot_nav/tools/localisation/voir_carte_en_direct.py [/tmp/nav_view.png]
Si le rouge colle aux murs noirs, le robot est bien localise.
"""
import math
import struct
import sys
import time
import zlib

import rclpy
import tf2_ros
from nav_msgs.msg import OccupancyGrid
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, QoSProfile, ReliabilityPolicy, qos_profile_sensor_data
from sensor_msgs.msg import LaserScan

OUT = sys.argv[1] if len(sys.argv) > 1 else '/tmp/nav_view.png'


def yaw_of(q):
    return math.atan2(2 * (q.w * q.z + q.x * q.y), 1 - 2 * (q.y * q.y + q.z * q.z))


def main():
    rclpy.init()
    n = Node('vue_nav')
    st = {}
    q = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL,
                   reliability=ReliabilityPolicy.RELIABLE)
    n.create_subscription(OccupancyGrid, '/map', lambda m: st.__setitem__('map', m), q)
    n.create_subscription(LaserScan, '/scan', lambda m: st.__setitem__('scan', m), qos_profile_sensor_data)
    buf = tf2_ros.Buffer()
    tf2_ros.TransformListener(buf, n)
    t0, tl, tb = time.time(), None, None
    while time.time() - t0 < 15:
        rclpy.spin_once(n, timeout_sec=0.1)
        if 'map' in st and 'scan' in st:
            try:
                tl = buf.lookup_transform('map', 'base_laser', rclpy.time.Time())
                tb = buf.lookup_transform('map', 'base_link', rclpy.time.Time())
                break
            except Exception:
                pass
    m = st.get('map')
    if m is None:
        print('Pas de /map : Nav2 tourne-t-il ?')
        sys.exit(1)
    W, H, res = m.info.width, m.info.height, m.info.resolution
    ox, oy = m.info.origin.position.x, m.info.origin.position.y
    grey = (205, 205, 205)
    pix = [None] * H
    for y in range(H):
        row = m.data[y * W:(y + 1) * W]
        pix[H - 1 - y] = [grey if v < 0 else (255, 255, 255) if v < 20 else (0, 0, 0) if v > 65
                          else (150, 150, 150) for v in row]

    def put(x, y, c, r=0):
        i, j = int((x - ox) / res), H - 1 - int((y - oy) / res)
        for dx in range(-r, r + 1):
            for dy in range(-r, r + 1):
                if 0 <= i + dx < W and 0 <= j + dy < H:
                    pix[j + dy][i + dx] = c

    if tl:
        s, T = st['scan'], tl.transform
        th = yaw_of(T.rotation)
        for k, rg in enumerate(s.ranges):
            if s.range_min < rg < min(s.range_max, 12.0):
                a = s.angle_min + k * s.angle_increment
                lx, ly = rg * math.cos(a), rg * math.sin(a)
                put(T.translation.x + lx * math.cos(th) - ly * math.sin(th),
                    T.translation.y + lx * math.sin(th) + ly * math.cos(th), (230, 0, 0), 1)
        B = tb.transform
        bth = yaw_of(B.rotation)
        for d in range(16):
            put(B.translation.x + d * 0.05 * math.cos(bth), B.translation.y + d * 0.05 * math.sin(bth),
                (0, 90, 255), 1)
        put(B.translation.x, B.translation.y, (0, 90, 255), 4)
        print(f'Robot : x={B.translation.x:.2f} y={B.translation.y:.2f} cap={math.degrees(bth):.0f} deg')
    ys = [j for j in range(H) if any(p != grey for p in pix[j])]
    xs = [i for i in range(W) if any(pix[j][i] != grey for j in ys)]
    y0, y1, x0, x1 = max(0, ys[0] - 5), min(H, ys[-1] + 6), max(0, xs[0] - 5), min(W, xs[-1] + 6)
    sc = 2
    raw = b''.join(b'\x00' + b''.join(bytes(pix[j][i]) * sc for i in range(x0, x1))
                   for j in range(y0, y1) for _ in range(sc))

    def chunk(t, d):
        return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    with open(OUT, 'wb') as f:
        f.write(b'\x89PNG\r\n\x1a\n'
                + chunk(b'IHDR', struct.pack('>IIBBBBB', (x1 - x0) * sc, (y1 - y0) * sc, 8, 2, 0, 0, 0))
                + chunk(b'IDAT', zlib.compress(raw)) + chunk(b'IEND', b''))
    print('Image :', OUT)
    n.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()
