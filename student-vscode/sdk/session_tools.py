"""One-shot ROS checks and the manual velocity publisher for the classroom panel."""
import json
import math
import os
import sys
import time
from threading import Lock, Thread

import rclpy
from geometry_msgs.msg import Twist
from nav_msgs.msg import OccupancyGrid, Odometry
from rclpy.qos import DurabilityPolicy, QoSProfile, qos_profile_sensor_data


def ready(node, classroom):
    waiting = {'odometry'}
    node.create_subscription(Odometry, '/odom', lambda _: waiting.discard('odometry'), qos_profile_sensor_data)
    if classroom:
        waiting.add('map')
        node.create_subscription(OccupancyGrid, '/map', lambda _: waiting.discard('map'),
                                 QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL))
    deadline = time.monotonic() + 45
    while waiting and time.monotonic() < deadline:
        rclpy.spin_once(node, timeout_sec=0.1)
    if waiting:
        raise RuntimeError('No ' + ' or '.join(sorted(waiting)) + ' received. Check the connection and reconnect.')


def load_map(node, filename):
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


def drive(node):
    writer = node.create_publisher(Twist, '/cmd_vel', 1)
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
            drive(node)
        elif sys.argv[1] == 'load':
            load_map(node, sys.argv[2])
        elif sys.argv[1] == 'ready':
            ready(node, sys.argv[2] == 'classroom')
    except Exception as error:
        sys.exit(str(error))
    finally:
        node.destroy_node()
        rclpy.try_shutdown()
