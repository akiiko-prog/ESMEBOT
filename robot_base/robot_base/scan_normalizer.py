"""Ramene chaque balayage du lidar a un nombre FIXE de points.

Le STL-19P envoie 500 a 502 points par tour selon la vitesse du moteur ;
slam_toolbox (Karto) rejette tout balayage dont la taille differe du premier.
Entree /scan -> sortie /scan_norm (NB_POINTS points sur 360 deg, plus proche voisin).

Parametre centrer:=true -> balayage de -180 a +180 deg au lieu de 0..360.
rf2o suppose un balayage centre sur 0 : avec 0..360 il voit tout tourne
de 180 deg et croit reculer quand le robot avance.
"""
import math

import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import LaserScan


class ScanNormalizer(Node):
    def __init__(self):
        super().__init__('scan_normalizer')
        self.n = self.declare_parameter('nb_points', 500).value
        self.centrer = self.declare_parameter('centrer', False).value
        self.pub = self.create_publisher(LaserScan, 'scan_norm', 10)
        self.create_subscription(LaserScan, 'scan', self.on_scan, qos_profile_sensor_data)

    def on_scan(self, m):
        src = len(m.ranges)
        if src == 0 or m.angle_increment == 0.0:
            return
        inc = 2.0 * math.pi / self.n
        out = LaserScan()
        out.header = m.header
        start = -math.pi if self.centrer else m.angle_min
        out.angle_min = start
        out.angle_max = start + (self.n - 1) * inc
        out.angle_increment = inc
        out.time_increment = m.time_increment * src / self.n
        out.scan_time = m.scan_time
        out.range_min = m.range_min
        out.range_max = m.range_max
        two_pi = 2.0 * math.pi
        idx = [min(src - 1, round(((start + i * inc - m.angle_min) % two_pi) / m.angle_increment))
               for i in range(self.n)]
        out.ranges = [m.ranges[j] for j in idx]
        if len(m.intensities) == src:
            out.intensities = [m.intensities[j] for j in idx]
        self.pub.publish(out)


def main():
    rclpy.init()
    node = ScanNormalizer()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
