"""Regression checks for Gazebo CAD scale and fixed-link sensor name collisions."""
from pathlib import Path
import runpy
import subprocess
from urllib.parse import urlparse
from xml.etree import ElementTree as ET

import numpy as np
import xacro


ROOT = Path(__file__).resolve().parents[2]
SIM = ROOT / "student-vscode/sim"


def test_gazebo_assembly(tmp_path):
    launch = runpy.run_path(str(SIM / "classroom.launch.py"))
    source = xacro.process_file(str(SIM / "classroom_robot.xacro"), mappings={
        "description_dir": str(ROOT / "ws/src/fossbot_description"), "classroom_physics": "true"
    }).toxml()
    xml = launch["classroom_description"](source, tmp_path)
    model = ET.fromstring(xml)
    def vertices(mesh):
        path = Path(urlparse(mesh.get("filename")).path)
        return np.fromfile(path, dtype=launch["FACET"], offset=84)["vertices"]

    for cad, gz in zip(ET.fromstring(source).iter("mesh"), model.iter("mesh"), strict=True):
        assert gz.get("scale") == "1 1 1"
        np.testing.assert_allclose(vertices(gz), vertices(cad) * 0.001, atol=1e-7)

    urdf = tmp_path / "robot.urdf"
    urdf.write_text(xml)
    sdf = ET.fromstring(subprocess.check_output(["gz", "sdf", "-p", str(urdf)]))
    chassis = sdf.find(".//link[@name='base_footprint']")
    sensors = [s.get("name") for s in chassis.findall("sensor")]
    assert len(sensors) == len(set(sensors))
    for probe in ("floor_left", "floor_center", "floor_right", "ir_side_left", "ir_side_right",
                  "ir_front_left", "ir_front_right", "ldr", "microphone"):
        assert model.find(f"link[@name='{probe}']/visual/geometry/box") is not None
    assert len(sdf.findall(".//link/collision/geometry/cylinder")) == 2

    sonar = model.find("link[@name='ultrasonic']")
    assert len(sonar.findall("visual/geometry/cylinder")) == 2
    # CAD aperture centres in base_footprint (metres), independent of housing size.
    for probe, xyz in {
        "ultrasonic": (.0405, 0, .0265), "ir_front_left": (.028, .0529, .04325),
        "ir_front_right": (.028, -.0529, .04325), "ir_side_left": (-.04497, .0787, .04225),
        "ir_side_right": (-.04497, -.0787, .04225), "floor_center": (.01607, 0, -.0007),
    }.items():
        origin = model.find(f"joint[@name='{probe}_mount']/origin")
        np.testing.assert_allclose(np.fromstring(origin.get("xyz"), sep=" "), xyz, atol=0.0001)
