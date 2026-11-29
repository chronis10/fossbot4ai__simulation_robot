"""Student-facing ROS 2 interface. Use one Robot per script in a with block."""
import math
import os
import time
from collections import namedtuple

import rclpy
from cv_bridge import CvBridge
from geometry_msgs.msg import Twist
from nav_msgs.msg import OccupancyGrid, Odometry
from rclpy.action import ActionClient
from rclpy.context import Context
from rclpy.executors import SingleThreadedExecutor
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, QoSProfile, qos_profile_sensor_data
from sensor_msgs.msg import Image, Imu, JointState, LaserScan, Range
from std_srvs.srv import SetBool
from tf2_ros import Buffer, TransformListener

Pose = namedtuple("Pose", "x y yaw")


def yaw_of(q):
    return math.atan2(2 * (q.w * q.z + q.x * q.y), 1 - 2 * (q.y ** 2 + q.z ** 2))


def pose_of(pose):
    return Pose(pose.position.x, pose.position.y, yaw_of(pose.orientation))


class Robot:
    def __init__(self, timeout=4.0):
        self.timeout = timeout
        self.context = Context()
        rclpy.init(context=self.context)
        self.node = Node(f"student_{os.getpid()}", context=self.context)
        self.executor = SingleThreadedExecutor(context=self.context)
        self.executor.add_node(self.node)
        self.subscriptions = {}
        self.samples = {}
        self.velocity = self.node.create_publisher(Twist, "/cmd_vel", 1)
        self.motor = None
        self.last_drive = None
        self.nav = None
        self.converter = CvBridge()
        self.tf = Buffer()
        self.listener = TransformListener(self.tf, self.node)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        try:
            self.stop()
        finally:
            self.executor.shutdown()
            self.node.destroy_node()
            self.context.shutdown()

    def _wait(self, ready, label, timeout=None):
        deadline = time.monotonic() + (self.timeout if timeout is None else timeout)
        while not ready():
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError(f"Timed out waiting for {label}")
            self.executor.spin_once(timeout_sec=min(remaining, 0.05))

    def _read(self, kind, topic):
        if topic not in self.subscriptions:
            self.subscriptions[topic] = self.node.create_subscription(
                kind, topic, lambda msg: self.samples.update({topic: msg}), qos_profile_sensor_data)
        self.samples.pop(topic, None)
        self._wait(lambda: topic in self.samples, topic)
        return self.samples[topic]

    def get_distance(self, sensor="lidar"):
        """Forward distance in metres. Infinity means no return in range."""
        if sensor == "ultrasonic":
            return self._read(Range, "/fossbot/ultrasonic").range
        if sensor != "lidar":
            raise ValueError("Choose lidar or ultrasonic")
        scan = self._read(LaserScan, "/scan")
        # Account for the physical mounting angle of the scanner.
        if not scan.ranges or not scan.angle_increment:
            raise ValueError("Empty scan")
        frame = scan.header.frame_id
        stamp = rclpy.time.Time()
        self._wait(lambda: self.tf.can_transform("base_footprint", frame, stamp), f"TF for {frame}")
        q = self.tf.lookup_transform("base_footprint", frame, stamp).transform.rotation
        offset = yaw_of(q)

        def bearing(i):
            return math.remainder(offset + scan.angle_min + i * scan.angle_increment, 2 * math.pi)
        index = min(range(len(scan.ranges)), key=lambda i: abs(bearing(i)))
        if abs(bearing(index)) > abs(scan.angle_increment) * 0.51:
            raise ValueError("Scan does not cover the forward direction")
        value = scan.ranges[index]
        if value != math.inf and not scan.range_min <= value <= scan.range_max:
            raise ValueError("Invalid range")
        return value

    def get_localization(self, frame="odom"):
        """Pose in odometry or another TF frame (metres, metres, radians)."""
        if frame == "odom":
            return pose_of(self._read(Odometry, "/odom").pose.pose)
        stamp = rclpy.time.Time()
        self._wait(lambda: self.tf.can_transform(frame, "base_footprint", stamp), f"localization in {frame}")
        tf = self.tf.lookup_transform(frame, "base_footprint", stamp).transform
        return Pose(tf.translation.x, tf.translation.y, yaw_of(tf.rotation))

    def get_image(self):
        """BGR image as a NumPy array."""
        return self.converter.imgmsg_to_cv2(self._read(Image, "/camera/image_raw"), "bgr8")

    def get_imu(self):
        return self._read(Imu, "/imu/data_raw")

    def get_encoders(self):
        """JointState, including joint names, positions (rad) and velocities (rad/s)."""
        return self._read(JointState, "/joint_states")

    def enable_motors(self, enabled=True):
        client = self.node.create_client(SetBool, "/fossbot/enable_motors")
        try:
            self._wait(client.service_is_ready, client.srv_name)
            future = client.call_async(SetBool.Request(data=enabled))
            self._wait(future.done, client.srv_name)
            if not future.result().success:
                raise RuntimeError(future.result().message)
        finally:
            self.node.destroy_client(client)

    def _drive(self, publisher, msg):
        self._wait(lambda: publisher.get_subscription_count() > 0, publisher.topic_name)
        publisher.publish(msg)
        self.last_drive = (publisher, type(msg))

    def drive(self, linear, angular):
        """Forward m/s and counterclockwise rad/s."""
        if not all(map(math.isfinite, (linear, angular))):
            raise ValueError("Speeds must be finite")
        msg = Twist()
        msg.linear.x, msg.angular.z = float(linear), float(angular)
        self._drive(self.velocity, msg)

    def set_wheel_speeds(self, left, right, track=0.1866):
        """Left/right rim speeds in m/s, converted to differential-drive twist."""
        if not math.isfinite(track) or track <= 0:
            raise ValueError("Track must be positive")
        self.drive((left + right) / 2, (right - left) / track)

    def set_motors(self, left, right):
        """Raw signed duty on the physical bridge. Refresh within 0.5 seconds."""
        if not all(-1 <= v <= 1 for v in (left, right)):
            raise ValueError("Duty must be between -1 and 1")
        from fossbot_msgs.msg import MotorCommand
        if self.motor is None:
            self.motor = self.node.create_publisher(MotorCommand, "/fossbot/motor_cmd", 1)
        self._drive(self.motor, MotorCommand(left=float(left), right=float(right)))

    def stop(self):
        if self.last_drive:
            publisher, kind = self.last_drive
            publisher.publish(kind())
            self.last_drive = None

    def wait_for_map(self):
        """Wait until the map publisher has supplied a grid for navigation."""
        received = []
        subscription = self.node.create_subscription(
            OccupancyGrid, "/map", received.append,
            QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL))
        try:
            self._wait(lambda: bool(received), "/map")
        finally:
            self.node.destroy_subscription(subscription)

    def wait_for_navigation(self):
        """Wait for the Nav2 navigator to finish its lifecycle startup."""
        from lifecycle_msgs.msg import State
        from lifecycle_msgs.srv import GetState

        client = self.node.create_client(GetState, "/bt_navigator/get_state")
        try:
            self._wait(client.service_is_ready, client.srv_name)
            deadline = time.monotonic() + self.timeout
            while time.monotonic() < deadline:
                state = client.call_async(GetState.Request())
                self._wait(state.done, client.srv_name, deadline - time.monotonic())
                if state.result().current_state.id == State.PRIMARY_STATE_ACTIVE:
                    return
                time.sleep(0.2)
            raise TimeoutError("Nav2 did not become active")
        finally:
            self.node.destroy_client(client)

    def navigate(self, x, y, yaw=0.0, frame="map", timeout=60):
        """Wait for a Nav2 NavigateToPose goal, in metres and radians."""
        from action_msgs.msg import GoalStatus
        from nav2_msgs.action import NavigateToPose
        if not all(map(math.isfinite, (x, y, yaw))):
            raise ValueError("Goal coordinates must be finite")
        if self.nav is None:
            self.nav = ActionClient(self.node, NavigateToPose, "/navigate_to_pose")
        self._wait(self.nav.server_is_ready, "/navigate_to_pose (start Nav2 first)")
        goal = NavigateToPose.Goal()
        goal.pose.header.frame_id = frame
        pose = goal.pose.pose
        pose.position.x, pose.position.y = float(x), float(y)
        pose.orientation.z, pose.orientation.w = math.sin(yaw / 2), math.cos(yaw / 2)
        sent = self.nav.send_goal_async(goal)
        self._wait(sent.done, "Nav2 goal acceptance")
        handle = sent.result()
        if not handle.accepted:
            raise RuntimeError("Nav2 rejected the goal")
        result = handle.get_result_async()
        try:
            self._wait(result.done, "Nav2 result", timeout)
        except (TimeoutError, KeyboardInterrupt):
            cancel = handle.cancel_goal_async()
            self._wait(cancel.done, "Nav2 cancellation")
            raise
        if result.result().status != GoalStatus.STATUS_SUCCEEDED:
            raise RuntimeError(f"Navigation ended with status {result.result().status}")
