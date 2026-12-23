"""Draw the live scan in map coordinates without RViz's scan transform filter."""
import math
import time

import rclpy
from geometry_msgs.msg import Point
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from rclpy.time import Time
from sensor_msgs.msg import LaserScan
from tf2_ros import Buffer, TransformException, TransformListener
from visualization_msgs.msg import Marker


class LidarOverlay(Node):
    def __init__(self):
        super().__init__('fossbot_rviz_lidar')
        self.transforms = Buffer()
        self.listener = TransformListener(self.transforms, self)
        self.markers = self.create_publisher(Marker, '/fossbot/rviz_lidar', qos_profile_sensor_data)
        self.create_subscription(LaserScan, '/scan', self.on_scan, qos_profile_sensor_data)
        self.scan = None
        self.visible = False
        self.last_display = 0.0
        self.create_timer(.08, self.draw)

    def on_scan(self, msg):
        self.scan = time.monotonic(), msg

    def draw(self):
        now = time.monotonic()
        marker = Marker()
        marker.header.frame_id = 'map'
        marker.ns = 'fossbot_lidar'
        if self.visible and now - self.last_display > .7:
            marker.action = Marker.DELETE
            self.markers.publish(marker)
            self.visible = False
        if self.scan is None:
            return
        received_at, scan = self.scan
        if now - received_at > .35:
            self.scan = None
            return
        try:
            transform = self.transforms.lookup_transform(
                'map', scan.header.frame_id, Time.from_msg(scan.header.stamp)).transform
        except TransformException:
            return
        self.scan = None

        # The FOSSBot's LiDAR and map use a horizontal plane.
        q = transform.rotation
        yaw = math.atan2(2 * (q.w * q.z + q.x * q.y), 1 - 2 * (q.y * q.y + q.z * q.z))
        marker.type = Marker.POINTS
        marker.action = Marker.ADD
        marker.pose.orientation.w = 1.0
        marker.scale.x = marker.scale.y = .023
        marker.color.r, marker.color.g, marker.color.b, marker.color.a = 1.0, .30, .20, 1.0
        marker.lifetime.nanosec = 600_000_000
        marker.points = [
            Point(x=transform.translation.x + radius * math.cos(angle),
                  y=transform.translation.y + radius * math.sin(angle), z=.035)
            for i, radius in enumerate(scan.ranges)
            if math.isfinite(radius) and scan.range_min <= radius <= scan.range_max
            for angle in (scan.angle_min + i * scan.angle_increment + yaw,)
        ]
        self.markers.publish(marker)
        self.last_display = now
        self.visible = True


if __name__ == '__main__':
    rclpy.init()
    overlay = LidarOverlay()
    try:
        rclpy.spin(overlay)
    except KeyboardInterrupt:
        pass
    finally:
        overlay.destroy_node()
        rclpy.try_shutdown()
