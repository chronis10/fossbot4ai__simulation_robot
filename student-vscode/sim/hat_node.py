"""Simulation-only HAT state and virtual classroom inputs."""
from functools import partial
import json
import math
import time

import numpy as np
import rclpy
from cv_bridge import CvBridge
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import Image, LaserScan, Range
from std_msgs.msg import String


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
        for name in ['ultrasonic', 'front_left', 'front_right', 'side_left', 'side_right',
                     'floor_left', 'floor_center', 'floor_right']:
            topic = '/fossbot/sim/range/' + name
            self.create_subscription(LaserScan, topic, partial(self.on_range, name),
                                     qos_profile_sensor_data)
        for name in ['ldr', 'floor_left', 'floor_center', 'floor_right']:
            self.create_subscription(Image, f'/fossbot/sim/{name}/image_raw',
                                     partial(self.on_light, name), qos_profile_sensor_data)
        self.create_timer(.1, self.publish_state)

    def on_range(self, name, msg):
        value = min((r for r in msg.ranges if msg.range_min <= r < msg.range_max), default=None)
        self.state['ranges'][name] = value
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
