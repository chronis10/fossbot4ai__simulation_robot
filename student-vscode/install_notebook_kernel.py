"""Register the classroom simulation SDK as a local Jupyter kernel."""
import argparse
import json
import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from jupyter_client.kernelspec import KernelSpecManager


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--domain", type=int, default=42, help="FOSSBot Classroom Sim Domain (default 42)")
    args = parser.parse_args()
    if not 0 <= args.domain <= 101:
        parser.error("--domain must match the classroom setting, between 0 and 101")

    name = f"fossbot-gazebo-{args.domain}"
    label = f"FOSSBot Gazebo (domain {args.domain})"
    sdk = Path(__file__).resolve().parent / "sdk"
    # VS Code discovers Python kernels by their interpreter. Capture Humble's
    # native library and package paths before Jupyter starts that interpreter.
    result = subprocess.run(
        ["/bin/bash", "-c", "source /opt/ros/humble/setup.bash && env -0"],
        env={"HOME": str(Path.home()), "PATH": os.defpath},
        check=True, capture_output=True, text=True,
    )
    sourced = dict(item.split("=", 1) for item in result.stdout.split("\0") if item)
    env = {key: sourced[key] for key in ("AMENT_PREFIX_PATH", "LD_LIBRARY_PATH", "PYTHONPATH",
                                         "ROS_DISTRO", "ROS_PYTHON_VERSION", "ROS_VERSION")}
    env["PYTHONPATH"] = str(sdk) + os.pathsep + env["PYTHONPATH"]
    env["ROS_DOMAIN_ID"] = str(args.domain)
    spec = {
        "argv": ["/usr/bin/python3", "-m", "ipykernel_launcher", "-f", "{connection_file}"],
        "display_name": label,
        "language": "python",
        "env": env,
    }
    with TemporaryDirectory() as temp:
        (Path(temp) / "kernel.json").write_text(json.dumps(spec, indent=2) + "\n")
        KernelSpecManager().install_kernel_spec(temp, kernel_name=name, user=True)
    print(f"Select {label} in the notebook's kernel picker.")


if __name__ == "__main__":
    main()
