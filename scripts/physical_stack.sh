#!/bin/bash
# Keep the workstation's physical-robot runtime folder in step with the repository
# and start the bridge, SLAM/Nav2 and RViz helper containers from it.
#
#   scripts/physical_stack.sh check            show files that differ from the repository
#   scripts/physical_stack.sh deploy           copy the repository files into the runtime folder
#   scripts/physical_stack.sh start ROBOT_IP   create whichever of the four containers are missing
#
# Environment: FOSSBOT_RUNTIME (default ~/.local/share/fossbot-nav2),
# FOSSBOT_IMAGE (default fossbot_bridge:jazzy, built by docker compose build),
# ROS_DOMAIN_ID (default 43, the Classroom robot domain).
# The containers mount the runtime folder as /config and its maps folder as /maps.
# Saved maps and waypoint files stay in the runtime folder and are never overwritten.
set -euo pipefail
cd "$(dirname "$0")/.."

RUNTIME="${FOSSBOT_RUNTIME:-$HOME/.local/share/fossbot-nav2}"
IMAGE="${FOSSBOT_IMAGE:-fossbot_bridge:jazzy}"
DOMAIN="${ROS_DOMAIN_ID:-43}"

# Runtime name, then repository source.
FILES=(
  "physical_nav.launch.py physical/physical_nav.launch.py"
  "connection_start.py    physical/connection_start.py"
  "slam-fresh.yaml        physical/slam-fresh.yaml"
  "bridge-physical.yaml   physical/bridge-physical.yaml"
  "nav2.yaml              student-vscode/sim/nav2.yaml"
  "navigate-physical.xml  student-vscode/sim/navigate.xml"
  "physical_maps.py       student-vscode/sdk/physical_maps.py"
  "scan_locate.py         student-vscode/sdk/scan_locate.py"
  "rviz_lidar_overlay.py  student-vscode/sdk/rviz_lidar_overlay.py"
  "waypoint_preview.py    student-vscode/sdk/waypoint_preview.py"
  "bridge_node.py         ws/src/fossbot_bridge/fossbot_bridge/bridge_node.py"
)

check() {
  local status=0 target source
  for entry in "${FILES[@]}"; do
    read -r target source <<<"$entry"
    if ! cmp -s "$source" "$RUNTIME/$target"; then
      echo "differs: $RUNTIME/$target (repository: $source)"
      diff -u "$RUNTIME/$target" "$source" | sed -n '1,20p' || true
      status=1
    fi
  done
  [ "$status" = 0 ] && echo "Runtime folder matches the repository: $RUNTIME"
  return "$status"
}

deploy() {
  local target source
  mkdir -p "$RUNTIME/maps" "$RUNTIME/waypoints"
  for entry in "${FILES[@]}"; do
    read -r target source <<<"$entry"
    install -m 0644 "$source" "$RUNTIME/$target"
  done
  echo "Copied ${#FILES[@]} files to $RUNTIME. Restart the containers to load them."
}

exists() {
  if docker container inspect "$1" >/dev/null 2>&1; then
    echo "$1 already exists, keeping it"
    return 0
  fi
  return 1
}

start() {
  local host="${1:?Give the robot IP address, for example: start fossbot.local}"
  local address
  address=$(getent ahostsv4 "$host" | awk 'NR == 1 {print $1}')
  [ -n "$address" ] || { echo "Cannot resolve $host" >&2; exit 1; }
  local common=(-d --restart unless-stopped --network host --ipc host
                --user "$(id -u):$(id -g)" -e HOME=/tmp -e "ROS_DOMAIN_ID=$DOMAIN"
                -e RMW_IMPLEMENTATION=rmw_cyclonedds_cpp -v "$RUNTIME:/config")
  # Classroom finds the shared bridge and the SLAM/Nav2 container by these labels.
  exists fossbot-physical-bridge || docker run "${common[@]}" --name fossbot-physical-bridge \
    --label "org.fossbot.robot-host=$address" --label "org.fossbot.robot-domain=$DOMAIN" \
    --label org.fossbot.ros-rmw=rmw_cyclonedds_cpp \
    -v "$RUNTIME/bridge_node.py:/ws/src/fossbot_bridge/fossbot_bridge/bridge_node.py" \
    "$IMAGE" ros2 launch fossbot_bridge bringup.launch.py "robot_host:=$address" \
    params_file:=/config/bridge-physical.yaml use_dashboard:=false command_timeout_s:=0.5
  exists fossbot-nav2 || docker run "${common[@]}" --name fossbot-nav2 -v "$RUNTIME/maps:/maps" \
    --label "org.fossbot.slam-domain=$DOMAIN" \
    -e "FOSSBOT_ROBOT_HOST=$address" "$IMAGE" ros2 launch /config/physical_nav.launch.py
  exists fossbot-rviz-lidar || docker run "${common[@]}" --name fossbot-rviz-lidar "$IMAGE" python3 -u /config/rviz_lidar_overlay.py
  exists fossbot-route-preview || docker run "${common[@]}" --name fossbot-route-preview "$IMAGE" python3 -u /config/waypoint_preview.py
}

case "${1:-}" in
  check) check ;;
  deploy) deploy ;;
  start) shift; start "$@" ;;
  *) sed -n '2,13p' "$0" | sed 's/^# \{0,1\}//'; exit 2 ;;
esac
