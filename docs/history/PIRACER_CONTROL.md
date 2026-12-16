# PiRacer ROS 2 command subscriber

> Historical network commands below use the former car-hosted discovery server.
> For the Windows-hosted server and current startup, use [START_HERE.md](../../START_HERE.md).


> This document records earlier bring-up tests. For current setup and the
> tested native-DDS loop demo, start with [START_HERE.md](../../START_HERE.md) and
> [the loop guide](../LOOPED_PATH_DEMO_GUIDE.md). Older test observations below
> are not the current verification status.

For the newer, physically tested native DDS and SCALEXIO integration, see
[SCALEXIO and PiRacer native DDS](SCALEXIO_PIRACER.md). The SSH relay described
below remains an alternative and is not used by that test.

The camera node publishes `ips_interfaces/msg/VehicleObservation` on
`/vehicle_<id>/vehicleObservation`. A controller can consume those observations
and publish `ips_interfaces/msg/DriveCommand` to
`/vehicle_<id>/drive_command`. This package supplies the car-side subscriber;
the controller that turns camera positions into drive commands is separate.

The software default car ID is `1`, so its default command topic is
`/vehicle_1/drive_command`. The user confirmed that this PiRacer carries tag
ID 5. For this car, use `vehicle_id:=5` as described below.
Build the same version of `ips_interfaces` on every machine that publishes or
subscribes to this message. The message contains:

| Field | Meaning |
| --- | --- |
| `enable` | `false` immediately sets neutral throttle and centers steering. |
| `throttle` | Normalized raw motor command: zero is neutral. The default subscriber limit is `[-0.35, 0.35]`. Physical direction must be verified for the particular car and ESC. Earlier low-magnitude tests were inconclusive; subsequent tests established the engagement sequence described in the loop guide. |
| `steering` | Normalized servo command: `-1` left, `0` center, `1` right, following the car's `fig_8.py`. |

An enabled command outside these ranges or containing a nonfinite value is
rejected and causes a stop. A valid enabled command must be repeated more
frequently than the `command_timeout` (default 0.5 seconds). After the timeout,
the subscriber commands neutral and centers steering. `dry_run` defaults to
`true`; in that mode commands are logged and the I²C hardware is not opened.
The watchdog acts while the process is running; a power loss, forced process
termination, or hardware fault needs an independent physical safety measure.

## Car setup

The car uses Debian 13 and the existing `piracer-mlc:latest` Docker image with
ROS 2 Jazzy and `smbus2`. The separately deployed workspace is
`/home/piracer/cavs_drive_ws`; the car's existing `~/CAVS-Lab` checkout has
uncommitted work and was not modified. Rebuild after copying updated
`ips_interfaces` and `piracer_control` source packages to that workspace:

```bash
docker run --rm --network host --ipc host -u 1000:1000 -e HOME=/tmp \
  -v "$HOME/cavs_drive_ws:/workspace" -w /workspace \
  --entrypoint /bin/bash piracer-mlc:latest -c \
  'source /opt/ros/jazzy/setup.bash && colcon build --packages-select ips_interfaces piracer_control'
```

Use the same reachable Fast DDS discovery server address on the controller and
car. This lab network blocks multicast; for testing, a dedicated discovery
server was run on the car on UDP port `11812`:

```bash
docker run --rm --network host --ipc host --entrypoint /bin/bash \
  piracer-mlc:latest -c \
  'source /opt/ros/jazzy/setup.bash && exec fastdds discovery -i 0 -l 10.169.130.22 -p 11812'
```

In another car shell, start a dry-run subscriber. Use `--ipc host` for all
local ROS containers using Fast DDS; without a shared IPC namespace, local
discovery succeeded in testing but data was not delivered.

```bash
docker run --rm --network host --ipc host -u 1000:1000 -e HOME=/tmp \
  -e ROS_DISCOVERY_SERVER=10.169.130.22:11812 \
  -v "$HOME/cavs_drive_ws:/workspace" -w /workspace \
  --entrypoint /bin/bash piracer-mlc:latest -c \
  'source /opt/ros/jazzy/setup.bash && source /workspace/install/setup.bash && exec ros2 run piracer_control drive_subscriber'
```

The car's IP is DHCP assigned; replace it in both commands if it changes. The
subscriber supports ROS parameters `vehicle_id`, `command_timeout`,
`max_throttle`, `dry_run`, and `tunneled_input`. To use hardware, stop any existing subscriber,
make sure the car is secured with its wheels clear, and start a single node
with `--device /dev/i2c-1 --group-add "$(getent group i2c | cut -d: -f3)"`
added to `docker run` and `--ros-args -p dry_run:=false` appended to the ROS
command. The I²C configuration follows `~/driving_test_standalone/fig_8.py`:
PCA9685 address `0x40`, 50 Hz, steering channel 0, throttle channel 1.
The device and group options were verified with a hardware subscriber running
as user `1000:1000`. After testing, the hardware subscriber was stopped and a
dry-run subscriber restored.

## Command test

After sourcing the same interface package and setting `ROS_DISCOVERY_SERVER`,
publish from a ROS 2 Jazzy shell:

```bash
ros2 topic pub -r 5 --times 10 /vehicle_1/drive_command ips_interfaces/msg/DriveCommand \
  '{enable: true, throttle: 0.1, steering: -0.2}'
```

In dry-run mode, the subscriber should log accepted values, then `Neutral and
centered: command timeout` about half a second after the last command. Use
`{enable: false, throttle: 0.0, steering: 0.0}` for an explicit stop. For a
hardware test, keep the wheels clear and observe the outputs; stop immediately
if behavior differs from the commanded direction or neutral.

On the Windows host, `ips_interfaces` was also built for the existing ROS 2
Jazzy installation in `C:\Users\zxw240006\Desktop\ros_dspace_communication\cavs_windows_build`.
The message was imported successfully using both the base ROS setup and that
workspace's `install\local_setup.ps1`. After network discovery is configured,
use the same two setup scripts for any Windows publisher. Rebuild that workspace
when the interface message changes; its `build_interfaces.cmd` invokes the
Visual Studio 2022 tools and the existing Pixi ROS environment.

## Network and current verification

In the earlier tests recorded here, the local car-container ROS test accepted
commands and logged the watchdog stop, and the SSH relay carried Windows
commands to the hardware subscriber. Native host-to-car DDS was verified in
later tests documented in the loop guide.

During network diagnosis, raw UDP from the host WSL instance to the car
(`10.169.130.22`) arrived, but raw UDP from the car to WSL's Wi-Fi address
(`10.169.130.153`) timed out. The WSL Hyper-V firewall had inbound traffic
blocked. An administrator can add a UDP allow rule scoped to those two IPs;
Fast DDS may use multiple ports. Recheck both IPs if DHCP changes, and remove
or update any stale rule. Do not change the SCALEXIO host route when setting up
this separate Wi-Fi path.

The current camera publisher labels `tag.pose_t` as `map` and writes a yaw-like
value into quaternion `x` with `w=0`. These fields should not be treated as a
verified map-frame pose or valid orientation until camera calibration and frame
transforms are corrected. This subscriber does not consume camera poses.
On December 11, 2026, the Windows publisher initialized an `acA2040-90uc`
Basler camera and a WSL probe matched all 20 configured observation publishers.
The probe received no detections in 15 seconds, so the camera calibration still requires verification. A later check did
receive a live observation for tag ID 5, which the user confirmed is on this
PiRacer.
An independent frame captured using the publisher's exposure and gain settings
was almost uniformly dark and contained no detected tags. Check the lens cover,
camera aim, and lighting before adjusting software detection parameters.
In a follow-up check, exposures of 771, 5,000, and 15,000 microseconds all
produced nearly uniform frames with a mean around 69/255 and no detected tags.
The publisher was restarted with its original settings after the check.
The detection and publication code was also tested with a synthetic tag36h11
image for ID 1: a ROS subscriber received one observation with finite position
values. That test replaces the physical camera input and does not verify lens
focus, calibration, or real-world tag visibility.

## SSH tunnel alternative for the host and car

When the host's inbound WSL firewall prevents direct Fast DDS traffic, the
command relay connects two separate ROS graphs through an authenticated SSH
connection initiated by the host. The controller publishes on
`/vehicle_1/drive_command` on the host graph. A WSL sender forwards each
command through loopback port `19120`; the car receiver publishes it on
`/vehicle_1/tunneled_drive_command` on the car graph. Set
`tunneled_input:=true` on the car subscriber. Different topic names prevent a
relay loop. Both graphs require the same `ips_interfaces` version. Run only one
controller for a vehicle.

The relay requires a receiver-ready handshake and a short frame deadline. It
does not queue commands for replay on reconnection. The car subscriber's
watchdog is the final stop mechanism. The TCP receiver listens only on car
loopback; SSH authenticates the tunnel. Other processes on either machine that
can access the respective loopback ports can inject commands, so use trusted
hosts.

1. On the car, start the Fast DDS server described above. Start the subscriber
   and tunnel receiver in separate terminals using the same ROS discovery
   setting. This example leaves the subscriber in dry-run mode:

   ```bash
   docker run --rm --network host --ipc host -u 1000:1000 -e HOME=/tmp \
     -e ROS_DISCOVERY_SERVER=10.169.130.22:11812 \
     -v "$HOME/cavs_drive_ws:/workspace" -w /workspace \
     --entrypoint /bin/bash piracer-mlc:latest -c \
     'source /opt/ros/jazzy/setup.bash && source /workspace/install/setup.bash && exec ros2 run piracer_control drive_subscriber --ros-args -p tunneled_input:=true'
   ```

   ```bash
   docker run --rm --network host --ipc host -u 1000:1000 -e HOME=/tmp \
     -e ROS_DISCOVERY_SERVER=10.169.130.22:11812 \
     -v "$HOME/cavs_drive_ws:/workspace" -w /workspace \
     --entrypoint /bin/bash piracer-mlc:latest -c \
     'source /opt/ros/jazzy/setup.bash && source /workspace/install/setup.bash && exec ros2 run piracer_control command_receiver'
   ```

2. On Windows, create the tunnel and leave the terminal open. Enter the car's
   SSH password locally when prompted:

   ```powershell
   ssh -N -L 127.0.0.1:19120:127.0.0.1:19120 piracer@piracer.local
   ```

3. Start the WSL sender on the host ROS graph. The host's discovery server at
   `127.0.0.1:11811` must already be running, as described in the SCALEXIO
   round-trip guide. The WSL workspace must contain and have built both
   `ips_interfaces` and `piracer_control`.

   ```powershell
   wsl -d Ubuntu-24.04 -u hamza -- bash -c 'source /opt/ros/jazzy/setup.bash; source ~/cavs_drive_ws/install/setup.bash; export ROS_DISCOVERY_SERVER=127.0.0.1:11811; exec ros2 run piracer_control command_sender'
   ```

4. Source the Windows ROS and `cavs_windows_build` setups and publish the
   command shown above on `/vehicle_1/drive_command`. Verify the car's
   subscriber logs the same values and then the timeout stop. For hardware,
   add the I²C device and group options described above and set both
   `tunneled_input:=true` and `dry_run:=false`; secure the car first.

On December 11, 2026, ten messages published by Windows reached the car-side
subscriber through this tunnel in dry-run mode, followed by the watchdog stop.
In a separate dry-run check, the tunnel was interrupted while Windows continued
publishing; the subscriber logged a timeout stop approximately 0.52 seconds
after the last accepted command. The tunnel was then restored.
An additional Windows dry-run probe sent active commands followed by an
explicit `enable=false`; the car subscriber logged `Neutral and centered:
disabled` immediately after the active commands.
Another probe sent active commands followed by a nonfinite throttle value; the
sender converted the invalid command to a disable and the car logged the
immediate neutral state.
A separate 20 Hz dry-run sent 60 commands from Windows; the car logged 56
accepted commands and then stopped on timeout. The command path favors the
latest value and does not guarantee delivery of every sample or hard real-time
latency. Choose the control rate and timeout for the actual network and validate
them before driving.
On the stand, a Windows command at throttle `0.20` reached the hardware
subscriber. The user confirmed the drive wheels spun and then stopped; the
watchdog returned throttle to neutral. A separate zero-throttle test delivered
steering commands `-0.80` and `0.80`, followed by disable. The user confirmed
the front wheels turned both ways and centered; the hardware PWM registers
subsequently showed neutral steering and throttle. The live camera also
published an observation for AprilTag ID 5, which the user confirmed is on
this PiRacer. The live test uses separately named Docker containers;
stop those before starting the foreground examples to avoid duplicate nodes
or a port-in-use error.

## Using the confirmed vehicle ID 5

The examples above use the software default ID 1. For this PiRacer, append
`--ros-args -p vehicle_id:=5` to both `command_sender` and
`command_receiver`. Append `-p vehicle_id:=5` to the subscriber's existing
`--ros-args` options. Publish commands on `/vehicle_5/drive_command`; the
car subscriber receives `/vehicle_5/tunneled_drive_command`, while the camera
publishes `/vehicle_5/vehicleObservation`. The camera observation and drive
command are separate topics: a controller must connect them.

The running relay and subscriber were configured for ID 5 and tested in
dry-run mode with commands from Windows, including an explicit disable. The
hardware motion tests described above used ID 1 before the tag identity was
confirmed. The car was left in dry-run mode after testing.
