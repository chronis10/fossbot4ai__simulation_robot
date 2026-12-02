"""Open the Harmonic GUI with the lesson camera angle and optional sensor tools."""
import os
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile
from xml.etree import ElementTree as ET


def main():
    vendor = Path("/opt/ros/jazzy/opt/gz_sim_vendor/share/gz")
    default = next(vendor.glob("gz-sim*/gui/gui.config"))
    xml = default.read_text().split("?>", 1)[-1]
    config = ET.fromstring("<config>" + xml + "</config>")
    config.find("dialog[@name='quick_start']").set("show_again", "false")
    config.find("window/dialog_on_exit").text = "false"
    if os.environ.get("FOSSBOT_SESSION_DIR"):
        stage = Path(os.environ.get("FOSSBOT_WORLD") or Path(__file__).with_name("classroom.world"))
        pose = ET.parse(stage).findtext("world/gui/camera/pose")
        if pose:
            config.find("plugin[@filename='MinimalScene']/camera_pose").text = pose.strip()
    if "--sensors" in sys.argv:
        image = ET.SubElement(config, "plugin", filename="ImageDisplay", name="FOSSBot camera")
        card = ET.SubElement(image, "gz-gui")
        ET.SubElement(card, "title").text = "FOSSBot camera"
        ET.SubElement(card, "property", key="state", type="string").text = "floating"
        ET.SubElement(card, "property", key="width", type="double").text = "320"
        ET.SubElement(card, "property", key="height", type="double").text = "260"
        ET.SubElement(image, "topic").text = "/camera/image_raw"
        ET.SubElement(image, "topic_picker").text = "false"
        ET.SubElement(config, "plugin", filename="VisualizeLidar", name="FOSSBot range scans")
    with NamedTemporaryFile(prefix="classroom-gui-", suffix=".config", delete=False) as output:
        output.write(b"\n".join(ET.tostring(child) for child in config))
    os.execvp("gz", ["gz", "sim", "-g", "--gui-config", output.name])


if __name__ == "__main__":
    main()
