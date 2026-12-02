"""Register a Docker-backed classroom simulation kernel with Jupyter."""
import argparse
import json
import os
from pathlib import Path
import sys


def run_kernel(connection_file, domain):
    root = Path(__file__).resolve().parent
    workspace = Path.cwd()
    connection = Path(connection_file).resolve()
    # Keep the five Jupyter ZMQ ports on the same loopback interface as VS Code.
    # Preserve the notebook working directory so relative reads and writes work.
    args = [
        "docker", "run", "--pull=never", "--rm", "--init", "-i", "--network=host", "--ipc=host",
        "--user", f"{os.getuid()}:{os.getgid()}", "-e", "HOME=/tmp", "-e", "PYTHONPATH=/classroom/sdk",
        "-e", f"ROS_DOMAIN_ID={domain}", "-v", f"{root}:/classroom:ro",
        "-v", f"{workspace}:{workspace}", "-v", f"{connection}:/tmp/kernel.json:ro",
        "-w", str(workspace), "fossbot_bridge:jazzy",
        "/usr/bin/python3", "-m", "ipykernel_launcher", "-f", "/tmp/kernel.json",
    ]
    os.execvp(args[0], args)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--domain", type=int, default=42, help="FOSSBot Classroom Sim Domain (default 42)")
    parser.add_argument("--connection-file", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if not 0 <= args.domain <= 101:
        parser.error("--domain must match the classroom setting, between 0 and 101")
    if args.connection_file:
        run_kernel(args.connection_file, args.domain)
        return
    root = Path(os.environ.get("JUPYTER_DATA_DIR", Path.home() / ".local/share/jupyter"))
    name = f"fossbot-jazzy-{args.domain}"
    label = f"FOSSBot Jazzy (domain {args.domain})"
    directory = root / "kernels" / name
    directory.mkdir(parents=True, exist_ok=True)
    spec = {
        "argv": [sys.executable, str(Path(__file__).resolve()), "--domain", str(args.domain),
                 "--connection-file", "{connection_file}"],
        "display_name": label,
        "language": "python",
        "interrupt_mode": "message",
    }
    (directory / "kernel.json").write_text(json.dumps(spec, indent=2) + "\n")
    print(f"Select {label} in the notebook's kernel picker.")


if __name__ == "__main__":
    main()
