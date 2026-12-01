"""Read the proximity probes, then use the simulated HAT for 30 seconds."""
from time import monotonic, sleep

from fossbot import Robot

with Robot(timeout=30) as robot:
    print(f"Front ultrasonic: {robot.get_distance('ultrasonic'):.2f} m")
    for side in ("front_left", "front_right", "side_left", "side_right"):
        print(f"IR {side}: {robot.get_ir_distance(side):.2f} m")
    for side in ("left", "center", "right"):
        print(f"Floor {side}: {robot.get_floor_distance(side):.3f} m, "
              f"brightness {robot.get_floor_sensor(side)}, on line {robot.check_on_line(side)}")

    print("Open Switches, OLED screen and RGB LED. Press SW4 to start the 30-second activity.")
    robot.write_oled("Press SW4 to start")
    while not robot.is_button_pressed(4):
        sleep(0.05)
    print("Hold SW1, SW2 or SW3 to mix a color.")
    end = monotonic() + 30
    while monotonic() < end:
        color = tuple(255 if robot.is_button_pressed(i) else 0 for i in (1, 2, 3))
        robot.set_rgb(*color)
        robot.write_oled(f"Light {robot.get_light_sensor()}/1023\nSound {robot.get_noise_detection()}%")
    robot.set_rgb(0, 0, 0)
    robot.write_oled("Lesson complete")
