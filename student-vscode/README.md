# FOSSBot Classroom

On a configured classroom PC, students can start from VS Code without opening a terminal.

1. Open the folder containing the lesson and click the **FOSSBot Classroom** robot icon on the left.
2. Click **Select connection** and choose **Gazebo practice world**. The simulator, navigation and map start automatically, and selected sensor views open on the right.
3. Open any lesson Python file in that folder and click **Run current Python file**. Click **Stop running script** to end the lesson or **Disconnect** to close the session.

| Target | What starts | Requirements |
| --- | --- | --- |
| Gazebo practice world | The repository’s FOSSBot v2 CAD model, a wall, a known map and Nav2, on domain 42 | Native ROS 2 Humble, xacro, robot_state_publisher, gazebo_ros_pkgs, nav2_bringup, cv_bridge, tf2_ros and Python OpenCV. Gazebo Classic uses the PC display for camera rendering. |
| Local Gazebo world | Starts the FOSSBot, sensors and Nav2 in a local Gazebo Classic .world or world-level .sdf file | Same requirements as the practice world. |
| Existing Gazebo simulation | Attaches the lesson and preview to the selected ROS domain | A running Humble simulator using the topics below. Set **FOSSBot › Sim Domain** to match it. |
| Physical robot | A Jazzy bridge in Docker on domain 43 | From the bridge repository run `docker compose build` once. Start the robot agent and enter the Pi's LAN IP or hostname. Stop any other hardware bridge using the same network ports first. |

The simulator and hardware use separate configurable ROS domains. Open a Python file and choose **FOSSBot: Run Python Lesson**. Output and exceptions appear in the task terminal. Click **FOSSBot Views** in the status bar or run **FOSSBot: Choose Views**. Check the windows you want and press Enter. Before connecting, this saves your startup selection for the workspace. During a lesson, it opens or closes the selected views immediately. Leaving all boxes clear runs the lesson with no viewers.

Gazebo and RViz open as independent desktop windows. The Gazebo viewer attaches to the practice world or to an existing Gazebo Classic server using the desktop environment’s GAZEBO_MASTER_URI. On hardware, RViz runs inside the Jazzy container and needs access to the desktop X display. Open **FOSSBot Classroom** in the left activity bar for connection, lesson, navigation, stop and disconnect controls. Select cameras and sensors with the checkboxes. **Live sensors** in the right secondary sidebar shows up to three feeds per row. Drag the sidebar divider to give the images more room. A new workspace starts with camera, lidar and map selected. Existing workspaces keep their saved choices.

Use **Tasks: Terminate Task** to close the connection before changing targets.

## Local lessons and stages

Open your lesson folder and its Python script. Choose **Select connection → Local Gazebo world** to list stages in the workspace or browse elsewhere. The world with the same directory and filename stem as the open script appears first. **Run current Python file** starts the lesson. Disconnect to switch stages. The repository includes three paired lessons in its top-level `examples` folder.

A local stage should contain a Gazebo Classic SDF world with ground and a clear robot start at (0, 0). The launcher spawns FOSSBot there. Referenced Gazebo models can live in a sibling `models` folder or on GAZEBO_MODEL_PATH. A same-stem Nav2 map YAML beside the world supplies the reference grid, for example `maze.yaml` for `maze.world`. Otherwise the mapper starts with an unexplored 20 × 20 m grid centred at the origin. Supply a map YAML for larger environments. For a world already running its own robot and ROS controllers, use **Existing Gazebo simulation**.

## Watch the navigation demo

With this repository open as a trusted workspace, select the Gazebo practice world, open `student-vscode/examples/navigation.py`, and click **Run current Python file** to drive a short route. Gazebo shows the robot from outside, RViz shows the planned path on the map, and the VS Code preview shows the onboard camera and current pose. The Script section on the left shows the active filename and a **Stop running script** button. After completion or cancellation the Run button returns. Click it to replay the route. Terminate the **Connection** task to close the simulation and its desktop viewers.

## First lesson

```python
from fossbot import Robot

with Robot() as robot:
    print(robot.get_localization())
    print(robot.get_distance())
    frame = robot.get_image()
    print(frame.shape)
    robot.navigate(0.65, 0.0)
```

The practice robot starts at the map origin, facing a wall about 1.45 m away. The Nav2 map server starts automatically and provides the 6 m reference grid on /classroom/base_map. The demo publishes the live grid on /map, starting with a surveyed area at the origin and a known wall. Gray cells outside that area start unexplored. Scans update the grid by clearing cells along lidar rays and marking their endpoints using the simulated robot pose. RViz overlays the latest scan points in orange. RViz and the docked map view both follow these updates. The reference map on disk is preserved for the next lesson. Gazebo supplies world-referenced odometry with an identity map-to-odom transform in this exercise. For experiments on estimator drift, read the individual wheel and IMU measurements.

## Python interface

| Method | Meaning and ROS interface |
| --- | --- |
| get_distance() | Forward lidar beam in metres from /scan, using the scan frame's transform to base_footprint. Positive infinity means no return. |
| get_distance("ultrasonic") | Physical front range sensor on /fossbot/ultrasonic, metres. |
| get_localization() | Pose in /odom as x, y (metres) and yaw (radians). Pass "map" for map-frame TF localization. |
| get_image() | BGR NumPy array from /camera/image_raw. |
| get_encoders(), get_imu() | Timestamped JointState and Imu messages from /joint_states and /imu/data_raw. Read names alongside wheel positions and velocities. |
| navigate(x, y, yaw=0, frame="map", timeout=60) | Blocks until Nav2 reaches the goal or reports failure. Coordinates in metres and yaw in radians. Requires an active /navigate_to_pose action and localization. |
| drive(linear, angular) | /cmd_vel forward speed in m/s and turn rate in rad/s. |
| set_wheel_speeds(left, right, track=0.1866) | Left/right wheel rim speeds in m/s via the differential-drive model. Positive drives forward. |
| enable_motors(enabled=True) | Call the physical bridge's enable service. |
| set_motors(left, right) | Independent signed duty from −1 to +1 via the physical bridge's /fossbot/motor_cmd, for example during wheel PID exercises. |
| stop() | Send zero to the last drive interface used by this script. Exiting the with block also calls stop(). |

For hardware motion, explicitly call `robot.enable_motors()` first. Refresh wheel or velocity commands within 0.5 s during a control loop. The student hardware bridge stops forwarding stale commands after that interval. Disable motors with `robot.enable_motors(False)` after the exercise. Nav2 sends its own command stream. Start the hardware navigation and localization stack on the robot ROS domain when using navigation. Map preview reads the transient-local /map topic provided by SLAM or a map server.

Lessons use the ROS distribution's system Python. The Jazzy Docker runner mounts the open lesson folder at /lesson, so sibling modules and saved results work inside that folder. On the PC the Humble runner uses /usr/bin/python3. To run from a Humble terminal outside VS Code, source Humble, add this extension's sdk directory to PYTHONPATH, set ROS_DOMAIN_ID to your simulator's domain, and run your script.

## Install from source

From the repository root, run:

```sh
cd student-vscode
npx --yes @vscode/vsce package --no-dependencies
code --install-extension fossbot-classroom-0.7.0.vsix
```

To try the extension directly from a checkout without packaging, run `code --extensionDevelopmentPath="$PWD/student-vscode" "$PWD"` from the repository root.
