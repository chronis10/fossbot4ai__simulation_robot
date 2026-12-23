"""Plan RViz's pending waypoints without sending a navigation command."""
import time

import rclpy
from action_msgs.msg import GoalStatus, GoalStatusArray
from geometry_msgs.msg import PoseStamped
from nav2_msgs.action import ComputePathThroughPoses
from nav_msgs.msg import Path
from rclpy.action import ActionClient
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, QoSProfile
from visualization_msgs.msg import Marker, MarkerArray


class WaypointPreview(Node):
    def __init__(self):
        super().__init__('fossbot_waypoint_preview')
        latched = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)
        self.preview = self.create_publisher(Path, '/fossbot/waypoint_preview', latched)
        self.create_subscription(MarkerArray, '/waypoints', self.on_waypoints, latched)
        self.active_actions = {}
        for name in ('navigate_to_pose', 'navigate_through_poses', 'follow_waypoints', 'follow_path'):
            self.create_subscription(
                GoalStatusArray, f'/{name}/_action/status',
                lambda msg, name=name: self.on_status(name, msg), latched)
        self.planner = ActionClient(self, ComputePathThroughPoses, '/compute_path_through_poses')
        self.poses = []
        self.pending_at = None
        self.requesting = False
        self.goal_handle = None
        self.generation = 0
        self.create_timer(.2, self.plan)

    def clear_preview(self):
        empty_path = Path()
        empty_path.header.frame_id = 'map'
        self.preview.publish(empty_path)
        self.generation += 1
        if self.goal_handle is not None:
            self.goal_handle.cancel_goal_async()

    def on_waypoints(self, msg):
        visible = [marker for marker in msg.markers if marker.action == Marker.ADD]
        poses = []
        for marker in visible:
            if marker.type == Marker.ARROW and marker.header.frame_id == 'map':
                pose = PoseStamped()
                pose.header.frame_id = 'map'
                pose.pose = marker.pose
                poses.append(pose)
        if poses == self.poses:
            return
        self.poses = poses
        self.clear_preview()
        self.pending_at = time.monotonic() + .6 if poses else None

    def on_status(self, name, msg):
        was_active = any(self.active_actions.values())
        self.active_actions[name] = any(
            entry.status in (GoalStatus.STATUS_ACCEPTED, GoalStatus.STATUS_EXECUTING,
                             GoalStatus.STATUS_CANCELING) for entry in msg.status_list)
        active = any(self.active_actions.values())
        if active and not was_active:
            self.clear_preview()
        elif was_active and not active and self.poses:
            self.pending_at = time.monotonic() + .6

    def plan(self):
        if (self.pending_at is None or time.monotonic() < self.pending_at or
                self.requesting or self.goal_handle is not None or any(self.active_actions.values())
                or not self.planner.server_is_ready()):
            return
        self.pending_at = None
        self.requesting = True
        goal = ComputePathThroughPoses.Goal()
        goal.goals = self.poses
        goal.use_start = False
        generation = self.generation
        self.planner.send_goal_async(goal).add_done_callback(
            lambda future: self.on_accept(future, generation))

    def on_accept(self, future, generation):
        self.requesting = False
        self.goal_handle = future.result()
        if not self.goal_handle.accepted:
            self.goal_handle = None
            return
        if generation != self.generation or any(self.active_actions.values()):
            self.goal_handle.cancel_goal_async()
        self.goal_handle.get_result_async().add_done_callback(
            lambda result: self.on_result(result, generation))

    def on_result(self, future, generation):
        self.goal_handle = None
        if generation != self.generation or any(self.active_actions.values()):
            return
        result = future.result()
        if result.status == GoalStatus.STATUS_SUCCEEDED:
            self.preview.publish(result.result.path)
        else:
            self.get_logger().info('Waypoint preview unavailable: ' + result.result.error_msg)


if __name__ == '__main__':
    rclpy.init()
    node = WaypointPreview()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()
