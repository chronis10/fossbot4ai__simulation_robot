"""Approach the orange wall and stop 0.5 metres away."""
import math
import time

from fossbot import Robot

with Robot(timeout=30) as robot:
    deadline = time.monotonic() + 25
    while time.monotonic() < deadline:
        distance = robot.get_distance()
        print(f"Forward distance: {distance:.2f} m")
        if not math.isfinite(distance):
            raise RuntimeError("No wall detected ahead. Check the selected world.")
        if distance <= 0.50:
            print("Reached the stopping distance.")
            break
        robot.drive(0.12, 0)
        time.sleep(0.1)
    else:
        raise TimeoutError("Wall not reached. Check that lidar_stop.world is selected.")
