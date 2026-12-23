#!/bin/sh
set -eu
folder=$(dirname "$0")
config=classroom.rviz
fixed_frame=
previous=
for argument in "$@"; do
    if [ "$previous" = "--fixed-frame" ]; then
        fixed_frame=$argument
    fi
    if [ "$argument" = "use_sim_time:=false" ]; then
        config=physical.rviz
    fi
    previous=$argument
done
config="$folder/$config"
if [ "$fixed_frame" = "map" ]; then
    map_config=$(mktemp /tmp/physical-map.XXXXXX.rviz)
    sed -e 's/Fixed Frame: base_footprint/Fixed Frame: map/' \
        -e 's/Target Frame: base_footprint/Target Frame: map/' \
        -e '/Name: Lidar returns/{n;s/Enabled: true/Enabled: false/;}' \
        -e '/Name: Live LiDAR overlay/{n;s/Enabled: false/Enabled: true/;}' "$config" > "$map_config"
    config=$map_config
fi
exec rviz2 -d "$config" "$@"
