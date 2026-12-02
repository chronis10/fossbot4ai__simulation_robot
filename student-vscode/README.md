# FOSSBot Classroom

On a configured classroom PC, students can start from VS Code without opening a terminal.

1. Open the folder containing the lesson and click the **FOSSBot Classroom** robot icon on the left.
2. Choose **Simulation · practice world** and click **Connect**. The simulator, navigation and map start automatically, and selected sensor views open on the right.
3. Open any lesson Python file in that folder and click the **Run** button with its filename. Click **Stop** to end the lesson or **Disconnect** to close the session.

Build the shared image once from the repository root with `docker compose build`. Both modes run ROS 2 Jazzy, Python, the live sensor views and optional desktop tools from that image. The classroom PC needs Docker and VS Code.

| Target | What starts | Setup |
| --- | --- | --- |
| Gazebo practice world | The FOSSBot v2 CAD model, a wall, a known map and Nav2 in Gazebo Harmonic | Simulation domain 42 by default. Camera rendering runs in the container. |
| Local Gazebo world | FOSSBot, sensors and Nav2 in a local `.world` or world-level `.sdf` file | Select a stage from the lesson folder or browse for one. |
| Existing Gazebo simulation | Attaches the lesson and preview to the selected ROS domain | Run a Jazzy simulation exposing the topics below. Match **Sim Domain** and, for the desktop Gazebo viewer, **Gz Partition**. |
| Physical robot | The FOSSBot bridge in a container on domain 43 by default | Start the robot agent, stop any other hardware bridge on this PC and enter the Pi’s LAN address. |

The simulator and hardware use separate configurable ROS domains. Open a Python file and choose **FOSSBot: Run Python Lesson**. Output and exceptions appear in the task terminal. Click **FOSSBot Views** in the status bar or run **FOSSBot: Choose Views**. Check the windows you want and press Enter. Before connecting, this saves your startup selection for the workspace. During a lesson, it opens or closes the selected views immediately. Leaving all boxes clear runs the lesson with no viewers.

Gazebo and RViz open as independent desktop windows using the Linux X11 or XWayland display. Open **FOSSBot Classroom** in the left activity bar for connection, lesson, navigation, stop and disconnect controls. Select cameras and sensors with the checkboxes. **Live sensors** in the right secondary sidebar stacks feeds and adds columns as the sidebar widens. Use **Expand** for a single instrument. Drag the sidebar divider to give the images more room. The lidar preview keeps the robot’s nose up. Desktop RViz starts in **Orbit** with **Move Camera** selected. Drag the left mouse button to orbit and tilt, drag the middle button to pan, and scroll to zoom. Select **Overhead map** in the Views panel for the original top-down view. A new workspace starts with camera, lidar and map selected. Existing workspaces keep their saved choices.

Use **Change target…** to switch between simulation and the physical robot. The extension stops the active lesson and backend before it starts the new target. It remembers the last robot address and prioritizes the most recent local world after the world matching the open lesson. Use **Disconnect** to finish a session.

## Local lessons and stages

Open your lesson folder and its Python script. Choose **Simulation · local lesson → Connect** to list stages in the workspace or browse elsewhere. The world with the same directory and filename stem as the open script appears first. The **Run** button with its filename starts the lesson. Disconnect to switch stages. All five classroom lessons in `examples/` include a Python script and a Jupyter notebook. For a notebook, connect to its matching world, select the FOSSBot Jazzy kernel for your simulation domain and run cells with **Shift+Enter**.

A local stage should contain a Gazebo Harmonic SDF world with ground and a clear robot start at (0, 0). The launcher spawns FOSSBot there. Place referenced models beside the world or in its `models` folder so the container can read them. A same-stem Nav2 map YAML beside the world supplies the reference grid, for example `maze.yaml` for `maze.world`. Otherwise the mapper starts with an unexplored 20 × 20 m grid centred at the origin. Supply a map YAML for larger environments. For a world already running its own robot and ROS controllers, use **Existing Gazebo simulation**.

## Gazebo maps and manual driving

In a local lesson or practice simulation, **Gazebo maps → Save current map** saves the scan-updated grid to `maps/<name>/<name>.yaml` and its PGM image in the workspace. **Load base map** lists saved maps or lets you browse to a Nav2 YAML. Loading replaces the reference grid for the current session. Scans continue to update the live grid. Choose a map surveyed in the same world coordinates. Reconnecting starts the world with its original base map.

Open **Manual driving** after stopping the lesson. Select **Keyboard**, then hold WASD or the arrow keys in the driving area. Release to stop. **Gamepad** reads a Linux joystick on the PC. Hold joystick button 5 (usually the left bumper) and move the left stick. Release the bumper to stop. Losing window focus or closing manual driving stops control. Select **End manual driving** before running another lesson.

## Send a route from desktop RViz

Open **Desktop windows → RViz window** in a connected simulation. The raw onboard image from `/camera/image_raw` appears in the upper-right corner of the map. Toggle **Displays → Robot camera** to hide or show it. Lidar returns appear as red 0.01 m spheres. In a classroom simulation, **Front ultrasonic** draws blue beams, **Perimeter IR** draws four orange fans and **Floor IR** draws three green fans under the chassis. Bright endpoints mark detections. Faint beams extend to the sensor limit when no echo returns. Each display has its own checkbox. To inspect the short floor beams, zoom in and toggle **FOSSBot v2** and **Live occupancy map** to see under the chassis. In the waypoint world the camera initially faces the nearby striped barrier. The Camera sensor view in VS Code displays the same topic and the frame timestamp.

For one goal, select **Nav2 Goal**, press on a clear point on the map, drag in the direction the robot should face, and release. For several goals, first select **Waypoint / Nav Through Poses Mode** in the **Navigation 2** panel. Use **Nav2 Goal** for each pose, then choose **Start Nav Through Poses** to drive the route or **Start Waypoint Following** to visit each goal separately. The map shows the waypoint markers and planned path. **Cancel** stops the RViz navigation action. End any running lesson or manual driving session before sending a route.

## Watch the navigation demo

With this repository open as a trusted workspace, select the Gazebo practice world, open `student-vscode/examples/navigation.py`, and click the **Run** button with its filename to drive a short route. Gazebo shows the robot from outside, RViz shows the planned path on the map, and the VS Code preview shows the onboard camera and current pose. The Lesson section on the left shows the active filename and a **Stop** button. After completion or cancellation the Run button returns. Click it to replay the route. Use **Disconnect** to close the simulation and its desktop viewers.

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

The practice robot starts at the map origin, facing a wall about 1.45 m away. The Nav2 map server starts automatically and provides the 6 m reference grid on /classroom/base_map. The demo publishes the live grid on /map, starting with a surveyed area at the origin and a known wall. Gray cells outside that area start unexplored. Scans update the grid by clearing cells along lidar rays and marking their endpoints using the simulated robot pose. RViz overlays the latest scan points in red. RViz and the docked map view both follow these updates. The reference map on disk is preserved for the next lesson. Gazebo produces wheel odometry with the map and odometry frames aligned at the start. For experiments on estimator drift, read the individual wheel and IMU measurements.

## Python interface

| Method | Meaning and ROS interface |
| --- | --- |
| get_distance() | Forward lidar beam in metres from /scan, using the scan frame's transform to base_footprint. Positive infinity means no return. |
| get_distance("ultrasonic") | Front range sensor on the physical robot or classroom simulator on /fossbot/ultrasonic, metres. |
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

Lessons use the Python interpreter in the shared Jazzy image. The plugin mounts the lesson workspace at the same path inside Docker. Sibling modules and saved results work in that folder. Add extra Python libraries to the image and rebuild it to use them from lessons and notebooks.

## Simulated HAT

Choose **Gazebo practice world** or **Local Gazebo world** for the v2 robot with the standard camera, lidar and HAT. In the left sidebar, select any of these views. The readings and controls appear in **Live sensors** on the right.

| View | What students can do in Python |
| --- | --- |
| Proximity sensors | Call `get_distance("ultrasonic")` for the forward cone (up to 4 m). Call `get_ir_distance(position)` for the four short-range IR probes (up to 0.30 m). Positions are `front_left`, `front_right`, `side_left`, and `side_right`. All return metres, or `math.inf` for no return. |
| Floor IR | Use `get_floor_distance(position)` for clearance in metres and `get_floor_sensor(position)` for reflected brightness from 0 (black) to 1023 (white). Positions are `left`, `center`, and `right`. Use `check_on_line(position, threshold=200)` for dark markings within reach of the probe. Materials and lighting affect the reading. |
| Light and sound | Read relative scene brightness with `get_light_sensor()` (0–1023). The light slider scales this reading. The sound slider supplies `get_noise_detection()` (0–100 percent) for repeatable classroom experiments. |
| Switches | Hold SW1–SW4 with the mouse, Space, or Enter. Read each switch with `is_button_pressed(1)` through `is_button_pressed(4)`. |
| RGB LED | Use `set_rgb(red, green, blue)` with integer channels 0–255. |
| OLED screen | Call `write_oled(text)` to display up to 168 characters, including line breaks. |

With a classroom simulation connected, click **Show sensor overlay** under **Desktop windows** to open Gazebo Harmonic with the onboard camera and the **Visualize lidar** tool. Refresh the topic list and select `/scan` or a scan under `/fossbot/sim/range/` to draw it in the scene. The RViz range displays show the perimeter, floor and ultrasonic beams together.

The colored blocks mark the sensing faces on the classroom CAD model. The four red blocks are perimeter IR, the three orange blocks below are floor IR, and the two gray transducers fit the round front openings for ultrasonic ranging. Yellow marks the LDR and black marks the microphone. Their positions are fitted to this shell; the simulation samples the world from each probe. Light is relative brightness, and sound is a classroom input. The buttons, RGB LED and OLED are virtual devices in the right sidebar. The simulator publishes their state on `/fossbot/sim/hat/state`; physical bridge drivers are maintained separately.

## Install from source

Build the image and package the extension from the repository root. Packaging uses Node.js 22 and npm.

```sh
docker compose build
(cd student-vscode && npx --yes @vscode/vsce package --no-dependencies --out fossbot-classroom-0.11.0.vsix)
code --install-extension student-vscode/fossbot-classroom-0.11.0.vsix
```

To test directly from a checkout, run `code --extensionDevelopmentPath="$PWD/student-vscode" "$PWD"` after building the image.
