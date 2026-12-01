# FOSSBot lessons

Open this folder in VS Code. Each lesson contains a Python script and a Gazebo Classic world with the same filename stem. Open the script first, then click **FOSSBot Classroom → Simulation · local lesson → Connect**. Choose its matching world and click the **Run** button bearing the filename. To change stages, click **Disconnect** and select another world.

| Lesson | Stage | What to observe |
| --- | --- | --- |
| [Lidar stopping distance](01-lidar-stop/lidar_stop.py) | [Orange wall](01-lidar-stop/lidar_stop.world) | Watch the distance decrease until the robot stops half a metre from the wall. Change the stopping distance and rerun in a fresh world. |
| [Camera colors](02-camera-colors/camera_colors.py) | [Colored panels](02-camera-colors/camera_colors.world) | Use the camera image to measure how much of the view is blue and where the blue panel appears. Try detecting red instead. |
| [Waypoint navigation](03-waypoint-navigation/waypoints.py) | [Barrier course](03-waypoint-navigation/waypoints.world) | Follow the robot on the occupancy map as Nav2 routes around a barrier, visits two waypoints, and returns to the start. |
| [HAT devices](04-hat-devices/hat_devices.py) | [Dark line and proximity targets](04-hat-devices/hat_devices.world) | Compare the three floor readings, find the obstacle on the left, vary light and sound, and press SW4 to start, then hold SW1–SW3 to mix the LED color. The OLED shows light and sound. |
| [HUA fifth-floor corridor](05-hua-fifth-floor/hua_floor.py) | [HUA fifth floor](05-hua-fifth-floor/hua_floor.world) | Drive 1.5 m down the scanned corridor and return facing the other way. Compare the camera view with the lidar, front ultrasonic and live map. |

The waypoint lesson includes a surveyed grid saved during a simulation run. Open **Gazebo maps → Load base map** and choose **Waypoint course.yaml** to use it.

The HUA lesson includes its mesh and texture locally. Its corridor starts at (0, 0), facing along +X. The visual mesh and collision surface were simplified separately from the [original HUA fifth-floor model by Christos Chronis](https://github.com/chronis10/fossbot_industrial_ros2/tree/269966dc9c0850cbde62616792a31ac902ab656f/ws_fossbot/src/fossbot_industrial_description/models/hua_5).
