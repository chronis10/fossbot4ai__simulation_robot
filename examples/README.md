# FOSSBot lessons

Open this folder in VS Code. Each lesson has a Python script, a Jupyter notebook and a Gazebo Classic world with the same filename stem. Open the script or notebook, choose **FOSSBot Classroom → Simulation · local lesson → Connect**, and select the matching world. For a script, click **Run** in the classroom panel. For a notebook, select the classroom kernel and press **Shift+Enter** to run a cell. To change stages, click **Disconnect** and select another world.

| Lesson | Stage | What to observe |
| --- | --- | --- |
| Lidar stopping distance · [Python](01-lidar-stop/lidar_stop.py) · [Notebook](01-lidar-stop/lidar_stop.ipynb) | [Orange wall](01-lidar-stop/lidar_stop.world) | Watch the distance decrease until the robot stops half a metre from the wall. Change the stopping distance and rerun in a fresh world. |
| Camera colors · [Python](02-camera-colors/camera_colors.py) · [Notebook](02-camera-colors/camera_colors.ipynb) | [Colored panels](02-camera-colors/camera_colors.world) | Use the camera image to measure how much of the view is blue and where the blue panel appears. Try detecting red instead. |
| Waypoint navigation · [Python](03-waypoint-navigation/waypoints.py) · [Notebook](03-waypoint-navigation/waypoints.ipynb) | [Barrier course](03-waypoint-navigation/waypoints.world) | Follow the robot on the occupancy map as Nav2 routes around a barrier, visits two waypoints, and returns to the start. |
| HAT devices · [Python](04-hat-devices/hat_devices.py) · [Notebook](04-hat-devices/hat_devices.ipynb) | [Dark line and proximity targets](04-hat-devices/hat_devices.world) | Compare the three floor readings, find the obstacle on the left, vary light and sound, and press SW4 to start, then hold SW1–SW3 to mix the LED color. The OLED shows light and sound. |
| HUA fifth-floor corridor · [Python](05-hua-fifth-floor/hua_floor.py) · [Notebook](05-hua-fifth-floor/hua_floor.ipynb) | [HUA fifth floor](05-hua-fifth-floor/hua_floor.world) | Drive 1.5 m down the scanned corridor and return facing the other way. Compare the camera view with the lidar, front ultrasonic and live map. |

The waypoint lesson includes a surveyed grid saved during a simulation run. Open **Gazebo maps → Load base map** and choose **Waypoint course.yaml** to use it.

The HUA lesson includes its mesh and texture locally. Its corridor starts at (0, 0), facing along +X. The visual mesh and collision surface were simplified separately from the [original HUA fifth-floor model by Christos Chronis](https://github.com/chronis10/fossbot_industrial_ros2/tree/269966dc9c0850cbde62616792a31ac902ab656f/ws_fossbot/src/fossbot_industrial_description/models/hua_5).

## Teach a lesson as a notebook

Open the **Notebook** link for the lesson above. Connect to the matching world in FOSSBot Classroom, then use **Select Kernel → Jupyter Kernel → FOSSBot Gazebo (domain N)**, matching **FOSSBot Classroom › Sim Domain** in VS Code settings. If the picker initially shows recent kernels, choose **Select Another Kernel**. Use **Shift+Enter** to run a cell. Each notebook includes a Matplotlib cell to explore the measurements collected in that lesson. Plots appear under the cells, while the usual live views keep updating. Run one driving activity at a time.

For a new teaching PC, install the Microsoft Python and Jupyter extensions in VS Code and make `ipykernel`, `jupyter_client`, Pillow, and Matplotlib available to Humble’s `/usr/bin/python3`. From the repository root, register the kernel once with `/usr/bin/python3 student-vscode/install_notebook_kernel.py --domain 42`. Use the simulation domain configured on that PC. Repeat the command if the checkout moves.
