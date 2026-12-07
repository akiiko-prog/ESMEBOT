# Environnement ROS complet du robot : source ~/robot_env.sh
source /opt/ros/jazzy/setup.bash
source ~/ldlidar_ros2_ws/install/local_setup.bash
source ~/imu_ws/install/local_setup.bash
source ~/rf2o_ws/install/local_setup.bash
source ~/robot_ws/install/local_setup.bash

# Tout tourne sur le Pi : ne pas chercher/annoncer de noeuds ROS sur le reseau IONIS
export ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
