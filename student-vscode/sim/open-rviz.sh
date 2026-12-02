#!/bin/sh
set -eu
folder=$(dirname "$0")
exec rviz2 -d "$folder/classroom.rviz" "$@"
