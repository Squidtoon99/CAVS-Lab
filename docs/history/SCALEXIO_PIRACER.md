# Native DDS camera → SCALEXIO → PiRacer test

> Historical network commands below use the former car-hosted discovery server.
> For the Windows-hosted server and current startup, use [START_HERE.md](../../START_HERE.md).


> The subsequent autonomous track experiment has replaced the active
> SCALEXIO application with a different protocol. This guide describes the
> earlier position-response application; restore its `scalexio_ros.sic` and
> adapter before using these instructions. For current setup and operation,
> see [START_HERE.md](../../START_HERE.md) and the [loop guide](../LOOPED_PATH_DEMO_GUIDE.md).

The physical test uses the Basler camera publisher on Windows, ROS 2 Jazzy,
the dSPACE ROS bridge in Ubuntu-24.04 WSL, the SCALEXIO application, and the
PiRacer ROS subscriber. Data travels over native Fast DDS/UDP; an SSH session
is used only to start programs on the car, not to carry ROS messages.

The camera publishes tag 5 as `/vehicle_5/vehicleObservation`. The WSL
`scalexio_adapter` sends the reported position to `/scalexio/sample` as a
`geometry_msgs/Point`. The dSPACE bridge sends it to SCALEXIO, whose Simulink
model calculates a test command and returns a Point on `/scalexio/reply`.
Point `x`, `y`, and `z` mean throttle, steering, and enable respectively in
the reply. The adapter publishes `ips_interfaces/DriveCommand` on
`/vehicle_5/drive_command`; the car subscriber controls its PWM hardware.

The example model outputs throttle 0.2, steering `clip(-0.5 * camera_x,
-0.8, 0.8)`, and enable 1. This is a communications demonstration, not a
driving controller. The reported coordinates are camera-frame estimates;
camera calibration and conversion to a map frame have not been verified.
The code checks that the model output is consistent with this example's
steering calculation before arming. That comparison does not prove fresh data
when the position is unchanged. When changing the model, update this check or
explicitly set `verify_demo_feedback:=false` after implementing an equivalent
freshness mechanism for the new controller.

## Before starting

- Secure the car on a stand with all drive wheels clear of the ground. Keep a
  physical way to remove motor power available. Only one drive subscriber and
  one command source should control the car at a time.
- Connect SCALEXIO by its dedicated Ethernet connection. Its address is
  `192.168.140.50`; WSL must reach it via `eth0` with source
  `192.168.140.55`.
- The verified Wi-Fi addresses were car `10.169.130.22` and Windows/WSL
  `10.169.130.153`. DHCP changes require updating the discovery address,
  `fastdds_wifi.xml`, and the scoped firewall rules. The profile disables
  built-in transports and selects the host Wi-Fi interface, preventing Fast
  DDS from advertising the wrong interfaces. Windows and WSL inbound UDP
  firewall rules are restricted to the car address.
- In ConfigurationDesk, the modified `scalexio_ros` SIC must be in the
  deployed, running `Application_001`. To rebuild it, start a fresh MATLAB
  session with dSPACE 2025-B and `ROS_INTERFACE` 25.2 initialized, load
  `Point` from `scalexio_bus.mat`, and build the model. Replace the SIC in
  ConfigurationDesk, build, download, and start the application. The ROS
  message layouts and dSPACE bridge were unchanged by this model edit; their
  earlier WSL autodeployment remains in `/home/hamza/scalexio_ros_ws`.
- If ROS bridge interfaces are changed, run `deploy_ros_bridge` to generate
  and automatically deploy the dSPACE ROS package to WSL as documented in
  `ROUND_TRIP_TEST.md`. Enter the WSL password in the local dialog.

## Start the native DDS nodes

The car's existing workspace is `/home/piracer/cavs_drive_ws`, built in its
`piracer-mlc:latest` Docker image. On the car, start a Fast DDS discovery
server and the **hardware** subscriber in separate terminals:

```bash
docker run --rm --network host --ipc host --entrypoint /bin/bash piracer-mlc:latest -c \
  'source /opt/ros/jazzy/setup.bash && exec fastdds discovery -i 0 -l 10.169.130.22 -p 11812'
```

```bash
docker run --rm --network host --ipc host --device /dev/i2c-1 \
  --group-add "$(getent group i2c | cut -d: -f3)" -u 1000:1000 -e HOME=/tmp \
  -e ROS_DISCOVERY_SERVER=10.169.130.22:11812 \
  -v "$HOME/cavs_drive_ws:/workspace" -w /workspace --entrypoint /bin/bash \
  piracer-mlc:latest -c 'source /opt/ros/jazzy/setup.bash && source /workspace/install/setup.bash && exec ros2 run piracer_control drive_subscriber --ros-args -p vehicle_id:=5 -p dry_run:=false -p max_throttle:=0.25'
```

On Windows, in a PowerShell terminal start the camera publisher:

```powershell
$env:ROS_DISCOVERY_SERVER='10.169.130.22:11812'
$env:FASTRTPS_DEFAULT_PROFILES_FILE='C:\Users\zxw240006\Desktop\ros_dspace_communication\fastdds_wifi.xml'
pixi run --manifest-path C:\pixi_ws\pixi.toml powershell -NoProfile -ExecutionPolicy Bypass -Command '. C:/pixi_ws/ros2-windows/local_setup.ps1; . C:/Users/zxw240006/Desktop/ros_dspace_communication/cavs_windows_build/install/local_setup.ps1; python C:/Users/zxw240006/Desktop/ros_dspace_communication/CAVS-Lab/src/ips_publisher/ips_publisher/publisher.py'
```

Confirm the SCALEXIO route, especially after a download, and restore it if
necessary:

```powershell
wsl -d Ubuntu-24.04 -u root -- ip route replace 192.168.140.50/32 dev eth0 src 192.168.140.55
wsl -d Ubuntu-24.04 -u hamza -- ip route get 192.168.140.50
```

Start the autodeployed dSPACE bridge in a second Windows terminal:

```powershell
wsl -d Ubuntu-24.04 -u hamza -- bash -c 'source /opt/ros/jazzy/setup.bash; source ~/scalexio_ros_ws/install/setup.bash; export ROS_DISCOVERY_SERVER=10.169.130.22:11812 FASTRTPS_DEFAULT_PROFILES_FILE=/mnt/c/Users/zxw240006/Desktop/ros_dspace_communication/fastdds_wifi.xml; exec ros2 launch scalexio_ros_bridge scalexio_ros_bridge_start_all.py'
```

Only one bridge may bind port 11111. In another terminal start the bounded,
armed hardware test:

```powershell
wsl -d Ubuntu-24.04 -u hamza -- bash -c 'source /opt/ros/jazzy/setup.bash; source ~/cavs_drive_ws/install/setup.bash; export ROS_DISCOVERY_SERVER=10.169.130.22:11812 FASTRTPS_DEFAULT_PROFILES_FILE=/mnt/c/Users/zxw240006/Desktop/ros_dspace_communication/fastdds_wifi.xml; ros2 run piracer_control scalexio_adapter --ros-args -p armed:=true -p active_seconds:=1.2'
```

### Run from the visualizer

Instead of the one-shot command above, start the interactive adapter in a
terminal and leave it running. It starts disarmed and offers the GUI bounded
start and stop services:

```powershell
wsl -d Ubuntu-24.04 -u hamza -- bash -c 'source /opt/ros/jazzy/setup.bash; source ~/cavs_drive_ws/install/setup.bash; export ROS_DISCOVERY_SERVER=10.169.130.22:11812 FASTRTPS_DEFAULT_PROFILES_FILE=/mnt/c/Users/zxw240006/Desktop/ros_dspace_communication/CAVS-Lab/config/fastdds_wifi.xml; exec ros2 run piracer_control scalexio_adapter --ros-args -p interactive:=true -p active_seconds:=1.2'
```

Then launch the GUI in another terminal:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File C:\Users\zxw240006\Desktop\ros_dspace_communication\CAVS-Lab\scripts\launch\start_visualizer.ps1
```

The camera publisher supplies the JPEG preview on
`/ips/camera/preview/compressed`; it brightens the preview only, without
changing the image used for tag detection. The visualizer shows the camera
view, tag 5 camera-frame coordinates, the SCALEXIO output and the published
drive command. **Run 1.2 s demo** requests a bounded powered run and **Send
stop** requests a disable. A request is refused if camera data or matching
SCALEXIO feedback is stale. These displayed commands are not feedback from a
wheel sensor; verify physical behavior separately. The buttons require the
interactive adapter to be running and do not replace a physical power cutoff.

To show that the model responds to position, use **Capture A** while the
secured car is stationary, move the stand to another visible position, and
use **Capture B**. The A/B panel displays camera X, SCALEXIO steering, and
their changes. Capture requires recent camera and target values and verifies
that steering matches `clip(-0.5 × X, -0.8, 0.8)`. Moving the car does not
itself start the motor; the powered run remains an explicit button action.
Because steering saturates at ±0.8, choose positions with different expected
outputs. The coordinates are uncalibrated camera-frame estimates.

Before the steering-direction correction, a live four-second sample at position A gave median
camera X `+1.4549` and SCALEXIO steering `+0.7275`. After moving the secured
car, position B gave X `-1.7558` and steering `-0.8000`, matching the model's
negative saturation. The car subscriber then accepted the position-B command
and returned to neutral on disable.

If you update the adapter source, copy the `piracer_control` package into
`~/cavs_drive_ws/src/piracer_control` and rebuild it with `colcon build
--packages-select piracer_control` before restarting the adapter. The GUI is
run from the repository source; the launcher uses the host's existing Windows
ROS/Pixi environment. The camera publisher must also use the updated source
for the preview topic.

The adapter requires a fresh camera observation and target reply, validates
the command range, runs for 1.2 seconds, sends disable, and exits. It defaults
to disarmed. Setting `active_seconds:=0` allows continuous output when
explicitly armed; use this only with an appropriate tested controller and
physical safety measures. The subscriber independently stops after 0.5 s
without a valid command. It cannot guarantee a stop after power loss, forced
termination, or hardware failure.

Check that the adapter logs camera coordinates and model commands, the car
logs matching accepted commands followed by `Neutral and centered`, and the
wheels physically spin and stop. The demonstration's steering should be
approximately negative one-half the camera X coordinate, bounded to ±0.8, and should
return to center when disabled. Stop the nodes after testing.

Before the steering-direction correction, the live camera reported an X coordinate near 1.456 m;
the deployed model returned throttle 0.20 and steering approximately 0.727.
The car logged those native DDS commands and then `Neutral and centered:
disabled`. The user confirmed that the drive wheels spun and stopped and
that steering moved and returned to center. Afterward, the throttle and
steering PWM registers both read their neutral value of 307 counts. The
SCALEXIO build reported an existing 40-versus-44-byte data-width mapping
warning; this end-to-end test demonstrates the tested messages passed, not
that the warning is resolved for other message layouts.

After the steering-direction correction, a live sample at camera X `+1.490`
gave SCALEXIO steering approximately `-0.745`. The user confirmed that the
front wheels faced the intended direction and then centered. The subscriber
logged the command and disable, and both PWM channels returned to neutral.
At position B, camera X `-1.627` produced steering `+0.800`; the user again
confirmed the intended wheel direction and centering, and both PWM channels
returned to neutral.
