"""Explore the HUA fifth-floor corridor with the classroom FOSSBot."""
from math import isinf, pi

from fossbot import Robot


def describe_distance(metres):
    if isinf(metres):
        return "no return within range"
    return f"{metres:.2f} m"


with Robot(timeout=60) as robot:
    robot.wait_for_map()
    robot.wait_for_navigation()
    for x, heading in [(1.5, 0.0), (0.0, pi)]:
        print(f"Driving to x={x:.1f} m along the corridor", flush=True)
        robot.navigate(x, 0.0, heading, timeout=90)
        print("Robot pose:", robot.get_localization())
        print("Forward lidar:", describe_distance(robot.get_distance()))
        print("Front ultrasonic:", describe_distance(robot.get_distance("ultrasonic")))
