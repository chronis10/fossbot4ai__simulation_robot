"""Humble practice world. Gazebo supplies world-referenced odometry."""
from pathlib import Path

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import ExecuteProcess, IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch_ros.actions import Node


def generate_launch_description():
    folder = Path(__file__).parent
    nav_launch = Path(get_package_share_directory("nav2_bringup")) / "launch"
    return LaunchDescription([
        ExecuteProcess(cmd=["gzserver", "-s", "libgazebo_ros_init.so",
                            str(folder / "classroom.world")], output="screen"),
        Node(package="tf2_ros", executable="static_transform_publisher",
             arguments=["--frame-id", "map", "--child-frame-id", "odom"]),
        Node(package="tf2_ros", executable="static_transform_publisher",
             arguments=["--frame-id", "base_footprint", "--child-frame-id", "base_link"]),
        Node(package="nav2_map_server", executable="map_server", name="map_server",
             parameters=[{"use_sim_time": True, "yaml_filename": str(folder / "classroom.yaml")}]),
        Node(package="nav2_lifecycle_manager", executable="lifecycle_manager",
             name="classroom_map_manager", parameters=[{"autostart": True,
             "use_sim_time": True, "node_names": ["map_server"]}]),
        IncludeLaunchDescription(PythonLaunchDescriptionSource(str(nav_launch / "navigation_launch.py")),
                                 launch_arguments={"use_sim_time": "true", "autostart": "true"}.items()),
    ])
