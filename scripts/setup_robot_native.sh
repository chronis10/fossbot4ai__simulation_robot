#!/bin/bash
# Install or update the agent on a FOSSBot running Raspberry Pi OS (native, no Docker).
#
#   scripts/setup_robot_native.sh [user@]robot-host [--install --pc-host PC_IP]
#                                 [--config robot.json] [--invert none|left|right|both]
#                                 [--pc-host-only]
#
#   --install       first-time setup: apt packages, SPI and I2C, a Python venv with
#                   the RPLIDAR driver, the Wi-Fi polkit rule and the systemd unit
#   --pc-host IP    the classroom PC that runs the bridge (required with --install)
#   --config FILE   install FILE as the robot's agent_config.json
#   --invert MODE   which motors are wired reversed, see README "Motor direction"
#   --pc-host-only  only accept commands and sensor clients from --pc-host
#
# --install ends by asking you to reboot the robot. Without --install it updates an existing robot: it backs up the agent files on
# the robot, uploads the current ones, keeps agent_config.json, restarts the
# service and waits for the agent to report ready.
#
# FOSSBOT_DIR is the agent folder in the robot user's home (default: fossbot).
# The robot user needs sudo; you are asked for its password if sudo needs one.
set -euo pipefail
source "$(dirname "$0")/common.sh"

if [ $# -gt 0 ] && [[ "$1" != --* ]]; then
  resolve_target "$1"
  shift
else
  resolve_target
fi
INSTALL=""; PC_HOST=""; CONFIG=""; INVERT=""; HOST_ONLY=""
while [ $# -gt 0 ]; do
  case "$1" in
    --install) INSTALL=1; shift ;;
    --pc-host) PC_HOST="$2"; shift 2 ;;
    --config) CONFIG="$2"; shift 2 ;;
    --invert) INVERT="$2"; check_invert_mode "$INVERT"; shift 2 ;;
    --pc-host-only) HOST_ONLY=1; shift ;;
    *) echo "unknown option $1" >&2; exit 2 ;;
  esac
done
if [ -n "$INSTALL" ] && [ -z "$PC_HOST" ]; then
  echo "--install needs --pc-host with the classroom PC's address" >&2; exit 2
fi

require_key_login
DIR=$(rsh "cd && mkdir -p '$FOSSBOT_DIR' && cd '$FOSSBOT_DIR' && pwd")
USER_NAME=$(rsh 'id -un')
rsudo() { ssh -t "${SSH_OPTS[@]}" "$TARGET" sudo "$@"; }

if [ -n "$INSTALL" ]; then
  echo "installing packages on $TARGET"
  rsudo apt-get update
  rsudo apt-get install -y python3-venv python3-lgpio python3-spidev python3-luma.oled \
      rpicam-apps-core network-manager
  rsudo raspi-config nonint do_spi 0
  rsudo raspi-config nonint do_i2c 0
  rsudo usermod -aG gpio,i2c,spi,video,dialout "$USER_NAME"
  rsh "test -x '$DIR/venv/bin/python' || python3 -m venv --system-site-packages '$DIR/venv'
       '$DIR/venv/bin/pip' install --quiet rplidar-roboticia"
  rsh "cat > /tmp/49-fossbot-network.rules" < "$REPO_ROOT/robot_agent/polkit/49-fossbot-network.rules"
  rsudo install -m 0644 /tmp/49-fossbot-network.rules /etc/polkit-1/rules.d/49-fossbot-network.rules
  sed -e "s|@USER@|$USER_NAME|g" -e "s|@DIR@|$DIR|g" -e "s|@PC_HOST@|$PC_HOST|g" \
      "$REPO_ROOT/robot_agent/systemd/fossbot-agent-native.service" | rsh "cat > /tmp/fossbot-agent.service"
  rsudo install -m 0644 /tmp/fossbot-agent.service /etc/systemd/system/fossbot-agent.service
  rsudo systemctl daemon-reload
  rsudo systemctl enable fossbot-agent.service
else
  rsh "systemctl cat fossbot-agent.service >/dev/null 2>&1" || {
    echo "$TARGET has no fossbot-agent service. Run with --install --pc-host PC_IP first." >&2; exit 1; }
  BACKUP="backup-$(date +%Y%m%d-%H%M%S)"
  rsh "cd '$DIR' && mkdir -p '$BACKUP' && cp -p *.py agent_config.json '$BACKUP'/ 2>/dev/null || true"
  echo "previous agent files saved in $DIR/$BACKUP"
fi

echo "uploading the agent to $TARGET:$DIR"
upload_agent
[ -n "$CONFIG" ] && upload_config "$CONFIG"
[ -n "$INVERT" ] && set_motor_invert "$INVERT"
if [ -n "$HOST_ONLY" ]; then
  rsh "python3 - '$DIR/agent_config.json'" <<'PY_EOF'
import json, os, sys
path = sys.argv[1]
cfg = json.load(open(path)) if os.path.exists(path) else {}
cfg["pc_host_only"] = True
with open(path + ".tmp", "w") as f:
    json.dump(cfg, f, indent=2); f.write("\n")
os.replace(path + ".tmp", path)
print(f"{path}: pc_host_only=true")
PY_EOF
fi
warn_if_unconfigured
# Refuse to restart into a config the new agent would reject.
rsh "cd '$DIR' && python3 -c 'import os, agent_config; os.path.exists(\"agent_config.json\") and agent_config.load_config(\"agent_config.json\")'"

if [ -n "$INSTALL" ]; then
  echo "Installed. Reboot the robot so SPI, I2C and the new groups apply; the agent starts at boot:"
  echo "    ssh $TARGET sudo reboot"
  exit 0
fi

echo "restarting fossbot-agent"
SINCE=$(rsh 'date "+%Y-%m-%d %H:%M:%S"')
rsudo systemctl restart fossbot-agent.service
echo -n "waiting for agent"
for _ in $(seq 1 20); do
  if rsh "journalctl -u fossbot-agent --since '$SINCE' --no-pager 2>/dev/null | grep -q '\[agent\] up\.'"; then
    echo; rsh "journalctl -u fossbot-agent --since '$SINCE' --no-pager | tail -n 20"; exit 0
  fi
  echo -n "."; sleep 2
done
echo; echo "agent did not report ready within 40 s. Log so far:" >&2
rsh "journalctl -u fossbot-agent --since '$SINCE' --no-pager | tail -n 40" >&2 || true
exit 1
