# PiRacer looped-path demo: operation and implementation

> For current first-time setup and daily startup, use [START_HERE.md](START_HERE.md).
> Commands and paths below record the original lab installation and may not
> reflect your `config/lab.local.json` settings.

This guide describes the lab setup as configured on December 11, 2026. The
demo tracks AprilTag 5 with an overhead Basler camera, runs a path controller
on the dSPACE SCALEXIO, and sends drive commands to a PiRacer over ROS 2. The
reference controller drives a loop, pauses at the intersection, and repeats
until stopped or an interlock ends the run.

**Current verification status:** on December 11, 2026, after the car was
charged, the documented service startup and GUI model selection, build,
download and disarmed heartbeat check completed. The GUI started the car, the
controller reported repeated laps and an intersection pause, and Stop was
acknowledged. One earlier ground attempt accepted commands but did not move;
the wheels spun forward in a subsequent stand check and the next ground run
moved. Motor engagement should therefore be checked rather than assumed.
A longer tracking interruption can still cause a SCALEXIO watchdog fault and
end the run; automatic recovery is not guaranteed.

## 1. Equipment and prerequisites

* Windows host workspace: `C:\Users\zxw240006\Desktop\ros_dspace_communication`
  (called the **workspace root** below). The repository is its `CAVS-Lab`
  subfolder. Open PowerShell in the workspace root for the commands below.
* Powered, charged PiRacer, with AprilTag **ID 5** securely mounted in the
  same orientation used for calibration. The front is detector corner edge
  **1–2**. The camera image's red heading arrow should point toward the
  actual front. If the tag is remounted or the camera is moved, check the
  orientation and route again.
* Overhead Basler camera connected to the Windows host; SCALEXIO connected on
  its dedicated Ethernet network; host and PiRacer on the lab Wi-Fi network.
* MATLAB **R2024b**, dSPACE **2025-B**, ConfigurationDesk, CodeMeter, Windows
  ROS environment and Pixi environment, Ubuntu-24.04 WSL account `hamza`, ROS
  2 Jazzy, and the previously built ROS workspaces and PiRacer containers.
  This is a guide to the existing installation, not a clean-machine installer.
* Keep the entire track clear. A person must watch the car and have an
  immediate physical power cutoff. The GUI Stop, the controller, and the
  route guard do not guarantee stopping distance; the car can coast.

| Item | Current value |
| --- | --- |
| PiRacer SSH / DDS discovery server | `piracer@10.169.130.22`, UDP `11812` |
| Windows and WSL Wi-Fi address | `10.169.130.153` |
| SCALEXIO data address | `192.168.140.50` |
| WSL SCALEXIO route | `eth0`, source `192.168.140.55` |
| WSL ROS bridge workspace | `/home/hamza/scalexio_ros_ws` |
| WSL PiRacer control workspace | `/home/hamza/cavs_drive_ws` |
| ConfigurationDesk project / application | `ScalexioRoundTrip` / `Application_001` |
| Reference Simulink controller | `scalexio_path_demo.slx` in the workspace root |

These addresses are installation-specific. If DHCP, WSL interfaces or lab
network settings change, update `config/lab.local.json` and the corresponding
firewall rules. The launchers generate the DDS profile from that configuration.
The ROS discovery server in this setup runs **on the car**; if the car loses
power, discovery for the lab participants can disappear as well.

## 2. Start the demo from the beginning

### 2.1 Prepare the track and car

1. Charge and power on the PiRacer. Confirm its tag is attached flat and
   unobstructed. Place the car on the displayed route, with its front and red
   heading arrow pointing in the direction of travel. At the green start
   circle on the bottom lane, that direction is left.
2. Connect the camera, SCALEXIO Ethernet and lab Wi-Fi. Clear the track and
   have the person supervising the run ready at the cutoff. For an initial
   hardware-only check, keep the car on a stand with its drive wheels clear.
3. Check basic reachability from Windows:

   ```powershell
   Test-Connection 10.169.130.22 -Count 2
   ```

   If the car does not respond, check power, battery and Wi-Fi first. Its
   address may have changed.

### 2.2 SSH to the car and start discovery and the hardware subscriber

From PowerShell:

```powershell
ssh -o StrictHostKeyChecking=accept-new piracer@10.169.130.22
```

Enter the PiRacer SSH password at the local prompt; do not put it in a script
or chat. In the car's shell, start the two **existing** containers:

```bash
docker stop cavs-drive-hardware cavs-drive-strong-test 2>/dev/null || true
docker start cavs-drive-discovery cavs-drive-trim-test
docker ps --filter name=cavs-drive
```

Verify that `cavs-drive-discovery` and `cavs-drive-trim-test` show as running.
The discovery container runs the Fast DDS discovery server on
`10.169.130.22:11812`. The trim-test container runs the actual PiRacer drive
subscriber, with a `0.40` maximum throttle and `0.15` steering trim for this
car. Do not run a second hardware subscriber on the same drive topic. Inspect
recent output if needed:

```bash
docker logs --tail 30 cavs-drive-discovery
docker logs --tail 30 cavs-drive-trim-test
exit
```

As an alternative to the interactive SSH commands, from the Windows workspace
root run the following and enter the SSH password at the local prompt:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\CAVS-Lab\scripts\resume_trim_services.ps1
```

Both approaches assume the containers already exist. If
they do not, the script cannot recreate them; see `SCALEXIO_PIRACER.md` and
the lab's historical `camera_calibration` files for setup history. Do not replace the
trimmed hardware driver with the older 0.25-throttle example by accident.

### 2.3 Start ConfigurationDesk and check the WSL route

Open dSPACE ConfigurationDesk on Windows, open project **ScalexioRoundTrip**,
and select **Application_001**. Connect its matching SCALEXIO platform. The
GUI's build operation replaces the model in this application, builds it,
downloads it and starts it on the target; it also saves a project backup under
`ConfigurationDesk_backups`. Do not delete target flash applications merely
because ConfigurationDesk shows a warning about them.

From PowerShell, inspect the WSL route:

```powershell
wsl -d Ubuntu-24.04 -u hamza -- ip route get 192.168.140.50
```

It should show `dev eth0 src 192.168.140.55`. If it does not, restore and
recheck it:

```powershell
wsl -d Ubuntu-24.04 -u root -- ip route replace 192.168.140.50/32 dev eth0 src 192.168.140.55
wsl -d Ubuntu-24.04 -u hamza -- ip route get 192.168.140.50
```

Interface names can change after WSL or network changes; verify the actual
address with `wsl -d Ubuntu-24.04 -u root -- ip -br address` before applying
an old route. A SCALEXIO download can temporarily take the interface down. The
GUI loader retries route restoration for up to 45 seconds.

### 2.4 Start the WSL dSPACE ROS bridge

Open a separate PowerShell window and leave it running:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\CAVS-Lab\start_bridge.ps1
```

This starts the previously autodeployed ROS encode/receive and decode/transmit
nodes. Run only one bridge instance; its UDP receiver needs port `11111`.
If that port is already in use, find the existing process before starting
another. SSH is only used for administration; ROS drive data does not travel
through the SSH terminal.

### 2.5 Start the camera, adapter and visualizer

Open **three separate PowerShell windows** at the workspace root. Run one
command in each and leave them open:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\CAVS-Lab\start_camera.ps1
```

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\CAVS-Lab\start_track_adapter.ps1
```

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\CAVS-Lab\start_visualizer.ps1
```

Start only one instance of each. The camera launcher uses 2,500 µs exposure,
8 dB gain, tag 5, edge 1–2 for the front, and a sharpened full-resolution
retry. The adapter starts **disarmed**, sends disabled drive commands until
started, and uses continuous-lap mode. If restarting a PowerShell window leaves
an old WSL process running, check for an existing `track_adapter` or bridge
process before starting a second instance. A competing position or drive
publisher can prevent a run from starting or cause the adapter to disarm.

### 2.6 Select, build and load the reference controller

1. In the visualizer, confirm the camera preview and tag position are live.
   Check that the red arrow points toward the car's front. If desired, turn on
   **Show reference track route**; the route overlay is a reference, not proof
   that the whole car is inside the physical boundaries.
2. In the controller panel, choose **Choose model…** and select
   `C:\Users\zxw240006\Desktop\ros_dspace_communication\scalexio_path_demo.slx`.
3. Make sure the adapter is connected and disarmed, then click **Build and
   load**. Wait for the loaded message; do not start the car while the build
   is running. The GUI launches a fresh MATLAB build, backs up the
   ConfigurationDesk project, replaces the model, builds/downloads/starts
   `Application_001`, restores the WSL route, and checks for a healthy,
   disarmed heartbeat. Building can take several minutes. Expand **Show build
   log** to see the full process output; it opens automatically on failure.
4. If loading or verification fails, read the message in the controller
   panel. Run remains disabled. Check car power and discovery, ConfigurationDesk,
   the WSL route and bridge, then repeat **Build and load**. A successful
   build alone does not prove the target, bridge and car are communicating.

The selector is for **compatible** controllers, not arbitrary Simulink
models. The loader checks several target, setup and transport block settings
against the reference, but cannot establish that another model implements the
same signal meanings or safe behavior. See section 5 before using a different
model. The model's hash is checked after loading; changing the `.slx` requires
building and loading again.

### 2.7 Drive and verify

1. With the car on the route and facing the direction of travel, the track clear,
   and the operator ready, click **Run controller**. The button is enabled
   only after a model is loaded and the compatible track adapter is available.
2. Observe the car as well as the GUI. A successful reference run follows the
   loop, pauses approximately two seconds at the intersection, resumes, and
   briefly resets near the green start before the next lap. When starting
   elsewhere, the first traversal is a partial lap to the green start; later
   laps follow the complete loop. The lap counter also counts that first
   partial traversal. If starting after the intersection, the intersection
   pause first occurs on the next lap. The controller rejects starts more
   than 40 preview pixels from the route or facing over about 52 degrees
   away from its local direction. The GUI displays the
   controller state, lap count and published command values; image-plane
   coordinates and heading are overlaid on the live preview.
   If the car does not begin moving promptly, press **Stop**; do not leave
   throttle applied while it is stationary. Check engagement on a stand before
   trying again.
3. Click **Stop** to end the demonstration. Verify the car comes to a complete
   stop and the GUI reports a disarmed state. Use the physical cutoff if the
   car approaches a boundary or does not stop. Published command values are
   not direct feedback that the wheels actually moved or stopped.
4. If tracking briefly becomes stale, the adapter pauses motor commands. If
   the SCALEXIO watchdog faults while camera poses are absent, the adapter
   resets the controller and waits for fresh, stationary tracking on the
   route facing the direction of travel for at least half a second before
   resuming. Recovery times out after five seconds; other controller faults,
   route guard trips and operator Stop still end the run. The car may coast
   while commands are disabled. Do not assume every interruption will recover.

### 2.8 Stop services after the demo

Stop the car using the GUI and confirm it has stopped. Close the camera,
adapter, bridge and visualizer only after the car is disarmed. In the SSH
session, `docker stop cavs-drive-trim-test` stops the hardware subscriber;
`docker stop cavs-drive-discovery` stops discovery if other lab users no
longer need it. Power off the car when finished. Closing a Windows terminal
does not always stop its WSL child: check before launching duplicates next time.

## 3. System architecture

```mermaid
flowchart LR
    Camera[Basler camera on Windows] --> Detector[AprilTag detector on Windows]
    Detector -->|"/vehicle_5/image_pose: x, y, heading"| Adapter[Track adapter in WSL]
    Adapter -->|"/scalexio/sample: Point"| Bridge[ROS bridge in WSL]
    Bridge -->|UDP / Ethernet| Target[SCALEXIO: Simulink controller]
    Target -->|UDP / Ethernet| Bridge
    Bridge -->|"/scalexio/reply: Point"| Adapter
    Adapter -->|"/vehicle_5/drive_command"| Driver[PiRacer drive subscriber]
    Driver --> PWM[PCA9685 → ESC and steering servo]
    Detector --> GUI[Windows visualizer]
    Adapter -->|status| GUI
    GUI -->|start / stop services| Adapter
    Discovery[Fast DDS discovery server on PiRacer] -. discovery .- Detector
    Discovery -. discovery .- Bridge
    Discovery -. discovery .- Adapter
    Discovery -. discovery .- Driver
```

The camera publishes both vehicle observations and an image-plane pose. The
pose used by the path controller is in an **816 × 818 pixel grid**, origin at
the bottom left, with heading in radians measured counterclockwise. It is not
a calibrated ground-plane position in meters. The proposed lens-calibration
candidate was not accepted as a metric map, so camera changes require route and
tracking revalidation.

The `track_adapter` is the gateway and supervisor. It checks freshness,
start position, heading, competing publishers, target status and the route
corridor. It forwards the pose to the WSL dSPACE bridge and converts the
returned controller output into a `DriveCommand`. The bridge serializes and
transports data between ROS and the real-time application; the actual
waypoint and steering calculation runs on the SCALEXIO. The PiRacer subscriber
checks commands and drives the PCA9685 over I²C. Its watchdog commands neutral
if commands stop arriving.

| ROS interface | Type | Meaning in this demo |
| --- | --- | --- |
| `/vehicle_5/image_pose` | `geometry_msgs/msg/PointStamped` | Camera x, y, heading; timestamp and `camera_image_pixels` frame |
| `/scalexio/sample` | `geometry_msgs/msg/Point` | x, y, and encoded heading/run flag sent to the target |
| `/scalexio/reply` | `geometry_msgs/msg/Point` | Target throttle, steering, encoded counter/status |
| `/vehicle_5/drive_command` | `ips_interfaces/msg/DriveCommand` | `enable`, normalized `throttle`, normalized `steering` |
| `/piracer/track/status` | `std_msgs/msg/String` | JSON adapter state, health, reason, lap count and other diagnostics |
| `/piracer/track/start`, `/piracer/track/stop` | `std_srvs/srv/Trigger` | GUI start and stop requests |

ROS discovery is provided by Fast DDS on the car, while WSL communicates with
SCALEXIO on the dedicated Ethernet path. DDS discovery is not itself the
transport path for the SCALEXIO UDP link.

## 4. MATLAB / Simulink implementation

### 4.1 Files and build flow

* `scalexio_path_demo.slx` is the reference real-time model. Its solver is
  fixed-step `ode1`, step `0.001` seconds, stop time `Inf`.
* `scalexio_bus.mat` supplies the `Point` Simulink bus. The model's
  `Setup_ROS_Interface` and `Update_ROS_Interface` are dSPACE ROS blocks.
* `CAVS-Lab/src/piracer_control/simulink/cavs_track_controller.m` is the
  readable standalone reference for the controller logic. The executing
  implementation is embedded in the Stateflow chart
  `Transmit/DataGenerator/WaypointController` in the `.slx`. Editing the
  standalone `.m` file alone does **not** change the deployed chart.
* `CAVS-Lab/src/gui_visualizer/gui_visualizer/build_controller.m` checks the
  selected model's dSPACE/ROS setup, loads the bus and invokes `slbuild`.
  `deploy_controller.py` launches MATLAB, backs up and updates ConfigurationDesk,
  builds/downloads the real-time application, restores the WSL route, and
  checks the disarmed ROS heartbeat.
* `CAVS-Lab/src/piracer_control/simulink/test_candidate_safety.m` and
  `evaluate_candidate_controller.m` are offline checks for the candidate
  controller. They help inspect logic but are not a substitute for a supervised
  hardware run.

The reference model's `Receive` subsystem accepts the dSPACE data inport,
decodes the incoming Point and passes both the Point and received packet
counter to `Transmit`. `Transmit/DataGenerator` selects Point x/y/z, calls the
Stateflow chart, creates the output Point and encodes it for the data outport.
The scopes and displays are for observation; they do not actuate the car.
The earlier `scalexio_ros.slx` is a separate round-trip/position-response
model. It is not the path controller selected for this demonstration.

### 4.2 Input and output encoding

The adapter puts image x and y in `Point.x` and `Point.y`. It puts heading in
`Point.z`, adding `10` when the run is armed. In the chart:

```matlab
run = double(encoded > 5);
heading = encoded - 10*run;
```

Because valid headings are between `-pi` and `pi`, the offset separates armed
and disarmed messages. When disarmed, the chart resets its state and commands
zero output. The returned Point contains throttle in x, steering in y, and
`8 * receive_counter + status` in z. The adapter uses integer division and
remainder by 8 to recover the counter and status. A changing counter is used
to detect loss of new target inputs, not as a vehicle position.

| Status | Controller meaning |
| --- | --- |
| 0 | Disarmed / reset |
| 1 | Driving |
| 2 | Intersection dwell; zero throttle |
| 3 | Route complete; zero output |
| 4 | Fault; zero output |

### 4.3 Waypoints, progression and intersection stop

The controller holds persistent `phase`, `waypoint`, `stopped`, `dwell_ticks`,
`last_counter`, `stale_ticks` and `run_ticks` values. It contains 26 waypoint
coordinates in the `wx` and `wy` arrays; the first and last are `(400, 70)`.
The separately stored `CAVS-Lab/config/candidate_route.json` supplies the GUI
overlay and the adapter's route guard. Keep the chart waypoints and that JSON
consistent when changing the route; changing the JSON alone does not update
the SCALEXIO controller.

On arming, the reference chart requires the tag within 30 pixels of the start
and heading within 0.5 radians of `pi` (left). It advances waypoints when near
a waypoint or sufficiently past it with limited lateral error. It avoids
skipping the mandatory stop and final point. The chart faults if the vehicle
is more than 65 pixels from its current segment. At waypoint 13 it enters a
zero-throttle dwell when close enough to the stop or across the stop-line
threshold. At 1 ms per chart step, 2,000 dwell ticks represent approximately
two seconds. It then continues from waypoint 14.

At the final waypoint the chart reports status 3. Continuous looping is
implemented in the **WSL adapter**, not by leaving the chart in an infinite
waypoint loop: the adapter disables the motor, sends an unarmed pose to reset
the chart, waits for status 0, checks the start position and heading, and
arms the next lap. It counts completed laps. It stops rather than rearming if
the reset times out or the start checks fail.

### 4.4 Steering and throttle calculation

The target projects the car onto the current segment and chooses a point up to
90 pixels ahead, without looking past the next mandatory stop or route end.
With target point `(tx, ty)` and current pose `(x, y, heading)`, it wraps the
heading error and computes:

```matlab
angle_error = atan2(sin(atan2(ty-y, tx-x)-heading), ...
                    cos(atan2(ty-y, tx-x)-heading));
wheel_angle = atan2(120*sin(angle_error), max(35, distance_to_target));
steering = max(-0.8, min(0.8, -wheel_angle/0.5));
throttle = 0.20;
```

These are empirically tuned image-plane values, not a calibrated physical
vehicle model. The adapter applies a `-1` throttle sign, `-1` steering sign,
throttle gain 2.0, a maximum magnitude of 0.40, and the configured ESC
engagement sequence; after the boost it uses a sustain ratio of 0.875. It
also gates power based on an estimated 40-pixels/second speed threshold.
The car's drive subscriber applies its own 0.40 command limit and steering
trim. The negative command is the direction found to propel this particular
car forward; verify direction on a stand after changing hardware or wiring.
The PiRacer-side Python driver sets the PCA9685 to 50 Hz. Its steering pulse
is `1500 + 400 * clip(steering + trim, -1, 1)` microseconds; its ESC pulse
is `1500 + 500 * throttle` microseconds. A disabled command sends neutral
throttle and the trimmed steering center. These are settings of the current
hardware driver, not values calculated by the Simulink chart.

### 4.5 Freshness and faults

The chart increments `stale_ticks` when the input counter does not change;
over 400 ticks at 1 ms triggers status 4. It also faults after 90,000 active
ticks or outside its broad image bounds. The adapter uses 0.2-second pose,
reply and counter freshness checks and a 40-pixel distance-to-route guard,
plus outer image bounds. A valid but briefly unusable speed sample does not
erase the last fresh estimate. When data is stale, the adapter disables motor
commands and waits up to two seconds for recovery; however, the target's
400 ms watchdog can fault first. Invalid commands, conflicting publishers,
the Stop service and route violations can disarm the run. The PiRacer driver
also neutralizes on disabled, invalid or timed-out commands.

The speed gate, pixel corridor, target watchdog and motor timeout are useful
checks, not a proof that the vehicle will remain within physical boundaries.
Tag position is not the same as every edge of the car, and commands and
measured camera position have latency.

## 5. Changing models or ROS interfaces

The GUI can build and deploy another `.slx` only if it is compatible with the
existing ConfigurationDesk application and the current PiRacer protocol. The
loader checks the dSPACE real-time target, required reference block paths, WSL
setup, and selected transport block settings. It does **not** prove that a
different algorithm obeys the same x/y/z encoding, status codes, start/reset
semantics, throttle and steering bounds, or path assumptions. Review and test
those explicitly before driving. The current adapter and route guard are
tailored to the reference route and continuous-lap protocol.

The GUI's normal build reuses the existing ROS bridge. It does **not** run the
ROS interface updater or regenerate a changed ROS package. If the ROS message
types, topics or bridge interface change, update the dSPACE ROS interface and
use its **autodeployment to Ubuntu-24.04 WSL** before loading a matching
controller. The existing `deploy_ros_bridge.m` updates the separate
`scalexio_ros.slx` model, not automatically an arbitrary selected model; review
and adapt the vendor workflow for the model being changed. The WSL `hamza`
password is entered locally in the updater's password dialog. See the
rebuild and license sections of `../ROUND_TRIP_TEST.md` and the supplied
dSPACE manual. After an interface update, restart the WSL bridge and verify its
endpoints and data path before any powered test.

## 6. Troubleshooting

| Symptom | Check |
| --- | --- |
| Car unreachable / discovery missing | Check battery, power, Wi-Fi and IP; SSH to the car and check both containers. Discovery is hosted on the car. |
| GUI cannot build or Run is disabled | Select a `.slx`; confirm adapter and discovery are live and disarmed; open `ScalexioRoundTrip / Application_001`; wait for a successful load and heartbeat. A changed model file must be loaded again. |
| Build succeeded but heartbeat verification failed | Confirm car/discovery and WSL bridge are running; check SCALEXIO target is running and restore the `eth0` route. The route can be temporarily unavailable after a target download. |
| Camera image or tag is stale | Check camera connection, tag visibility/orientation and camera launcher. The 8 dB setting improved stationary detection at one difficult location; it is not a guarantee under blur or occlusion. |
| `Route boundary reached` | Stop and inspect the car's physical location and route overlay before changing settings. The 40-pixel guard is referenced to the tag, not the vehicle outline. |
| Stale pose / speed / SCALEXIO counter | Check tag tracking, ROS discovery, bridge and target network route. A brief gap may pause and recover; a target watchdog fault requires restarting from the start. |
| Car turns or drives unexpectedly | Stop immediately. Check tag arrow, steering trim, throttle sign, car direction and model protocol. Test on a stand before returning to the track. |
| Commands are accepted but car does not move | Press Stop promptly. Keep the wheels clear on a stand and check motor engagement and direction before another ground run. ROS receipt alone does not establish that the ESC or wheels responded. |
| `ROS_INTERFACE` 25.2 license error | Start a fresh MATLAB R2024b session with dSPACE 2025-B initialized; check the dSPACE/CodeMeter entitlement and version coverage. A fresh initialized session resolved the earlier failure, but its precise cause was not established. See `../ROUND_TRIP_TEST.md`. |
| ROS bridge port already bound | Do not launch a second bridge. Check the existing WSL process and port `11111`, then stop the appropriate old instance before restarting. |

Record actual behavior during a demonstration. A status message or a ROS
command confirms what software reported, not a measured physical outcome.
