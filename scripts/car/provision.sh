#!/usr/bin/env bash
# Run on the PiRacer from its clone. Creates containers but does not start them.
set -euo pipefail
if [ "$#" -lt 1 ] || [ "$#" -gt 5 ]; then
    echo "Usage: $0 CAR_IPV4 [VEHICLE_ID=5] [STEERING_TRIM=0.15] [DISCOVERY_PORT=11812] [MAX_THROTTLE=0.40]" >&2
    exit 2
fi
car_ip=$1
vehicle_id=${2:-5}
trim=${3:-0.15}
port=${4:-11812}
max_throttle=${5:-0.40}
[[ $car_ip =~ ^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$ ]] || { echo 'Invalid IPv4 address' >&2; exit 2; }
[[ $vehicle_id =~ ^[0-9]+$ ]] && (( vehicle_id <= 255 )) || { echo 'Invalid vehicle ID' >&2; exit 2; }
[[ $trim =~ ^-?0(\.[0-9]+)?$ ]] || { echo 'Invalid trim' >&2; exit 2; }
awk -v value="$trim" 'BEGIN { exit !(value >= -0.3 && value <= 0.3) }' || { echo 'Trim outside [-0.3, 0.3]' >&2; exit 2; }
[[ $port =~ ^[0-9]+$ ]] && (( port >= 1 && port <= 65535 )) || { echo 'Invalid port' >&2; exit 2; }
[[ $max_throttle =~ ^0(\.[0-9]+)?$ ]] && awk -v value="$max_throttle" 'BEGIN { exit !(value > 0 && value <= 0.4) }' || { echo 'Max throttle must be in (0, 0.4]' >&2; exit 2; }
repo=$(cd "$(dirname "$0")/../.." && pwd)
workspace="$HOME/cavs_lab_demo_ws"
for name in cavs-drive-discovery cavs-drive-trim-test; do
    if docker container inspect "$name" >/dev/null 2>&1; then
        echo "Container $name already exists; no changes made. Inspect it before replacing it." >&2
        exit 1
    fi
done
if [ -e "$workspace" ]; then
    echo "$workspace already exists; refusing to overwrite it." >&2
    exit 1
fi
test -e /dev/i2c-1 || { echo 'Missing /dev/i2c-1; enable I2C first.' >&2; exit 1; }
i2c_group=$(getent group i2c | cut -d: -f3)
test -n "$i2c_group" || { echo 'Missing i2c group.' >&2; exit 1; }
docker build -t cavs-piracer:jazzy "$repo/scripts/car"
mkdir -p "$workspace/src"
cp -a "$repo/src/ips_interfaces" "$repo/src/piracer_control" "$workspace/src/"
docker run --rm --network host --ipc host -u "$(id -u):$(id -g)" -e HOME=/tmp \
    -v "$workspace:/workspace" -w /workspace --entrypoint /bin/bash cavs-piracer:jazzy -c \
    'source /opt/ros/jazzy/setup.bash && colcon build --packages-select ips_interfaces piracer_control'
docker create --name cavs-drive-discovery --network host --ipc host --entrypoint /bin/bash \
    cavs-piracer:jazzy -c "source /opt/ros/jazzy/setup.bash && exec fastdds discovery -i 0 -l $car_ip -p $port" >/dev/null
docker create --name cavs-drive-trim-test --network host --ipc host --device /dev/i2c-1 \
    --group-add "$i2c_group" -u "$(id -u):$(id -g)" -e HOME=/tmp \
    -e "ROS_DISCOVERY_SERVER=$car_ip:$port" -v "$workspace:/workspace" -w /workspace \
    --entrypoint /bin/bash cavs-piracer:jazzy -c \
    "source /opt/ros/jazzy/setup.bash && source /workspace/install/setup.bash && exec ros2 run piracer_control drive_subscriber --ros-args -p vehicle_id:=$vehicle_id -p dry_run:=false -p max_throttle:=$max_throttle -p steering_trim:=$trim" >/dev/null
echo 'Containers created but not started. Verify the trim, tag ID, motor direction and track safety before starting them.'
