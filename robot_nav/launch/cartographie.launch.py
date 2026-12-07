# Cartographie : fusion (IMU + rf2o) + slam_toolbox + pont ESP32 + Foxglove
#
#   ros2 launch robot_nav cartographie.launch.py
# Piloter avec : ros2 run robot_base teleop_clavier
# Voir la carte : Foxglove -> ws://<IP_Pi>:8765
# Sauvegarder (dans un autre terminal, pendant que ca tourne) :
#   ros2 run nav2_map_server map_saver_cli -f ~/maps/etage

import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch_ros.actions import Node


def generate_launch_description():
    share = get_package_share_directory('robot_nav')
    return LaunchDescription([
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(os.path.join(share, 'launch', 'fusion.launch.py'))),
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(os.path.join(
                get_package_share_directory('slam_toolbox'), 'launch', 'online_async_launch.py')),
            launch_arguments={
                'slam_params_file': os.path.join(share, 'config', 'mapper_params_online_async.yaml'),
                'use_sim_time': 'false',
            }.items(),
        ),
        # Balayages a taille fixe pour slam_toolbox (/scan -> /scan_norm)
        Node(package='robot_base', executable='scan_normalizer', name='scan_normalizer'),
        Node(package='robot_base', executable='base_node', name='robot_base', output='screen'),
        Node(package='foxglove_bridge', executable='foxglove_bridge', name='foxglove_bridge',
             parameters=[{'port': 8765}]),
    ])
