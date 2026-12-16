# Build a camera-guided PiRacer controller from scratch

This tutorial is a hands-on introduction to the lab. You will create the
Simulink diagram, write a waypoint controller, generate its ROS interface,
create a ConfigurationDesk project, and use the visualizer to load and run
your controller on SCALEXIO. It uses the lab's installed software and ROS
support packages, but does **not** require a prebuilt Simulink model, bus
file, waypoint controller, or ConfigurationDesk project from this repository.

The block and network values below describe the lab's dSPACE 2025-B setup.
The exercise was rebuilt in a separate MATLAB project, WSL bridge workspace,
and ConfigurationDesk project on the configured lab PC. The resulting model
was loaded through the GUI and completed a supervised lap. Software installation
on a new computer was not part of that test; dialogs and hardware assignments
can differ across installations.

This exercise creates `scalexio_path_demo.slx` and the WSL package
`scalexio_ros_bridge`. Keep your model and its `scalexio_bus.mat` together in
a separate training folder. The GUI can build the model from that folder. If a
file or project with one of these names already exists, work in a separate
training workspace and coordinate with the lab maintainer; do not overwrite
shared work.

The final steps download a real-time application and can move a physical car.
Coordinate with the person using the SCALEXIO, keep the car stopped while
building, and make the first powered check with the car secured on a stand.
During ground driving, keep the track clear and have a person watching with
an immediate physical power cutoff.

## 1. Understand the system

```mermaid
flowchart LR
  camera[Windows: Basler camera] --> detect[AprilTag detector]
  detect -->|position and heading| adapter[WSL: track adapter]
  adapter -->|sample Point| bridge[WSL: generated ROS bridge]
  bridge -->|Ethernet UDP| target[SCALEXIO: your Simulink controller]
  target -->|Ethernet UDP| bridge
  bridge -->|reply Point| adapter
  adapter -->|DriveCommand| car[PiRacer: motor and steering]
  detect --> gui[Windows visualizer]
  gui -->|start and stop| adapter
  discovery[Windows: discovery server] -. helps nodes find peers .- adapter
  discovery -. helps nodes find peers .- car
```

MATLAB is the programming environment. Simulink represents a controller as
blocks connected by signals; a **subsystem** groups blocks, and a **bus**
bundles named signals. A `.slx` file stores the model; a `.sic` is the dSPACE
build product used by ConfigurationDesk.

ROS 2 runs separate programs called **nodes**. Nodes publish and subscribe to
named **topics** carrying typed messages. The Windows discovery server helps
the nodes find each other. The bridge in Ubuntu/WSL translates between ROS
messages and Ethernet packets to the SCALEXIO; it is not the controller.

The adapter sends `geometry_msgs/msg/Point` on `/scalexio/sample`:

| Field | Meaning |
| --- | --- |
| `x`, `y` | Tag position in the 816 × 818 camera preview, origin at bottom left, in pixels. |
| `z` | Heading in radians, plus 10 while the controller is armed. |

The target returns another Point on `/scalexio/reply`: `x` is nominal
throttle, `y` is steering, and `z` is `8 * received_counter + status`. Status
is 0 disarmed, 1 driving, 2 intersection pause, 3 complete, or 4 fault. The
WSL adapter applies the motor-direction, gain, freshness and route checks before
publishing `/vehicle_5/drive_command`. Image pixels are not ground-plane meters.

## 2. Prepare the computer, network, and car

1. Install MATLAB R2024b/Simulink, dSPACE RCPHIL and ConfigurationDesk 2025-B,
   the licensed dSPACE Interface Blockset for ROS, Basler pylon, Pixi and
   Windows ROS 2 Jazzy. Install Ubuntu 24.04, ROS 2 Jazzy, `colcon`, and
   `openssh-server` in WSL. The Windows environment also needs `pypylon`,
   `pupil-apriltags`, OpenCV, PyQt5, and pywin32. Installation details are in
   [START_HERE](../START_HERE.md#1-install-prerequisites-once).
2. Obtain the lab software checkout, including the visualizer, ROS packages,
   launchers and car provisioning tools. Put it in a workspace folder as
   `CAVS-Lab`. Choose a separate training folder as your **workspace root**;
   put your model and `scalexio_bus.mat` together there.
3. In PowerShell, change to `CAVS-Lab`. Create a local configuration without
   running the workspace setup command, which would copy a supplied model:

   ```powershell
   if (-not (Test-Path .\config\lab.local.json)) {
       Copy-Item .\config\lab.example.json .\config\lab.local.json
   }
   notepad .\config\lab.local.json
   ```

   If the local file already exists, inspect it instead of overwriting it. Set
   `wifi_address` to the Windows Wi-Fi IPv4 address reachable by the car;
   set the car address, WSL distribution/user/workspaces, SCALEXIO address,
   Ethernet source/interface, project and application names, and tag ID.
   The file is Git-ignored. Never put passwords in it. Use
   `Get-NetIPAddress -AddressFamily IPv4` on Windows and `ip -br address` in
   WSL to inspect addresses.

   To keep this exercise separate from a shared lab configuration, save a
   copy in the training folder, replacing the example path below with your
   actual training folder. The check avoids overwriting an existing file. Set
   the variable in the PowerShell window you use to launch the demo:

   ```powershell
   $env:CAVS_LAB_CONFIG = 'C:\Training\lab.training.json'
   if (-not (Test-Path $env:CAVS_LAB_CONFIG)) {
       Copy-Item .\config\lab.local.json $env:CAVS_LAB_CONFIG
   }
   notepad $env:CAVS_LAB_CONFIG
   ```

   Set its `wsl_bridge_workspace` and ConfigurationDesk project name to the
   training values. The launchers and GUI inherit the override. Paths for
   lab software can remain shared; do not store passwords in either file.
4. Build the ROS packages without copying a model. In WSL, replace the example
   repository and workspace paths below with your own paths; check that the
   destination package directories do not already contain other work:

   ```bash
   source /opt/ros/jazzy/setup.bash
   mkdir -p ~/cavs_drive_ws/src
   ln -s /mnt/c/PATH/TO/CAVS-Lab/src/ips_interfaces ~/cavs_drive_ws/src/ips_interfaces
   ln -s /mnt/c/PATH/TO/CAVS-Lab/src/piracer_control ~/cavs_drive_ws/src/piracer_control
   cd ~/cavs_drive_ws
   colcon build --packages-select ips_interfaces piracer_control
   ```

   The `ln -s` commands link your checkout into the WSL workspace. For a
   different configured `wsl_control_workspace`, substitute that path. From
   PowerShell at `CAVS-Lab`, build the Windows ROS interfaces:

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\build_windows_interfaces.ps1
   ```

5. Prepare the PiRacer container using the car setup instructions in
   [START_HERE](../START_HERE.md#3-prepare-the-piracer-containers-once). The
   car needs Docker and I²C access. The configured ID, steering trim, throttle
   limit and motor direction are hardware-specific. The car's subscriber must
   point at the Windows Wi-Fi address and discovery port.
6. Get the SCALEXIO management address, the target processing unit and its
   Ethernet channel from the maintainer. Example **data** addresses in this
   lab are target `192.168.140.50/24`, host `192.168.140.55`, target UDP
   receive `5813`, and host UDP receive `11111`. Confirm them for your network;
   management, Wi-Fi, and target data addresses serve different purposes.

## 3. Create a MATLAB project and the Point bus

1. Start MATLAB R2024b with the dSPACE integration initialized. Use
   **Home → New → Project → Blank Project** to create a new MATLAB project in
   the training workspace root. Set Current Folder to that workspace root.
   A MATLAB project organizes files and paths; it is separate
   from a ConfigurationDesk project.
2. Create the `Point` bus yourself in the MATLAB Command Window:

   ```matlab
   clear pointElements Point
   pointElements(1) = Simulink.BusElement;
   pointElements(1).Name = 'x';
   pointElements(1).DataType = 'double';
   pointElements(2) = Simulink.BusElement;
   pointElements(2).Name = 'y';
   pointElements(2).DataType = 'double';
   pointElements(3) = Simulink.BusElement;
   pointElements(3).Name = 'z';
   pointElements(3).DataType = 'double';
   Point = Simulink.Bus;
   Point.Elements = pointElements;
   Point.DataScope = 'Imported';
   Point.HeaderFile = 'dsa_gen_Point.h';
   save('scalexio_bus.mat', 'Point')
   ```

   The three fields match `geometry_msgs/msg/Point`, in that order, and are
   scalar doubles. The imported scope and generated header tell the dSPACE
   code generator to use the ROS interface's Point type. You can inspect the
   bus in **Modeling → Type Editor**. The
   GUI's build script loads the `Point` variable from this MAT file. Before
   building or updating the interface in a new MATLAB session, load it with
   `load('scalexio_bus.mat','Point')`.

## 4. Create the Simulink model and receive path

1. In Simulink choose **Blank Model**, and save it as `scalexio_ros.slx` in
   the workspace root. Its name matters: dSPACE derives the generated ROS
   package name `scalexio_ros_bridge` from it. Later you will save a separate
   copy as the GUI's controller model. In the MATLAB Command Window, register
   the model with the project and add its folder to the project path:

   ```matlab
   project = currentProject;
   addFile(project, fullfile(project.RootFolder, 'scalexio_ros.slx'));
   addPath(project, project.RootFolder);
   ```

   File registration and the project path serve different purposes: the first
   tracks the model as project content, and the second lets MATLAB find it.
2. Open **Model Settings**. Select the dSPACE real-time system target for your
   SCALEXIO installation (`dsrt.tlc` on the lab PC). Set a fixed-step solver,
   `ode1`, a `0.001` second fixed step, and stop time `inf`. Save the model.
3. Open the Simulink Library Browser. The dSPACE ROS library is `ds_roslib`
   and the dSPACE Model Interface library is `dsmpblib`. Add **Setup ROS
   Interface** and **Update ROS Interface** at model top level. Name them
   `Setup_ROS_Interface` and `Update_ROS_Interface`.
4. Double-click Setup ROS Interface. Select ROS `jazzy`, enable automatic
   remote deployment, and enter the WSL SSH user, host address, and target
   ROS workspace from your configuration. The lab's helper checks the host
   address against `scalexio_host_address`; verify that address is reachable
   by SSH into WSL. Start WSL's SSH service. Do not save the password in the
   model; it will be supplied locally for the interface update.

   ![Setup ROS Interface dialog with automatic remote deployment enabled](images/01b-setup-ros-interface.jpg)

   *Example settings from the training model. Use your configured WSL user,
   address and workspace; the password field is intentionally blank.*
5. Add two Subsystem blocks at top level called `Receive` and `Transmit`.
   Delete their default contents so you can build the signal paths. Create
   `Receive` with two Outport blocks, named `Sample_point` and `RxCounter`.

   ![Top-level Setup, Update, Receive, and Transmit blocks](images/01-top-level-blocks.jpg)

   *The four top-level blocks after they are added to a fresh training model.
   The subsystems are still empty at this stage; placement may differ.*
6. Inside `Receive`, add a **dSPACE Data Inport** from `dsmpblib`, named
   `DataReceive`. Configure its model-port signals so that it exposes, in
   order: `Data` (`uint8[1024]`), `Received Bytes` (`uint32` scalar), `Status`
   (`uint32` scalar), `Source IP Address` (`uint8[4]`), and `Source Port`
   (`uint32` scalar). The ConfigurationDesk UDP Receive function supplies
   these. Use the Data Inport's model-interface/port editor in your release;
   exact dialog labels are vendor-version specific. In 2025-B, double-click
   `DataReceive` and choose the **Signal Configuration** tab. Select `signal1`,
   change its Name, Type and Width. To add each remaining top-level signal,
   select **Ports** first, then use the first toolbar button above the tree.
   Selecting an existing signal before adding would instead nest a signal in
   it. Select each new row to edit its
   properties; use the arrow buttons to keep the specified order. Click **OK**
   to apply the changes and expose the ports on the block.

   ![The Data Inport Signal Configuration editor before adding signals](images/02-data-inport-signal-editor.jpg)

   *The Signal Configuration tab starts with one default signal.*

   ![Configuring the Data signal as a uint8 vector of width 1024](images/03-receive-data-signal.jpg)

   *The first signal after setting Name = Data, Type = uint8 and Width = 1024.
   Add and configure the remaining four rows before applying.*

   ![All five receive signals configured at the top level](images/03b-receive-five-signals.png)

   *The five top-level signals in order. Source Port is selected here, with
   its scalar uint32 type shown at right.*
7. Add a **ROS Decode** block from `ds_roslib`, named `ROSDecode`. Configure:

   | Decode field | Value |
   | --- | --- |
   | Bus name | `Point` |
   | Target host / port | target data IPv4, e.g. `192.168.140.50`, port `5813` |
   | ROS topic | `scalexio/sample` |
   | Package reference | enabled, package `geometry_msgs` |
   | TCP | off (UDP); any ROS IP and port on; QoS field empty |

   ![ROS Decode settings for the Point bus and sample topic](images/04-ros-decode-settings.jpg)

   *ROS Decode configured for the example SCALEXIO address. Substitute the
   target's confirmed data address if it differs.*

   `ROSDecode` represents the WSL ROS subscriber's data arriving at the
   target. Connect Data Inport outputs 1, 2 and 3 to Decode's Data, Size and
   Status inputs, respectively. Connect Decode's Bus output to `Sample_point`
   and its Counter output to `RxCounter`. Connect unused outputs to Terminator
   blocks (or displays while learning). The running counter lets the target
   detect missing updates.

   ![Completed receive path with all five outputs connected](images/04c-receive-complete.png)

   *The completed receive path: the first three outputs feed ROS Decode,
   while the unused source address, source port and timestamp are terminated.*

## 5. Write the waypoint controller

The controller repeatedly answers three questions: **Where am I on the
route? Where should I aim? How much should I steer?** It runs once per model
step, using the tag's position `(x, y)` and heading. It works in preview-image
pixels: `x` increases to the right and `y` increases downward. Heading is in
radians, measured from positive `x` toward positive `y`. Positive angles
therefore turn clockwise in the displayed image. Check that the visualizer's
heading arrow points toward the actual front of the car.

Each route segment is a straight line between consecutive waypoints. The
controller joins a nearby segment, aims ahead, pauses at the intersection,
and reports completion at the end. The external adapter decides whether to
start another lap. This sketch is conceptual; the real route has more bends:

```text
    A (previous waypoint) ----- P ------- T ------ B (next waypoint)
                                |
                                | distance to segment
                                C = car/tag position (x, y)
                                           T = lookahead target
```

`P` is the car's nearest point on segment A–B, clipped to its endpoints. The
target `T` is farther along the route and can lie on a later segment. Steering
toward `T` helps the car start turning before it reaches a corner.

If MATLAB is new to you, `=` assigns a value, `==` compares values, `~=`
means “not equal,” `&&` means “and,” `||` means “or,” and `~` means “not.”
`%` starts a comment, `...` continues a statement on the next line, and a
semicolon suppresses command-window output. A `for` loop repeats its body;
`if` chooses a branch; `end` closes a loop, conditional, or function.
`return` exits the function for the current model step.

You will build **one function** in stages. Add each code section below to the
same MATLAB Function editor, in the order shown. Do not add extra `end`
statements between sections. MATLAB may show an incomplete-function error until
you add the final section and its closing `end`. Once all sections are in
place, save and check that the block has inputs `x`, `y`, `encoded`, `counter`
and outputs `throttle`, `steering`, `status`.

Inside `Transmit`, add a subsystem named `DataGenerator`, with two inputs
`Sample_point` and `RxCounter` and three outputs `Out`, `Size`, and `Enable`.
In `DataGenerator`, add a **MATLAB Function** block named
`WaypointController` and double-click it.

### 5.1 Define the function and its memory

Replace the default contents with this first section. A `function` line names
four inputs and three outputs. Simulink creates matching ports from that line.
`encoded > 5` detects the adapter's +10 run flag: normal headings are between
−π and π. Subtracting 10 when armed recovers the heading.

`persistent` variables survive from one 1 ms call to the next. `phase` tracks
the state, `waypoint` the next target, and `stopped` whether the intersection
pause has occurred. `isempty` initializes memory on the first call. Begin each
call with zero outputs; an unarmed input resets the state and returns before
any movement command is calculated.

The lab protocol packs the run flag and heading into one number. If `encoded`
is `10.5`, the run flag is 1 and the recovered heading is `0.5` radians; if it
is `0.5`, the run flag is 0 and the car is disarmed. `double` converts the
true/false comparison to numeric 1 or 0. Sender and controller must agree on
this encoding.

```matlab
function [throttle, steering, status] = control(x, y, encoded, counter)
run = double(encoded > 5);
heading = encoded - 10*run;
% Image-plane waypoint demo controller. One call per 1 ms model step.
% Status: 0 disarmed, 1 driving, 2 intersection dwell, 3 complete, 4 fault.
% Inputs are pixels and radians in camera_image_pixels, not calibrated metres.
%#codegen
persistent phase waypoint stopped dwell_ticks last_counter stale_ticks run_ticks
if isempty(phase)
    phase = 0; waypoint = 2; stopped = false; dwell_ticks = 0;
    last_counter = -1; stale_ticks = 0; run_ticks = 0;
end
throttle = 0; steering = 0; status = 0;
if run < 0.5
    phase = 0; waypoint = 2; stopped = false; dwell_ticks = 0;
    last_counter = counter; stale_ticks = 0; run_ticks = 0;
    return
end
```

![MATLAB Function editor after the memory section](images/05a-controller-memory.png)

*After section 5.1, the function has its inputs, outputs and persistent state.*

### 5.2 Reject invalid or stale inputs

Append this section. `isfinite` rejects NaN and infinity. `counter` changes
when a new target input packet arrives; each unchanged call increments
`stale_ticks`. With a 1 ms model step, more than 400 unchanged ticks is about
0.4 seconds. The 90,000-tick limit is 90 seconds of one target run. The pixel
bounds are broad checks in image space. Any failure sets `phase` to 4; the
zero outputs set above remain in effect when the fault is handled below.

```matlab
if ~isfinite(x) || ~isfinite(y) || ~isfinite(heading) || ~isfinite(counter)
    phase = 4;
end
if counter ~= last_counter
    last_counter = counter; stale_ticks = 0;
else
    stale_ticks = stale_ticks + 1;
end
run_ticks = run_ticks + 1;
if stale_ticks > 400 || run_ticks > 90000 || x < 100 || x > 710 || y < 35 || y > 780
    phase = 4;
end
```

![MATLAB Function editor after the stale-input checks](images/05b-controller-stale.png)

*After section 5.2, the new checks follow the disarmed reset.*

### 5.3 Describe the path

Append the route arrays. MATLAB indexes arrays starting at 1, so waypoint 1
is `(wx(1), wy(1)) = (400, 70)` and waypoint 2 is `(300, 70)`. Consecutive
pairs form 25 directed segments; the final point returns to the first. These
coordinates are pixels in this particular camera view, not meters. Later you
will create a matching route file for the visualizer and adapter.

```matlab
% Proposed route on the 816 x 818 preview. Requires physical validation.
wx = [400 300 240 190 160 150 150 155 165 185 215 250 290 350 420 490 560 600 625 645 660 665 650 610 550 400];
wy = [70 70 78 108 155 220 300 330 350 365 375 375 375 375 375 375 375 375 355 325 300 220 140 90 70 70];
```

![MATLAB Function editor after adding waypoint coordinates](images/05c-controller-route.png)

*The `wx` and `wy` waypoint arrays follow the input checks.*

### 5.4 Choose a starting segment

Append the following. While `phase` is 0, the loop projects the tag position
onto each route segment. The clipped `u` lies between its endpoints; `hypot`
then measures the distance from the car to that projected point. Heading error
breaks ties at shared points, with `atan2(sin(...), cos(...))` wrapping angles
around ±π. The start is rejected if it is over 40 pixels away or its heading
error exceeds 0.9 radians.

The special case near `(400, 70)` selects the first segment after a lap reset;
otherwise the shared last endpoint could immediately count another lap. The
`stopped` flag prevents an extra intersection pause when joining later in the
route.

Here is the projection calculation for one segment. Let its start be
`A = (wx(j), wy(j))`, its end be `B`, and the car position be `C = (x, y)`.
The vector `v = B - A = (dx, dy)` points along the segment. The expression

```text
u = ((C - A) dot v) / (v dot v)
P = A + u v
```

finds how far along the segment the car projects. The dot product multiplies
corresponding components and adds them: `(C - A) dot v` is the numerator in
the code, and `v dot v = dx*dx + dy*dy`. `max(0, min(1, ...))` clamps `u`
to 0–1, so `P` cannot lie beyond the segment. For example, on a segment from
`(100, 100)` to `(200, 100)`, a car at `(140, 130)` gives `u = 0.4`,
`P = (140, 100)`, and `hypot(0, 30) = 30` pixels of distance.

`atan2(dy, dx)` gives the segment's direction in radians. Subtracting it from
the car's heading gives a difference, but angles wrap at ±π: headings just
below +π and just above −π are close, not almost a full turn apart.
`atan2(sin(difference), cos(difference))` expresses the shortest signed
difference in that interval. The loop normally chooses the closest segment;
heading only breaks ties within `1e-9` pixels. The subsequent checks require
the chosen segment to be within 40 pixels and its heading error to be at most
0.9 radians (about 52°). These are joining checks, not measurements of the
whole car's clearance.

```matlab
if phase == 0
    % Select the nearest directed route segment; heading breaks ties at
    % shared waypoints. Do not join from outside the guarded corridor or
    % when the vehicle faces against the selected segment.
    best_distance = Inf; best_heading_error = Inf; best_segment = 1;
    for j = 1:25
        dx = wx(j+1)-wx(j); dy = wy(j+1)-wy(j);
        u = max(0, min(1, ((x-wx(j))*dx+(y-wy(j))*dy)/(dx*dx+dy*dy)));
        distance_to_segment = hypot(x-(wx(j)+u*dx), y-(wy(j)+u*dy));
        heading_error = abs(atan2(sin(heading-atan2(dy,dx)), cos(heading-atan2(dy,dx))));
        if distance_to_segment < best_distance - 1e-9 || ...
                (abs(distance_to_segment-best_distance) <= 1e-9 && heading_error < best_heading_error)
            best_distance = distance_to_segment; best_heading_error = heading_error; best_segment = j;
        end
    end
    % The finish and start share an endpoint. After lap reset, a car just
    % short of that endpoint is geometrically nearer the final segment;
    % reselecting it immediately reports another completed lap. Treat the
    % adapter's start/reset area as the beginning of the next traversal.
    if best_segment == 25 && hypot(x-wx(1), y-wy(1)) <= 30 && ...
            abs(atan2(sin(heading-pi), cos(heading-pi))) <= 0.5
        best_segment = 1;
    end
    if best_distance > 40 || best_heading_error > 0.9
        phase = 4;
    else
        waypoint = best_segment + 1;
        stopped = best_segment >= 13;
        phase = 1;
    end
end
```

![MATLAB Function editor after selecting a starting segment](images/05d-controller-start.png)

*The nearest aligned segment sets the initial waypoint.*

### 5.5 Handle the pause and terminal states

Append this section. Phase 2 holds zero throttle for 2,000 calls: about two
seconds at the configured 1 ms step. It then continues at waypoint 14. Phases
3 and 4 return completion or fault, respectively, without issuing a drive
command. Status 2 is still sent on the call that ends the pause; driving
continues on the next call.

```matlab
if phase == 2
    dwell_ticks = dwell_ticks + 1;
    if dwell_ticks >= 2000
        phase = 1; stopped = true; waypoint = 14;
    end
    status = 2;
    return
end
if phase == 3 || phase == 4
    status = phase;
    return
end
```

![MATLAB Function editor after the intersection pause](images/05e-controller-pause.png)

*The pause and terminal-state cases follow the start selection.*

### 5.6 Advance along the route

Append the next section. The loop advances when the tag is close to a target
or has passed it while staying near the segment. It does not skip waypoint 13
(the intersection) before the pause or waypoint 26 (the finish). The following
projection checks distance from the current segment; a deviation over 65
pixels faults. Separate distance and along-track tests trigger the mandatory
pause and completion. A controller corridor checks the tag center, not the
entire car footprint.

For each current segment, `along` is the **unclipped** version of `u`: 0 at
the previous waypoint, 1 at the target, and greater than 1 after passing it.
`lateral` is the perpendicular distance to the segment's extended line:

```text
along   = ((C - A) dot v) / (v dot v)
lateral = abs((C.x - A.x)*v.y - (C.y - A.y)*v.x) / length(v)
```

The numerator of `lateral` is a 2-D cross-product magnitude. Dividing by
`length(v) = sqrt(v.x^2 + v.y^2)` converts it to a distance in pixels. The
loop advances when the car is within 35 pixels of the waypoint, or has passed
it (`along >= 1`) while within 35 pixels of the extended line. `break` exits
the loop as soon as it cannot advance; the loop may advance through more than
one waypoint in one call, but stops before skipping the mandatory pause or
finish.

The next projection clamps `u` again and faults if the tag is over 65 pixels
from the current **finite segment**. `distance` is the straight-line distance
to the target. `along_target` is signed distance along the segment from that
target: negative before it and positive after it. For waypoint 13, the pause
starts within 30 pixels or when the car is no more than 25 pixels before the
target along the segment. At waypoint 26, the corresponding limits are 25 and
20 pixels. These thresholds are lab tuning values, not guarantees about the
car's stopping position; it can coast after a stop command.

```matlab
% Advance only when close to the current waypoint; the stop and final point
% are never skipped. Off-route detection limits the current segment error.
for k = 1:26
    if waypoint >= 26 || (waypoint == 13 && ~stopped)
        break
    end
    px = wx(waypoint)-wx(waypoint-1); py = wy(waypoint)-wy(waypoint-1);
    along = ((x-wx(waypoint-1))*px + (y-wy(waypoint-1))*py)/(px*px+py*py);
    lateral = abs((x-wx(waypoint-1))*py - (y-wy(waypoint-1))*px)/sqrt(px*px+py*py);
    if hypot(x-wx(waypoint), y-wy(waypoint)) < 35 || (along >= 1 && lateral < 35)
        waypoint = waypoint + 1;
    else
        break
    end
end
ax = wx(waypoint-1); ay = wy(waypoint-1);
bx = wx(waypoint); by = wy(waypoint);
vx = bx-ax; vy = by-ay;
u = max(0, min(1, ((x-ax)*vx+(y-ay)*vy)/(vx*vx+vy*vy)));
if hypot(x-(ax+u*vx), y-(ay+u*vy)) > 65
    phase = 4; status = 4; return
end
distance = hypot(x-wx(waypoint), y-wy(waypoint));
along_target = ((x-bx)*vx + (y-by)*vy) / sqrt(vx*vx+vy*vy);
if waypoint == 13 && ~stopped && (distance < 30 || along_target >= -25)
    phase = 2; dwell_ticks = 0; status = 2; return
end
if waypoint == 26 && (distance < 25 || along_target >= -20)
    phase = 3; status = 3; return
end
```

![MATLAB Function editor after waypoint advancement](images/05f-controller-advance.png)

*The controller advances the current waypoint and checks for the stop and finish.*

### 5.7 Look ahead and calculate steering

Append the final section, including its last `end`, which closes the function.
Start at the projected point on the current segment and walk up to 90 pixels
forward along the waypoints. Stop looking ahead at the intersection or finish.
The target's angle relative to the car gives `angle_error`; wrapping with sine
and cosine avoids a discontinuity at ±π. `wheel_angle` and the steering limit
are lab-tuned approximations, not a calibrated vehicle model. Finally, output
nominal throttle 0.20 and driving status 1. The adapter performs additional
sign conversion, scaling and safeguards before a command reaches the PiRacer.

First, `(tx, ty)` starts at `P`, the projected point. The loop spends the
90-pixel lookahead distance along successive segments. If the next waypoint is
farther away than the remaining distance, `dx/length_to_end` and
`dy/length_to_end` form a unit vector, and multiplying it by `lookahead` moves
exactly that many pixels toward the waypoint. Otherwise, the loop reaches that
waypoint, subtracts the distance traveled, and continues. It cannot look past
the intersection before the pause or past the finish.

`atan2(ty-y, tx-x)` is the direction from the car to the target. Subtract the
car heading and wrap the result to ±π to get `angle_error`: zero means the
target is directly ahead. In this image coordinate system, a positive error
points clockwise from the car's heading. For example, if the car points right
(`heading = 0`) and the target is directly below it, the target direction and
error are `π/2` radians (90°).

The next line is a **tuned steering heuristic** inspired by looking ahead:
`sin(angle_error)` gives zero for a target directly ahead, and its sign changes
on opposite sides of the heading. The denominator uses the target distance,
but never less than 35 pixels, to avoid excessive response near the target.
The constants `120`, `35`, and `0.5` were tuned for this lab; they are not
derived here from a calibrated tire or vehicle model. Dividing by `0.5`
scales the angle into a steering command, the leading minus sign follows this
controller's measured sign convention, and `max`/`min` clamp the result to
−0.8 through +0.8. For example, a zero angle error produces zero steering;
positive error produces a negative controller output before any clamp. The
adapter subsequently applies its own configured sign conversion, so do not
infer physical wheel direction from this sign alone.

`throttle = 0.20` is a nominal controller request, not a speed in meters per
second. The adapter may modify or suppress it based on its settings and
checks. The status values communicate controller state separately from these
commands.

```matlab
% Aim ahead along the route so the vehicle starts turning before a corner.
% Do not look beyond a mandatory stop or the end of the route.
lookahead = 90;
tx = ax + u*vx; ty = ay + u*vy;
last_target = 26;
if ~stopped
    last_target = 13;
end
for j = waypoint:26
    dx = wx(j)-tx; dy = wy(j)-ty;
    length_to_end = hypot(dx, dy);
    if length_to_end >= lookahead && length_to_end > 0
        tx = tx + lookahead*dx/length_to_end;
        ty = ty + lookahead*dy/length_to_end;
        break
    end
    tx = wx(j); ty = wy(j);
    lookahead = lookahead - length_to_end;
    if j >= last_target
        break
    end
end
distance_to_target = hypot(tx-x, ty-y);
angle_error = atan2(sin(atan2(ty-y, tx-x)-heading), ...
                    cos(atan2(ty-y, tx-x)-heading));
% 35 pixels approximates the PiRacer wheelbase at the tag plane. Steering
% direction follows the measured PiRacer convention: positive is right.
wheel_angle = atan2(120*sin(angle_error), max(35, distance_to_target));
steering = max(-0.8, min(0.8, -wheel_angle/0.5));
throttle = 0.20;
status = 1;
end
```

![MATLAB Function editor after steering and throttle calculations](images/05g-controller-steering.png)

*The final section calculates steering and ends the function.*

The completed function is the controller inside your model. Editing a
separate `.m` file later does not automatically update this block. These tuned
values depend on the lab camera, car and track; validate changes on a stand
and then under supervision.

## 6. Wire and configure the transmit path

1. In `DataGenerator`, add a **Signal Specification** named `PointType` with
   data type `Bus: Point` and **Require nonvirtual bus** enabled. Add a Bus
   Selector named `SelectPoint` and select `x`, `y`, `z` in that order.
   Connect `Sample_point → PointType → SelectPoint`, then connect the
   selector's `x`, `y`, and `z` to `WaypointController` inputs `x`, `y`, and
   `encoded`.
2. Add a Data Type Conversion block set to `double`. Connect `RxCounter` to
   it, then its output to the controller's `counter` input and to a Gain
   block set to `8`. Add a Sum block set to `++` and connect the Gain output
   and controller `status` output. This produces the reply's encoded `z`.
3. Add a three-input Bus Creator named `CreatePoint`. Name its input signals
   `x`, `y`, `z` in that order; connect controller `throttle` to `x`, steering
   to `y`, and the Sum output to `z`. Set its output data type to `Bus: Point`
   and configure it as a nonvirtual bus for the ROS encoder.
4. Add **ROS Encode** from `ds_roslib`, named `ROSEncode`. Set time source to
   `Real Time`, TCP off, remote ROS port `11111`, topic `scalexio/reply`, and
   package reference on with package `geometry_msgs`; leave QoS empty. Connect
   the Point bus to Encode and its Data and Size outputs to `Out` and `Size`.
   Connect a Constant `1` to the `Enable` outport.

   ![ROS Encode settings for the reply topic](images/06-ros-encode-settings.jpg)

   *ROS Encode configured for UDP port 11111, the reply topic and geometry_msgs.*

   ![Completed DataGenerator wiring](images/06c-datagenerator-complete.png)

   *The completed controller, counter encoding, Point bus and ROS encoder.*
5. Return to `Transmit`. Add Inports `Sample_point` and `RxCounter` and connect
   them to `DataGenerator`. Add a dSPACE **Data Outport** named `Data Transmit`.
   In its Signal Configuration tab, define `Data` as `uint8[40]` and
   `Bytes to Send` as a scalar `uint32`, in that order. Select the **Ports**
   node before adding each signal so both are top-level. Connect
   `DataGenerator`'s Out and Size to
   those two inputs. `Enable` may be terminated as in this protocol. A
   separately configured Data Inport named `DataTransmitStatus` can accept
   transmit status/sent-byte feedback; terminate or display its outputs.

   ![Data Outport signal list](images/06b-transmit-two-signals.png)

   *Two top-level transmit signals, with Bytes to Send selected.*

   ![Completed transmit subsystem](images/06d-transmit-complete.png)

   *DataGenerator feeds the Data Outport; its unused Enable output is terminated.*
6. Return to the top level. Connect `Receive/Sample_point` and
   `Receive/RxCounter` to the matching `Transmit` inputs. Save. Check your
   port types, dimensions and connections in the model interface editor.

   ![Completed top-level controller model](images/06e-top-level-complete.png)

   *The finished top-level connections. The two green blocks configure and
   generate the ROS interface; they do not need signal wires.*

## 7. Generate the WSL ROS package and create the GUI model

1. Create the configured WSL bridge workspace and `src` directory if absent;
   for the example `/home/hamza/scalexio_ros_ws`, run in WSL:

   ```bash
   mkdir -p /home/hamza/scalexio_ros_ws/src
   ```

2. In MATLAB, with the model `scalexio_ros` open and `Point` loaded, enter
   your WSL SSH password in Setup ROS Interface **locally**, then open/double
   click **Update ROS Interface**. It generates encoder/decoder code, deploys
   it to WSL and builds the ROS package. Watch the MATLAB diagnostics and WSL
   build output. Clear the password field immediately afterwards and save the
   model without credentials. Repeat the update whenever bus elements, types,
   dimensions, ROS topic or interface settings change. Never commit passwords.
3. Confirm the package expected by the launcher is installed. In WSL, using
   your configured bridge path:

   ```bash
   source /opt/ros/jazzy/setup.bash
   source /home/hamza/scalexio_ros_ws/install/setup.bash
   ros2 pkg prefix scalexio_ros_bridge
   ```

   If the package is missing or has another name, stop and fix the interface
   generation before proceeding. The launcher explicitly uses this name.
4. In Simulink use **Save As** to make a separate workspace-root copy named
   `scalexio_path_demo.slx`. Keep `scalexio_ros.slx` as your bridge-generation
   model. Verify the copy has the same Point bus and block settings. Run its
   **Update ROS Interface** as well, entering and then clearing the WSL
   password, so its model-specific encoder/decoder implementation is generated.
   This can generate another WSL package; the launcher must still find the
   `scalexio_ros_bridge` package from step 3. Check both updates and build logs.
5. With `scalexio_path_demo` open, build it using **Ctrl+B** or `slbuild`.
   MATLAB should produce `scalexio_path_demo.sic` in the workspace root. The
   Simulink/SIC build runs in Windows MATLAB; ROS generation and the remote
   package build run in WSL. Save without a password.
6. If the update reports `ROS_INTERFACE` version 25.2 is unavailable, retry
   from a fresh dSPACE-integrated MATLAB session. If it still fails, check the
   CodeMeter service and have the dSPACE license administrator verify the
   entitlement and version coverage. MATLAB's own `license('test',...)` is not
   a reliable test of the separate dSPACE entitlement.

## 8. Create and configure a ConfigurationDesk project

1. Open ConfigurationDesk and create a **new project** in a training project
   root. Add an application, for example `Application_001`. Set the exact
   project and application names in your selected configuration file; the GUI checks
   them. Do not overwrite an existing project.
2. Add the connected SCALEXIO using its **management** address and scan the
   hardware topology, or import the approved `.htfx` topology. During the
   training-project check, ConfigurationDesk listed the lab SCALEXIO at
   `192.168.140.10` and identified `SCALEXIO Rack (1)`. Confirm the address
   and identify the intended processing unit and Ethernet data channel with
   the maintainer; the management address differs from the data address below.
3. Add the newly built `scalexio_path_demo.sic` as the single model. Create a
   processing-unit application and a preconfigured application process for it,
   assign the intended processing unit, and check the periodic task is 1 ms.
4. Add an Ethernet Setup function and assign it to the actual Ethernet
   channel. On the example lab network, set target data IPv4
   `192.168.140.50` and subnet `255.255.255.0`; use your confirmed values.
   Add UDP Receive and UDP Transmit functions using this Ethernet setup.
   Set UDP Receive local port `5813` and a maximum receive vector of 1024
   bytes. Set UDP Transmit destination to the host data address, for example
   `192.168.140.55`, port `11111`; set the transmit maximum to 40 bytes to
   match the model's Data port.

   ![ConfigurationDesk Ethernet Setup properties](images/07-configurationdesk-ethernet.png)

   *In this intermediate training project, Ethernet Setup is selected and the
   target IP address and subnet mask are visible in Properties. The model and
   UDP functions have not yet been connected in this image.*

   Under **Electrical Interface → Hardware Assignment**, select the confirmed
   channel set and Ethernet controller. This lab's test used **SCALEXIO
   Processing Unit (1) → Ethernet Adapter 1 (Onboard)** and `Eth0_1`.
   Confirm the physical connection before applying those values elsewhere.

   ![Ethernet hardware assignment](images/07b-ethernet-assignment.png)

   *The onboard adapter and Eth0_1 controller selected for the data network.*

   For each UDP block, choose the Ethernet Setup block in its **UDP on
   Ethernet** property. For Receive, set **Vector size** to `1024` and **Local
   port** to `5813`. For Transmit, set **Maximum vector size** to `40`,
   **Destination IP address** to the host data address, and **Destination
   port** to `11111`.

   ![UDP Receive properties in the training project](images/08-configurationdesk-udp-receive.png)

   *The receive port and its Ethernet provider have been set.*

   ![UDP Transmit properties in the training project](images/09-configurationdesk-udp-transmit.png)

   *The destination and maximum transmit size are set. In this image the
   model has also been added and mapped.*
5. Open **Signal Chain** at the bottom of ConfigurationDesk. Add the model
   port blocks and UDP function blocks to the view, then connect the arrow
   endpoints for each pair. Connect UDP Receive's `Data Vector` to `DataReceive`
   `Data`; connect `Received Bytes`, `Status`, `Source IP Address`, and
   `Source Port` to the same-named model ports. Connect the model's
   `Data Transmit` `Data` to UDP Transmit `Data Vector`, and `Bytes to Send`
   to `Vector Size`. If you created the optional transmit-status input,
   connect its corresponding outputs. Resolve any channel or task conflicts.

   ![Model port blocks mapped to UDP functions](images/10-configurationdesk-mapped.png)

   *The UDP Receive and UDP Transmit functions appear under their corresponding
   model port blocks in Model-Function Mapping.*

   ![Completed UDP signal chain](images/10b-signal-chain.png)

   *The completed training signal chain, showing all five receive mappings
   and both transmit mappings.*
6. Save the project and verify there are no configuration conflicts. Coordinate
   with the target operator and back up existing work before building,
   downloading and starting the application; downloading replaces the target's
   running application. Verify its state is Running.

## 9. Create the matching route guard and test before driving

The track adapter and GUI read a JSON route independently of your chart. Make
the points match the `wx`/`wy` arrays you typed. In the PowerShell window you
will use to start the demo, set `CAVS_ROUTE_FILE` to a new file in your
training workspace. Replace the example path below with your own. Then create
the file; the command refuses to overwrite one that already exists:

```powershell
$env:CAVS_ROUTE_FILE = 'C:\Training\candidate_route.json'
@'
import json, os
from pathlib import Path
wx = [400,300,240,190,160,150,150,155,165,185,215,250,290,350,420,490,560,600,625,645,660,665,650,610,550,400]
wy = [70,70,78,108,155,220,300,330,350,365,375,375,375,375,375,375,375,375,355,325,300,220,140,90,70,70]
route = {'frame':'camera_image_pixels', 'image_width':816, 'image_height':818,
         'stop_waypoint':12, 'points':list(map(list, zip(wx, wy)))}
with Path(os.environ['CAVS_ROUTE_FILE']).open('x', encoding='utf-8') as f:
    json.dump(route, f, indent=2)
'@ | python -
```

The JSON index 12 is MATLAB waypoint 13 because Python/JSON arrays are
zero-based. Both the launcher and GUI inherit `CAVS_ROUTE_FILE` from this
PowerShell window. Changing the JSON does not change the MATLAB Function
block, and vice versa. Without the override, the lab's reference route is used.

Before hardware, check your own function offline:

1. In MATLAB choose **New → Function** and save a separate training file as
   `waypoint_control.m`. Paste the code you typed into the Function block.
   Change **only** its first line to:

   ```matlab
   function [throttle, steering, status] = waypoint_control(x, y, encoded, counter)
   ```

   Set Current Folder to the folder containing that file. This copy is a test
   artifact; later edits to it do not update the Simulink block.
2. Run these checks in the Command Window:

   ```matlab
   % Valid start: facing left, armed, with a new input counter.
   clear waypoint_control
   [t, s, status] = waypoint_control(400, 70, pi + 10, 1);
   assert(status == 1 && t > 0)

   % Intersection: heading right and armed; it must pause.
   clear waypoint_control
   [t, s, status] = waypoint_control(290, 375, 10, 1);
   assert(status == 2 && t == 0)

   % A counter that stops changing must fault and command zero.
   clear waypoint_control
   for k = 1:402
       [t, s, status] = waypoint_control(400, 70, pi + 10, 1);
   end
   assert(status == 4 && t == 0 && s == 0)

   % With no +10 run flag, the controller must be disarmed.
   clear waypoint_control
   [t, s, status] = waypoint_control(400, 70, pi, 2);
   assert(status == 0 && t == 0 && s == 0)
   disp('PASS: start, dwell, stale counter and disarmed')
   ```

   `clear waypoint_control` resets its persistent state between cases. These
   checks exercise the separate function with synthetic values; they do not
   verify the Simulink wiring, a real car or the target. Also verify all model
   ports are connected and Ctrl+B builds your own model successfully.

## 10. Start the visualizer, load, and run

1. Place the charged car on a secure stand, wheels clear, with tag 5 visible.
   Keep the track clear, open your ConfigurationDesk project/application, and
   connect the camera, car Wi-Fi and SCALEXIO Ethernet. At `CAVS-Lab` in
   PowerShell start the prepared car subscriber:

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\resume_trim_services.ps1
   ```

   Enter the car password in the local prompt. Confirm
   `cavs-drive-windows-discovery` is running. The adapter starts disarmed.
2. Run `powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\preflight.ps1`.
   Resolve `[NEED]` items and verify the WSL target route; if it needs changing,
   consult the maintainer and the route instructions in
   [START_HERE](../START_HERE.md#6-daily-startup).
3. Run `powershell -NoProfile -ExecutionPolicy Bypass -File .\start_demo.ps1`.
   It starts Windows discovery, the WSL bridge and disarmed adapter, the
   camera publisher, and the GUI. Confirm the preview updates, the tag is
   detected, and the red arrow points toward the car's actual front.
4. Click **Choose model…**, select the `scalexio_path_demo.slx` you created,
   and click **Build and load**. Expand **Show build log**. The GUI builds a
   SIC, backs up the open ConfigurationDesk project, replaces its single
   model, builds/downloads/starts the target, restores the WSL route and checks
   a disarmed heartbeat. It checks the selected model's dSPACE transport signal
   definitions against the expected interface. A heartbeat is not evidence of
   motion.

   ![Visualizer after loading the training controller](images/11-gui-controller-loaded.png)

   *The model is loaded, the build log reports a disarmed heartbeat, and the
   camera preview shows tag 5. The Run controller and Stop buttons are below
   the log.*
5. With the stand secure and an operator watching, click **Run controller**.
   Confirm the wheels turn in the intended forward direction; press **Stop**
   and confirm they stop and steering returns to its trimmed center. If they
   do not, stop and investigate. Do not assume a received command means the
   physical wheels moved.
6. Only after the stand test, place the car on the route, facing its direction
   of travel, clear the full track and keep the Stop button and physical cutoff
   ready. Run under supervision. Observe forward travel, an intersection
   pause, resumption, and continued laps. Press Stop and verify the car comes
   to a complete stop. It can coast; the route guard does not guarantee that
   the whole car stays within the track.

When finished, stop and disarm the car, close the GUI, and stop the car
subscriber separately if no longer needed. Closing the combined GUI launcher
stops its own discovery, camera, adapter and bridge processes. Check the log
directory printed by the launcher if startup fails.

The offline check validates only the cases you exercised; a successful build
does not prove communication; a heartbeat does not prove wheel movement; and a
single successful drive does not guarantee future runs. Recheck if the camera,
tag, track, car, network or target configuration changes.
