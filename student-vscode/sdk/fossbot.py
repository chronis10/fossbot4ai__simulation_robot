"""Student-facing ROS 2 interface. Use one Robot per script in a with block."""
import json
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
from std_msgs.msg import String
from std_srvs.srv import SetBool
from tf2_ros import Buffer, TransformListener

HAT_STATE = "/fossbot/hat/state"
HAT_INPUT = "/fossbot/hat/input"
PERIMETER = ("front_left", "front_right", "side_left", "side_right")
FLOOR = ("left", "center", "right")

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
        self.hat_writer = None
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
            value = self._read(Range, "/fossbot/ultrasonic").range
            if math.isnan(value):
                raise RuntimeError("The ultrasonic sensor is not answering. Check its cable.")
            return value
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

    def _hat(self, ready=lambda state: True):
        """Wait for a fresh HAT snapshot (simulated or physical) containing the reading."""
        if HAT_STATE not in self.subscriptions:
            def receive(msg):
                self.samples[HAT_STATE] = json.loads(msg.data)
            self.subscriptions[HAT_STATE] = self.node.create_subscription(String, HAT_STATE, receive, 1)
        self.samples.pop(HAT_STATE, None)
        self._wait(lambda: HAT_STATE in self.samples and ready(self.samples[HAT_STATE]),
                   "the FOSSBot HAT")
        return self.samples[HAT_STATE]

    def _hat_range(self, position):
        ranges = self._hat(lambda state: position in state["ranges"])["ranges"]
        return math.inf if ranges[position] is None else ranges[position]

    def get_ir_distance(self, position):
        """Perimeter IR distance in metres, or infinity outside its range."""
        if position not in PERIMETER:
            raise ValueError("Choose " + ", ".join(PERIMETER))
        return self._hat_range(position)

    def get_floor_distance(self, position):
        """Clearance under the given floor probe, in metres (simulator only)."""
        if position not in FLOOR:
            raise ValueError("Choose left, center or right")
        if self._hat().get("hardware"):
            raise RuntimeError("The physical FOSSBot's line sensors measure brightness, not distance. "
                               "Use get_floor_sensor() or check_on_line().")
        return self._hat_range("floor_" + position)

    def get_floor_sensor(self, position):
        """Floor brightness from 0 (black) to 1023 (white); raw line-sensor counts on the robot."""
        if position not in FLOOR:
            raise ValueError("Choose left, center or right")
        return self._hat(lambda state: position in state["floor"])["floor"][position]

    def check_on_line(self, position, threshold=200):
        """Detect a dark floor marking with a threshold adjustable for the stage."""
        if position not in FLOOR:
            raise ValueError("Choose left, center or right")
        probe = "floor_" + position
        state = self._hat(lambda state: position in state["floor"]
                          and (state.get("hardware") or probe in state["ranges"]))
        if not state.get("hardware") and state["ranges"][probe] is None:
            return False      # no floor within reach of the simulated probe
        return state["floor"][position] < threshold

    def get_light_sensor(self):
        """Relative brightness at the LDR from 0 to 1023."""
        return self._hat(lambda state: state["light"] is not None)["light"]

    def get_noise_detection(self):
        """Sound level from 0 to 100 percent: the Classroom slider in the simulator,
        the microphone's recent signal swing on the robot."""
        return self._hat()["noise"]

    def is_button_pressed(self, number):
        if type(number) is not int or not 1 <= number <= 4:
            raise ValueError("Choose a switch from 1 to 4")
        buttons = self._hat()["buttons"]
        if number > len(buttons):
            raise RuntimeError(f"SW{number} is unavailable. Reconnect with the updated extension.")
        return buttons[number - 1]

    def _set_hat(self, device, value, expected=None):
        if self.hat_writer is None:
            self.hat_writer = self.node.create_publisher(String, HAT_INPUT, 5)
        self._wait(lambda: self.hat_writer.get_subscription_count() > 0, "the FOSSBot HAT")
        self.hat_writer.publish(String(data=json.dumps({"device": device, "value": value})))
        self._hat(lambda state: state[device] == (value if expected is None else expected))

    def set_rgb(self, red, green, blue):
        values = [red, green, blue]
        if not all(type(v) is int and 0 <= v <= 255 for v in values):
            raise ValueError("RGB channels must be integers from 0 to 255")
        if self._hat().get("hardware"):
            # Each channel of the robot's LED is on or off: 128 and above turns it on.
            self._set_hat("rgb", values, [255 if v >= 128 else 0 for v in values])
        else:
            self._set_hat("rgb", values)

    def write_oled(self, text):
        if not isinstance(text, str) or len(text) > 168:
            raise ValueError("Use up to 168 characters for the OLED")
        if self._hat().get("hardware"):
            raise RuntimeError("The physical FOSSBot's OLED shows its own status and Wi-Fi screens.")
        self._set_hat("oled", text)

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
            OccupancyGrid, "/map", lambda msg: received.append(msg),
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
