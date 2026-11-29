"""Visit two waypoints around the barrier and return to the start."""
from math import pi

from fossbot import Robot

with Robot(timeout=60) as robot:
    robot.wait_for_map()
    robot.wait_for_navigation()
    for x, y, yaw in [(0.0, 1.1, 0.0), (1.35, 1.1, pi), (0.0, 0.0, 0.0)]:
        print(f"Navigating to x={x:.2f}, y={y:.2f}")
        robot.navigate(x, y, yaw, timeout=90)
        print("Reached:", robot.get_localization())
