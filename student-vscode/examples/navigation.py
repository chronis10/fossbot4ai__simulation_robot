"""Drive a lap in the Gazebo practice world. Distances are in metres."""
from math import pi

from fossbot import Robot

waypoints = [
    (0.8, 0.0, pi / 2),
    (0.8, 1.15, pi),
    (-0.8, 1.15, -pi / 2),
    (-0.8, -0.5, 0.0),
    (0.0, 0.0, 0.0),
]

try:
    with Robot(timeout=60) as robot:
        print("Waiting for Gazebo and Nav2…")
        robot.wait_for_map()
        robot.wait_for_navigation()
        for x, y, heading in waypoints:
            print(f"Navigating to ({x:.2f}, {y:.2f})")
            robot.navigate(x, y, heading, timeout=100)
        print("Lap complete")
except KeyboardInterrupt:
    print("Navigation stopped.")
