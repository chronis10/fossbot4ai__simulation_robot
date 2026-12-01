#!/bin/sh
set -eu
folder=$(dirname "$0")
# Prefer the native Humble plugin bundled with this extension. The Jazzy
# container builds the same display in its own ROS workspace.
prefix="$folder/rviz-humble-$(uname -m)"
if [ "${ROS_DISTRO:-}" = humble ] && [ -d "$prefix" ]; then
    export AMENT_PREFIX_PATH="$prefix:${AMENT_PREFIX_PATH:-}"
fi
exec rviz2 -d "$folder/classroom.rviz" "$@"
