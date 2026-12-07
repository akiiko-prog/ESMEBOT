from setuptools import setup

package_name = 'robot_base'

setup(
    name=package_name,
    version='0.1.0',
    packages=[package_name],
    data_files=[
        ('share/ament_index/resource_index/packages', ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='equipe robot',
    maintainer_email='robot@example.com',
    description='Pont /cmd_vel -> ESP32 (BTS7960) et pilotage clavier',
    license='MIT',
    entry_points={
        'console_scripts': [
            'base_node = robot_base.base_node:main',
            'teleop_clavier = robot_base.teleop_clavier:main',
            'scan_normalizer = robot_base.scan_normalizer:main',
        ],
    },
)
