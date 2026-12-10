"""Test d'equilibrage : 0,15 m/s tout droit pendant 8 s, mesure de la rotation parasite.
    python3 tester_ligne_droite.py <balance_actuelle>
"""
import math
import sys
import time

import rclpy
import tf2_ros
from geometry_msgs.msg import Twist
from nav_msgs.msg import Odometry
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import LaserScan

V, T, TRACK = 0.15, 8.0, 0.55
B0 = float(sys.argv[1])
rclpy.init()
n = rclpy.create_node('test_droit')
s = {'tel': 0.0}


def yaw(m):
    q = m.pose.pose.orientation
    return math.atan2(2 * (q.w * q.z + q.x * q.y), 1 - 2 * (q.y * q.y + q.z * q.z))


n.create_subscription(Odometry, '/odometry/filtered', lambda m: s.__setitem__('ekf', m), 10)
n.create_subscription(Odometry, '/odom_rf2o', lambda m: s.__setitem__('rf', m), 10)
n.create_subscription(Twist, '/cmd_vel_teleop', lambda m: s.__setitem__('tel', time.time()), 10)
n.create_subscription(LaserScan, '/scan', lambda m: s.__setitem__('scan', m), qos_profile_sensor_data)
pub = n.create_publisher(Twist, '/cmd_vel', 10)
buf = tf2_ros.Buffer()
tf2_ros.TransformListener(buf, n)

L = None
t = time.time()
while time.time() - t < 8 and (L is None or not all(k in s for k in ('ekf', 'rf', 'scan'))):
    rclpy.spin_once(n, timeout_sec=0.05)
    if L is None:
        try:
            L = buf.lookup_transform('base_link', 'base_laser', rclpy.time.Time()).transform
        except Exception:
            pass
if L is None or not all(k in s for k in ('ekf', 'rf', 'scan')):
    print('Il manque des donnees (odometrie, lidar ou TF). Test annule.')
    sys.exit(1)
lth = math.atan2(2 * L.rotation.w * L.rotation.z, 1 - 2 * L.rotation.z ** 2)


def front_clear():
    """Distance libre devant l'avant du robot, dans un couloir de 1 m de large."""
    m, d = s['scan'], 9.0
    for k, r in enumerate(m.ranges):
        if not (0.2 < r < 3.0):
            continue
        a = m.angle_min + k * m.angle_increment + lth
        x, y = r * math.cos(a), r * math.sin(a)
        if x > 0.3 and abs(y) < 0.5:
            d = min(d, x - 0.47)
    return d


if s['tel'] > 0 and time.time() - s['tel'] < 0.5:
    print('Le clavier est en MANUEL : appuie sur a. Test annule.')
    sys.exit(1)
d0 = front_clear()
print('Place libre devant le robot : %.2f m' % d0)
if d0 < 1.8:
    print('Pas assez de place (il faut 1,8 m). Test annule.')
    sys.exit(1)

e0, r0 = s['ekf'], s['rf']
t0 = time.time()
why = 'fin des 8 s'
while time.time() - t0 < T:
    if s['tel'] > t0:
        why = 'reprise au clavier'
        break
    if front_clear() < 0.5:
        why = 'obstacle a moins de 50 cm'
        break
    m = Twist()
    m.linear.x = V
    pub.publish(m)
    rclpy.spin_once(n, timeout_sec=0.05)
for _ in range(10):
    pub.publish(Twist())
    rclpy.spin_once(n, timeout_sec=0.05)
dt = time.time() - t0
t = time.time()
while time.time() - t < 1.5:
    rclpy.spin_once(n, timeout_sec=0.05)
e1, r1 = s['ekf'], s['rf']


def dist(a, b):
    return math.hypot(b.pose.pose.position.x - a.pose.pose.position.x,
                      b.pose.pose.position.y - a.pose.pose.position.y)


def dyaw(a, b):
    return (yaw(b) - yaw(a) + math.pi) % (2 * math.pi) - math.pi


de, dr = dist(e0, e1), dist(r0, r1)
ye, yr = math.degrees(dyaw(e0, e1)), math.degrees(dyaw(r0, r1))
print('Arret : %s apres %.1f s' % (why, dt))
print('Distance : filtre %.2f m, lidar %.2f m' % (de, dr))
print('Rotation parasite : IMU/filtre %+.1f deg, lidar %+.1f deg  (+ = vers la gauche)' % (ye, yr))
if de > 0.5:
    d = (de + dr) / 2
    th = math.radians((ye + yr) / 2)
    k = th / d  # courbure (rad/m)
    print('Ecart lateral equivalent sur 2 m : %+.0f cm (+ = gauche)' % (100 * 2.0 * k))
    v, w = d / dt, th / dt
    print('balance actuelle %.3f -> conseillee %.3f' % (B0, B0 + w * TRACK / (2 * v)))
n.destroy_node()
rclpy.shutdown()
