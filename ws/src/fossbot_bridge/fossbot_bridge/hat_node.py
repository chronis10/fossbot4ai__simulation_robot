"""Publish the physical FOSSBot HAT as the same JSON state the classroom simulator uses.

Lessons and Classroom views read /fossbot/hat/state on both targets, so a script that
works in Gazebo reads the real perimeter IR, ultrasonic, line sensors, LDR, microphone
and switches unchanged. /fossbot/hat/input drives the RGB LED.
"""
from collections import deque
import json
import math
import time

import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import Range
from std_msgs.msg import String

from fossbot_msgs.msg import AnalogRaw, Buttons, LineSensors
from fossbot_msgs.srv import SetRGB

from .protocol import ADC_LDR, ADC_MIC

# Lesson names for the perimeter IR, against the bridge's ROS topics. The PCB labels
# the two rear-mounted probes BL and BR; on the v2 shell they face the sides.
PERIMETER = {"front_left": "front_left", "front_right": "front_right",
             "side_left": "back_left", "side_right": "back_right"}
NOISE_WINDOW_S = 0.5


def in_range(msg):
    """Range in metres, or None when nothing is detected or the reading is invalid."""
    value = msg.range
    if not math.isfinite(value) or value >= msg.max_range - 1e-6 or value < msg.min_range:
        return None
    return value


class HardwareHat(Node):
    def __init__(self):
        super().__init__("fossbot_hat")
        self.state = dict(hardware=True, ranges={}, floor={}, light=None, light_level=100,
                          noise=0, buttons=[False] * 4, rgb=[0, 0, 0], oled="")
        self.mic = deque()
        self.writer = self.create_publisher(String, "/fossbot/hat/state", 5)
        self.create_subscription(String, "/fossbot/hat/input", self.control, 20)
        self.rgb = self.create_client(SetRGB, "/fossbot/set_rgb")
        self.create_subscription(Range, "/fossbot/ultrasonic",
                                 lambda msg: self.set_range("ultrasonic", msg), qos_profile_sensor_data)
        for lesson, topic in PERIMETER.items():
            self.create_subscription(Range, f"/fossbot/range/{topic}",
                                     lambda msg, name=lesson: self.set_range(name, msg),
                                     qos_profile_sensor_data)
        self.create_subscription(LineSensors, "/fossbot/line_sensors", self.on_line, qos_profile_sensor_data)
        self.create_subscription(AnalogRaw, "/fossbot/analog_raw", self.on_analog, qos_profile_sensor_data)
        self.create_subscription(Buttons, "/fossbot/buttons", self.on_buttons, 10)
        self.create_timer(0.1, self.publish_state)

    def set_range(self, name, msg):
        self.state["ranges"][name] = in_range(msg)

    def on_line(self, msg):
        self.state["floor"] = {"left": msg.left_raw, "center": msg.middle_raw, "right": msg.right_raw}

    def on_analog(self, msg):
        if len(msg.counts) <= max(ADC_LDR, ADC_MIC):
            return
        # Higher LDR counts mean darker on the v2 board; lessons expect 1023 = bright.
        self.state["light"] = 1023 - int(msg.counts[ADC_LDR])
        now = time.monotonic()
        self.mic.append((now, int(msg.counts[ADC_MIC])))
        while self.mic and now - self.mic[0][0] > NOISE_WINDOW_S:
            self.mic.popleft()
        # Telemetry samples the MAX4466 output far below audio rates, so the spread of
        # recent samples tracks loudness rather than reproducing the waveform.
        values = [v for _, v in self.mic]
        self.state["noise"] = min(100, round((max(values) - min(values)) * 100 / 1023))

    def on_buttons(self, msg):
        self.state["buttons"] = [msg.sw1, msg.sw2, msg.sw3, msg.sw4]

    def control(self, msg):
        try:
            data = json.loads(msg.data)
            device, value = data["device"], data["value"]
        except (ValueError, KeyError, TypeError):
            return
        if device == "rgb" and isinstance(value, list) and len(value) == 3 \
                and all(type(c) is int and 0 <= c <= 255 for c in value):
            # Each channel of the real LED is either on or off.
            on = [c >= 128 for c in value]
            if not self.rgb.service_is_ready():
                self.get_logger().warning("RGB LED service is not available")
                return
            future = self.rgb.call_async(SetRGB.Request(red=on[0], green=on[1], blue=on[2]))
            future.add_done_callback(lambda f, on=on: self.rgb_done(f, on))

    def rgb_done(self, future, on):
        result = future.result()
        if result is not None and result.success:
            self.state["rgb"] = [255 if c else 0 for c in on]
            self.publish_state()

    def publish_state(self):
        self.writer.publish(String(data=json.dumps(self.state, allow_nan=False)))


def main():
    rclpy.init()
    node = HardwareHat()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()
