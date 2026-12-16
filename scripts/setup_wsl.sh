#!/usr/bin/env bash
set -eo pipefail
repo=$(printf %s "$1" | base64 -d)
workspace=$(printf %s "$2" | base64 -d)
mkdir -p "$workspace/src"
for package in ips_interfaces piracer_control; do
    target="$workspace/src/$package"
    source="$repo/src/$package"
    if [ -e "$target" ] || [ -L "$target" ]; then
        if [ "$(readlink -f "$target")" != "$(readlink -f "$source")" ]; then
            echo "Existing $target is not the repository link; refusing to overwrite it." >&2
            exit 1
        fi
    else
        ln -s "$source" "$target"
    fi
done
source /opt/ros/jazzy/setup.bash
cd "$workspace"
colcon build --packages-select ips_interfaces piracer_control
