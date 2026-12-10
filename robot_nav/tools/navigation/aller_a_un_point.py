"""Envoie un but a Nav2 et suit le trajet. Ctrl-C annule le trajet.
    python3 aller_a_un_point.py devant 1.5        -> 1,5 m droit devant le robot
    python3 aller_a_un_point.py 2.0 -1.0 [90]     -> point (x, y) de la carte, cap final en degres (optionnel)
Le robot ne bouge que si le terminal clavier est en mode AUTO (touche a).
"""
import math
import sys

import rclpy
import tf2_ros
from geometry_msgs.msg import PoseStamped
from nav2_msgs.action import NavigateToPose
from rclpy.action import ActionClient
from rclpy.node import Node

STATUS = {4: 'ARRIVE', 5: 'ANNULE', 6: 'ECHEC (chemin impossible ou robot bloque)'}


def yaw_of(q):
    return math.atan2(2 * (q.w * q.z + q.x * q.y), 1 - 2 * (q.y * q.y + q.z * q.z))


def main():
    a = sys.argv[1:]
    if not a or (a[0] == 'devant' and len(a) != 2) or (a[0] != 'devant' and len(a) not in (2, 3)):
        print(__doc__)
        sys.exit(1)
    rclpy.init()
    n = Node('but')
    buf = tf2_ros.Buffer()
    tf2_ros.TransformListener(buf, n)
    pose = None
    for _ in range(100):
        rclpy.spin_once(n, timeout_sec=0.1)
        try:
            pose = buf.lookup_transform('map', 'base_link', rclpy.time.Time()).transform
            break
        except Exception:
            pass
    if pose is None:
        print('Position du robot inconnue (map -> base_link) : Nav2 tourne-t-il ?')
        sys.exit(1)
    rx, ry, rth = pose.translation.x, pose.translation.y, yaw_of(pose.rotation)

    if a[0] == 'devant':
        d = float(a[1])
        x, y, th = rx + d * math.cos(rth), ry + d * math.sin(rth), rth
    else:
        x, y = float(a[0]), float(a[1])
        th = math.radians(float(a[2])) if len(a) == 3 else math.atan2(y - ry, x - rx)
    print(f'Robot : x={rx:.2f} y={ry:.2f} cap={math.degrees(rth):.0f}  ->  but : '
          f'x={x:.2f} y={y:.2f} cap={math.degrees(th):.0f}')

    goal = NavigateToPose.Goal()
    goal.pose = PoseStamped()
    goal.pose.header.frame_id = 'map'
    goal.pose.header.stamp = n.get_clock().now().to_msg()
    goal.pose.pose.position.x, goal.pose.pose.position.y = x, y
    goal.pose.pose.orientation.z, goal.pose.pose.orientation.w = math.sin(th / 2), math.cos(th / 2)

    ac = ActionClient(n, NavigateToPose, 'navigate_to_pose')
    if not ac.wait_for_server(timeout_sec=10):
        print('Nav2 ne repond pas (navigate_to_pose).')
        sys.exit(1)
    last = [0.0]

    def fb(m):
        f = m.feedback
        t = f.navigation_time.sec
        if t - last[0] >= 2:
            last[0] = t
            print(f'  {t:3d} s   reste {f.distance_remaining:5.2f} m   recuperations {f.number_of_recoveries}')

    fut = ac.send_goal_async(goal, feedback_callback=fb)
    rclpy.spin_until_future_complete(n, fut)
    h = fut.result()
    if not h.accepted:
        print('But refuse par Nav2.')
        sys.exit(1)
    print('But accepte. Ctrl-C pour annuler.')
    res = h.get_result_async()
    try:
        rclpy.spin_until_future_complete(n, res)
        print('Resultat :', STATUS.get(res.result().status, res.result().status))
    except KeyboardInterrupt:
        c = h.cancel_goal_async()
        rclpy.spin_until_future_complete(n, c, timeout_sec=3)
        print('\nTrajet annule.')
    n.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()
