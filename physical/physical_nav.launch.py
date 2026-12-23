from pathlib import Path

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import ExecuteProcess, IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch_ros.actions import Node


def generate_launch_description():
    config = Path(__file__).parent
    slam = Path(get_package_share_directory('slam_toolbox')) / 'launch'
    nav = Path(get_package_share_directory('nav2_bringup')) / 'launch'
    return LaunchDescription([
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(str(slam / 'online_async_launch.py')),
            launch_arguments={'use_sim_time': 'false', 'use_lifecycle_manager': 'true',
                              'slam_params_file': str(config / 'slam-fresh.yaml')}.items()),
        Node(package='nav2_lifecycle_manager', executable='lifecycle_manager',
             name='lifecycle_manager_localization', output='screen',
             parameters=[{'autostart': True, 'node_names': ['slam_toolbox'], 'bond_timeout': 12.0}]),
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(str(nav / 'navigation_launch.py')),
            launch_arguments={'params_file': str(config / 'nav2.yaml'), 'use_sim_time': 'false',
                              'autostart': 'false', 'use_respawn': 'true'}.items()),
        ExecuteProcess(cmd=['python3', '-u', str(config / 'connection_start.py')], output='screen'),
    ])
