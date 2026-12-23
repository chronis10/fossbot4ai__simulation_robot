"""One-shot ROS checks and the manual velocity publisher for the classroom panel."""
import json
import math
import os
from pathlib import Path
from shutil import copyfile
import sys
import time
from threading import Lock, Thread
from tempfile import TemporaryDirectory

import rclpy
from geometry_msgs.msg import Twist
from nav_msgs.msg import OccupancyGrid, Odometry
from rclpy.qos import DurabilityPolicy, QoSProfile, qos_profile_sensor_data
from sensor_msgs.msg import Image, LaserScan
import yaml


def ready(node, classroom):
    waiting = {'odometry'}
    node.create_subscription(Odometry, '/odom', lambda _: waiting.discard('odometry'), qos_profile_sensor_data)
    if classroom:
        waiting.update(('camera', 'lidar', 'map'))
        node.create_subscription(Image, '/camera/image_raw', lambda _: waiting.discard('camera'),
                                 qos_profile_sensor_data)
        node.create_subscription(LaserScan, '/scan', lambda _: waiting.discard('lidar'),
                                 qos_profile_sensor_data)
        node.create_subscription(OccupancyGrid, '/map', lambda _: waiting.discard('map'),
                                 QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL))
    deadline = time.monotonic() + 45
    while waiting and time.monotonic() < deadline:
        rclpy.spin_once(node, timeout_sec=0.1)
    if waiting:
        raise RuntimeError('No ' + ' or '.join(sorted(waiting)) + ' received. Check the connection and reconnect.')


def load_map(node, filename):
    # The server cannot see the helper's read-only mount for a browsed map.
    # Hand it a self-contained copy from the directory shared with this session.
    with TemporaryDirectory(dir=os.environ["FOSSBOT_SESSION_DIR"]) as stage:
        source = Path(filename)
        config = yaml.safe_load(source.read_text())
        image = source.parent / config["image"]
        staged_image = Path(stage) / ("occupancy" + image.suffix)
        copyfile(image, staged_image)
        config["image"] = staged_image.name
        staged_map = Path(stage) / "map.yaml"
        staged_map.write_text(yaml.safe_dump(config))
        request_map(node, str(staged_map))


def request_map(node, filename):
    from nav2_msgs.srv import LoadMap
    client = node.create_client(LoadMap, '/map_server/load_map')
    if not client.wait_for_service(timeout_sec=5):
        raise RuntimeError('The Gazebo map server is unavailable.')
    future = client.call_async(LoadMap.Request(map_url=filename))
    rclpy.spin_until_future_complete(node, future, timeout_sec=10)
    if not future.done():
        raise RuntimeError('Map server did not reply. Check the map view before retrying.')
    result = future.result()
    if result.result != LoadMap.Response.RESULT_SUCCESS:
        raise ValueError(f'Map server rejected the map (code {result.result}). Check the YAML and its image.')


def stop_navigation(node, writer):
    from action_msgs.srv import CancelGoal

    actions = ('navigate_to_pose', 'navigate_through_poses', 'follow_waypoints',
               'follow_path', 'assisted_teleop', 'drive_on_heading', 'backup', 'spin')
    clients = [node.create_client(CancelGoal, f'/{name}/_action/cancel_goal') for name in actions]
    deadline = time.monotonic() + 1.5
    futures = {}
    try:
        while time.monotonic() < deadline:
            writer.publish(Twist())
            for client in clients:
                if client not in futures and client.service_is_ready():
                    futures[client] = client.call_async(CancelGoal.Request())
            if len(futures) == len(clients) and all(future.done() for future in futures.values()):
                return
            rclpy.spin_once(node, timeout_sec=.03)
    finally:
        for client in clients:
            node.destroy_client(client)


def drive(node, hardware=False):
    writer = node.create_publisher(Twist, '/fossbot/manual_cmd_vel' if hardware else '/cmd_vel', 1)
    if hardware:
        stop_navigation(node, writer)
    lock = Lock()
    latest = None
    closed = False

    def read():
        nonlocal latest, closed
        try:
            for line in sys.stdin:
                command = json.loads(line)
                stamp, forward, turn = command
                if not all(math.isfinite(v) for v in command) or max(abs(forward), abs(turn)) > 1:
                    break
                with lock:
                    latest = stamp / 1000, forward, turn
        finally:
            with lock:
                closed = True

    Thread(target=read, daemon=True).start()
    try:
        print('ready', flush=True)
        while rclpy.ok():
            with lock:
                sample, done = latest, closed
            if done:
                break
            msg = Twist()
            if sample and 0 <= time.time() - sample[0] <= .35:
                msg.linear.x = .18 * sample[1]
                msg.angular.z = .9 * sample[2]
            writer.publish(msg)
            time.sleep(.05)
    finally:
        if rclpy.ok():
            writer.publish(Twist())
            time.sleep(.08)


if __name__ == '__main__':
    rclpy.init()
    node = rclpy.create_node(f'classroom_controls_{os.getpid()}')
    try:
        if sys.argv[1] == 'drive':
            drive(node, 'hardware' in sys.argv[2:])
        elif sys.argv[1] == 'load':
            load_map(node, sys.argv[2])
        elif sys.argv[1] == 'ready':
            ready(node, sys.argv[2] == 'classroom')
    except Exception as error:
        sys.exit(str(error))
    finally:
        node.destroy_node()
        rclpy.try_shutdown()
