"""Run the FOSSBot classroom world with Gazebo Harmonic and ROS 2 Jazzy."""
import hashlib
import os
from copy import deepcopy
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from urllib.parse import unquote, urlparse
from xml.etree import ElementTree

import numpy as np

import xacro

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import ExecuteProcess, IncludeLaunchDescription, RegisterEventHandler
from launch.event_handlers import OnShutdown
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch_ros.actions import Node
from nav2_common.launch import RewrittenYaml


# Binary STL stores a normal, three vertices and an attribute word per facet.
FACET = np.dtype([("normal", "<f4", 3), ("vertices", "<f4", (3, 3)), ("attribute", "<u2")])


def classroom_description(robot_xml, directory):
    """Bake CAD units into STL vertices so Gazebo renders every part at chassis scale."""
    robot = ElementTree.fromstring(robot_xml)
    converted = {}
    for mesh in robot.iter("mesh"):
        source = Path(unquote(urlparse(mesh.attrib["filename"]).path))
        scale = tuple(map(float, mesh.get("scale", "1 1 1").split()))
        if scale == (1, 1, 1):
            continue
        key = (source, scale)
        if key not in converted:
            raw = source.read_bytes()
            count = int.from_bytes(raw[80:84], "little")
            if len(raw) != 84 + count * FACET.itemsize:
                raise ValueError(f"Expected a binary CAD STL: {source}")
            digest = hashlib.sha256(raw + repr(scale).encode("ascii")).hexdigest()
            target = directory / f"{digest}-{source.name}"
            if not target.is_file():
                facets = np.frombuffer(raw, dtype=FACET, offset=84).copy()
                facets["vertices"] *= scale
                # Parallel classrooms can prepare the same mesh simultaneously.
                with NamedTemporaryFile(dir=directory, delete=False) as output:
                    pending = Path(output.name)
                    try:
                        output.write(raw[:84])
                        output.write(facets.tobytes())
                        output.flush()
                        pending.replace(target)
                    finally:
                        pending.unlink(missing_ok=True)
            converted[key] = target.as_uri()
        mesh.set("filename", converted[key])
        mesh.set("scale", "1 1 1")
    return ElementTree.tostring(robot, encoding="unicode")


def prepare_world(source, defaults, destination):
    tree = ElementTree.parse(source)
    world = tree.getroot().find("world")
    if world is None or not world.get("name"):
        raise ValueError(f"Select an SDF file containing a named Gazebo world: {source}")
    for include in world.findall("include"):
        uri = include.findtext("uri", "").strip()
        builtin = next((item for item in defaults if uri == "model://" + item.get("name")), None)
        if builtin is None:
            continue
        name = builtin.get("name")
        if any((source.parent / folder / name / "model.config").is_file() for folder in ("", "models")):
            continue
        entity = deepcopy(builtin)
        entity.set("name", include.findtext("name") or name)
        pose = include.find("pose")
        if pose is not None:
            entity.append(deepcopy(pose))
        world.insert(list(world).index(include), entity)
        world.remove(include)
    # Keep custom world systems and add the Harmonic systems the classroom requires.
    systems = {
        "physics": ("Physics", {}),
        "user-commands": ("UserCommands", {}),
        "scene-broadcaster": ("SceneBroadcaster", {}),
        "sensors": ("Sensors", {"render_engine": "ogre2"}),
        "imu": ("Imu", {}),
    }
    installed = {plugin.get("name") for plugin in world.findall("plugin")}
    for library, (system, options) in systems.items():
        name = "gz::sim::systems::" + system
        if name in installed:
            continue
        plugin = ElementTree.SubElement(world, "plugin", name=name, filename=f"gz-sim-{library}-system")
        for key, value in options.items():
            ElementTree.SubElement(plugin, key).text = value
    tree.write(destination, encoding="utf-8")
    return world.get("name")


def generate_launch_description():
    folder = Path(__file__).resolve().parent
    world = Path(os.environ.get("FOSSBOT_WORLD") or folder / "classroom.world").resolve()
    map_file = world.with_suffix(".yaml")
    if not map_file.is_file():
        map_file = folder / "unexplored.yaml"
    description = folder.parents[1] / "ws/src/fossbot_description"
    if not description.is_dir():
        description = Path(get_package_share_directory("fossbot_description"))

    shared = os.environ.get("FOSSBOT_SESSION_DIR")
    session = None if shared else TemporaryDirectory(prefix="fossbot-classroom-")
    session_dir = Path(shared or session.name)
    defaults = ElementTree.parse(folder / "world_defaults.sdf").getroot().find("world")
    stage = session_dir / "classroom.sdf"
    world_name = prepare_world(world, defaults, stage)
    bridge = session_dir / "bridge.yaml"
    bridge.write_text((folder / "bridge.yaml").read_text().replace("@WORLD@", world_name))
    meshes = session_dir / "meshes"
    meshes.mkdir(exist_ok=True)
    robot_xml = xacro.process_file(str(folder / "classroom_robot.xacro"),
                                   mappings={"description_dir": str(description),
                                             "classroom_physics": "true"}).toxml()
    robot_xml = classroom_description(robot_xml, meshes)
    model = session_dir / "fossbot.urdf"
    model.write_text(robot_xml)
    nav_launch = Path(get_package_share_directory("nav2_bringup")) / "launch"
    # Share the physical robot's tuned controller, footprint, speed limits and behavior tree.
    # Classroom worlds can start fully unexplored, so planning through unknown cells stays on.
    nav_params = RewrittenYaml(source_file=str(folder / "nav2.yaml"),
                               param_rewrites={"default_nav_to_pose_bt_xml": str(folder / "navigate.xml"),
                                               "allow_unknown": "true"})
    models = [str(world.parent), str(world.parent / "models"), os.environ.get("GZ_SIM_RESOURCE_PATH", "")]
    def cleanup(event, context):
        if session:
            session.cleanup()

    return LaunchDescription([
        RegisterEventHandler(OnShutdown(on_shutdown=cleanup)),
        ExecuteProcess(cmd=["gz", "sim", "-s", "-r", "--headless-rendering", str(stage)],
                       cwd=str(world.parent),
                       additional_env={"GZ_SIM_RESOURCE_PATH": os.pathsep.join(filter(None, models))}, output="screen"),
        Node(package="ros_gz_bridge", executable="parameter_bridge",
             parameters=[{"config_file": str(bridge)}], output="screen"),
        Node(package="tf2_ros", executable="static_transform_publisher",
             arguments=["--frame-id", "map", "--child-frame-id", "odom"]),
        Node(package="robot_state_publisher", executable="robot_state_publisher",
             parameters=[{"robot_description": robot_xml, "use_sim_time": True}]),
        Node(package="ros_gz_sim", executable="create",
             arguments=["-world", world_name, "-name", "fossbot", "-file", str(model), "-z", "0.023"]),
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
