"""Read the proximity, floor, light and sound sensors in the simulator or on the robot."""

from fossbot import Robot

with Robot(timeout=30) as robot:
    print(f"Front ultrasonic: {robot.get_distance('ultrasonic'):.2f} m")
    for side in ("front_left", "front_right", "side_left", "side_right"):
        print(f"IR {side}: {robot.get_ir_distance(side):.2f} m")
    for side in ("left", "center", "right"):
        try:
            clearance = f"{robot.get_floor_distance(side):.3f} m, "
        except RuntimeError:
            clearance = ""      # the physical robot's line sensors measure brightness only
        print(f"Floor {side}: {clearance}"
              f"brightness {robot.get_floor_sensor(side)}, on line {robot.check_on_line(side)}")

    print(f"Light: {robot.get_light_sensor()}/1023")
    print(f"Sound: {robot.get_noise_detection()}%")
