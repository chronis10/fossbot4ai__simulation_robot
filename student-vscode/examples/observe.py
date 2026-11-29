from fossbot import Robot

with Robot() as robot:
    print("Odometry:", robot.get_localization())
    print("Forward lidar distance (m):", robot.get_distance())
    print("Camera image shape:", robot.get_image().shape)
    print("Wheel joints:", robot.get_encoders().name)
