"""Pilotage au clavier AZERTY, prioritaire sur Nav2.

Lancer : ros2 run robot_base teleop_clavier

Mode MANUEL : le clavier commande (publie /cmd_vel_teleop en continu, Nav2 est ignore).
Mode AUTO   : le clavier se tait, Nav2 conduit (/cmd_vel).
ESPACE = arret immediat + mode MANUEL + annulation du trajet Nav2 en cours.
"""
import select
import sys
import termios
import tty

import rclpy
from action_msgs.srv import CancelGoal
from geometry_msgs.msg import Twist
from std_msgs.msg import Bool

AIDE = """
  z : avancer plus vite        s : ralentir / reculer
  q : tourner a gauche         d : tourner a droite
  ESPACE : STOP + reprendre la main (annule le trajet Nav2)
  a : rendre la main a Nav2    b : bras on/off        x : quitter
"""
STEP_V, STEP_W = 0.05, 0.2   # m/s, rad/s par appui
VMAX, WMAX = 2.4, 1.2


def main():
    rclpy.init()
    node = rclpy.create_node('teleop_clavier')
    pub = node.create_publisher(Twist, 'cmd_vel_teleop', 10)
    pub_bras = node.create_publisher(Bool, 'arms_swing', 10)
    cancel = node.create_client(CancelGoal, '/navigate_to_pose/_action/cancel_goal')
    v = w = 0.0
    bras = False
    manuel = True
    old = termios.tcgetattr(sys.stdin)
    print(AIDE)

    def afficher(msg=''):
        mode = 'MANUEL' if manuel else 'AUTO (Nav2)'
        print(f'\r[{mode:11}] v = {v:+.2f} m/s   w = {w:+.2f} rad/s   bras = {"on " if bras else "off"} {msg:25}',
              end='', flush=True)

    afficher()
    try:
        tty.setcbreak(sys.stdin.fileno())
        while rclpy.ok():
            if select.select([sys.stdin], [], [], 0.1)[0]:
                k = sys.stdin.read(1).lower()
                msg = ''
                if k == ' ':
                    v = w = 0.0
                    manuel = True
                    if cancel.service_is_ready():
                        cancel.call_async(CancelGoal.Request())  # requete vide = annuler tous les buts
                        msg = '-> trajet Nav2 annule'
                elif k == 'a':
                    v = w = 0.0
                    manuel = False
                elif k in 'zsqd':
                    manuel = True  # toucher le clavier reprend la main
                    if k == 'z':
                        v = min(VMAX, v + STEP_V)
                    elif k == 's':
                        v = max(-VMAX, v - STEP_V)
                    elif k == 'q':
                        w = min(WMAX, w + STEP_W)
                    else:
                        w = max(-WMAX, w - STEP_W)
                elif k == 'b':
                    bras = not bras
                    pub_bras.publish(Bool(data=bras))
                elif k == 'x':
                    break
                afficher(msg)
            if manuel:
                t = Twist()
                t.linear.x = v
                t.angular.z = w
                pub.publish(t)
    except KeyboardInterrupt:
        pass
    finally:
        termios.tcsetattr(sys.stdin, termios.TCSADRAIN, old)
        try:
            pub.publish(Twist())
        except Exception:
            pass
        print()
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
