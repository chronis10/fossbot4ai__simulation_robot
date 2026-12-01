"""A scan arriving ahead of odometry should remain visible on its sensor mount."""
from pathlib import Path
import sys

from sensor_msgs.msg import LaserScan

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'sim'))
from hat_node import range_markers


def test_range_overlays_follow_the_mount_between_pose_updates():
    scan = LaserScan(range_min=0.01, range_max=1.0, ranges=[0.35])
    scan.header.frame_id = 'ir_front_left'
    scan.header.stamp.sec = 12

    beams, hits = range_markers(scan, 'perimeter').markers
    for marker in (beams, hits):
        assert marker.frame_locked
        assert marker.header == scan.header
        assert marker.lifetime.sec > 0 or marker.lifetime.nanosec > 0
