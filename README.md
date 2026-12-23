# fossbot-ros2-bridge

A ROS 2 Jazzy bridge for the [FOSSBot](https://github.com/eellak/fossbot)
educational robot. It exposes the robot's motors, encoders, IMU, analog sensors,
buttons, LED, buzzer, RPLIDAR and Pi camera as standard ROS 2 topics, services
and TF.

ROS 2 runs **on your PC**, in Docker. Each FOSSBot runs a small Python agent
that owns its hardware and needs no ROS at all. The two talk over the network.

The ROS interface mirrors the FOSSBot Gazebo simulation (`/cmd_vel`, `/odom`,
`/scan`, `/joint_states`, `/tf`, frames `odom` → `base_footprint`), so Nav2 and
slam_toolbox configurations written against the simulator work on the real
robot unchanged.

```
 PC: Docker, ROS 2 Jazzy                    Robot: Raspberry Pi 5, no ROS
+-----------------------------+            +-----------------------------+
| fossbot_bridge   -> topics  | <-UDP 5005-| fossbot_agent.py            |
| fossbot_lidar    -> /scan   |  telemetry |   GPIO, SPI ADCs, I2C IMU   |
| fossbot_camera   -> /camera | -UDP 5006->|   motors (closed loop)      |
| robot_state_publisher       |  commands  |   RPLIDAR, camera, PMIC     |
| RViz, Nav2, your nodes ...  | <-TCP 5007>|                             |
|                             |  services  |                             |
|                             | <-TCP 5008-|  lidar scans                |
|                             | <-TCP 5009-|  camera JPEG frames         |
+-----------------------------+            +-----------------------------+
```

## FOSSBot Classroom in VS Code

Set up the Docker image and VS Code extension once per classroom PC. Students can then open a lesson, connect to its world and run Python from VS Code. For a prepared PC, go straight to [Run the waypoint example](#run-the-waypoint-example).

### Install on a classroom PC

Use a Linux PC with **VS Code 1.145 or later**, **Docker Engine** and **Docker Compose**. Start Docker and open a terminal in the root of this repository, where `docker-compose.yml` lives. Build the image once for both simulation and physical robot lessons.

```bash
docker compose build
```

The image includes ROS 2 Jazzy, Gazebo Harmonic, Nav2 and Python. VS Code runs on the PC. Gazebo and RViz can display their own windows on the PC through X11 or XWayland.

Install **FOSSBot Classroom 0.12.2** using one of these methods.

- **Use the teacher’s installer.** In VS Code, choose **Extensions → … → Install from VSIX…** and select `fossbot-classroom-0.12.2.vsix`.
- **Build the installer from this checkout.** With Node.js 22 and npm available, run the following from the repository root.

```bash
(cd student-vscode && npx --yes @vscode/vsce package --no-dependencies --out fossbot-classroom-0.12.2.vsix)
code --install-extension student-vscode/fossbot-classroom-0.12.2.vsix
```

If VS Code is already open after an upgrade, run **Developer: Reload Window** from the Command Palette. To check the Docker setup before class, run the [automated smoke test](#test-both-classroom-modes).

### Run the waypoint example

1. In VS Code, choose **File → Open Folder…**, open this repository and trust the workspace. Open [waypoints.py](examples/03-waypoint-navigation/waypoints.py) in the editor.
2. Click the **FOSSBot Classroom** robot icon on the left. Under **Connection**, choose **Simulation · local lesson**, click the green **Connect** button and select `waypoints.world`. The plugin starts Gazebo, the map and Nav2. Wait for **Connected**.
3. Under **Sensor views**, check **Camera**, **Lidar scan** and **Occupancy map**. The feeds appear in **Live sensors** on the right. Drag the sidebar divider to give them more space.
4. Click the green **Run waypoints.py** button or the play icon at the top right of the editor. The robot drives around the barrier, visits two waypoints and returns to the start. The VS Code task terminal prints the pose at each arrival.
5. To end a lesson early, click the red **Stop** button or the square icon in the editor toolbar. Use **Disconnect** to close the simulation and its desktop windows.

![FOSSBot Classroom running waypoints.py, with the red Stop button in the left sidebar, the square stop icon in the editor toolbar, and camera, lidar and map views on the right](docs/media/waypoint-sensors.png)

Use **Change target… → Local Gazebo world** to switch lessons. Open the Python script first so its matching `.world` appears at the top of the picker. For ROS commands, click **Open container terminal** and try `ros2 topic list`. [All five lessons, notebooks and worlds](examples/README.md)

### Open Gazebo or RViz on the desktop

With a simulation connected, expand **Desktop windows** in the left sidebar and check **Gazebo window**, **RViz window** or both. You can open or close either window during the lesson from those checkboxes.

| Follow the planned route in RViz | Inspect the waypoint world in Gazebo Harmonic |
| --- | --- |
| ![RViz with the robot, green planned path, red lidar returns and onboard camera inset](docs/media/rviz-navigation.png) | ![Gazebo Harmonic showing the FOSSBot v2 chassis beside the orange-striped barrier in the waypoint world](docs/media/gazebo-waypoints.png) |
| The green line is the Nav2 plan, red dots mark lidar returns, and the robot’s camera appears in the upper-right corner. | The 3D scene shows the simulated FOSSBot beside the barrier it drives around. |

![Close-up of the simulated FOSSBot v2 with the replacement top cover, the raised LiDAR deck, the yellow LDR and black microphone in the front-right window, red perimeter IR and the two ultrasonic openings](docs/media/robot-model.png)

The simulated robot uses the same parts as the real one: the v2 top cover and the raised LiDAR deck, with the scan plane 145 mm above the floor. The yellow LDR and the black microphone sit behind the front-right oval window, red blocks mark the perimeter IR sensors, and the two round openings hold the ultrasonic sensor.

### Run a lesson as a Jupyter notebook

Each lesson also includes a notebook with a Matplotlib plot. For one-time setup, run the following from the repository root on the simulation PC.

```bash
code --install-extension ms-python.python
code --install-extension ms-toolsai.jupyter
/usr/bin/python3 student-vscode/install_notebook_kernel.py --domain 42
```

Connect to the lesson’s world as above. Open its notebook, such as [waypoints.ipynb](examples/03-waypoint-navigation/waypoints.ipynb), and choose **Select Kernel → Jupyter Kernel → FOSSBot Jazzy (domain 42)**. If VS Code shows recent kernels first, choose **Select Another Kernel**. Run the cells in order with **Shift+Enter**. The plot appears below its cell while the live sensor views update. Finish or stop any driving script before running the notebook.

Scripts and notebooks run in Docker on the PC. Add any extra Python libraries to the shared Docker image and rebuild it so both can import them. If your classroom uses a different **FOSSBot Classroom › Sim Domain**, use that number when registering and selecting the kernel.

![Camera colors notebook showing a Matplotlib plot of blue pixels by image column beside the live camera view of blue and red panels](docs/media/camera-notebook.png)

In the camera colors lesson, the blue panel sits left of center. The plot measures that offset by counting blue pixels in each image column.

### Connect to a physical robot

Prepare the Pi once using [Robot setup](#robot-setup-once-per-robot). Put the PC and the Pi on the same network and start the robot agent. In the Classroom panel, choose **Physical robot → Connect**, or choose **Change target… → Physical robot** from an active session. Enter the Pi’s IP address. The plugin starts the Jazzy bridge on the PC.

For a first hardware check, open [observe.py](student-vscode/examples/observe.py) and click **Run observe.py** to read the robot’s sensors. The HAT views work on the robot too: select **Proximity sensors**, **Floor IR**, **Light and sound**, **Switches** and **RGB LED** under **Sensor views** to watch its real IR, ultrasonic, line, light, microphone and switch readings. The [HAT lesson](examples/04-hat-devices/hat_devices.py) runs unchanged on both targets.

![FOSSBot Classroom connected to a physical robot, with live proximity, floor IR, light and sound, switch and RGB LED views](docs/media/robot-hat-sensors.png) Hardware motion requires `robot.enable_motors()`. Waypoint navigation also requires Nav2 and localization running on the hardware ROS domain. For manual driving, Gazebo map saving and loading, and the Python API, see the [extension guide](student-vscode/README.md).

### Map and navigate with a physical robot

For SLAM mapping, saved maps and Nav2 goals on real hardware, run the shared
physical stack on the PC. It starts four containers on ROS domain 43: the
hardware bridge, SLAM Toolbox with Nav2, the RViz LiDAR overlay and the
waypoint route preview. Classroom finds and reuses them when you connect to the
same robot address. Build the image first with `docker compose build`.

```bash
scripts/physical_stack.sh deploy
scripts/physical_stack.sh start <robot-ip>
```

`deploy` copies the launch, SLAM, Nav2 and bridge settings from the repository
into `~/.local/share/fossbot-nav2`. Saved maps live in its `maps` folder and
waypoint lists in `waypoints`. Both stay on the PC and are never overwritten or
committed. Nav2 uses the same parameters as the simulator,
[student-vscode/sim/nav2.yaml](student-vscode/sim/nav2.yaml), so a route tuned
in one behaves the same in the other.

In Classroom, **Robot maps → Load saved map** first locates the robot from its
LiDAR and falls back to **2D Pose Estimate** in RViz when the match is not
clear. Keep the robot still with walls in view while it loads, and load the map
again after carrying the robot somewhere else. See the
[extension guide](student-vscode/README.md#physical-robot-maps).

Before you drive a new robot, review [physical/bridge-physical.yaml](physical/bridge-physical.yaml).
Its gyro odometry values come from the reference robot. Set `odom_gyro_weight`
to `0.0` until you have measured your robot's gyro sign and bias.

After you edit those files, run `scripts/physical_stack.sh check` to list
differences, then `deploy` and restart the containers:

```bash
docker restart fossbot-physical-bridge fossbot-nav2 fossbot-rviz-lidar fossbot-route-preview
```

To use a different robot address, remove the four containers with `docker rm -f`
and run `start` again.

The image raises Cyclone DDS's limit of 32 ROS processes per domain on one PC to
100 ([docker/cyclonedds.xml](docker/cyclonedds.xml)). A physical session with its
sensor previews and RViz needs about 30, so map tools and new nodes would
otherwise fail with `Failed to find a free participant index`. Rebuild the image
and reconnect Classroom after updating.

### Update an existing classroom

After pulling a new version of this repository, update each part in this order.

1. Rebuild the shared image:

   ```bash
   docker compose build
   ```

2. Install the new Classroom extension, then run **Developer: Reload Window**
   from the Command Palette. VS Code keeps running the old extension code
   until the window reloads.

   ```bash
   (cd student-vscode && npx --yes @vscode/vsce package --no-dependencies --out fossbot-classroom-0.12.2.vsix)
   code --install-extension student-vscode/fossbot-classroom-0.12.2.vsix
   ```

3. If you run the shared physical stack, copy its settings and recreate the
   containers on the new image. SLAM starts with an empty map, so load your
   saved map afterwards.

   ```bash
   scripts/physical_stack.sh deploy
   docker rm -f fossbot-physical-bridge fossbot-nav2 fossbot-rviz-lidar fossbot-route-preview
   scripts/physical_stack.sh start <robot-ip>
   ```

4. Update the agent on each robot, as described in [Robot setup](#robot-setup-once-per-robot):

   ```bash
   scripts/setup_robot_native.sh fossbot@<robot>
   ```

5. Reconnect Classroom so its sensor previews and RViz use the new image.

## Requirements

**Robot**

- Reference platform: FOSSBot v2 PCB (TB6612, 2× MCP3008, MPU-6050/6500)
  on a Raspberry Pi 5
- Raspberry Pi OS (Debian 13 "trixie", 64-bit) with the native agent, the
  recommended setup. Ubuntu 24.04 (arm64) with the Docker agent also works.
- SPI and I2C enabled. The native setup script does this for you.
- The v2 top cover and the raised LiDAR deck. The simulator, RViz and the
  robot's TF use these parts, see
  [ws/src/fossbot_description/meshes](ws/src/fossbot_description/meshes)
  (`top_mount_v2.stl`, `lidar_deck_raised_10mm.stl`, in millimetres).
- Optional: RPLIDAR A1 on USB, Raspberry Pi Camera Module 3 (IMX708)

**PC**

- Linux x86_64 with Docker and Docker Compose
- Optional: an X11 display for RViz; the bridge also works headless.
- Optional: Avahi for `<robot>.local` hostnames; IP addresses need no Avahi.

`run.sh` enables the GUI overlay when `DISPLAY` is set. Set `FOSSBOT_MDNS=1`
to pass the host's Avahi socket into the container when using `.local` names;
otherwise use the robot's IP address.

PC and robot must be on the same network, and the network must allow the UDP
and TCP ports above between them. Client-isolated guest Wi-Fi will not work.
`robot_agent/pinmap.py` targets the reference v2 PCB. Other FOSSBot boards
need a matching pin map and per-robot config; host selection and PC-side ROS
parameters are configurable for each robot.

## Robot setup (once per robot)

### Raspberry Pi OS (recommended)

1. Flash Raspberry Pi OS Lite (64-bit) with Raspberry Pi Imager. Set the
   hostname, a user such as `fossbot`, SSH and Wi-Fi in the Imager settings.
2. Install your SSH key on the robot:

   ```bash
   ssh-copy-id fossbot@<robot>
   ```

3. Install the agent, giving the address of the classroom PC that will run
   the bridge:

   ```bash
   scripts/setup_robot_native.sh fossbot@<robot> --install --pc-host <pc-ip> --pc-host-only
   ```

   This installs the apt packages (GPIO, SPI, OLED, `rpicam-apps-core`,
   NetworkManager), enables SPI and I2C, creates a Python venv with the RPLIDAR
   driver in `~/fossbot`, installs the Wi-Fi polkit rule and a
   `fossbot-agent` systemd unit that starts the agent at boot.
   `--pc-host-only` makes the agent ignore every other PC. Add
   `--config robot.json` or `--invert both` as for the Docker setup below.
   Then reboot the robot so the SPI and I2C changes and group membership apply:

   ```bash
   ssh fossbot@<robot> sudo reboot
   ```

4. Check the motor direction and calibrate — see
   [Per-robot setup](#per-robot-setup).

To update the agent later, run the same script without `--install`. It saves
the robot's current agent files in a `backup-<date>` folder, uploads the new
ones, keeps `agent_config.json`, restarts the service and waits until the agent
reports ready:

```bash
scripts/setup_robot_native.sh fossbot@<robot>
```

If the agent lives in another folder, set `FOSSBOT_DIR`, for example
`FOSSBOT_DIR=fossbot-sensors`.

### Ubuntu 24.04 with Docker

This setup needs Docker on the robot, with its login user in the `docker`
group, and SPI and I2C enabled (`dtparam=spi=on` and `dtparam=i2c_arm=on` in
`/boot/firmware/config.txt`).

1. Install your SSH key on the robot:

   ```bash
   ssh-copy-id <user>@<robot>
   ```

2. Provision it from this repository:

   ```bash
   scripts/setup_robot.sh <user>@<robot> --camera
   ```

   This copies the agent to `~/fossbot` on the robot, builds the agent image,
   creates a privileged `fb` container that restarts with the robot, and
   installs a systemd unit that starts the agent at boot. It asks for the
   robot user's password once, for `sudo`.

   - `--camera` also builds the Raspberry Pi 5 camera stack (about 15 minutes;
     see [Camera](#camera) for why it must be built from source). Omit it if
     there is no camera.
   - `--http-time` installs a boot-time clock sync over HTTP, for networks that
     block NTP (see [Troubleshooting](#troubleshooting)).
   - `--config robot.json` installs a per-robot settings file.
   - `--invert both` (or `left`/`right`) if the motors are wired reversed —
     see [Motor direction](#1-motor-direction).

3. Check the motor direction and calibrate — see
   [Per-robot setup](#per-robot-setup). Every robot is wired slightly
   differently, and the defaults are not verified for yours.

The scripts also read `FOSSBOT_HOST` (robot hostname or IP), `FOSSBOT_USER`
(the robot's login, if it differs from yours) and `FOSSBOT_DIR` (agent directory
on the robot, default `~/fossbot`), so `scripts/restart_agent.sh` works without
arguments once those are set.

### Onboard screen and Wi-Fi

The FOSSBot v2 OLED shows the Pi's IPv4 address, drive or e-stop status, and
estimated charge for the standard 3S battery. The battery gauge uses the FOSSBot
platform's voltage-divider calibration on CE1 channel 4. If that input has no
usable reading, the screen shows the Pi supply voltage and marks the battery
unavailable. The default OLED controller is `sh1106`. Set `oled_controller`
to `ssd1306` for that display or `off` to skip OLED initialization.
To calibrate an individual board, set `battery_adc_volts_per_count` to the
voltage measured at the board's battery input divided by the average ADC count.

With the drive disabled, press **SW3** on the home screen to open Wi-Fi.
Use **SW1** and **SW2** to scroll, **SW3** to select, and **SW4** to go back.
For a protected new network, use **SW1** and **SW2** to choose a character,
tap **SW3** to add it, and hold **SW3** to delete the last character.
Press **SW4** after entering at least eight characters, then **SW3** to confirm.
Only the pending character and password length appear on the screen.

Wi-Fi setup runs on the Raspberry Pi OS host with NetworkManager. For a native
agent using the `fossbot` service account, install `python3-luma.oled` and copy
`robot_agent/polkit/49-fossbot-network.rules` to `/etc/polkit-1/rules.d/`.
Docker deployments can display status. The Wi-Fi menu needs host NetworkManager
access. After changing networks, reconnect the desktop bridge using the IP on
the screen.

Set `"auto_enable_motors": true` in the robot's agent config and start the agent
with `--pc-host` set to the bridge PC's address to enable driving automatically.
The agent waits for neutral commands from that PC and disables the drive if the
command link drops. A manual disable or e-stop requires an explicit motor
enable to resume. Leave auto-enable off during standalone floor calibration.

Set `"pc_host_only": true` as well to make the agent ignore commands, service
requests and LiDAR or camera clients from any host other than `--pc-host`.

## Quick start

```bash
FOSSBOT_HOST=<robot> ./run.sh
```

`<robot>` is the robot's hostname or IP, for example `fossbot1.local`. The
script builds the image on first use, starts the container, builds the ROS
workspace, and opens a shell in the container. There:

```bash
ros2 launch fossbot_bridge bringup.launch.py use_rviz:=true
```

A **dashboard** window opens with it: link quality, battery, motor state and
duty, commanded versus measured motion, odometry and every sensor, plus buttons
to enable/disable the motors, toggle the e-stop and reset odometry. Without a
display it prints the same summary to the terminal every few seconds instead.
It only reads the bridge's topics, so you can also run it on its own on any
machine on the same `ROS_DOMAIN_ID`:

```bash
ros2 run fossbot_bridge dashboard
```

Drive with the keyboard from a **second** terminal:

```bash
docker exec -it fossbot_bridge bash -lc 'source /ws/install/setup.bash && ros2 run fossbot_bridge teleop'
```

**Motors start disabled. Press `e` in teleop before anything moves.** The agent
ignores `/cmd_vel` until `/fossbot/enable_motors` is called with `true`, and it
stops the motors if no command arrives for 500 ms — closing the PC side brings
the robot to a stop.

Useful launch arguments:

| Argument | Default | |
|---|---|---|
| `robot_host` | `$FOSSBOT_HOST` | Robot hostname or IP. Required. |
| `use_rviz` | `false` | Start RViz with the bundled config |
| `use_lidar` | `true` | Start the lidar node |
| `use_camera` | `true` | Start the camera node |
| `use_description` | `true` | Publish the URDF and TF below `base_footprint` |
| `use_dashboard` | `true` | Show the status dashboard |
| `params_file` | bundled `bridge.yaml` | ROS parameters |

### Several robots on one network

Give every robot/PC pair its own `ROS_DOMAIN_ID`. The bridge publishes on the
PC with host networking, so two PCs on the same domain see — and can command —
each other's robots:

```bash
ROS_DOMAIN_ID=3 FOSSBOT_MDNS=1 FOSSBOT_HOST=fossbot3.local ./run.sh
```

Run one bridge per workstation and one controlling workstation per robot.
The container name and host ports are shared; changing `ROS_DOMAIN_ID` alone
does not support multiple bridge containers on the same workstation.

## Interface

### Published

| Topic | Type | Rate |
|---|---|---|
| `/odom` | `nav_msgs/Odometry` | ~90 Hz |
| `/tf` | `odom` → `base_footprint` | ~90 Hz |
| `/joint_states` | `sensor_msgs/JointState` | ~90 Hz |
| `/imu/data_raw` | `sensor_msgs/Imu` (no orientation) | ~90 Hz |
| `/scan` | `sensor_msgs/LaserScan` | lidar rotation rate, ~6 Hz |
| `/camera/image_raw/compressed` | `sensor_msgs/CompressedImage` (JPEG) | 15 Hz |
| `/camera/image_raw` | `sensor_msgs/Image` (decoded on the PC) | 15 Hz |
| `/camera/camera_info` | `sensor_msgs/CameraInfo` | 15 Hz |
| `/fossbot/line_sensors` | `fossbot_msgs/LineSensors` | ~90 Hz |
| `/fossbot/range/{front,back}_{left,right}` | `sensor_msgs/Range` (IR) | ~90 Hz |
| `/fossbot/ultrasonic` | `sensor_msgs/Range` | ~90 Hz |
| `/fossbot/analog_raw` | `fossbot_msgs/AnalogRaw` (all 16 ADC channels) | ~90 Hz |
| `/fossbot/buttons` | `fossbot_msgs/Buttons` | ~90 Hz |
| `/fossbot/light` | `sensor_msgs/Illuminance` (relative) | ~90 Hz |
| `/fossbot/microphone`, `/fossbot/photodiode` | `std_msgs/Float32` (volts) | ~90 Hz |
| `/fossbot/hat/state` | `std_msgs/String` (JSON, same layout as the simulator's HAT) | 10 Hz |
| `/fossbot/battery` | `sensor_msgs/BatteryState` | ~90 Hz |
| `/fossbot/link_status` | `fossbot_msgs/LinkStatus` | 2 Hz |

`robot_state_publisher` also publishes `/robot_description` and the static TF
tree from `fossbot_description`.

### Subscribed

- `/cmd_vel` — `geometry_msgs/Twist`. Closed-loop wheel control on the robot.
- `/fossbot/motor_cmd` — `fossbot_msgs/MotorCommand`, raw per-wheel duty
  −1..1. Suspends the closed loop while in use.

### Services

- `/fossbot/enable_motors` — `std_srvs/SetBool`
- `/fossbot/estop` — `std_srvs/SetBool`
- `/fossbot/reset_odometry` — `std_srvs/Trigger`
- `/fossbot/set_rgb` — `fossbot_msgs/SetRGB` (each channel on/off; no brightness)
- `/fossbot/play_tone` — `fossbot_msgs/PlayTone`

### Notes on what the values mean

- **Odometry** comes from single-channel encoders: 20 ticks per wheel turn, and
  **no direction sensing** — tick sign is taken from the commanded direction.
  A wheel pushed backwards by hand still counts forwards. Covariances are set
  loose accordingly.
- **IR ranges** are a monotonic approximation of an uncharacterised sensor.
  Treat threshold crossings as meaningful, not the absolute distance.
- **`/fossbot/light`** is relative brightness, not calibrated lux.
- **`/fossbot/battery`**: `voltage` is the Pi 5's 5 V input rail as measured
  by its PMIC (`EXT5V_V`) — the rail that collapses in a brownout.
  `percentage` is an **estimate** from that rail unless you add a battery
  sense; see [Battery](#battery).
- **`CameraInfo`** is a nominal pinhole model from the lens field of view, not
  a calibration. Run `camera_calibration` if you need metric accuracy.

## Per-robot setup

Settings that differ between robots live in `agent_config.json` in the agent
directory on the robot (`~/fossbot` by default). Start from
[`robot_agent/config.example.json`](robot_agent/config.example.json); every key
is optional and validated at startup (see
[`robot_agent/agent_config.py`](robot_agent/agent_config.py) for the full list
and ranges). Install or update it with:

```bash
scripts/restart_agent.sh <user>@<robot> --config my-robot.json
```

Routine deployment preserves `agent_config.json`; `--config` explicitly replaces
it, and `--invert` updates only motor polarity. Keep your robots' files outside
this repository. Wi-Fi credentials, SSH logins, hostnames and deployment paths
belong in your site's connection instructions, not in the shared defaults.

### 1. Motor direction

Motor polarity depends on how the motor leads were soldered. Lift the robot so
the wheels are free, start teleop, press `e`, then `w` and `a`:

| `w` (forward) | `a` (turn left) | Fault | Fix |
|---|---|---|---|
| forward | left | none | |
| **backward** | **right** | both motors reversed | `--invert both` |
| forward | **right** | left/right channels swapped | swap the motor connectors |
| **backward** | left | robot frame 180° out | check which end you call the front |

Apply the fix when deploying; it is stored in the robot's `agent_config.json`
and kept on every later deploy:

```bash
scripts/restart_agent.sh <user>@<robot> --invert both
```

`--invert` takes `none`, `left`, `right` or `both`, and changes only those two
settings in the robot's config. It works on `setup_robot.sh` too.

**Do not use `/odom` to check this.** With direction-less encoders, odometry
always agrees with the command, even when the robot drives the other way.

### 2. Motor feedforward (optional, improves tracking)

`wheel_calibrate` drives both wheels at a series of raw duties, forward and
reverse, measures the speed each produces, and fits a per-motor, per-direction
model `duty = static_duty + duty_per_mps × |speed|`. It talks to the agent
directly, so stop the ROS bringup and teleop first.

```bash
# Print the plan without connecting or moving anything:
PYTHONPATH=ws/src/fossbot_bridge python3 -m fossbot_bridge.wheel_calibrate --host <robot>

# On the floor, with clear space for slightly curved travel:
PYTHONPATH=ws/src/fossbot_bridge python3 -m fossbot_bridge.wheel_calibrate \
  --host <robot> --run --condition floor --output floor-run1.json
```

If the default duties (6–20%) do not overcome rolling friction, raise them
explicitly, e.g. `--max-duty 0.40 --duties 0.30 0.33 0.36 0.40`. Each fit needs
at least three moving levels with eight encoder ticks each; inconclusive data is
reported rather than turned into a correction. The sweep aborts on telemetry
loss, low supply voltage or unexpected command echoes, and the robot's 500 ms
watchdog stops the motors if the tool dies.

Copy each valid fit into the config as `[static_duty, duty_per_mps]`:

```json
"motor_ff_left_forward": [0.13, 1.03]
```

**Repeat the run and compare before trusting it.** Fits from separate runs on
the same robot can differ substantially, especially near the stiction
threshold. Suspended runs show motor asymmetry but are not floor calibration.
The defaults reproduce a plain proportional feedforward, and the closed loop
corrects the rest either way.

### 3. Gyro heading hold (optional)

The encoders are too coarse to hold a heading well; the IMU gyro is not.
Heading hold is off by default because the gyro's sign must be verified on
each robot first — the wrong sign turns it into positive feedback:

```bash
ros2 run fossbot_bridge gyro_sign_check
```

Then set `"gyro_sign"` as reported and `"gyro_heading_kp": 0.25`.

### 4. Lidar alignment

`bridge.yaml` sets `invert: true` and `angle_offset_deg: -90` for the standard
mount. To check yours, put an object about 30 cm directly in front of the robot:

```bash
ros2 run fossbot_bridge scan_bearing
```

Straight ahead should read about 0°, an object on the left about +90°. If adding
offset rotates the scan the *wrong* way, the scan is mirrored: fix `invert`
before touching the offset — no rotation can correct a mirror.

## Battery

The reference FOSSBot v2 PCB has no battery voltage sense, so by default the charge in
`/fossbot/battery` and the dashboard is **estimated from the Pi's regulated
5 V rail**, mapped linearly between `battery_rail_empty_v` (4.65 V) and
`battery_rail_full_v` (4.90 V) and smoothed over 10 s. A regulated rail stays
near 5 V for most of the discharge and only sags once the battery can no longer
hold it, so this gauge is coarse: it says "fine" for most of the run and then
drops quickly. Treat it as an early warning, not a fuel gauge. The Pi 5 flags
undervoltage near 4.63 V and resets around 4.4 V.

For a real reading, wire a resistor divider from the battery pack to a spare
ADC header and tell the bridge about it in `bridge.yaml`:

```yaml
battery_source: "adc"
battery_adc_index: 11        # J10 (U7 ch3); J11 is 14
battery_divider_ratio: 3.0   # V_pack / V_adc; keep V_adc below 3.3 V
battery_cells: 2             # series Li-ion cells
```

The charge is then read off a Li-ion discharge curve per cell. For example,
20 kΩ from the pack to the header and 10 kΩ from the header to ground gives a
ratio of 3.0, which keeps a full 2S pack (8.4 V) at 2.8 V on the ADC.

## Camera

Ubuntu 24.04 cannot drive a Raspberry Pi 5 camera with its own packages: it
ships libcamera 0.2.0, whose only Raspberry Pi IPA is for the Pi 4 ISP (VC4).
The Pi 5's PiSP needs a newer libcamera, and `rpicam-apps` and `picamera2` are
not packaged. `cam --list` comes up empty even though the sensor probes fine.

On Raspberry Pi OS the system `rpicam-vid` already supports the Pi 5 camera.
The agent uses it when no custom build exists under `camera_prefix`.

`setup_robot.sh --camera` builds `libpisp`, Raspberry Pi's `libcamera` fork and
`rpicam-apps` into `~/fossbot/opt/camera` on the robot (it survives container
recreation). To build it later:

```bash
ssh -t <user>@<robot> docker exec -it fb bash /ws/build_camera_stack.sh
```

Frames travel as JPEG (about 22 kB at 640×480) and are decoded on the PC.
`/camera/image_raw` is published **Best Effort**: 921 kB frames pushed Reliable
at 15 Hz overrun the publisher's history and drop half the frames. Use Best
Effort in RViz for it, or `/camera/image_raw/compressed`, which is Reliable.

## Troubleshooting

**RViz shows topics but draws nothing.** Three independent causes:
`robot_state_publisher` is not running (so `lidar_scan_frame` has no
transform — check with `ros2 run tf2_ros tf2_echo base_footprint lidar_scan_frame`),
the Fixed Frame is `map` while nothing publishes `map` (use `odom`), or a QoS
mismatch. Use the bundled config: `use_rviz:=true`.

**`ros2 topic list` shows only `/parameter_events` and `/rosout`.** Nothing is
running. A launch started in an interactive shell dies with that shell.

**`package 'fossbot_description' not found`.** The container was recreated and
fell back to the workspace baked into the image. `./run.sh` rebuilds the
workspace every time; inside the container, run
`cd /ws && colcon build --symlink-install`.

**`robot_host` is required / `Set robot_host or FOSSBOT_HOST`.** Pass
`robot_host:=<robot>`, or start the container with `FOSSBOT_HOST` set.

**Teleop does nothing.** Press `e`. Teleop also needs a real terminal: attach
with `docker exec -it`, not plain `docker exec`.

**The robot resets while driving.** On the reference Raspberry Pi 5 platform,
this is usually a weak battery: motor current sags the supply until it browns
out. Watch `/fossbot/battery`; the Pi 5
flags undervoltage near 4.63 V and resets around 4.4 V. After a reset,
`vcgencmd get_throttled` reads `0x0` — not because nothing happened, but
because the reset cleared it. The agent ramps motor duty and caps it at 85% to
limit current spikes; the real fix is a charged battery or a stronger supply.

**apt on the robot fails with "Release file is not valid yet".** The clock is
wrong. Systems without a battery-backed RTC depend on NTP; on networks that
block NTP, install the HTTP clock sync with `setup_robot.sh --http-time`.

**The agent log says `GPIO busy` a few times.** Normal after a restart: the
kernel releases the previous process's GPIO lines asynchronously, and the agent
retries until it can claim them.

**No `/scan`, agent log shows lidar descriptor errors.** The lidar's serial
buffer held stale data. The agent resets the device on each connection; if it
persists, unplug and replug the lidar.

**`<robot>.local` does not resolve inside the container.** Start with
`FOSSBOT_MDNS=1 ./run.sh` so the container can ask the host's avahi-daemon. If
the PC has no avahi, use the robot's IP address.

## How it works

**One batched frame instead of per-sensor calls.** The upstream FOSSBot Python
API reads one sensor per call. Wrapped over Wi-Fi, every read would cost a round
trip. Instead the agent samples everything locally — SPI and I2C reads are
sub-millisecond on the robot — and sends one 110-byte frame per cycle.

**UDP where the newest sample wins, TCP where data must arrive.** Telemetry and
velocity commands are UDP: a lost frame is superseded ~11 ms later, while TCP's
head-of-line blocking would stall every later frame behind it. Services,
lidar scans and camera frames use TCP because they are discrete or only useful
complete. `protocol.py` defines the wire format and is deployed to both ends,
so they cannot drift apart.

**Wheel control is closed-loop on the robot and tracks distance, not
velocity.** With 20 ticks per turn, a velocity estimate over a 0.2 s window
moves in steps of 0.055 m/s — nearly half of a typical 0.12 m/s setpoint — and
a velocity loop chasing that noise makes the robot weave. Accumulated tick
counts are exact, so the agent integrates the commanded speed into a target
distance and drives the error to zero. It runs at 50 Hz on the robot, so Wi-Fi
jitter never enters the loop.

**Reliable QoS by default.** RViz subscribes Reliable, and a Best Effort
publisher never matches a Reliable subscriber, so best-effort sensor topics
would appear in RViz and deliver nothing. A Reliable publisher also satisfies
the Best Effort subscriptions Nav2 and slam_toolbox use. The one exception is
the raw camera image (see [Camera](#camera)).

**Wheel geometry.** `wheel_track` (0.1866 m) is the distance between the wheel
*centre planes* in the URDF meshes, not between the URDF joint origins
(0.1559 m), which would put ~17% error into every rotation.

## Development

```
robot_agent/               runs on the robot
  fossbot_agent.py           hardware agent
  agent_config.py            per-robot settings schema and validation
  config.example.json        starting point for a robot's agent_config.json
  pinmap.py                  FOSSBot v2 PCB pin map
  Dockerfile                 robot image
  build_camera_stack.sh      Pi 5 camera stack build
  http-time-sync.sh          optional clock sync for NTP-blocked networks
  systemd/                   units installed by setup_robot.sh
ws/src/fossbot_msgs/       messages and services
ws/src/fossbot_bridge/
  fossbot_bridge/protocol.py wire format, deployed to BOTH ends
  fossbot_bridge/*_node.py   bridge, lidar and camera nodes
  fossbot_bridge/dashboard.py status window / terminal summary
  fossbot_bridge/battery.py  charge estimation (no ROS dependency)
  fossbot_bridge/teleop.py, scan_bearing.py, gyro_sign_check.py, wheel_calibrate.py
  config/bridge.yaml         ROS parameters
  launch/bringup.launch.py
ws/src/fossbot_description/ URDF, meshes, RViz config
scripts/                   setup_robot.sh, restart_agent.sh, sync_description.sh
run.sh, Dockerfile, docker-compose.yml   PC side
```

After changing the agent or `protocol.py`, redeploy to the robot:

```bash
scripts/restart_agent.sh <user>@<robot>
```

### Test both Classroom modes

To smoke-test both Classroom modes, build the shared image and run:

```bash
docker compose build
python3 student-vscode/test/smoke_jazzy.py
```

The test checks the live camera, lidar and map, then runs the lidar stopping
lesson. After the simulation shuts down, it starts the hardware bridge in a
separate container and checks odometry, ultrasonic range and the HAT sensors using emulated
robot telemetry. Both containers use private loopback networking.

The bridge and agent also have hardware-free unit tests:

```bash
PYTHONPATH=ws/src/fossbot_bridge python3 -m unittest discover -s ws/src/fossbot_bridge/test -v
PYTHONPATH=ws/src/fossbot_bridge python3 -m unittest discover -s robot_agent/test -v
```

`fossbot_description` is derived from the FOSSBot simulation's description
package; `scripts/sync_description.sh <path-to-fossbot_educational_description>`
re-vendors it. See [NOTICE](NOTICE).

## License

MIT — see [LICENSE](LICENSE). The robot design and the URDF meshes come from the
[FOSSBot](https://github.com/eellak/fossbot) project, also MIT; see
[NOTICE](NOTICE).
