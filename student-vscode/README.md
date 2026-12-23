# FOSSBot Classroom

On a configured classroom PC, students can start from VS Code without opening a terminal.

1. Open the folder containing the lesson and click the **FOSSBot Classroom** robot icon on the left.
2. Choose **Simulation · local lesson**, click **Connect** and select the world that goes with the lesson. The simulator, navigation and map start automatically, and selected sensor views open on the right.
3. Open any lesson Python file in that folder and click **Run** in the left panel or the play icon at the top right of the editor. Use **Stop** or the square icon to end the lesson. Click **Disconnect** to close the session.

Build the shared image once from the repository root with `docker compose build`. Both modes run ROS 2 Jazzy, Python, the live sensor views and optional desktop tools from that image. The classroom PC needs Docker and VS Code.

| Target | What starts | Setup |
| --- | --- | --- |
| Local Gazebo world | FOSSBot, sensors and Nav2 in a local `.world` or world-level `.sdf` file | Select a stage from the lesson folder or browse for one. |
| Physical robot | The FOSSBot bridge in a container on domain 43 by default | Start the robot agent, stop any other hardware bridge on this PC and enter the Pi’s LAN address. |

The simulator and hardware use separate configurable ROS domains. Open a Python file and choose **FOSSBot: Run Python Lesson**. Output and exceptions appear in the task terminal. Click **FOSSBot Views** in the status bar or run **FOSSBot: Choose Views**. Check the windows you want and press Enter. Before connecting, this saves your startup selection for the workspace. During a lesson, it opens or closes the selected views immediately. Leaving all boxes clear runs the lesson with no viewers.

Gazebo and RViz open as independent desktop windows using the Linux X11 or XWayland display. Open **FOSSBot Classroom** in the left activity bar for connection, lesson, navigation, stop and disconnect controls. Select cameras and sensors with the checkboxes. **Live sensors** in the right secondary sidebar stacks feeds and adds columns as the sidebar widens. Use **Expand** for a single instrument. Drag the sidebar divider to give the images more room. The lidar preview keeps the robot’s nose up. Desktop RViz starts in **Orbit** with **Move Camera** selected. Drag the left mouse button to orbit and tilt, drag the middle button to pan, and scroll to zoom. Select **Overhead map** in the Views panel for the original top-down view. A new workspace starts with camera, lidar and map selected. Existing workspaces keep their saved choices.

Use **Change target…** to switch between simulation and the physical robot. The extension stops the active lesson and backend before it starts the new target. It remembers the last robot address and prioritizes the most recent local world after the world matching the open lesson. Use **Disconnect** to finish a session. To run ROS commands in the active backend, choose **Open container terminal** in the left panel. The terminal opens a shell in that container with its ROS domain and Jazzy environment. Try `ros2 topic list`.

## Local lessons and stages

Open your lesson folder and its Python script. Choose **Simulation · local lesson → Connect** to list stages in the workspace or browse elsewhere. The world with the same directory and filename stem as the open script appears first. The **Run** button with its filename starts the lesson. Use **Change target…** to switch stages. All five classroom lessons in `examples/` include a Python script and a Jupyter notebook. For a notebook, connect to its matching world, select the FOSSBot Jazzy kernel for your simulation domain and run cells with **Shift+Enter**.

A local stage should contain a Gazebo Harmonic SDF world with ground and a clear robot start at (0, 0). The launcher spawns FOSSBot there. Place referenced models beside the world or in its `models` folder so the container can read them. A same-stem Nav2 map YAML beside the world supplies the reference grid, for example `maze.yaml` for `maze.world`. Otherwise the mapper starts with an unexplored 20 × 20 m grid centred at the origin. Supply a map YAML for larger environments.

## Physical robot maps

When Classroom connects to a shared hardware bridge with SLAM Toolbox,
open **Robot maps** in the sidebar. **Save current map** stores the occupancy
grid and the SLAM data needed to resume mapping. **Load saved map** opens a
map saved by this panel and first tries to locate the robot from its LiDAR.
Keep the robot still and the area around it clear while it does. It accepts a
pose only when at least 80% of the scan lies on the map's walls and no other
place fits nearly as well. The status then reads **located automatically**.
Otherwise, once the map appears in RViz, use **2D Pose Estimate** within
90 seconds to click the robot’s current location and drag in the direction it
faces. Use the green **2D Pose Estimate** arrow, not **Nav2 Goal**, and leave
the Navigation 2 panel's **Startup** alone while the map loads. Loading cancels
the current goal and pauses navigation while it waits for the pose. If the time
expires, load the map again and set the pose. Check the live scan against the
walls before sending a goal.

A robot that is picked up and carried keeps its old position, because its
wheels do not turn. Load the saved map again after you put it down. While you
are building a new map, carrying the robot smears the map; drive it instead. An occupancy grid exported on its
own does not contain the SLAM data needed to resume mapping.

In physical RViz, **Waypoint / Nav Through Poses Mode** lets you add poses
with **Nav2 Goal**. Numbered arrows mark the queued waypoints. The blue line
previews a valid route through them without moving the robot. Choose **Start
Nav Through Poses** to drive, then follow the green **Controller path** display
for the path the controller receives. **Save WPs** and **Load WPs** store
waypoint lists as YAML files. Keep those files with the map they refer to.

## Gazebo maps and manual driving

In a local lesson simulation, **Gazebo maps → Save current map** saves the scan-updated grid to `maps/<name>/<name>.yaml` and its PGM image in the workspace. **Load base map** lists saved maps or lets you browse to a Nav2 YAML. Loading replaces the reference grid for the current session. Scans continue to update the live grid. Choose a map surveyed in the same world coordinates. Reconnecting starts the world with its original base map.

Open **Manual driving** after stopping the lesson. Select **Keyboard**, then hold WASD or the arrow keys in the driving area. Release to stop. **Gamepad** reads a Linux joystick on the PC. Hold joystick button 5 (usually the left bumper) and move the left stick. Release the bumper to stop. Losing window focus or closing manual driving stops control. Select **End manual driving** before running another lesson.

## Send a route from desktop RViz

Open **Desktop windows → RViz window** in a connected simulation. The raw onboard image from `/camera/image_raw` appears in the upper-right corner of the map. Toggle **Displays → Robot camera** to hide or show it. Lidar returns appear as red 0.01 m spheres. In a classroom simulation, **Front ultrasonic** draws blue beams, **Perimeter IR** draws four orange fans and **Floor IR** draws three green fans under the chassis. Bright endpoints mark detections. Faint beams extend to the sensor limit when no echo returns. Each display has its own checkbox. To inspect the short floor beams, zoom in and toggle **FOSSBot v2** and **Live occupancy map** to see under the chassis. In the waypoint world the camera initially faces the nearby striped barrier. The Camera sensor view in VS Code displays the same topic and the frame timestamp.

For one goal, select **Nav2 Goal**, press on a clear point on the map, drag in the direction the robot should face, and release. For several goals, first select **Waypoint / Nav Through Poses Mode** in the **Navigation 2** panel. Use **Nav2 Goal** for each pose, then choose **Start Nav Through Poses** to drive the route or **Start Waypoint Following** to visit each goal separately. The map shows the waypoint markers and planned path. **Cancel** stops the RViz navigation action. End any running lesson or manual driving session before sending a route.

## First lesson

Connect to `examples/01-lidar-stop/lidar_stop.world` before running this example.

```python
from fossbot import Robot

with Robot() as robot:
    print(robot.get_localization())
    print(robot.get_distance())
    frame = robot.get_image()
    print(frame.shape)
    robot.navigate(0.65, 0.0)
```

The Nav2 map server starts automatically. Laser scans update the live grid on `/map`, and the docked map and RViz display those updates. Gazebo produces wheel odometry with the map and odometry frames aligned at the start. For experiments on estimator drift, read the individual wheel and IMU measurements.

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

Choose **Simulation · local lesson** for the v2 robot with the standard camera, lidar and HAT. In the left sidebar, select any of these views. The readings and controls appear in **Live sensors** on the right.

| View | What students can do in Python |
| --- | --- |
| Proximity sensors | Call `get_distance("ultrasonic")` for the forward cone (up to 4 m). Call `get_ir_distance(position)` for the four short-range IR probes (up to 0.40 m, matching the physical bridge). Positions are `front_left`, `front_right`, `side_left`, and `side_right`. All return metres, or `math.inf` for no return. |
| Floor IR | Use `get_floor_distance(position)` for clearance in metres and `get_floor_sensor(position)` for reflected brightness from 0 (black) to 1023 (white). Positions are `left`, `center`, and `right`. Use `check_on_line(position, threshold=200)` for dark markings within reach of the probe. Materials and lighting affect the reading. |
| Light and sound | Read relative scene brightness with `get_light_sensor()` (0–1023). The light slider scales this reading. The sound slider supplies `get_noise_detection()` (0–100 percent) for repeatable classroom experiments. |
| Switches | Hold SW1–SW4 with the mouse, Space, or Enter. Read each switch with `is_button_pressed(1)` through `is_button_pressed(4)`. |
| RGB LED | Use `set_rgb(red, green, blue)` with integer channels 0–255. |
| OLED screen | Call `write_oled(text)` to display up to 168 characters, including line breaks. |

With a classroom simulation connected, click **Show sensor overlay** under **Desktop windows** to open Gazebo Harmonic with the onboard camera and the **Visualize lidar** tool. Refresh the topic list and select `/scan` or a scan under `/fossbot/sim/range/` to draw it in the scene. The RViz range displays show the perimeter, floor and ultrasonic beams together.

The colored blocks mark the sensing faces on the classroom CAD model. The four red blocks are perimeter IR, the three orange blocks below are floor IR, and the two gray transducers fit the round front openings for ultrasonic ranging. Yellow marks the LDR and black marks the microphone, both behind the right-hand oval window of the front band, where the LDR looks forward at the room. Their positions are fitted to this shell; the simulation samples the world from each probe. Light is relative brightness, and sound is a classroom input. The buttons, RGB LED and OLED are virtual devices in the right sidebar. The simulator publishes their state on `/fossbot/hat/state`.

## HAT on the physical robot

The same calls and views work on the robot. The physical bridge's `fossbot_hat` node publishes the real sensors on `/fossbot/hat/state`, so a lesson written in the simulator runs unchanged. Connect with **Physical robot** and select **Proximity sensors**, **Floor IR**, **Light and sound**, **Switches** or **RGB LED**. The readings differ from the simulator in these ways:

![FOSSBot Classroom connected to a physical robot, with live proximity, floor IR, light and sound, switch and RGB LED views from the robot's HAT](../docs/media/robot-hat-sensors.png)

| Reading | On the robot |
| --- | --- |
| `get_distance("ultrasonic")` | HC-SR04 range, up to 4 m, or `math.inf` with nothing in range. Raises an error if the sensor does not answer. |
| `get_ir_distance(position)` | An approximate range from the analog IR reading, not calibrated for distance. Compare it with a threshold you measure in your room. `side_left` and `side_right` are the probes the PCB labels back-left and back-right. |
| `get_floor_sensor(position)`, `check_on_line()` | Raw line-sensor counts, 0–1023, lower is darker. Measure your floor and tape to pick a threshold. `get_floor_distance()` raises an error: the line sensors measure brightness only. |
| `get_light_sensor()` | Relative brightness, 0–1023, higher is brighter, from the LDR. There is no light slider. |
| `get_noise_detection()` | Microphone loudness, 0–100 percent, from the spread of recent samples. A quiet room reads a few percent. |
| `is_button_pressed(n)` | The real SW1–SW4. The sidebar shows them but cannot press them. |
| `set_rgb(r, g, b)` | Each channel is on or off: 128 and above turns it on. |
| `write_oled(text)` | Raises an error. The robot's OLED shows its own status and Wi-Fi screens. |

## Install from source

Build the image and package the extension from the repository root. Packaging uses Node.js 22 and npm.

```sh
docker compose build
(cd student-vscode && npx --yes @vscode/vsce package --no-dependencies --out fossbot-classroom-0.12.2.vsix)
code --install-extension student-vscode/fossbot-classroom-0.12.2.vsix
```

To test directly from a checkout, run `code --extensionDevelopmentPath="$PWD/student-vscode" "$PWD"` after building the image.
