#!/bin/sh
set -eu
cd "$(dirname "$0")"
# A packaged extension contains the Gazebo 11 library for the build PC's architecture.
library="sim/classroom-preview-$(uname -m).so"
c++ -O2 -shared -fPIC sim/sensor_preview.cc -o "$library.tmp" $(pkg-config --cflags --libs gazebo Qt5Widgets OGRE-Paging OGRE-Terrain OGRE-RTShaderSystem OGRE-Overlay) -std=c++17
mv "$library.tmp" "$library"
