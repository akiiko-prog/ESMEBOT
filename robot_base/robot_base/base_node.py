"""Pont ROS 2 <-> ESP32 : /cmd_vel -> consignes moteurs par USB serie.

Pas d'encodeurs. Depuis le 04/12 soir : ASSERVISSEMENT EN VITESSE.
La vitesse reelle (v, w) vient de /odometry/filtered (lidar rf2o + IMU fusionnes
par l'EKF). A chaque pas, on compare a la consigne et on corrige la puissance
(anticipation + PI). Si l'odometrie manque, on repasse en boucle ouverte bridee.

Verrou ON / STOP (interface web, 07/12) : les ordres de Nav2 ne sont suivis que si le
robot est ACTIF. /robot_actif (Bool) : true = ON, false = STOP (arret immediat, reste
bloque jusqu'au prochain ON). Le clavier en mode MANUEL passe toujours (reglages, tests).
Au demarrage le robot est BLOQUE (parametre actif_au_demarrage). Etat publie sur
/robot_base/etat (String JSON : actif, source) 2 fois par seconde.
    ros2 topic pub --once /robot_actif std_msgs/msg/Bool "data: true"

Ultrasons (10/12) : l'ESP32 envoie "U <g> <c> <d>" (mm, 0 = rien vu) ~11 fois par seconde.
Publies en sensor_msgs/Range sur /ultrasons/gauche, /ultrasons/centre, /ultrasons/droite
(reperes us_gauche, us_centre, us_droite, places par navigation.launch.py). Nav2 s'en sert
pour contourner les obstacles bas. "Rien vu" est publie a max_range (Nav2 efface alors le cone).
Filet de securite de l'ESP32 (plus d'avance a moins de 30 cm) :
    ros2 param set /robot_base securite_ultrasons false

Reglage en direct (exemples) :
    ros2 param set /robot_base kp_v 0.6
    ros2 param set /robot_base closed_loop false     # revenir a la boucle ouverte
Lancer : ros2 run robot_base base_node
"""
import json
import threading
import time

import rclpy
import serial
from geometry_msgs.msg import Twist
from nav_msgs.msg import Odometry
from rcl_interfaces.msg import SetParametersResult
from rclpy.node import Node
from sensor_msgs.msg import Range
from std_msgs.msg import Bool, String

# parametre -> (min, max) autorises en direct
LIVE = {
    'balance': (-0.5, 0.5),
    'deadband_left_permille': (0, 600), 'deadband_right_permille': (0, 600),
    'kp_v': (0.0, 3.0), 'ki_v': (0.0, 5.0), 'kp_w': (0.0, 3.0), 'ki_w': (0.0, 5.0),
    'ff_v': (0.0, 2.0), 'ff_w': (0.0, 2.0),
    'max_linear': (0.0, 1.5), 'max_angular': (0.0, 2.0),
    'max_permille': (100, 1000),
    'min_rotation_speed': (0.0, 0.6),
}

ULTRASONS = ('gauche', 'centre', 'droite')  # ordre des valeurs dans la ligne "U" de l'ESP32


def clamp(x, lo, hi):
    return lo if x < lo else hi if x > hi else x


class BaseNode(Node):
    def __init__(self):
        super().__init__('robot_base')
        p = self.declare_parameter
        self.port = p('port', '/dev/serial/by-id/usb-1a86_USB_Serial-if00-port0').value
        self.baud = p('baud', 115200).value
        self.track = p('wheel_separation', 0.55).value    # m entre les 2 roues motrices
        # Modele (anticipation) : vitesse roue ~= max_wheel_speed * (PWM - seuil) / (1000 - seuil)
        self.vmax = p('max_wheel_speed', 2.0).value        # m/s d'une roue a 100 % PWM
        self.timeout = p('cmd_timeout', 0.5).value         # s sans commande -> arret
        self.params = {
            # Plafond de puissance : l'asservissement ne peut jamais depasser 60 %
            'max_permille': p('max_permille', 600).value,
            # Consignes bridees (m/s, rad/s), quelle que soit la source
            'max_linear': p('max_linear', 0.8).value,
            'max_angular': p('max_angular', 1.2).value,
            # PWM ou chaque roue commence a tourner (tools/moteurs/mesurer_seuil_roues.py, 04/12 soir :
            # gauche ~240 a l'arret mais moins une fois lancee, droite <= 150)
            'deadband_left_permille': p('deadband_left_permille', 200).value,
            'deadband_right_permille': p('deadband_right_permille', 125).value,
            # > 0 renforce la roue gauche et freine la droite (l'integrale corrige le reste)
            'balance': p('balance', 0.0).value,
            # Anticipation : part de la consigne envoyee directement. Mesure du 04/12 :
            # juste au-dessus des seuils (G ~225, D ~148) le robot roule deja a ~0,25 m/s.
            'ff_v': p('ff_v', 0.3).value,
            'ff_w': p('ff_w', 1.0).value,
            # Correcteurs PI (v doux : avec 0.5 / 1.0 il avancait par a-coups de 2 s)
            'kp_v': p('kp_v', 0.25).value, 'ki_v': p('ki_v', 0.4).value,
            'kp_w': p('kp_w', 0.5).value, 'ki_w': p('ki_w', 1.0).value,
        }
        # Rotation sur place : en dessous de ~0,25 rad/s les roues collent (a-coups).
        # Nav2 (RPP) demarre ses rotations a 0,08 rad/s et accelere a partir de la
        # vitesse MESUREE : sans ce plancher, il reste bloque a 0,08.
        self.params['min_rotation_speed'] = p('min_rotation_speed', 0.25).value
        # Lissage de la vitesse d'avance mesuree (bruit ~ +-0,1 m/s), constante de temps
        self.tau_v = p('tau_v', 0.3).value
        self.vf = 0.0
        self.closed_loop = p('closed_loop', True).value
        self.add_on_set_parameters_callback(self.on_params)

        self.cmd = (0.0, 0.0)          # /cmd_vel (Nav2)
        self.last_cmd = 0.0
        self.teleop = (0.0, 0.0)       # /cmd_vel_teleop (clavier, PRIORITAIRE)
        self.last_teleop = 0.0
        self.source = None
        self.meas = (0.0, 0.0)         # vitesse mesuree (v, w)
        self.last_odom = 0.0
        self.iv = self.iw = 0.0        # integrales
        self.last_tick = time.monotonic()
        self.last_log = 0.0
        self.ser = None
        self.next_try = 0.0
        # Verrou ON / STOP : sans ON, les ordres de Nav2 sont ignores
        self.actif = bool(p('actif_au_demarrage', False).value)
        self.bras = False  # balancement des bras (dernier ordre envoye a l'ESP32)
        # Ultrasons HC-SR04 : portee utile limitee a 2 m (au-dela les mesures sont peu fiables)
        self.us_max = p('ultrasons_portee_max', 2.0).value
        self.us_fov = p('ultrasons_angle', 0.35).value   # rad, ~20 deg de cone utile
        self.us_securite = bool(p('securite_ultrasons', True).value)
        self.pub_us = [self.create_publisher(Range, f'ultrasons/{n}', 10) for n in ULTRASONS]

        self.create_subscription(Bool, 'robot_actif', self.on_actif, 10)
        self.pub_etat = self.create_publisher(String, 'robot_base/etat', 10)
        self.create_timer(0.5, self.publish_etat)
        self.create_subscription(Twist, 'cmd_vel', self.on_cmd, 10)
        self.create_subscription(Twist, 'cmd_vel_teleop', self.on_teleop, 10)
        self.create_subscription(Odometry, 'odometry/filtered', self.on_odom, 10)
        self.create_subscription(Bool, 'arms_swing', self.on_swing, 10)
        self.create_timer(0.05, self.tick)  # 20 Hz
        threading.Thread(target=self.reader, daemon=True).start()
        self.get_logger().info('Asservissement en vitesse : ' + ('ACTIF' if self.closed_loop else 'coupe'))

    # ---------- serie ----------
    def connect(self):
        if time.monotonic() < self.next_try:
            return
        self.next_try = time.monotonic() + 2.0
        try:
            s = serial.Serial()
            s.port, s.baudrate, s.timeout = self.port, self.baud, 0.2
            s.dtr = False  # evite de reset l'ESP32 a l'ouverture (selon la carte)
            s.rts = False
            s.open()
            self.ser = s
            self.bras = False  # l'ESP32 redemarre a la connexion : bras arretes
            if not self.us_securite:
                self.send('U 0')  # il redemarre filet actif : on lui redit de le couper
            self.get_logger().info(f'ESP32 connecte sur {self.port}')
        except serial.SerialException as e:
            self.get_logger().warn(f'ESP32 introuvable ({e}), nouvel essai...',
                                   throttle_duration_sec=10.0)

    def close(self):
        s, self.ser = self.ser, None
        if s is not None:
            try:
                s.close()
            except Exception:
                pass

    def send(self, line):
        s = self.ser
        if s is None:
            return
        try:
            s.write((line + '\n').encode())
        except (serial.SerialException, OSError) as e:
            self.get_logger().error(f'Ecriture serie impossible : {e}')
            self.close()

    def reader(self):
        while rclpy.ok():
            s = self.ser
            if s is None:
                time.sleep(0.5)
                continue
            try:
                line = s.readline().decode(errors='replace').strip()
            except (serial.SerialException, OSError, TypeError):
                self.close()
                continue
            if line.startswith('U ') and line.count(' ') == 3:
                self.publish_ultrasons(line)
            elif line:
                self.get_logger().info(f'ESP32 : {line}')

    def publish_ultrasons(self, line):
        try:
            mms = [int(v) for v in line.split()[1:]]
        except ValueError:
            return
        stamp = self.get_clock().now().to_msg()
        for name, mm, pub in zip(ULTRASONS, mms, self.pub_us):
            msg = Range()
            msg.header.stamp = stamp
            msg.header.frame_id = f'us_{name}'
            msg.radiation_type = Range.ULTRASOUND
            msg.field_of_view = float(self.us_fov)
            msg.min_range = 0.03
            msg.max_range = float(self.us_max)
            r = mm / 1000.0
            msg.range = r if 0.0 < r < self.us_max else float(self.us_max)  # 0 = rien vu
            pub.publish(msg)

    # ---------- ROS ----------
    def on_cmd(self, msg):
        self.cmd = (msg.linear.x, msg.angular.z)
        self.last_cmd = time.monotonic()

    def on_teleop(self, msg):
        self.teleop = (msg.linear.x, msg.angular.z)
        self.last_teleop = time.monotonic()

    def on_actif(self, msg):
        if bool(msg.data) != self.actif:
            self.actif = bool(msg.data)
            self.get_logger().info('Robot ' + ('ACTIF (ON)' if self.actif else 'BLOQUE (STOP)'))
        if not self.actif:
            self.cmd = (0.0, 0.0)
            self.iv = self.iw = 0.0
            if self.source != 'clavier':
                self.send('M 0 0')   # arret tout de suite, sans attendre le prochain pas

    def publish_etat(self):
        self.pub_etat.publish(String(data=json.dumps(
            {'actif': self.actif, 'source': self.source or 'aucune',
             'esp32': self.ser is not None, 'bras': self.bras})))

    def on_odom(self, msg):
        self.meas = (msg.twist.twist.linear.x, msg.twist.twist.angular.z)
        self.last_odom = time.monotonic()

    def on_params(self, params):
        for prm in params:
            if prm.name == 'securite_ultrasons':
                self.us_securite = bool(prm.value)
                self.send('U 1' if self.us_securite else 'U 0')
            elif prm.name == 'closed_loop':
                self.closed_loop = bool(prm.value)
                self.iv = self.iw = 0.0
                self.get_logger().info('Asservissement : ' + ('ACTIF' if self.closed_loop else 'coupe'))
            elif prm.name in LIVE:
                lo, hi = LIVE[prm.name]
                if not lo <= float(prm.value) <= hi:
                    return SetParametersResult(successful=False, reason=f'{prm.name} entre {lo} et {hi}')
                self.params[prm.name] = prm.value
                self.get_logger().info(f'{prm.name} = {prm.value}')
        return SetParametersResult(successful=True)

    def on_swing(self, msg):
        self.bras = bool(msg.data)
        self.send(f'B {1 if msg.data else 0}')

    @staticmethod
    def shape(p, deadband, limit):
        """Compense les frottements : 0..1000 -> seuil..1000 (decalage, pas un plancher)."""
        if abs(p) < 5:
            return 0
        out = deadband + abs(p) * (1000 - deadband) / 1000.0
        return int(min(out, limit) * (1 if p > 0 else -1))

    def tick(self):
        if self.ser is None:
            self.connect()
            return
        P = self.params
        now = time.monotonic()
        dt = clamp(now - self.last_tick, 0.0, 0.2)
        self.last_tick = now
        # Priorite : clavier (mode manuel) > Nav2 (seulement si ON) > arret
        if now - self.last_teleop < self.timeout:
            source, (vt, wt) = 'clavier', self.teleop
        elif now - self.last_cmd < self.timeout and self.actif:
            source, (vt, wt) = 'nav2', self.cmd
        elif now - self.last_cmd < self.timeout:
            source, (vt, wt) = 'bloque', (0.0, 0.0)
        else:
            source, (vt, wt) = 'aucune', (0.0, 0.0)
        if source != self.source:
            self.get_logger().info(f'Commande : {source}')
            self.source = source
            self.iv = self.iw = 0.0
        vt = clamp(vt, -P['max_linear'], P['max_linear'])
        wt = clamp(wt, -P['max_angular'], P['max_angular'])
        pure_rot = abs(vt) < 0.02
        mr = P['min_rotation_speed']
        if pure_rot and 1e-3 < abs(wt) < mr:
            wt = mr if wt > 0 else -mr

        self.vf += (self.meas[0] - self.vf) * dt / (self.tau_v + dt)
        vm, wm = self.vf, self.meas[1]

        # Consigne nulle -> arret immediat, on oublie les integrales
        if abs(vt) < 1e-3 and abs(wt) < 1e-3:
            self.iv = self.iw = 0.0
            self.send('M 0 0')
            return

        fresh = now - self.last_odom < 0.3
        if self.closed_loop and fresh:
            ev, ew = vt - vm, wt - wm
            if pure_rot:
                # Rotation sur place : la vitesse d'avance mesuree est faussee par la
                # rotation -> on n'asservit que la rotation.
                ev, self.iv = 0.0, 0.0
            self.iv = clamp(self.iv + P['ki_v'] * ev * dt, -0.3, 0.3)
            self.iw = clamp(self.iw + P['ki_w'] * ew * dt, -1.0, 1.0)
            uv = P['ff_v'] * vt + P['kp_v'] * ev + self.iv
            uw = P['ff_w'] * wt + P['kp_w'] * ew + self.iw
            # Jamais de marche arriere pour freiner une marche avant (et inversement) :
            # les inversions brutales donnaient les a-coups.
            if vt * uv < 0.0:
                uv = 0.0
                self.iv -= P['ki_v'] * ev * dt   # et l'integrale ne s'y enfonce pas
            if pure_rot and wt * uw < 0.0:
                # idem en rotation : jamais tourner a l'envers pour freiner
                uw = 0.0
                self.iw -= P['ki_w'] * ew * dt
        else:
            if self.closed_loop:
                self.get_logger().warn('Odometrie absente : boucle ouverte bridee',
                                       throttle_duration_sec=2.0)
            uv, uw = P['ff_v'] * vt, P['ff_w'] * wt

        # Cinematique differentielle -> pour-mille par roue
        left = (uv - uw * self.track / 2.0) / self.vmax * 1000.0
        right = (uv + uw * self.track / 2.0) / self.vmax * 1000.0
        left *= 1.0 + P['balance']
        right *= 1.0 - P['balance']
        limit = P['max_permille']
        m = max(abs(left), abs(right))
        if m > limit:
            # Sature : garde la courbure et n'accumule plus (anti-emballement)
            left, right = left * limit / m, right * limit / m
            if self.closed_loop and fresh:
                self.iv -= P['ki_v'] * ev * dt
                self.iw -= P['ki_w'] * (wt - wm) * dt
        cl = self.shape(left, P['deadband_left_permille'], limit)
        cr = self.shape(right, P['deadband_right_permille'], limit)
        self.send(f'M {cl} {cr}')

        if now - self.last_log > 1.0:
            self.last_log = now
            self.get_logger().info(
                f'v cible {vt:+.2f} mesuree {vm:+.2f} | w cible {wt:+.2f} mesuree {wm:+.2f} '
                f'| PWM G {cl:+d} D {cr:+d}')


def main():
    rclpy.init()
    node = BaseNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.send('X')
        node.close()
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
