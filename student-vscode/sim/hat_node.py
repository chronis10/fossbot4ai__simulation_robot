"""Simulation-only HAT state and virtual classroom inputs."""
from functools import partial
import json
import math
import time

import numpy as np

from builtin_interfaces.msg import Duration
from geometry_msgs.msg import Point, Vector3
import rclpy
from cv_bridge import CvBridge
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import Image, LaserScan, Range
from std_msgs.msg import ColorRGBA, String
from visualization_msgs.msg import Marker, MarkerArray


BEAM_COLORS = {
    'ultrasonic': ColorRGBA(r=0.1, g=0.45, b=1.0, a=1.0),
    'perimeter': ColorRGBA(r=1.0, g=0.45, b=0.0, a=1.0),
    'floor': ColorRGBA(r=0.1, g=1.0, b=0.2, a=1.0),
}


def range_markers(scan, group):
    """Draw rays in the probe's own frame. Only measured echoes get endpoint dots."""
    color = BEAM_COLORS[group]
    faint = ColorRGBA(r=color.r, g=color.g, b=color.b, a=0.23)
    # RViz can receive a scan before odometry for its timestamp. These live
    # beams follow the sensor mount using the latest available transform.
    properties = dict(header=scan.header, ns=scan.header.frame_id, color=color, frame_locked=True,
                      lifetime=Duration(nanosec=500_000_000))
    beams = Marker(**properties, id=0, type=Marker.LINE_LIST, scale=Vector3(x=0.0025))
    hits = Marker(**properties, id=1, type=Marker.SPHERE_LIST,
                  scale=Vector3(x=0.006, y=0.006, z=0.006))
    beams.pose.orientation.w = hits.pose.orientation.w = 1.0
    for i, reading in enumerate(scan.ranges):
        detected = scan.range_min <= reading < scan.range_max
        if not detected and reading != math.inf and reading != scan.range_max:
            continue
        angle = scan.angle_min + i * scan.angle_increment
        distance = reading if detected else scan.range_max
        end = Point(x=distance * math.cos(angle), y=distance * math.sin(angle))
        beams.points.extend((Point(), end))
        beam_color = color if detected else faint
        beams.colors.extend((beam_color, beam_color))
        if detected:
            hits.points.append(end)
    if not beams.points:
        beams.action = Marker.DELETE
    if not hits.points:
        hits.action = Marker.DELETE
    return MarkerArray(markers=[beams, hits])


class SimHat(Node):
    def __init__(self):
        super().__init__('classroom_hat')
        self.cv = CvBridge()
        self.state = dict(ranges={}, floor={}, light=None, light_level=100, noise=0,
                          buttons=[False] * 4, rgb=[0, 0, 0], oled='')
        self.button_seen = [0.] * len(self.state['buttons'])
        self.brightness = None
        self.writer = self.create_publisher(String, '/fossbot/sim/hat/state', 5)
        self.create_subscription(String, '/fossbot/sim/hat/input', self.control, 20)
        self.sonar = self.create_publisher(Range, '/fossbot/ultrasonic', qos_profile_sensor_data)
        self.range_views = {
            group: self.create_publisher(MarkerArray, '/fossbot/sim/views/' + group, 10)
            for group in BEAM_COLORS
        }
        probes = {
            'ultrasonic': ['ultrasonic'],
            'perimeter': ['front_left', 'front_right', 'side_left', 'side_right'],
            'floor': ['floor_left', 'floor_center', 'floor_right'],
        }
        for group, names in probes.items():
            for name in names:
                self.create_subscription(LaserScan, '/fossbot/sim/range/' + name,
                                         partial(self.on_range, name, group), qos_profile_sensor_data)
        for name in ['ldr', 'floor_left', 'floor_center', 'floor_right']:
            self.create_subscription(Image, f'/fossbot/sim/{name}/image_raw',
                                     partial(self.on_light, name), qos_profile_sensor_data)
        self.create_timer(.1, self.publish_state)

    def on_range(self, name, group, msg):
        value = min((r for r in msg.ranges if msg.range_min <= r < msg.range_max), default=None)
        self.state['ranges'][name] = value
        publisher = self.range_views[group]
        if publisher.get_subscription_count():
            publisher.publish(range_markers(msg, group))
        if name == 'ultrasonic':
            self.sonar.publish(Range(header=msg.header, radiation_type=Range.ULTRASOUND,
                                     field_of_view=msg.angle_max - msg.angle_min,
                                     min_range=msg.range_min, max_range=msg.range_max,
                                     range=math.inf if value is None else value))

    def on_light(self, name, msg):
        gray = self.cv.imgmsg_to_cv2(msg, 'mono8')
        brightness = float(np.mean(gray)) / 255
        if name == 'ldr':
            self.brightness = brightness
        else:
            self.state['floor'][name.removeprefix('floor_')] = round(1023 * brightness)

    def control(self, msg):
        try:
            data = json.loads(msg.data)
            key, value = data['device'], data['value']
            if key in ('light_level', 'noise') and type(value) is int and 0 <= value <= 100:
                self.state[key] = value
            elif key == 'button' and type(data.get('number')) is int and 1 <= data['number'] <= len(self.button_seen) and type(value) is bool:
                i = data['number'] - 1
                self.state['buttons'][i] = value
                self.button_seen[i] = time.monotonic()
                self.publish_state()
            elif key == 'rgb' and isinstance(value, list) and len(value) == 3 and all(type(c) is int and 0 <= c <= 255 for c in value):
                self.state[key] = value
            elif key == 'oled' and isinstance(value, str) and len(value) <= 168:
                self.state[key] = value
        except (ValueError, KeyError, TypeError):
            return

    def publish_state(self):
        if self.brightness is not None:
            self.state['light'] = round(1023 * self.brightness * self.state['light_level'] / 100)
        for i, seen in enumerate(self.button_seen):
            if time.monotonic() - seen > 1.5:
                self.state['buttons'][i] = False
        self.writer.publish(String(data=json.dumps(self.state, allow_nan=False)))


if __name__ == '__main__':
    rclpy.init()
    node = SimHat()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()
