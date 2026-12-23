"""Save and load maps made by SLAM Toolbox on the physical FOSSBot."""
import argparse
from collections import deque
import json
import math
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import time

import rclpy
from geometry_msgs.msg import Pose2D, PoseWithCovarianceStamped
from lifecycle_msgs.msg import State
from lifecycle_msgs.srv import GetState
from nav2_msgs.srv import ManageLifecycleNodes
from nav_msgs.msg import OccupancyGrid
from rclpy.qos import DurabilityPolicy, QoSProfile, qos_profile_sensor_data
from rclpy.time import Time
from sensor_msgs.msg import LaserScan
from slam_toolbox.srv import DeserializePoseGraph, SerializePoseGraph
from std_srvs.srv import Trigger


def request(node, service_type, name, values, timeout=15):
    client = node.create_client(service_type, name)
    try:
        if not client.wait_for_service(timeout_sec=5):
            raise RuntimeError(f"Map service unavailable: {name}")
        future = client.call_async(service_type.Request(**values))
        rclpy.spin_until_future_complete(node, future, timeout_sec=timeout)
        if not future.done():
            raise RuntimeError(f"Map request timed out: {name}")
        return future.result()
    finally:
        node.destroy_client(client)


def navigation(node, command):
    response = request(node, ManageLifecycleNodes, '/lifecycle_manager_navigation/manage_nodes',
                       {'command': command}, timeout=35)
    if not response.success:
        raise RuntimeError("Nav2 could not change state")


def save(node, root, name):
    destination = root / name
    if destination.exists():
        raise RuntimeError("A map with this name already exists")
    with TemporaryDirectory(prefix='.saving-', dir=root) as temp:
        stage = Path(temp)
        stem = stage / 'map'
        result = request(node, SerializePoseGraph, '/slam_toolbox/serialize_map',
                         {'filename': str(stem)})
        if result.result != SerializePoseGraph.Response.RESULT_SUCCESS:
            raise RuntimeError("SLAM Toolbox could not save the pose graph")
        if not (stem.with_suffix('.posegraph').is_file() and stem.with_suffix('.data').is_file()):
            raise RuntimeError("SLAM Toolbox did not produce both map data files")
        subprocess.run(
            ['ros2', 'run', 'nav2_map_server', 'map_saver_cli', '-t', '/map', '-f', str(stem),
             '--fmt', 'pgm', '--free', '0.19', '--ros-args', '-p', 'save_map_timeout:=8.0'],
            check=True, capture_output=True, timeout=15,
        )
        stage.rename(destination)


def load_graph(node, stem, pose, maps):
    request_values = {'filename': str(stem), 'match_type': DeserializePoseGraph.Request.START_AT_FIRST_NODE}
    if pose is not None:
        request_values.update(match_type=DeserializePoseGraph.Request.START_AT_GIVEN_POSE,
                              initial_pose=Pose2D(x=pose[0], y=pose[1], theta=pose[2]))
    request(node, DeserializePoseGraph, '/slam_toolbox/deserialize_map', request_values)
    loaded_at = node.get_clock().now().nanoseconds
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        rclpy.spin_once(node, timeout_sec=.1)
        if maps:
            stamp = maps[-1].header.stamp
            if stamp.sec * 10**9 + stamp.nanosec >= loaded_at:
                return
    raise RuntimeError("Loaded map did not update. Check that the LiDAR is online before resuming navigation.")


def rviz_pose(node, poses):
    poses.clear()
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        rclpy.spin_once(node, timeout_sec=.1)
        if poses and poses[-1].header.frame_id == 'map':
            pose = poses[-1].pose.pose
            q = pose.orientation
            yaw = math.atan2(2 * (q.w * q.z + q.x * q.y), 1 - 2 * (q.y * q.y + q.z * q.z))
            values = (pose.position.x, pose.position.y, yaw)
            if all(math.isfinite(value) for value in values):
                return values
    raise RuntimeError("No robot pose received. Reload the map and set position and heading with 2D Pose Estimate in RViz. Navigation is paused.")


def auto_pose(node, stem):
    """Match the live LiDAR against the saved grid. Return (pose or None, reason)."""
    import cv2
    import yaml
    from tf2_ros import Buffer, TransformException, TransformListener
    import scan_locate

    meta = yaml.safe_load(stem.with_suffix('.yaml').read_text())
    image = cv2.imread(str(stem.with_suffix('.pgm')), cv2.IMREAD_GRAYSCALE)
    if image is None:
        return None, "The saved map has no occupancy image."
    scans = []
    subscription = node.create_subscription(LaserScan, '/scan', lambda msg: scans.append(msg),
                                            qos_profile_sensor_data)
    transforms = Buffer()
    listener = TransformListener(transforms, node)
    mount = None
    deadline = time.monotonic() + 10
    try:
        while time.monotonic() < deadline and (len(scans) < 5 or mount is None):
            rclpy.spin_once(node, timeout_sec=.1)
            if scans and mount is None:
                try:
                    t = transforms.lookup_transform('base_footprint', scans[0].header.frame_id, Time())
                except TransformException:
                    continue
                q = t.transform.rotation
                mount = (t.transform.translation.x, t.transform.translation.y,
                         math.atan2(2 * (q.w * q.z + q.x * q.y), 1 - 2 * (q.y * q.y + q.z * q.z)))
    finally:
        node.destroy_subscription(subscription)
        getattr(listener, 'unregister', lambda: None)()
    if len(scans) < 5 or mount is None:
        return None, "No LiDAR scan received."
    import numpy as np
    points = np.concatenate([scan_locate.scan_points(s.ranges, s.angle_min, s.angle_increment,
                                                     s.range_min, s.range_max, mount) for s in scans])
    if len(points) < 50:
        return None, "The LiDAR sees too few walls."
    grid = scan_locate.Grid(image, meta['resolution'], meta['origin'])
    return scan_locate.decide(scan_locate.locate(grid, points))


def load(node, root, name, pose, use_rviz_pose, use_auto_pose=False):
    stem = root / name / 'map'
    if not (stem.with_suffix('.posegraph').is_file() and stem.with_suffix('.data').is_file()):
        raise RuntimeError("The saved map is missing its SLAM data")
    if use_auto_pose:
        pose, reason = auto_pose(node, stem)
        if pose is not None:
            print(f"Located the robot automatically at x={pose[0]:.2f} y={pose[1]:.2f} "
                  f"yaw={pose[2]:.2f}. {reason}", flush=True)
            use_rviz_pose = False
        elif use_rviz_pose:
            print(f"Could not locate the robot automatically. {reason} "
                  "Set the pose with 2D Pose Estimate in RViz.", flush=True)
        else:
            raise RuntimeError(f"Could not locate the robot automatically. {reason}")
    commands = ManageLifecycleNodes.Request
    active = request(node, Trigger, '/lifecycle_manager_navigation/is_active', {}).success
    state = request(node, GetState, '/controller_server/get_state', {}).current_state.id
    if active or state == State.PRIMARY_STATE_ACTIVE:
        navigation(node, commands.PAUSE)
    maps = deque(maxlen=1)
    node.create_subscription(OccupancyGrid, '/map', lambda msg: maps.append(msg),
        QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL))
    poses = deque(maxlen=1)
    if use_rviz_pose:
        node.create_subscription(PoseWithCovarianceStamped, '/initialpose', lambda msg: poses.append(msg), 10)
        load_graph(node, stem, None, maps)
        pose = rviz_pose(node, poses)
    load_graph(node, stem, pose, maps)
    if active or state in (State.PRIMARY_STATE_ACTIVE, State.PRIMARY_STATE_INACTIVE):
        navigation(node, commands.RESUME)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('list', 'save', 'load'))
    parser.add_argument('name', nargs='?')
    parser.add_argument('--root', type=Path, default=Path('/maps'))
    pose_options = parser.add_mutually_exclusive_group()
    pose_options.add_argument('--pose', nargs=3, type=float, metavar=('X', 'Y', 'YAW'))
    pose_options.add_argument('--rviz-pose', action='store_true')
    parser.add_argument('--auto-pose', action='store_true',
                        help='match the live LiDAR to the map first; with --rviz-pose, fall back to RViz')
    args = parser.parse_args()
    if args.auto_pose and args.pose:
        parser.error('--auto-pose cannot be combined with --pose')
    args.root.mkdir(parents=True, exist_ok=True)
    if args.action == 'list':
        print(json.dumps(sorted(path.name for path in args.root.iterdir()
              if not path.name.startswith('.') and (path / 'map.posegraph').is_file()
              and (path / 'map.data').is_file())))
        return
    if (not args.name or not args.name[0].isalnum() or len(args.name) > 80
            or not all(c.isalnum() or c in ' _-' for c in args.name)):
        parser.error('Invalid map name')
    rclpy.init()
    node = rclpy.create_node('fossbot_physical_maps')
    try:
        if args.action == 'save':
            save(node, args.root, args.name)
        else:
            load(node, args.root, args.name, args.pose, args.rviz_pose, args.auto_pose)
    except (RuntimeError, subprocess.SubprocessError) as error:
        parser.exit(1, str(error) + '\n')
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()
