"""Find the blue panel and measure its horizontal position in the camera."""
import numpy as np

from fossbot import Robot

with Robot(timeout=30) as robot:
    frame = robot.get_image().astype(float)
    blue, green, red = frame.transpose(2, 0, 1)
    rows, columns = np.where((blue > 50) & (blue > 1.6 * green) & (blue > 1.6 * red))
    if not columns.size:
        raise RuntimeError("No blue panel visible. Check that camera_colors.world is selected.")
    offset = columns.mean() / frame.shape[1] - 0.5
    print(f"Blue covers {100 * columns.size / blue.size:.1f}% of the image.")
    print(f"Panel centre is {abs(offset) * 100:.1f}% of the image width "
          f"to the {'left' if offset < 0 else 'right'} of centre.")
