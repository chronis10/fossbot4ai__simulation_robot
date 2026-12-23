"""Exercise both classroom modes with the shared Jazzy image and no hardware."""

from contextlib import contextmanager
import math
import os
from pathlib import Path
import socket
import subprocess
import sys
from threading import Event, Thread
import time
from uuid import uuid4


ROOT = Path(__file__).resolve().parents[2]
IMAGE = "fossbot_bridge:jazzy"
IN_CONTAINER = "/repo/student-vscode/test/smoke_jazzy.py"


@contextmanager
def backend(mode, launch, environment):
    name = f"fossbot-smoke-{mode}-{uuid4().hex[:8]}"
    # Each backend and its clients share one isolated loopback interface.
    # The hardware test can use the real agent ports without reaching a robot.
    env = {"HOME": "/tmp", "PYTHONPATH": "/repo/student-vscode/sdk",
           "ROS_AUTOMATIC_DISCOVERY_RANGE": "LOCALHOST", **environment}
    subprocess.run([
        "docker", "run", "-d", "--rm", "--pull=never", "--init", "--network=none",
        "--name", name, "--stop-signal", "SIGINT", "--user", f"{os.getuid()}:{os.getgid()}",
        "-v", f"{ROOT}:/repo:ro",
        *[arg for key, value in env.items() for arg in ("-e", f"{key}={value}")],
        IMAGE, "ros2", "launch", *launch,
    ], check=True, stdout=subprocess.DEVNULL, timeout=30)
    try:
        yield name
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        subprocess.run(["docker", "logs", "--tail", "50", name], check=False, timeout=10)
        raise
    finally:
        subprocess.run(["docker", "stop", "--time", "8", name], check=True,
                       stdout=subprocess.DEVNULL, timeout=15)


def run_in(name, *args, timeout=60):
    subprocess.run(["docker", "exec", name, "/entrypoint.sh", *args], check=True, timeout=timeout)


def check_simulation():
    from fossbot import Robot

    with Robot(timeout=10) as robot:
        robot.wait_for_map()
        frame = robot.get_image()
        distance = robot.get_distance()
        if frame.shape != (480, 640, 3) or frame.max() == frame.min():
            raise RuntimeError(f"Expected a rendered camera image, got shape {frame.shape}")
        if not 1.0 < distance < 1.6:
            raise RuntimeError(f"Expected the lesson wall about 1.4 m ahead, got {distance:.3f} m")
        print(f"PASS simulation camera, lidar, and map (wall at {distance:.2f} m)", flush=True)


def check_hardware_bridge():
    from fossbot import Robot
    from fossbot_bridge import protocol
    from fossbot_bridge.protocol import FLAG_IMU_OK, TELEMETRY_PORT, pack_telemetry

    finished = Event()
    # Known HAT readings: front-left IR at mid scale, LDR 700, dark left line sensor.
    ADC = [0] * 16
    ADC[protocol.ADC_DIST_FL], ADC[protocol.ADC_LDR], ADC[protocol.ADC_MIC] = 512, 700, 500
    ADC[protocol.ADC_LINE_LEFT], ADC[protocol.ADC_LINE_MID], ADC[protocol.ADC_LINE_RIGHT] = 100, 600, 900

    def send_telemetry():
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender:
            sequence = 0
            while not finished.is_set():
                packet = pack_telemetry(
                    seq=sequence, cmd_echo=0, t_robot=time.time(), enc_left=0, enc_right=0,
                    adc=ADC, imu=(0, 0, 9.81, 0, 0, 0), imu_temp=30, ultrasonic=1.25,
                    duty_left=0, duty_right=0, supply_v=5.05, supply_a=0.1,
                    buttons=0b0010, flags=FLAG_IMU_OK,
                )
                sender.sendto(packet, ("127.0.0.1", TELEMETRY_PORT))
                sequence += 1
                finished.wait(0.025)

    with Robot(timeout=20) as robot:
        telemetry = Thread(target=send_telemetry)
        telemetry.start()
        try:
            pose = robot.get_localization()
            distance = robot.get_distance("ultrasonic")
            hat = (robot.get_ir_distance("front_left"), robot.get_light_sensor(),
                   robot.get_noise_detection(), robot.get_floor_sensor("left"),
                   robot.check_on_line("left"), robot.check_on_line("center"),
                   robot.is_button_pressed(1), robot.is_button_pressed(2))
        finally:
            finished.set()
            telemetry.join()
        if pose.x != 0 or pose.y != 0 or not math.isclose(distance, 1.25, abs_tol=0.001):
            raise RuntimeError(f"Unexpected bridge data from loopback fixture: {pose}, {distance} m")
        expected = (0.05 + 512 / 1023 * 0.35, 1023 - 700, 0, 100, True, False, False, True)
        if not math.isclose(hat[0], expected[0], abs_tol=0.002) or hat[1:] != expected[1:]:
            raise RuntimeError(f"Unexpected HAT readings {hat}, expected {expected}")
        print(f"PASS hardware bridge odometry, ultrasonic ({distance:.2f} m) and HAT sensors", flush=True)


def main():
    lesson = "/repo/examples/01-lidar-stop/lidar_stop"
    print("Starting the Gazebo simulation from the shared image…", flush=True)
    with backend("sim", ["/repo/student-vscode/sim/classroom.launch.py"], {
        "FOSSBOT_WORLD": lesson + ".world", "GZ_IP": "127.0.0.1",
        "LIBGL_ALWAYS_SOFTWARE": "1", "LP_NUM_THREADS": "4",
    }) as simulator:
        run_in(simulator, "python3", "/repo/student-vscode/sdk/session_tools.py", "ready", "classroom")
        run_in(simulator, "python3", IN_CONTAINER, "check-sim")
        run_in(simulator, "python3", "-u", lesson + ".py")

    print("Starting the physical-robot bridge from the same image…", flush=True)
    launch = ["fossbot_bridge", "bringup.launch.py", "robot_host:=127.0.0.1",
              "use_dashboard:=false", "use_lidar:=false", "use_camera:=false"]
    with backend("bridge", launch, {}) as bridge:
        run_in(bridge, "python3", IN_CONTAINER, "check-bridge")
    print("PASS both Jazzy Docker modes", flush=True)


if __name__ == "__main__":
    if sys.argv[1:] == ["check-sim"]:
        check_simulation()
    elif sys.argv[1:] == ["check-bridge"]:
        check_hardware_bridge()
    elif not sys.argv[1:]:
        main()
    else:
        sys.exit(f"Usage: python3 {sys.argv[0]}")
