# Navigation autonome : fusion (IMU + rf2o) + Nav2 (AMCL sur une carte) + pont ESP32 + Foxglove
#
#   ros2 launch robot_nav navigation.launch.py                       (carte ~/maps/etage.yaml)
#   ros2 launch robot_nav navigation.launch.py map:=/home/ruben/carte_fusion.yaml
# Dans Foxglove (ws://<IP_Pi>:8765) : donner la position de depart (/initialpose)
# puis un but (/goal_pose).

import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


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
        Node(package='foxglove_bridge', executable='foxglove_bridge', name='foxglove_bridge',
             parameters=[{'port': 8765}]),
    ])
