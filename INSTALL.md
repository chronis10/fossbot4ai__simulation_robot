# Install FOSSBot Classroom

Start with the simulator. No physical robot is needed for the first lesson.

## 1. Prepare the classroom PC

Use a Linux x86_64 PC with Git, VS Code 1.145 or newer, Docker Engine, and the Docker Compose plugin. Start Docker and check that your regular user can run:

```bash
docker info
docker compose version
```

Use a desktop session with X11 or XWayland if you want to open the standalone Gazebo and RViz windows.

## 2. Get the code and build the Docker image

```bash
git clone --branch codex/jazzy-classroom-docker https://github.com/chronis10/fossbot4ai__simulation_robot.git
cd fossbot4ai__simulation_robot
docker compose build
```

Run the build from the repository root, next to `docker-compose.yml`. The image includes ROS 2 Jazzy, Gazebo Harmonic, Nav2, and Python. You do not need to install ROS 2 or Gazebo separately on the PC.

## 3. Install the Classroom extension from VS Code

The **FOSSBot Classroom** extension is planned for the Visual Studio Marketplace. Until the project team shares the official listing, build and install it from the clone. This needs Node.js 22 with npm:

```bash
(cd student-vscode && npx --yes @vscode/vsce package --no-dependencies --out fossbot-classroom-0.12.2.vsix)
code --install-extension student-vscode/fossbot-classroom-0.12.2.vsix
```

If VS Code was open, run **Developer: Reload Window** from the Command Palette.

In VS Code, use **File → Open Folder…** and select the cloned repository. Open **FOSSBot Classroom** using the robot icon in the Activity Bar.

## 4. Run your first simulation

1. Open [`examples/01-lidar-stop/lidar_stop.py`](examples/01-lidar-stop/lidar_stop.py).
2. In the Classroom panel, choose **Simulation · local lesson**, click **Connect**, and select `lidar_stop.world`. Wait for **Connected**.
3. Click **Run lidar_stop.py** in the Classroom panel. The simulated robot approaches the wall and stops about 0.5 m away. The task terminal prints the forward distance. Use **Lidar scan** or open the **Gazebo window** to watch the run.
4. Use **Stop** to interrupt a running lesson or **Disconnect** to end the session. See the [lesson list](examples/README.md) for what to try next.

## 5. Connect a physical robot (optional)

1. On a FOSSBot v2 with a Raspberry Pi 5, flash Raspberry Pi OS Lite (64-bit) and install the agent from the PC, giving the PC's own address:

   ```bash
   ssh-copy-id fossbot@<robot>
   scripts/setup_robot_native.sh fossbot@<robot> --install --pc-host <pc-ip> --pc-host-only
   ssh fossbot@<robot> sudo reboot
   ```

   The robot model in the simulator and RViz assumes the v2 top cover and the raised LiDAR deck. See [Robot setup](README.md#robot-setup-once-per-robot) for details, the Ubuntu with Docker alternative and motor calibration. Keep the PC and Pi on the same local network. Stop any other hardware bridge running on the PC.
2. In Classroom choose **Physical robot → Connect** and enter the Pi's local IP address. If simulation is running, use **Change target…** first. Classroom starts the ROS 2 bridge on the PC.
3. For a first check without motion, use [`observe.py`](student-vscode/examples/observe.py) on a robot with a working lidar and camera. For further hardware exercises, see the [Classroom guide](student-vscode/README.md).
4. For mapping, saved maps and Nav2 navigation on the robot, start the [shared physical stack](README.md#map-and-navigate-with-a-physical-robot) before you connect. Drive the robot slowly to build a map and save it with **Robot maps → Save current map**. When you load it later, Classroom locates the robot from its LiDAR, or asks you to set **2D Pose Estimate** in RViz.

## Update an existing installation

Pull the new version, then follow [Update an existing classroom](README.md#update-an-existing-classroom): rebuild the image, reinstall the extension and reload the window, recreate the physical stack and update the agent on each robot.

## Optional: use Jupyter notebooks

Install Microsoft's **Python** and **Jupyter** extensions in VS Code. From the repository root, register the Docker-backed simulation kernel:

```bash
/usr/bin/python3 student-vscode/install_notebook_kernel.py --domain 42
```

Connect to the lesson's matching world, open its notebook, and select **FOSSBot Jazzy (domain 42)** as the Jupyter kernel. If you changed the Classroom simulation domain, use that number instead. Stop any running driving script before running notebook cells.
