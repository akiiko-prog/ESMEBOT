"""Mesure l'inclinaison de l'IMU (robot IMMOBILE, sur sol plat) a partir de la gravite
et donne la rotation base_link -> imu_link a mettre dans launch/fusion.launch.py.
    python3 ~/robot_ws/src/robot_nav/tools/reglages/mesurer_inclinaison_imu.py
Seule l'inclinaison compte : le filtre n'utilise que la vitesse de rotation autour
de la verticale, qui ne depend pas de l'orientation de l'IMU autour de cette verticale.
"""
import math
import time

import rclpy
from sensor_msgs.msg import Imu
from rclpy.qos import qos_profile_sensor_data

rclpy.init()
n = rclpy.create_node('mesure_imu')
acc, gyr = [], []


def cb(m):
    a, g = m.linear_acceleration, m.angular_velocity
    acc.append((a.x, a.y, a.z))
    gyr.append((g.x, g.y, g.z))


n.create_subscription(Imu, '/imu', cb, qos_profile_sensor_data)
t = time.time()
while time.time() - t < 4:
    rclpy.spin_once(n, timeout_sec=0.05)
if len(acc) < 20:
    print('Pas assez de mesures sur /imu (%d) : le service imu tourne-t-il ?' % len(acc))
    raise SystemExit(1)

m = [sum(v[i] for v in acc) / len(acc) for i in range(3)]
var = sum(sum((v[i] - m[i]) ** 2 for i in range(3)) for v in acc) / len(acc)
g = math.sqrt(sum(x * x for x in m))
u = [x / g for x in m]  # direction "haut" vue par l'IMU (au repos l'accelero mesure +g vers le haut)
print('%d mesures, gravite mesuree %.2f m/s2 (attendu ~9.8), agitation %.3f' % (len(acc), g, math.sqrt(var)))
if math.sqrt(var) > 0.3:
    print('ATTENTION : ca bouge, la mesure est douteuse. Robot immobile ?')
gz = [sum(v[i] for v in gyr) / len(gyr) for i in range(3)]
print('gyro au repos (rad/s) : %.3f %.3f %.3f' % tuple(gz))

# Rotation qui amene u (repere IMU) sur z (repere robot) : axe u x z, angle acos(u.z)
ax = [u[1], -u[0], 0.0]
s = math.sqrt(ax[0] ** 2 + ax[1] ** 2)
ang = math.acos(max(-1.0, min(1.0, u[2])))
if s < 1e-6:
    q = (0.0, 0.0, 0.0, 1.0) if u[2] > 0 else (1.0, 0.0, 0.0, 0.0)
else:
    k = math.sin(ang / 2) / s
    q = (ax[0] * k, ax[1] * k, 0.0, math.cos(ang / 2))
print('Inclinaison de l\'IMU : %.1f deg' % math.degrees(ang))
print("Dans fusion.launch.py : '--qx', '%.4f', '--qy', '%.4f', '--qz', '%.4f', '--qw', '%.4f'" % q)
n.destroy_node()
rclpy.shutdown()
