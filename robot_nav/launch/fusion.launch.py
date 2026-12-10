# Fusion IMU + odometrie laser -> repere odom -> base_link
# (repris de ~/fusion/fusion.launch.py, travail de l'equipe)
#
#   1. base_link -> imu_link (repere statique : IMU au centre, inclinaison mesuree)
#   2. rf2o_laser_odometry : /scan -> /odom_rf2o (sans publier de TF)
#   3. ekf_node (robot_localization) : /odom_rf2o + /imu -> TF odom -> base_link
#      et /odometry/filtered (utilise par Nav2)
# Le repere base_link -> base_laser est publie par ldlidar.service.

import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch_ros.actions import Node


def generate_launch_description():
    ekf_params = os.path.join(get_package_share_directory('robot_nav'), 'config', 'ekf.yaml')
    return LaunchDescription([
        Node(
            package='tf2_ros',
            executable='static_transform_publisher',
            name='base_link_to_imu_link',
            # IMU fixee au chassis le 04/12 soir, retournee (~173 deg, mesure de la gravite) :
            # cette rotation remet son axe "haut" a la verticale du robot.
            # A RE-MESURER si l'IMU est demontee ou bougee :
            #   python3 ~/robot_ws/src/robot_nav/tools/reglages/mesurer_inclinaison_imu.py   (robot immobile)
            arguments=['--x', '0', '--y', '0', '--z', '0',
                       '--qx', '-0.7916', '--qy', '0.6082', '--qz', '0.0', '--qw', '0.0603',
                       '--frame-id', 'base_link', '--child-frame-id', 'imu_link'],
        ),
        # rf2o suppose un balayage centre sur 0 (-180..180 deg) ; le lidar donne 0..360.
        # Sans ce recentrage, rf2o croit reculer quand le robot avance (constate le 04/12).
        Node(
            package='robot_base',
            executable='scan_normalizer',
            name='scan_rf2o',
            parameters=[{'nb_points': 500, 'centrer': True}],
            remappings=[('scan_norm', 'scan_rf2o')],
        ),
        Node(
            package='rf2o_laser_odometry',
            executable='rf2o_laser_odometry_node',
            name='rf2o_laser_odometry',
            output='screen',
            parameters=[{
                'laser_scan_topic': '/scan_rf2o',
                'odom_topic': '/odom_rf2o',
                'publish_tf': False,
                'base_frame_id': 'base_link',
                'odom_frame_id': 'odom',
                'init_pose_from_topic': '',
                'freq': 10.0,
            }],
            arguments=['--ros-args', '--log-level', 'warn'],
        ),
        Node(
            package='robot_localization',
            executable='ekf_node',
            name='ekf_filter_node',
            output='screen',
            parameters=[ekf_params],
        ),
    ])
