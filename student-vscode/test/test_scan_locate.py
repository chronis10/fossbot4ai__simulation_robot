"""The auto-locate search must find a known pose and refuse ambiguous ones."""
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'sdk'))
import scan_locate  # noqa: E402

RES = 0.05


def room(walls):
    """Trinary PGM-style grid: 254 free, 0 wall, 205 unknown outside."""
    image = np.full((120, 160), 205, np.uint8)
    for r0, r1, c0, c1, value in walls:
        image[r0:r1, c0:c1] = value
    return scan_locate.Grid(image, RES, (0.0, 0.0))


def cast(grid, pose, count=360):
    """Ideal scan from pose, in the robot frame."""
    x, y, yaw = pose
    points = []
    for a in np.linspace(0, 2 * math.pi, count, endpoint=False):
        for r in np.arange(0.1, 6.0, RES / 2):
            wx, wy = x + r * math.cos(yaw + a), y + r * math.sin(yaw + a)
            col = int((wx - grid.ox) / RES)
            row = grid.height - 1 - int((wy - grid.oy) / RES)
            if not (0 <= row < grid.height and 0 <= col < grid.width) or grid.image[row, col] == 205:
                break
            if grid.image[row, col] == 0:
                points.append((r * math.cos(a), r * math.sin(a)))
                break
    return np.array(points)


def l_shaped():
    return room([(10, 110, 10, 150, 0), (12, 108, 12, 148, 254),     # outer box
                 (12, 60, 80, 148, 0), (12, 58, 82, 148, 205)])      # cut-out corner


def test_finds_pose_in_asymmetric_room():
    grid = l_shaped()
    truth = (1.6, 1.2, 0.7)
    candidates = scan_locate.locate(grid, cast(grid, truth))
    pose, reason = scan_locate.decide(candidates)
    assert pose is not None, reason
    assert math.hypot(pose[0] - truth[0], pose[1] - truth[1]) < 0.1
    assert scan_locate.heading_gap(pose[2], truth[2]) < math.radians(5)


def test_refuses_symmetric_room():
    grid = room([(20, 100, 40, 120, 0), (22, 98, 42, 118, 254)])     # 4 m square
    candidates = scan_locate.locate(grid, cast(grid, (4.0, 2.95, 0.3)))
    pose, reason = scan_locate.decide(candidates)
    assert pose is None and 'Two places' in reason


def test_refuses_scan_that_does_not_fit():
    grid = l_shaped()
    rng = np.random.default_rng(1)
    noise = rng.uniform(-3, 3, (300, 2))
    pose, reason = scan_locate.decide(scan_locate.locate(grid, noise))
    assert pose is None and 'Only' in reason
