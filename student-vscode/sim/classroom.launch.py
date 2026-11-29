"""Humble practice world. Gazebo supplies world-referenced odometry."""
import os
from pathlib import Path
from xml.etree import ElementTree

import xacro

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, ExecuteProcess, IncludeLaunchDescription
from launch.conditions import IfCondition
from launch.substitutions import LaunchConfiguration
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch_ros.actions import Node
from nav2_common.launch import RewrittenYaml


def generate_launch_description():
    folder = Path(__file__).parent
    world = Path(os.environ.get("FOSSBOT_WORLD") or folder / "classroom.world").resolve()
    if ElementTree.parse(world).getroot().find("world") is None:
        raise ValueError(f"Select an SDF file containing a Gazebo <world>: {world}")
    map_file = world.with_suffix(".yaml")
    if not map_file.is_file():
        map_file = folder / "unexplored.yaml"
    models = [str(world.parent), str(world.parent / "models"), os.environ.get("GAZEBO_MODEL_PATH", "")]
    description = folder.parents[1] / "ws/src/fossbot_description"
    if not description.is_dir():
        description = folder.parent / "fossbot_description"
    robot_xml = xacro.process_file(str(folder / "classroom_robot.xacro"),
                                   mappings={"description_dir": str(description)}).toxml()
    nav_launch = Path(get_package_share_directory("nav2_bringup")) / "launch"
    # On this CAD model base_link is rotated 90 degrees from the drive direction.
    nav_params = RewrittenYaml(source_file=str(nav_launch.parent / "params/nav2_params.yaml"),
                               param_rewrites={"robot_base_frame": "base_footprint"})
    return LaunchDescription([
        DeclareLaunchArgument("desktop", default_value="true" if os.environ.get("DISPLAY") else "false"),
        ExecuteProcess(cmd=["gzclient"], condition=IfCondition(LaunchConfiguration("desktop"))),
        Node(package="rviz2", executable="rviz2", arguments=["-d", str(folder / "classroom.rviz")],
             parameters=[{"use_sim_time": True}], condition=IfCondition(LaunchConfiguration("desktop"))),
        ExecuteProcess(cmd=["gzserver", "-s", "libgazebo_ros_init.so", "-s", "libgazebo_ros_factory.so",
                            str(world)], cwd=str(world.parent),
                       additional_env={"GAZEBO_MODEL_PATH": os.pathsep.join(filter(None, models))}, output="screen"),
        Node(package="tf2_ros", executable="static_transform_publisher",
             arguments=["--frame-id", "map", "--child-frame-id", "odom"]),
        Node(package="robot_state_publisher", executable="robot_state_publisher",
             parameters=[{"robot_description": robot_xml, "use_sim_time": True}]),
        Node(package="gazebo_ros", executable="spawn_entity.py",
             arguments=["-entity", "fossbot", "-topic", "/robot_description", "-z", "0.023"]),
        ExecuteProcess(cmd=["/usr/bin/python3", str(folder / "hat_node.py")], output="screen"),
        Node(package="nav2_map_server", executable="map_server", name="map_server",
             parameters=[{"use_sim_time": True, "topic_name": "/classroom/base_map",
                          "yaml_filename": str(map_file)}]),
        ExecuteProcess(cmd=["/usr/bin/python3", str(folder / "classroom_map.py"),
                            "--ros-args", "-p", "use_sim_time:=true"], output="screen"),
        IncludeLaunchDescription(PythonLaunchDescriptionSource(str(nav_launch / "navigation_launch.py")),
                                 launch_arguments={"use_sim_time": "true", "autostart": "true",
                                                   "params_file": nav_params}.items()),
    ])
