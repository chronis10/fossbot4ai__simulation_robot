"""Known scan directions must line up with the chassis heading shown to students."""
import sys
from pathlib import Path

import numpy as np
from geometry_msgs.msg import Transform
from sensor_msgs.msg import LaserScan

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'sdk'))
from preview import lidar_image


def test_rotated_scanner_draws_front_obstacle_above_robot():
    mount = Transform()
    mount.rotation.z = mount.rotation.w = 2 ** -0.5
    mount.translation.y = 0.2
    scan = LaserScan(angle_min=-np.pi/2, angle_increment=np.pi/2,
                     range_min=0.1, range_max=2., ranges=[1., 1.])
    image = lidar_image(scan, mount)
    # A -90° ray in the scan frame points forward; a 0° ray points to the left.
    for x, y in [(181, 108), (89, 200)]:
        assert tuple(image[y, x]) == (120, 235, 100)
