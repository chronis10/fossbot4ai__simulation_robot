"""Find the robot's pose in a saved occupancy grid from one stationary LiDAR view.

The search scores every free cell and heading by how close the scan's returns fall
to mapped walls, then refines the best distinct candidates. A pose is accepted only
when most returns lie on walls and no other place fits nearly as well, so similar
rooms or a changed environment leave the decision to the user.
"""
import math

import numpy as np

WALL_LIMIT = 0.3      # m; distances beyond this carry no extra penalty
INLIER = 0.10         # m; a return this close to a mapped wall counts as matched
MIN_INLIERS = 0.80    # share of returns that must match
MIN_MARGIN = 0.15     # lead over the best distinct alternative


def wall_distance(image, resolution):
    """Distance in metres from each cell to the nearest occupied cell (trinary PGM)."""
    import cv2
    occupied = (image < 100).astype(np.uint8)
    distance = cv2.distanceTransform(1 - occupied, cv2.DIST_L2, 5) * resolution
    distance = np.minimum(distance, WALL_LIMIT)
    distance[image == 205] = WALL_LIMIT        # unknown cells are no evidence
    return distance


class Grid:
    def __init__(self, image, resolution, origin):
        self.image = image
        self.resolution = resolution
        self.ox, self.oy = origin[0], origin[1]
        self.height, self.width = image.shape
        self.distance = wall_distance(image, resolution)

    def distances(self, xs, ys, yaw, points):
        """Wall distance of every point for each candidate position at one heading."""
        c, s = math.cos(yaw), math.sin(yaw)
        wx = np.asarray(xs)[:, None] + c * points[:, 0] - s * points[:, 1]
        wy = np.asarray(ys)[:, None] + s * points[:, 0] + c * points[:, 1]
        col = np.floor((wx - self.ox) / self.resolution).astype(int)
        row = self.height - 1 - np.floor((wy - self.oy) / self.resolution).astype(int)
        inside = (col >= 0) & (col < self.width) & (row >= 0) & (row < self.height)
        result = np.full(col.shape, WALL_LIMIT)
        result[inside] = self.distance[row[inside], col[inside]]
        return result

    def inliers(self, pose, points):
        x, y, yaw = pose
        return float((self.distances([x], [y], yaw, points)[0] < INLIER).mean())


def heading_gap(a, b):
    return abs(math.atan2(math.sin(a - b), math.cos(a - b)))


def locate(grid, points, rng=None, keep=4):
    """Return candidate poses [(inlier_share, x, y, yaw)], best first.

    points are scan returns in the robot base frame (N x 2, metres).
    """
    rng = rng or np.random.default_rng(0)
    search = points[rng.choice(len(points), min(160, len(points)), replace=False)]
    rows, cols = np.nonzero(grid.image > 250)
    pick = (rows % 2 == 0) & (cols % 2 == 0)                  # 10 cm grid at 5 cm cells
    cx = grid.ox + (cols[pick] + 0.5) * grid.resolution
    cy = grid.oy + (grid.height - rows[pick] - 0.5) * grid.resolution
    coarse = []
    for yaw in np.radians(np.arange(0, 360, 3)):
        score = (grid.distances(cx, cy, yaw, search) ** 2).mean(1)
        for i in np.argsort(score)[:5]:
            coarse.append((score[i], cx[i], cy[i], yaw))
    coarse.sort()
    offsets = np.arange(-0.12, 0.121, 0.02)
    gx, gy = (v.ravel() for v in np.meshgrid(offsets, offsets))
    refined = []
    for _, x0, y0, yaw0 in coarse:
        if any(math.hypot(x0 - x, y0 - y) < 0.5 and heading_gap(yaw0, yaw) < 0.5
               for _, x, y, yaw in refined):
            continue
        best = None
        for yaw in yaw0 + np.radians(np.arange(-4, 4.1, 0.5)):
            score = (grid.distances(x0 + gx, y0 + gy, yaw, search) ** 2).mean(1)
            i = int(np.argmin(score))
            if best is None or score[i] < best[0]:
                best = (score[i], x0 + gx[i], y0 + gy[i], yaw)
        _, x, y, yaw = best
        yaw = math.atan2(math.sin(yaw), math.cos(yaw))
        refined.append((grid.inliers((x, y, yaw), points), x, y, yaw))
        if len(refined) == keep:
            break
    refined.sort(reverse=True)
    return refined


def decide(candidates):
    """Accept the best candidate only when it is clearly correct."""
    if not candidates:
        return None, "No free space in the map to search."
    best = candidates[0]
    second = candidates[1][0] if len(candidates) > 1 else 0.0
    if best[0] < MIN_INLIERS:
        return None, f"Only {best[0]:.0%} of the scan matches the map's walls."
    if best[0] - second < MIN_MARGIN:
        return None, f"Two places match the scan similarly ({best[0]:.0%} and {second:.0%})."
    return best[1:], f"{best[0]:.0%} of the scan matches the map's walls."


def scan_points(ranges, angle_min, angle_increment, range_min, range_max, mount):
    """Convert a LaserScan into base-frame points using the sensor mount (x, y, yaw)."""
    r = np.asarray(ranges, dtype=float)
    a = angle_min + np.arange(len(r)) * angle_increment
    ok = np.isfinite(r) & (r > range_min) & (r < min(range_max, 6.0))
    lx, ly = r[ok] * np.cos(a[ok]), r[ok] * np.sin(a[ok])
    mx, my, myaw = mount
    c, s = math.cos(myaw), math.sin(myaw)
    return np.stack([mx + c * lx - s * ly, my + s * lx + c * ly], 1)
