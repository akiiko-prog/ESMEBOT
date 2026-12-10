"""Genere config/nav2_params.yaml a partir des parametres par defaut de Nav2 (Jazzy),
adaptes au robot guide. A relancer si on change la taille ou les vitesses :
    python3 tools/navigation/generer_reglages_nav2.py
"""
import os

import yaml

SRC = '/opt/ros/jazzy/share/nav2_bringup/params/nav2_params.yaml'
DST = os.path.join(os.path.dirname(__file__), '..', '..', 'config', 'nav2_params.yaml')

# Gabarit : 91,5 x 84,5 cm (bras compris) + ~1 cm de marge, centre = milieu de l'essieu
FOOTPRINT = '[[0.47, 0.43], [0.47, -0.43], [-0.47, -0.43], [-0.47, 0.43]]'
ODOM = '/odometry/filtered'  # sortie de l'EKF (rf2o + IMU)
V_MAX = 0.4                  # m/s, allure de marche lente
W_MAX = 0.8                  # rad/s

d = yaml.safe_load(open(SRC))


def walk(node):
    """base_footprint -> base_link et odom_topic -> sortie EKF, partout."""
    if isinstance(node, dict):
        for k, v in node.items():
            if k == 'odom_topic':
                node[k] = ODOM
            elif v == 'base_footprint':
                node[k] = 'base_link'
            else:
                walk(v)
    elif isinstance(node, list):
        for v in node:
            walk(v)


walk(d)


def params(name, sub=None):
    return d[name][sub]['ros__parameters'] if sub else d[name]['ros__parameters']


# --- Localisation ---
amcl = params('amcl')
amcl.update({'laser_max_range': 12.0, 'update_min_d': 0.15, 'update_min_a': 0.2,
             # Le robot demarre la ou la carte a commence (origine du repere map)
             'set_initial_pose': True,
             'initial_pose': {'x': 0.0, 'y': 0.0, 'z': 0.0, 'yaw': 0.0}})

# --- Suivi de trajectoire : Regulated Pure Pursuit (leger, doux, ralentit pres des obstacles) ---
cs = params('controller_server')
cs['controller_frequency'] = 20.0
cs['FollowPath'] = {
    'plugin': 'nav2_regulated_pure_pursuit_controller::RegulatedPurePursuitController',
    'desired_linear_vel': V_MAX,
    'lookahead_dist': 0.8,
    'min_lookahead_dist': 0.4,
    'max_lookahead_dist': 1.2,
    'lookahead_time': 1.5,
    'use_velocity_scaled_lookahead_dist': True,
    'rotate_to_heading_angular_vel': 0.6,
    'use_rotate_to_heading': True,
    'rotate_to_heading_min_angle': 0.6,
    # RPP accelere ses rotations a partir de la vitesse MESUREE : avec 1.5 il restait
    # bloque a 0,08 rad/s (roues collees) -> rotations par a-coups (04/12)
    'max_angular_accel': 3.0,
    'allow_reversing': False,
    'transform_tolerance': 0.2,
    'min_approach_linear_velocity': 0.08,
    'approach_velocity_scaling_dist': 0.8,
    'use_collision_detection': True,
    'max_allowed_time_to_collision_up_to_carrot': 1.5,
    'use_regulated_linear_velocity_scaling': True,
    'use_cost_regulated_linear_velocity_scaling': True,
    'regulated_linear_scaling_min_radius': 0.9,
    'regulated_linear_scaling_min_speed': 0.15,
    'max_robot_pose_search_dist': 10.0,
}
for gc in cs.get('goal_checker_plugins', []):
    if gc in cs:
        cs[gc].update({'xy_goal_tolerance': 0.3, 'yaw_goal_tolerance': 0.6})

# --- Costmaps : obstacles 2D vus par le lidar (a 1,20 m de haut) ---
scan_source = lambda obs_range, ray_range: {
    'topic': '/scan', 'data_type': 'LaserScan',
    'min_obstacle_height': 0.0, 'max_obstacle_height': 2.0,
    'marking': True, 'clearing': True,
    'obstacle_max_range': obs_range, 'obstacle_min_range': 0.0,
    'raytrace_max_range': ray_range, 'raytrace_min_range': 0.0,
}
inflation = {'plugin': 'nav2_costmap_2d::InflationLayer',
             'inflation_radius': 0.7, 'cost_scaling_factor': 4.0}

# --- Ultrasons HC-SR04 (3 a l'avant, en bas) : ce que le lidar rate (pieds de table, enfants) ---
# Publies par robot_base (pont ESP32). Dans les deux costmaps : la locale ralentit / arrete,
# la globale fait recalculer un chemin qui contourne l'obstacle.
ULTRASONS = ['/ultrasons/gauche', '/ultrasons/centre', '/ultrasons/droite']
range_layer = {'plugin': 'nav2_costmap_2d::RangeSensorLayer', 'enabled': True,
               'topics': ULTRASONS, 'input_sensor_type': 'ALL',
               # "rien vu" = max_range : efface le cone (une personne partie disparait)
               'clear_on_max_reading': True,
               'mark_threshold': 0.8, 'clear_threshold': 0.2,
               'phi': 1.2, 'inflate_cone': 1.0, 'no_readings_timeout': 0.0}

lc = params('local_costmap', 'local_costmap')
lc.pop('voxel_layer', None)
lc.pop('robot_radius', None)
lc.update({'footprint': FOOTPRINT, 'footprint_padding': 0.02, 'width': 4, 'height': 4,
           'robot_base_frame': 'base_link',
           'plugins': ['obstacle_layer', 'range_layer', 'inflation_layer']})
lc['obstacle_layer'] = {'plugin': 'nav2_costmap_2d::ObstacleLayer', 'enabled': True,
                        'observation_sources': 'scan', 'scan': scan_source(3.5, 4.0)}
lc['range_layer'] = dict(range_layer)
lc['inflation_layer'] = dict(inflation)

gcm = params('global_costmap', 'global_costmap')
gcm.pop('robot_radius', None)
gcm.update({'footprint': FOOTPRINT, 'footprint_padding': 0.02, 'robot_base_frame': 'base_link'})
gcm['obstacle_layer'].update({'observation_sources': 'scan', 'scan': scan_source(5.5, 6.0)})
gcm['plugins'] = ['static_layer', 'obstacle_layer', 'range_layer', 'inflation_layer']
gcm['range_layer'] = dict(range_layer)
gcm['inflation_layer'] = dict(inflation)

# --- Collision monitor : dernier filtre avant les moteurs, voit aussi les ultrasons ---
cm = params('collision_monitor')
cm['observation_sources'] = ['scan', 'us_gauche', 'us_centre', 'us_droite']
for topic in ULTRASONS:
    cm['us_' + topic.rsplit('/', 1)[1]] = {'type': 'range', 'topic': topic,
                                           'obstacles_angle': 0.035, 'enabled': True}

# --- Vitesses et accelerations douces ---
vs = params('velocity_smoother')
vs.update({'max_velocity': [V_MAX, 0.0, W_MAX], 'min_velocity': [-0.15, 0.0, -W_MAX],
           'max_accel': [0.4, 0.0, 1.2], 'max_decel': [-0.8, 0.0, -1.6]})

bs = params('behavior_server')
bs.update({'max_rotational_vel': 0.6, 'min_rotational_vel': 0.2, 'rotational_acc_lim': 1.5})

with open(DST, 'w') as f:
    f.write('# GENERE par tools/navigation/generer_reglages_nav2.py a partir des parametres Nav2 par defaut.\n'
            '# Modifier le script plutot que ce fichier.\n')
    yaml.safe_dump(d, f, sort_keys=False, default_flow_style=None)
print('ecrit :', os.path.abspath(DST))
