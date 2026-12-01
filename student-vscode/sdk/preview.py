"""Stream one selected ROS topic to its classroom view."""
import argparse
import base64
import json
import math
import time
import sys
from queue import SimpleQueue
from threading import Thread

import cv2
import numpy as np
from rclpy.time import Time
from nav_msgs.msg import OccupancyGrid, Odometry
from rclpy.qos import DurabilityPolicy, QoSProfile, qos_profile_sensor_data
from sensor_msgs.msg import Image, Imu, JointState, LaserScan, Range

from std_msgs.msg import String

from fossbot import HAT_INPUT, HAT_STATE, Robot, pose_of, yaw_of


def image_uri(image, extension, mime):
    height, width = image.shape[:2]
    scale = min(1, 640 / max(width, height))
    if scale < 1:
        image = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_NEAREST)
    ok, data = cv2.imencode(extension, image)
    if not ok:
        raise ValueError("Could not encode preview image")
    return f"data:image/{mime};base64," + base64.b64encode(data).decode("ascii")


def lidar_image(scan, mount):
    """Project scanner returns into the chassis XY plane, with the nose up."""
    center = 200
    canvas = np.full((401, 401, 3), 32, dtype=np.uint8)
    radius = min(scan.range_max, 8.0)
    if not math.isfinite(radius) or radius <= 0:
        raise ValueError("Invalid lidar range")
    scale = 185 / radius
    for metres in range(1, math.floor(radius) + 1):
        cv2.circle(canvas, (center, center), round(metres * scale), (72, 72, 72), 1)
    cv2.arrowedLine(canvas, (center, center), (center, center - 12), (255, 180, 50), 2)
    q = mount.rotation
    # XY columns of the scan-to-chassis rotation, including an inverted scanner.
    xx, xy = 1 - 2*(q.y*q.y + q.z*q.z), 2*(q.x*q.y - q.z*q.w)
    yx, yy = 2*(q.x*q.y + q.z*q.w), 1 - 2*(q.x*q.x + q.z*q.z)
    for i, distance in enumerate(scan.ranges):
        if math.isfinite(distance) and scan.range_min <= distance <= scan.range_max:
            angle = scan.angle_min + i * scan.angle_increment
            sx, sy = distance * math.cos(angle), distance * math.sin(angle)
            forward = mount.translation.x + xx*sx + xy*sy
            left = mount.translation.y + yx*sx + yy*sy
            if math.hypot(forward, left) > radius:
                continue
            x = center - round(left * scale)
            y = center - round(forward * scale)
            cv2.circle(canvas, (x, y), 2, (120, 235, 100), -1)
    return canvas


def vector(v):
    return f"x {v.x:.3f}   y {v.y:.3f}   z {v.z:.3f}"


def wheel_feedback(msg):
    lines = []
    for i, name in enumerate(msg.name):
        position = f"{msg.position[i]:.3f} rad" if i < len(msg.position) else "—"
        velocity = f"{msg.velocity[i]:.3f} rad/s" if i < len(msg.velocity) else "—"
        lines.append(f"{name}   {position}   {velocity}")
    return "\n".join(lines)


def read_controls(queue, devices):
    for line in sys.stdin:
        try:
            command = json.loads(line)
            if isinstance(command, dict) and command.get("device") in devices:
                queue.put(String(data=line.strip()))
        except ValueError:
            continue


def main():
    topics = {
        "ultrasonic": (Range, "/fossbot/ultrasonic", qos_profile_sensor_data),
        "camera": (Image, "/camera/image_raw", qos_profile_sensor_data),
        "pose": (Odometry, "/odom", qos_profile_sensor_data),
        "lidar": (LaserScan, "/scan", qos_profile_sensor_data),
        "imu": (Imu, "/imu/data_raw", qos_profile_sensor_data),
        "encoders": (JointState, "/joint_states", qos_profile_sensor_data),
        "map": (OccupancyGrid, "/map", QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)),
    }
    hat_views = ("proximity", "floor", "environment", "switches", "oled", "rgb")
    for view in hat_views:
        topics[view] = (String, HAT_STATE, 1)
    parser = argparse.ArgumentParser()
    parser.add_argument("view", choices=topics)
    parser.add_argument("--hardware", action="store_true")
    args = parser.parse_args()
    key = args.view
    with Robot() as robot:
        pending = {}
        map_image = None
        last_marker = None

        controls = {"environment": ("noise", "light_level"), "switches": ("button",)}
        if key in controls:
            queue = SimpleQueue()
            writer = robot.node.create_publisher(String, HAT_INPUT, 20)
            Thread(target=read_controls, args=(queue, controls[key]), daemon=True).start()
        kind, topic, qos = topics[key]
        robot.node.create_subscription(kind, topic, lambda msg: pending.update({key: msg}), qos)
        period = {'camera': .10, 'lidar': .12, 'map': .25}.get(key, .15)
        while robot.context.ok():
            deadline = time.monotonic() + period
            while time.monotonic() < deadline:
                robot.executor.spin_once(timeout_sec=0.05)
                if key in controls and not queue.empty() and writer.get_subscription_count():
                    while not queue.empty():
                        writer.publish(queue.get())
            update = {}
            if key in hat_views and key in pending:
                update["hatState"] = json.loads(pending.pop(key).data)
            if "pose" in pending:
                msg = pending.pop("pose")
                update["pose"] = dict(frame=msg.header.frame_id, **pose_of(msg.pose.pose)._asdict())
            if "ultrasonic" in pending:
                msg = pending.pop("ultrasonic")
                update["distance"] = msg.range * 100 if math.isfinite(msg.range) and msg.min_range <= msg.range <= msg.max_range else None
                update["maximum"] = msg.max_range * 100
            if "imu" in pending:
                msg = pending.pop("imu")
                update["text"] = (f"Acceleration (m/s²)\n{vector(msg.linear_acceleration)}\n\n"
                                  f"Angular velocity (rad/s)\n{vector(msg.angular_velocity)}")
            if "encoders" in pending:
                msg = pending.pop("encoders")
                update["text"] = wheel_feedback(msg)
                speeds = dict(zip(msg.name, msg.velocity))
                names = ["Revolute 21", "Revolute 20"] if args.hardware else ["Revolute 20", "Revolute 21"]
                if all(math.isfinite(speeds.get(name, math.nan)) for name in names):
                    update["series"] = [speeds[name] for name in names]
            if "lidar" in pending:
                scan = pending.pop("lidar")
                stamp = Time.from_msg(scan.header.stamp)
                frame = scan.header.frame_id
                if frame and robot.tf.can_transform("base_footprint", frame, stamp):
                    mount = robot.tf.lookup_transform("base_footprint", frame, stamp).transform
                    update["lidar"] = image_uri(lidar_image(scan, mount), ".png", "png")
                    update["text"] = "↑ Robot front · 1 m rings"
                else:
                    update["lidar"] = None
                    update["text"] = "Waiting for the scanner position on the robot"
            if "camera" in pending:
                msg = pending.pop("camera")
                frame = robot.converter.imgmsg_to_cv2(msg, "bgr8")
                update["camera"] = image_uri(frame, ".jpg", "jpeg")
                stamp = msg.header.stamp
                update["text"] = f"{msg.width} × {msg.height} · Frame {stamp.sec}.{stamp.nanosec // 1_000_000:03d} s"
            if "map" in pending:
                msg = pending.pop("map")
                grid = np.asarray(msg.data, dtype=np.int16).reshape(msg.info.height, msg.info.width)
                if grid.size:
                    pixels = np.where(grid < 0, 160, 255 - grid * 255 // 100).astype(np.uint8)
                    map_image = cv2.cvtColor(np.flipud(pixels), cv2.COLOR_GRAY2BGR)
                    origin = pose_of(msg.info.origin)
                    resolution = msg.info.resolution
                    map_frame = msg.header.frame_id
                    last_marker = None
                    update["map"] = image_uri(map_image, ".png", "png")
            if map_image is not None and robot.tf.can_transform(map_frame, "base_footprint", Time()):
                tf = robot.tf.lookup_transform(map_frame, "base_footprint", Time()).transform
                dx, dy = tf.translation.x - origin.x, tf.translation.y - origin.y
                cs, sn = math.cos(origin.yaw), math.sin(origin.yaw)
                col = math.floor((dx * cs + dy * sn) / resolution)
                row = map_image.shape[0] - 1 - math.floor((-dx * sn + dy * cs) / resolution)
                angle = yaw_of(tf.rotation) - origin.yaw
                tip = (col + round(7 * math.cos(angle)), row - round(7 * math.sin(angle)))
                marker = (col, row, tip)
                if marker != last_marker:
                    overlay = map_image.copy()
                    cv2.circle(overlay, (col, row), 2, (180, 80, 0), -1)
                    cv2.arrowedLine(overlay, (col, row), tip, (180, 80, 0), 1, tipLength=0.5)
                    update["map"] = image_uri(overlay, ".png", "png")
                    last_marker = marker
            if update:
                print(json.dumps(update, allow_nan=False), flush=True)


if __name__ == "__main__":
    main()
