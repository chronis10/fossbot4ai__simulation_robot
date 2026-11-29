"""Stream camera, map and odometry updates to the VS Code panel."""
import base64
import json
import math
import time

import cv2
import numpy as np
from rclpy.time import Time
from nav_msgs.msg import OccupancyGrid, Odometry
from rclpy.qos import DurabilityPolicy, QoSProfile, qos_profile_sensor_data
from sensor_msgs.msg import Image

from fossbot import Robot, pose_of, yaw_of


def image_uri(image, extension, mime):
    height, width = image.shape[:2]
    scale = min(1, 640 / max(width, height))
    if scale < 1:
        image = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_NEAREST)
    ok, data = cv2.imencode(extension, image)
    if not ok:
        raise ValueError("Could not encode preview image")
    return f"data:image/{mime};base64," + base64.b64encode(data).decode("ascii")


def main():
    with Robot() as robot:
        pending = {}
        map_image = None
        last_marker = None

        def subscribe(kind, topic, key, qos):
            robot.node.create_subscription(kind, topic, lambda msg: pending.update({key: msg}), qos)
        subscribe(Image, "/camera/image_raw", "camera", qos_profile_sensor_data)
        subscribe(Odometry, "/odom", "pose", qos_profile_sensor_data)
        subscribe(OccupancyGrid, "/map", "map", QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL))
        while robot.context.ok():
            deadline = time.monotonic() + 0.3
            while time.monotonic() < deadline:
                robot.executor.spin_once(timeout_sec=0.05)
            update = {}
            if "pose" in pending:
                msg = pending.pop("pose")
                update["pose"] = dict(frame=msg.header.frame_id, **pose_of(msg.pose.pose)._asdict())
            if "camera" in pending:
                frame = robot.converter.imgmsg_to_cv2(pending.pop("camera"), "bgr8")
                update["camera"] = image_uri(frame, ".jpg", "jpeg")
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
            print(json.dumps(update), flush=True)


if __name__ == "__main__":
    main()
