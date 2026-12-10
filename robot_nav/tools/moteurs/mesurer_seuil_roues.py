"""Mesure la puissance (PWM) a partir de laquelle chaque roue demarre.
Une seule roue est commandee (l'autre a 0) : le robot pivote sur la roue arretee.
La puissance monte par paliers ; des que l'IMU voit le robot tourner, on s'arrete.
Passe par le pilote (base_node) : la touche ESPACE du clavier reste prioritaire.
    python3 mesurer_seuil_roues.py gauche|droite [balance=0.11]
"""
import math
import sys
import time

import rclpy
from geometry_msgs.msg import Twist
from nav_msgs.msg import Odometry

VMAX, TRACK, DEADBAND = 2.0, 0.55, 125      # memes valeurs que base_node
P_START, P_STOP, P_STEP, STEP_S = 150, 600, 25, 1.5
SEUIL_ROT = math.radians(4.0)               # rad/s : la roue tourne

cote = sys.argv[1]
b = float(sys.argv[2]) if len(sys.argv) > 2 else 0.11
rclpy.init()
n = rclpy.create_node('seuil_roues')
s = {'tel': 0.0}
n.create_subscription(Odometry, '/odometry/filtered', lambda m: s.__setitem__('wz', m.twist.twist.angular.z), 10)
n.create_subscription(Twist, '/cmd_vel_teleop', lambda m: s.__setitem__('tel', time.time()), 10)
pub = n.create_publisher(Twist, '/cmd_vel', 10)
t = time.time()
while time.time() - t < 5 and 'wz' not in s:
    rclpy.spin_once(n, timeout_sec=0.05)
if 'wz' not in s:
    print('Pas d\'odometrie filtree. Test annule.')
    sys.exit(1)
if time.time() - s['tel'] < 0.5:
    print('Clavier en MANUEL : appuie sur a. Test annule.')
    sys.exit(1)


def cmd(pwm):
    """(v, w) qui donne `pwm` sur une roue et 0 sur l'autre, apres balance et decalage."""
    p = (pwm - DEADBAND) / (1 - DEADBAND / 1000.0)
    if cote == 'gauche':
        v = p * VMAX / (2000.0 * (1 + b))
        return v, -2 * v / TRACK
    v = p * VMAX / (2000.0 * (1 - b))
    return v, 2 * v / TRACK


trouve, why = None, 'puissance max atteinte sans mouvement'
pwm = P_START
t0 = time.time()
while pwm <= P_STOP and trouve is None:
    v, w = cmd(pwm)
    print('roue %s : PWM %d / 1000 ...' % (cote, pwm), flush=True)
    ts, fort = time.time(), 0
    while time.time() - ts < STEP_S:
        if s['tel'] > t0:
            why = 'reprise au clavier'
            pwm = P_STOP + 1
            break
        m = Twist()
        m.linear.x, m.angular.z = v, w
        pub.publish(m)
        rclpy.spin_once(n, timeout_sec=0.05)
        fort = fort + 1 if abs(s['wz']) > SEUIL_ROT else 0
        if fort >= 6:  # ~0,3 s de rotation franche
            trouve = pwm
            break
    pwm += P_STEP
for _ in range(10):
    pub.publish(Twist())
    rclpy.spin_once(n, timeout_sec=0.05)
if trouve:
    print('=> roue %s : demarre a PWM %d / 1000 (%.1f %%)' % (cote, trouve, trouve / 10.0))
else:
    print('=> roue %s : %s' % (cote, why))
n.destroy_node()
rclpy.shutdown()
