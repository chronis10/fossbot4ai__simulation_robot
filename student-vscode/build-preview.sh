#!/bin/sh
set -eu
cd "$(dirname "$0")"
# A packaged extension contains the Gazebo 11 library for the build PC's architecture.
library="sim/classroom-preview-$(uname -m).so"
c++ -O2 -shared -fPIC sim/sensor_preview.cc -o "$library.tmp" $(pkg-config --cflags --libs gazebo Qt5Widgets OGRE-Paging OGRE-Terrain OGRE-RTShaderSystem OGRE-Overlay) -std=c++17
mv "$library.tmp" "$library"

# Build RViz against its own ROS/Ogre libraries, separately from Gazebo Classic.
build=$(mktemp -d)
trap 'rm -rf "$build"' EXIT
prefix="$PWD/sim/rviz-humble-$(uname -m)"
bash -c 'source /opt/ros/humble/setup.bash && cmake -S ../ws/src/fossbot_rviz -B "$1" -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX="$2" -DPython3_EXECUTABLE=/usr/bin/python3 && cmake --build "$1" && cmake --install "$1"' _ "$build" "$prefix"
