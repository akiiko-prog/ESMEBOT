from glob import glob

from setuptools import setup

package_name = 'robot_nav'

setup(
    name=package_name,
    version='0.1.0',
    packages=[],
    data_files=[
        ('share/ament_index/resource_index/packages', ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        ('share/' + package_name + '/launch', glob('launch/*.launch.py')),
        ('share/' + package_name + '/config', glob('config/*.yaml')),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='equipe robot',
    maintainer_email='robot@example.com',
    description='Cartographie et navigation Nav2 du robot guide',
    license='MIT',
)
