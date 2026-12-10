# Navigation autonome : fusion (IMU + rf2o) + Nav2 (AMCL sur une carte) + pont ESP32 + Foxglove
# + reperes des 3 ultrasons (leurs mesures arrivent par le pont ESP32 : /ultrasons/*)
#
#   ros2 launch robot_nav navigation.launch.py                       (carte ~/maps/etage.yaml)
#   ros2 launch robot_nav navigation.launch.py map:=/home/ruben/carte_fusion.yaml
# Dans Foxglove (ws://<IP_Pi>:8765) : donner la position de depart (/initialpose)
# puis un but (/goal_pose).

import math
import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node

# Position des 3 ultrasons HC-SR04 sur le robot, par rapport a base_link (milieu de l'essieu,
# au sol) : x vers l'avant, y vers la gauche, z en hauteur (m), lacet en degres (+ = a gauche).
# A MESURER sur le robot et a corriger ici. L'avant du gabarit est a x = 0,47.
ULTRASONS = {
    'us_gauche': (0.47, 0.30, 0.25, 30.0),   # bas : pieds de table, chaises, enfants
    'us_centre': (0.47, 0.00, 0.65, 0.0),    # haut : bord des plateaux de table
    'us_droite': (0.47, -0.30, 0.25, -30.0),
}


def ultrason_tf(nom, x, y, z, lacet_deg):
    return Node(package='tf2_ros', executable='static_transform_publisher', name=f'tf_{nom}',
                arguments=['--x', str(x), '--y', str(y), '--z', str(z),
                           '--yaw', str(math.radians(lacet_deg)),
                           '--frame-id', 'base_link', '--child-frame-id', nom])


def generate_launch_description():
    share = get_package_share_directory('robot_nav')
    nav2 = get_package_share_directory('nav2_bringup')
    return LaunchDescription([
        DeclareLaunchArgument('map', default_value=os.path.expanduser('~/maps/etage.yaml')),
        # base:=false -> pas de pont ESP32 (essai a blanc, moteurs jamais commandes)
        DeclareLaunchArgument('base', default_value='true'),
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(os.path.join(share, 'launch', 'fusion.launch.py'))),
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(os.path.join(nav2, 'launch', 'bringup_launch.py')),
            launch_arguments={
                'map': LaunchConfiguration('map'),
                'params_file': os.path.join(share, 'config', 'nav2_params.yaml'),
                'use_sim_time': 'false',
                'autostart': 'true',
            }.items(),
        ),
        Node(package='robot_base', executable='base_node', name='robot_base', output='screen',
             condition=IfCondition(LaunchConfiguration('base'))),
        *[ultrason_tf(nom, *pos) for nom, pos in ULTRASONS.items()],
        Node(package='foxglove_bridge', executable='foxglove_bridge', name='foxglove_bridge',
             parameters=[{'port': 8765}]),
    ])
