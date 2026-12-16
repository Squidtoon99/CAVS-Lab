# Set up and run the SCALEXIO / PiRacer demo

This is the starting point for a new lab operator. It covers first-time
installation and normal startup. The supplied settings describe the December
2026 lab; edit them for your host, network and car. The camera route and
steering/motor settings are calibrated to that physical setup and must be
checked again if hardware, the camera or the track changes.

For a guided introduction to creating a model and ConfigurationDesk project,
see the [new member tutorial](docs/NEW_MEMBER_TUTORIAL.md).

The code and models are in this repository. The dSPACE-generated ROS bridge,
Windows and WSL build outputs, and the ConfigurationDesk project are generated
or installed separately. The setup scripts do not install vendor software,
change firewall rules, deploy to SCALEXIO, or start the PiRacer motor.

The new bootstrap, launch and cleanup paths have been exercised with isolated
builds or mock processes. A complete clean-machine installation, new car image,
and supervised hardware run using these new launchers remain to be verified.

## 1. Install prerequisites once

On Windows install Git, Pixi, Visual Studio 2022 C++ build tools, Basler pylon
and its camera driver, MATLAB R2024b, dSPACE RCPHIL / ConfigurationDesk 2025-B,
and the licensed dSPACE Interface Blockset for ROS. Install ROS 2 Jazzy for
Windows and its Pixi environment using the [ROS Windows installation guide](https://docs.ros.org/en/jazzy/Installation/Windows-Install-Binary.html).
The example configuration expects that environment at `C:/pixi_ws`; point the
configuration at your installation if it differs. The tested Pixi environment
also has `pypylon`, `pupil-apriltags`, `pywin32`, OpenCV and PyQt5. For example,
install the missing Python packages in that environment, not system Python:

```powershell
pixi run --manifest-path C:/pixi_ws/pixi.toml python -m pip install pypylon pupil-apriltags pywin32
```

In WSL install Ubuntu 24.04, ROS 2 Jazzy and `colcon`; use the [ROS Ubuntu
installation guide](https://docs.ros.org/en/jazzy/Installation/Ubuntu-Install-Debs.html).
The WSL account needs SSH access for dSPACE autodeployment. Set up the lab's
WSL networking and firewall so it can reach both the PiRacer and SCALEXIO.
Do not assume an Ethernet interface name or DHCP address is unchanged.
For example, install `openssh-server` in Ubuntu, start its `ssh` service and
verify SSH login to the configured WSL address before running the dSPACE
updater. Use a local password prompt, and follow your lab's firewall policy.

```bash
sudo apt update
sudo apt install python3-colcon-common-extensions openssh-server
sudo service ssh start
```

On the PiRacer install Docker, enable I²C, and ensure the operator can use
Docker and `/dev/i2c-1`. Installations and system/network changes may require
the lab administrator. Keep the car on a stand with the wheels clear during
initial hardware checks.

## 2. Clone and configure

Clone this repository on the Windows host and open PowerShell in the clone:

```powershell
git clone <repository-url> CAVS-Lab
cd CAVS-Lab
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup_workspace.ps1
```

The first run creates the ignored `config/lab.local.json` from
`config/lab.example.json` and stops. Edit the local file: in particular check
the ROS/Pixi paths, WSL distribution and account, WSL workspace paths, car and
Wi-Fi addresses, SCALEXIO address/interface, ConfigurationDesk project and
application, and tag ID. These settings contain no passwords. The launchers
generate a Fast DDS profile from `wifi_address`; do not edit the generated
profile. The route geometry and gains remain specific to the demonstrated lab.
To inspect addresses, use `Get-NetIPAddress -AddressFamily IPv4` on Windows
and `wsl -d <distribution> -- ip -br address` for WSL; confirm the PiRacer's
address on the car or with the lab administrator.
Stop existing demo processes before changing settings or starting another
configuration; concurrently running instances can contend for the camera and
ROS/UDP endpoints.

Then run:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup_workspace.ps1 -BuildWsl
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\build_windows_interfaces.ps1
```

The first command copies the reference model and bus into the **parent** of
the clone if absent, and builds the WSL interface and controller packages. It
refuses to replace an existing WSL source directory, and warns rather than
overwriting different existing model files. Back up and resolve those files
deliberately if you want to replace them. The second command builds the Windows
ROS message package in the configured Windows interface workspace. Both require
the prerequisites above; neither downloads the controller to SCALEXIO.

## 3. Prepare the PiRacer containers once

Get this repository onto the PiRacer, for example by cloning it there. On the
PiRacer, from that clone, run the following with values from `lab.local.json`:

```bash
bash scripts/car/provision.sh WINDOWS_IPV4 VEHICLE_ID STEERING_TRIM DISCOVERY_PORT MAX_THROTTLE
```

For the previously tested car the ID, trim, port and throttle limit were `5`,
`0.15`, `11812` and `0.40`; the same values appear in the example config. The
script builds the supplied ROS Jazzy Docker image, builds the two
ROS packages and **creates but does not start** the hardware subscriber.
`WINDOWS_IPV4` must match `wifi_address` in the Windows configuration; the
Windows host runs the discovery server. The script refuses to replace an
existing installation or container. This new provisioning path has not yet been verified on a fresh
PiRacer; verify the image, I²C access, ID, trim, throttle direction and neutral
on a stand before driving. The trim and motor direction are specific to the car.
For an existing lab car, preserve its current driver and prepare a stopped
copy using the Windows discovery address (from PowerShell in the clone):

```powershell
Get-Content -Raw .\scripts\car\prepare_windows_discovery.py | ssh piracer@CAR_IPV4 "python3 - WINDOWS_IPV4 DISCOVERY_PORT"
```

Replace the placeholders with configured values and enter the password locally.
The original `cavs-drive-trim-test` remains unchanged. The helper refuses to
overwrite an existing new container. If the Windows Wi-Fi address changes, the
new container must be recreated with the new address before running the demo;
stop and remove only `cavs-drive-windows-discovery`, then repeat the preparation.
Keep the car disarmed during this change.

## 4. Generate the dSPACE bridge and initial SIC once

In MATLAB, start with dSPACE 2025-B integration initialized. The startup list
should include `ROS_INTERFACE` 25.2; the [round-trip guide](dspace/round_trip/ROUND_TRIP_TEST.md)
has the license troubleshooting steps. In the workspace-root
`scalexio_path_demo.slx`, open **Setup ROS Interface** and verify that ROS Jazzy,
remote autodeployment, WSL user, SCALEXIO host address and WSL bridge workspace
match `lab.local.json`. The helper checks these fields but does not silently
change a model for a new machine.

In MATLAB, set the current folder to this clone and run:

```matlab
addpath(fullfile(pwd, 'dspace', 'full_loop'));
deploy_loop_bridge;       % enter the WSL password in the local dialog
build_first_controller;  % creates scalexio_path_demo.sic in the parent workspace
```

The dSPACE updater generates the ROS interface and autodeploys/builds its ROS
package in WSL. The SIC model build runs in Windows MATLAB. Do not save the WSL
password in the model or repository. Confirm the updater and WSL build succeeded;
the GUI does not regenerate a changed ROS interface automatically.

## 5. Set up ConfigurationDesk once

The fastest route is to restore a known-good **ScalexioRoundTrip** project
backup from the lab administrator using ConfigurationDesk's project restore
function, then reconnect its platform to the actual SCALEXIO. The backup is
machine- and hardware-specific and is not in this repository. Keep your own
backup outside the repository before making changes.

If no backup exists, create a project and application with the configured names,
register/scan the connected SCALEXIO platform, add the generated SIC as the
single model, and create/assign its application process to the appropriate
processing unit. Build, download and start the application using
ConfigurationDesk; verify the platform and network configuration with the lab
administrator. The exact hardware topology is lab-specific, and this clean
project creation path has not yet been tested end to end. The GUI expects the
configured project/application to be open and exactly one model in its topology.

## 6. Daily startup

1. Power the PiRacer and SCALEXIO, connect the camera and networks, put tag 5
   (or your configured tag) in view, and open the configured ConfigurationDesk
   project/application. Start the car containers with:

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\resume_trim_services.ps1
   ```

   Enter the car SSH password locally if asked. The containers must already
   exist. Verify `cavs-drive-windows-discovery` is running. This stops the old car
   discovery and competing subscribers, then starts the hardware subscriber; the
   adapter remains disarmed until a controller run is requested.
2. Run `powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\preflight.ps1`.
   Resolve any `[NEED]` item. The check does not command the car, open the
   camera, verify the dSPACE license, or prove the car containers are running.
   `-Offline` skips reachability and routing checks for installation work. If
   the SCALEXIO route is wrong, first verify the configured source address and
   interface exist in WSL, then run
   `powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\restore_route.ps1`
   and repeat preflight. This explicitly changes the WSL host route.
3. With the track clear and a person at the power cutoff, run:

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\start_demo.ps1
   ```

   It starts the Windows discovery server, bridge, disarmed adapter, camera
   and GUI, and prints the log directory. It refuses to start a duplicate session. Closing the GUI stops
   the processes started by that command; stop the car subscriber separately
   when they are no longer needed.
4. In the GUI select the workspace-root `scalexio_path_demo.slx`, click **Build
   and load**, and wait for the disarmed heartbeat. Check the tag, heading and
   route. Place the car on the route facing the direction of travel and click
   **Run controller**. Watch continuously; Stop and the physical cutoff must be
   available. Close the GUI only after confirming the car has stopped.

For details, recovery behavior and limitations see the [loop demo guide](docs/LOOPED_PATH_DEMO_GUIDE.md).
For the separate Point echo test, see [round-trip connectivity](dspace/round_trip/ROUND_TRIP_TEST.md).
The echo and loop models replace each other on SCALEXIO; changing the target
application requires an intentional ConfigurationDesk build/download.

For independent diagnostics, run the following to keep the Windows discovery
server in the current window:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\launch\start_discovery.ps1
```

Stop it before starting `start_demo.ps1`, which starts and owns its server. The round-trip test uses its own separate loopback server and port.
