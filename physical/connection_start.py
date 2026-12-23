"""Start navigation when the hardware bridge is online."""
import json
import os
import socket
import time
from collections import deque

import rclpy
from fossbot_msgs.msg import LinkStatus
from nav2_msgs.srv import ManageLifecycleNodes
from rclpy.node import Node
from rclpy.time import Time
from tf2_ros import Buffer, TransformListener
from std_srvs.srv import Trigger


class ConnectionStart(Node):
    def __init__(self):
        super().__init__('fossbot_navigation_start')
        self.last_link = None
        self.last_seen = False
        self.start_pending = False
        self.navigation_paused = False
        self.reset_pending = deque()
        self.boot_id = None
        self.last_boot_check = 0.0
        # scripts/physical_stack.sh start sets the robot address.
        self.robot_host = os.environ['FOSSBOT_ROBOT_HOST']
        self.create_subscription(LinkStatus, '/fossbot/link_status', self.on_link, 10)
        self.create_timer(1, self.check)
        self.active = {part: self.create_client(Trigger, f'/lifecycle_manager_{part}/is_active')
                       for part in ('localization', 'navigation')}
        self.manage = {part: self.create_client(ManageLifecycleNodes, f'/lifecycle_manager_{part}/manage_nodes')
                       for part in self.active}
        self.job = None
        self.job_deadline = 0.0
        self.transforms = Buffer()
        self.listener = TransformListener(self.transforms, self)

    def submit(self, future, timeout):
        self.job = future
        self.job_deadline = time.monotonic() + timeout

    def on_link(self, msg):
        if msg.connected:
            self.last_link = time.monotonic()

    def check_robot_boot(self):
        try:
            with socket.create_connection((self.robot_host, 5007), timeout=.25) as peer:
                peer.sendall(b'{"op":"status"}\n')
                with peer.makefile('rb') as reply:
                    boot_id = json.loads(reply.readline(4096)).get('boot_id')
        except (OSError, ValueError):
            return
        if not boot_id:
            return
        if self.boot_id is not None and boot_id != self.boot_id:
            self.get_logger().info('Robot reboot detected; clearing the live map')
            self.reset_pending = deque(('navigation', 'localization'))
            self.start_pending = True
        self.boot_id = boot_id

    def check(self):
        online = self.last_link is not None and time.monotonic() - self.last_link < 2.5
        if online and not self.last_seen:
            self.start_pending = True
        elif not online and self.last_seen:
            if "navigation" not in self.reset_pending:
                self.reset_pending.appendleft("navigation")
        self.last_seen = online
        if online and time.monotonic() - self.last_boot_check >= 2:
            self.last_boot_check = time.monotonic()
            self.check_robot_boot()
        if self.job is not None:
            if not self.job.done():
                if time.monotonic() < self.job_deadline:
                    return
                self.job.cancel()
            self.job = None
        if self.reset_pending:
            part = self.reset_pending[0]
            manager = self.manage[part]
            if manager.service_is_ready():
                self.reset_pending.popleft()
                if part == 'navigation' and self.navigation_paused:
                    return
                command = (ManageLifecycleNodes.Request.PAUSE if part == 'navigation'
                           else ManageLifecycleNodes.Request.RESET)
                self.submit(manager.call_async(ManageLifecycleNodes.Request(command=command)), 20)
                if part == 'navigation':
                    self.job.add_done_callback(self.on_pause)
            return
        if online and self.start_pending and all(client.service_is_ready() for client in self.active.values()):
            self.check_active('localization')

    def on_pause(self, future):
        if not future.cancelled():
            result = future.result()
            self.navigation_paused = bool(result and result.success)

    def check_active(self, part):
        self.submit(self.active[part].call_async(Trigger.Request()), 4)
        self.job.add_done_callback(lambda future: self.on_active(part, future))

    def on_active(self, part, future):
        if not self.last_seen:
            return
        try:
            active = future.result().success
        except Exception as error:
            self.get_logger().warn(f'Unable to check {part}: {error}')
            return
        if active:
            if part == 'localization':
                if self.transforms.can_transform('map', 'base_footprint', Time()):
                    transform = self.transforms.lookup_transform('map', 'base_footprint', Time())
                    age = self.get_clock().now() - Time.from_msg(transform.header.stamp)
                    if age.nanoseconds < 1_000_000_000:
                        self.check_active('navigation')
            else:
                self.start_pending = False
            return
        manager = self.manage[part]
        if manager.service_is_ready():
            self.get_logger().info(f'Bridge connected; starting {part}')
            resume = part == 'navigation' and self.navigation_paused
            command = (ManageLifecycleNodes.Request.RESUME if resume
                       else ManageLifecycleNodes.Request.STARTUP)
            self.submit(manager.call_async(ManageLifecycleNodes.Request(command=command)), 25)
            if resume:
                self.job.add_done_callback(lambda future: self.on_resume(future))

    def on_resume(self, future):
        if not future.cancelled() and future.result() is not None:
            self.navigation_paused = False


if __name__ == '__main__':
    rclpy.init()
    node = ConnectionStart()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()
