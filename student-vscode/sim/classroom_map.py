"""Start the Nav2 map server and maintain a scan-updated classroom grid."""
import math
from array import array
import time

import cv2
import numpy as np
import rclpy
from lifecycle_msgs.msg import State, Transition
from lifecycle_msgs.srv import ChangeState, GetState
from nav_msgs.msg import OccupancyGrid
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, QoSProfile, qos_profile_sensor_data
from rclpy.time import Time
from sensor_msgs.msg import LaserScan
from tf2_ros import Buffer, TransformException, TransformListener


def yaw(q):
    return math.atan2(2 * (q.w*q.z + q.x*q.y), 1 - 2 * (q.y*q.y + q.z*q.z))


def activate_server(node):
    """A lost transition reply can still mean success. Read back state before retrying."""
    state = node.create_client(GetState, '/map_server/get_state')
    change = node.create_client(ChangeState, '/map_server/change_state')
    transitions = {State.PRIMARY_STATE_UNCONFIGURED: Transition.TRANSITION_CONFIGURE,
                   State.PRIMARY_STATE_INACTIVE: Transition.TRANSITION_ACTIVATE}

    def request(client, msg):
        future = client.call_async(msg)
        rclpy.spin_until_future_complete(node, future, timeout_sec=2)
        if future.done():
            return future.result()
        client.remove_pending_request(future)
        return None

    try:
        while rclpy.ok():
            if not state.wait_for_service(timeout_sec=1) or not change.wait_for_service(timeout_sec=1):
                continue
            reply = request(state, GetState.Request())
            if reply:
                current = reply.current_state.id
                if current == State.PRIMARY_STATE_ACTIVE:
                    node.get_logger().info('Classroom map server is active')
                    return
                if current in transitions:
                    cmd = ChangeState.Request()
                    cmd.transition.id = transitions[current]
                    request(change, cmd)
            time.sleep(0.2)
    finally:
        node.destroy_client(state)
        node.destroy_client(change)


class ClassroomMap(Node):
    def __init__(self):
        super().__init__('classroom_mapping')
        qos = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)
        self.publisher = self.create_publisher(OccupancyGrid, '/map', qos)
        self.tf = Buffer()
        self.listener = TransformListener(self.tf, self)
        self.grid = self.scan = None
        self.create_subscription(OccupancyGrid, '/classroom/base_map', self.load, qos)
        self.create_subscription(LaserScan, '/scan', self.receive_scan, qos_profile_sensor_data)
        self.create_timer(0.4, self.integrate)

    def load(self, grid):
        self.grid = grid
        self.cells = np.array(grid.data, dtype=np.int8).reshape(grid.info.height, grid.info.width)
        self.publisher.publish(grid)

    def receive_scan(self, scan):
        # Give odometry a chance to catch up to this scan's timestamp.
        if self.scan is None:
            self.scan = scan

    def integrate(self):
        scan = self.scan
        if scan is None or self.grid is None:
            return
        try:
            tf = self.tf.lookup_transform(self.grid.header.frame_id, scan.header.frame_id,
                                          Time.from_msg(scan.header.stamp)).transform
        except TransformException:
            # Skip scans outside TF history, e.g. while Gazebo first spawns the robot.
            if (self.get_clock().now() - Time.from_msg(scan.header.stamp)).nanoseconds > 1e9:
                self.scan = None
            return
        self.scan = None
        info = self.grid.info
        origin = info.origin
        angle = yaw(origin.orientation)
        dx, dy = tf.translation.x - origin.position.x, tf.translation.y - origin.position.y
        x = (dx * math.cos(angle) + dy * math.sin(angle)) / info.resolution
        y = (dy * math.cos(angle) - dx * math.sin(angle)) / info.resolution
        start = (math.floor(x), math.floor(y))
        heading = yaw(tf.rotation) - angle + scan.angle_min
        hits = []
        for i, measured in enumerate(scan.ranges):
            if math.isnan(measured) or measured < scan.range_min:
                continue
            distance = min(measured, scan.range_max) / info.resolution
            bearing = heading + i * scan.angle_increment
            end = (math.floor(x + distance * math.cos(bearing)),
                   math.floor(y + distance * math.sin(bearing)))
            cv2.line(self.cells, start, end, 0, 1)
            if measured < scan.range_max and 0 <= end[0] < info.width and 0 <= end[1] < info.height:
                hits.append(end)
        for col, row in hits:
            self.cells[row, col] = 100
        self.grid.data = array('b', self.cells.tobytes())
        self.grid.header.stamp = scan.header.stamp
        self.publisher.publish(self.grid)


if __name__ == '__main__':
    rclpy.init()
    node = ClassroomMap()
    try:
        activate_server(node)
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()
