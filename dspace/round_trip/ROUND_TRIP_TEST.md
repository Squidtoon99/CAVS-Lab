# Start and verify the SCALEXIO ROS round-trip test

> This exact-match test requires the echo model packaged as `dspace/round_trip/scalexio_ros.slx`. The currently deployed PiRacer application uses different reply values. Replacing the running SCALEXIO application requires coordination with the operator; see the rebuild section. After the test, restore the loop controller described in [the demo guide](../../docs/LOOPED_PATH_DEMO_GUIDE.md).

With the echo application already built, downloaded and running, the WSL route
set up, and the loop demo's bridge and adapter stopped, the configurable
launcher can run the test from the repository root:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\run_round_trip.ps1
```

It starts its own loopback discovery server and WSL bridge, sends five Points,
and stops its processes. It prints the log directory. This convenience launcher
has not yet been validated against the physical echo application; the original
three-window procedure and its earlier hardware result are documented below.
It does not switch or download target applications. The loopback discovery
path assumes WSL networking can reach the Windows loopback endpoint.

This guide starts the already deployed SCALEXIO application, the ROS bridge in WSL, and the sample publisher on Windows. The sample sends `geometry_msgs/msg/Point` messages to `/scalexio/sample`. The Simulink model echoes each Point through the SCALEXIO target, and the bridge publishes it on `/scalexio/reply`.

## System settings

| Part | Setting |
| --- | --- |
| Windows ROS | ROS 2 Jazzy at `C:\pixi_ws\ros2-windows`, launched through `C:\pixi_ws\pixi.toml` |
| WSL ROS | Ubuntu 24.04, ROS 2 Jazzy, account `hamza` |
| WSL bridge workspace | `/home/hamza/scalexio_ros_ws` |
| SCALEXIO data address | `192.168.140.50` |
| Windows SCALEXIO data NIC | `192.168.140.55` (`Ethernet`) |
| WSL SCALEXIO data interface | `eth0`, `192.168.140.55` |
| ROS discovery | Fast DDS Discovery Server on Windows at `127.0.0.1:11811` |
| Input topic | `/scalexio/sample` (`geometry_msgs/msg/Point`) |
| Reply topic | `/scalexio/reply` (`geometry_msgs/msg/Point`) |
| UDP to SCALEXIO | `192.168.140.50:5813` |
| UDP reply receiver | WSL port `11111` |

Wi-Fi provides the host's regular network connection. Keep the dedicated Ethernet connection to the SCALEXIO plugged in; Wi-Fi does not replace that link. If WSL restarts or network interfaces change, recheck the route in step 2 before testing.

## Start from a fresh session

Use three PowerShell windows. Keep the first two open while the test runs.

### 1. Confirm the SCALEXIO application is running

Open ConfigurationDesk and connect to the SCALEXIO. The deployed application should be `Application_001`, built from the packaged echo model, and in the **Running** state. If it is stopped, start it from ConfigurationDesk. Do not download or replace the application for a normal test.

Confirm Windows can reach the target data address:

```powershell
Test-Connection 192.168.140.50 -Count 2
```

Replies from `192.168.140.50` indicate the target data link is reachable. The host should have `192.168.140.55` on the Ethernet interface connected to SCALEXIO.

### 2. Confirm WSL routes target traffic over the SCALEXIO data link

Run:

```powershell
wsl -d Ubuntu-24.04 -u root -- ip route get 192.168.140.50
```

The route should show `dev eth0 src 192.168.140.55`. If it selects `eth2` (the management interface) or another interface, set the target host route:

```powershell
wsl -d Ubuntu-24.04 -u root -- ip route replace 192.168.140.50/32 dev eth0 src 192.168.140.55
```

Then confirm it:

```powershell
wsl -d Ubuntu-24.04 -u root -- ip route get 192.168.140.50
wsl -d Ubuntu-24.04 -- ping -c 2 192.168.140.50
```

The explicit route can be lost when WSL restarts or the network changes. It changed back to `eth2` during the successful recovery even though the target could still send replies. Recheck it after deployment and whenever the test times out, and reapply it whenever the route does not select `eth0` with source `192.168.140.55`.

### 3. Start the Windows Fast DDS Discovery Server

In PowerShell window 1, run:

```powershell
pixi run --manifest-path C:/pixi_ws/pixi.toml --no-install powershell.exe -NoProfile -Command '. C:/pixi_ws/ros2-windows/local_setup.ps1; fastdds discovery -i 0 -l 127.0.0.1 -p 11811'
```

Leave this window open. It provides discovery between ROS running on Windows and ROS running in WSL.

### 4. Start the ROS bridge in WSL

In PowerShell window 2, run:

```powershell
wsl -d Ubuntu-24.04 -- bash -c 'source /opt/ros/jazzy/setup.bash; source /home/hamza/scalexio_ros_ws/install/setup.bash; export ROS_DISCOVERY_SERVER=127.0.0.1:11811; exec ros2 launch scalexio_ros_bridge scalexio_ros_bridge_start_all.py'
```

Leave this window open. Wait for both bridge nodes to start. The ROSDecode transmitter sends `/scalexio/sample` data to the target at UDP port `5813`; the ROSEncode receiver listens for target replies on UDP port `11111` and publishes `/scalexio/reply`.

Only one bridge launch can run at a time because it owns UDP port `11111`. If startup reports `Binding socket failed`, stop the old bridge launch with **Ctrl+C** in its window, then start one bridge launch again. If closing the Windows window leaves the WSL process running, identify the owner with `wsl -d Ubuntu-24.04 -u hamza -- ss -lunp` and stop the old bridge launch before retrying. After autodeployment rebuilds the package, restart the bridge so it runs the newly installed executables.

### 5. Run the sample publisher and check each reply

In PowerShell window 3, run:

```powershell
pixi run --manifest-path C:/pixi_ws/pixi.toml --no-install powershell.exe -NoProfile -ExecutionPolicy Bypass -Command '$env:ROS_DISCOVERY_SERVER="127.0.0.1:11811"; . C:/pixi_ws/ros2-windows/local_setup.ps1; python C:/Users/zxw240006/Desktop/ros_dspace_communication/CAVS-Lab/dspace/round_trip/windows_sample.py --count 5 --timeout 15'
```

The sample waits for the ROS endpoints, sends five Points with distinct values, and waits for the matching reply to each one. A successful test exits with code `0` and prints five lines in this form:

```text
Windows sent (12.0, 6.0, -12.0), SCALEXIO replied (12.0, 6.0, -12.0)
```

The actual numbers vary from run to run. For every line, all three SCALEXIO reply values must exactly match the corresponding Windows sent values. Five matching lines and exit code `0` confirm the complete Windows → ROS → WSL bridge → SCALEXIO → WSL bridge → ROS → Windows round trip. A timeout, missing endpoint, nonzero exit code, missing line, or mismatched value means the test did not pass.

### 6. Optionally inspect the reply topic

With the discovery server and bridge running, open another PowerShell window and run:

```powershell
pixi run --manifest-path C:/pixi_ws/pixi.toml --no-install powershell.exe -NoProfile -ExecutionPolicy Bypass -Command '$env:ROS_DISCOVERY_SERVER="127.0.0.1:11811"; . C:/pixi_ws/ros2-windows/local_setup.ps1; ros2 topic echo /scalexio/reply geometry_msgs/msg/Point'
```

Run the sample in another window. The echoed `x`, `y`, and `z` fields should match the sample's sent values. Stop the topic echo with **Ctrl+C**.

## Stop the test

Stop the Windows sample when it completes. Stop the bridge and discovery server with **Ctrl+C** in their respective windows. Leave the SCALEXIO application running if you plan to repeat the test soon.

## Troubleshooting

| Symptom | Action |
| --- | --- |
| Windows cannot ping `192.168.140.50` | Check that the SCALEXIO data cable is connected and the Windows SCALEXIO Ethernet NIC still has `192.168.140.55`. Wi-Fi connectivity alone does not provide the target data link. |
| WSL route chooses the wrong interface | Reapply the host route in step 2, then verify `ip route get` shows `dev eth0 src 192.168.140.55`. |
| `Missing ROS bridge endpoint` | Confirm the discovery server and WSL bridge are running. The bridge and the Windows test command must both use `ROS_DISCOVERY_SERVER=127.0.0.1:11811`. |
| Test times out waiting for a reply | Confirm ConfigurationDesk shows `Application_001` running, verify the target ping and WSL route, and check both bridge processes are still running. |
| Replies are `(0, 0, 0)` | Check that the current application is loaded and running, then check the WSL target route. During recovery the target sent zero replies while WSL was sending input over `eth2`; restoring the route to `eth0` fixed the round trip. Zero replies alone do not identify the cause. |
| WSL reports `Binding socket failed` on port `11111` | Stop any earlier bridge launch with **Ctrl+C**. Start only one bridge launch. |
| Test worked before Wi-Fi or WSL restart but fails now | Keep the SCALEXIO Ethernet link connected, recheck Windows reachability and WSL route, and restart the discovery server and bridge if they exited. |

## Rebuild after changing the model or ROS interface

No rebuild is needed for the normal test above. After changing the model or ROS interface:

1. Start a fresh MATLAB R2024b session with dSPACE 2025-B integration. The startup output should list `ROS_INTERFACE` 25.2 as `okay`. Open `CAVS-Lab/dspace/round_trip` in MATLAB and run `deploy_ros_bridge`. Enter the `hamza` password in the local dialog. The script loads the `Point` bus into MATLAB's base workspace for the dSPACE updater and clears the password from the model after the update.
2. Confirm MATLAB reports **ROS Manager finished** and inspect `/home/hamza/scalexio_ros_ws/log/latest_build/logger_all.log` for a successful build. The ROS package is transferred and built in WSL by autodeployment. The Simulink target build in the next step runs in MATLAB on Windows.
3. Build `scalexio_ros` with **Ctrl+B**. Confirm that `scalexio_ros.sic` has a newer modification time than the saved model. In ConfigurationDesk, replace the `scalexio_ros` model with that SIC, build `Application_001`, download it to SCALEXIO, and start it.
4. Restart the WSL bridge to load the newly built package, recheck the WSL route in step 2, and run the five-message test.

The last successful recovery built the WSL ROS package, generated a new SIC, rebuilt and downloaded `Application_001`, and returned five exact matches on December 11, 2026. Simulink reported dangling-line and disabled or parameterized library-link warnings during the build; the test passed with those warnings present.

### ROS Interface license error

The reported error named **ROS Interface Blockset**, feature `ROS_INTERFACE`, version 25.2. The successful recovery used a fresh MATLAB session with dSPACE integration initialized. Its startup listed the blockset as `okay`, and the subsequent ROS interface update and WSL build completed without the license error. The precise cause of the earlier popup was not established; a successful startup status alone does not prove checkout until the update runs.

MATLAB's `license('test','ROS_INTERFACE')` checks MathWorks licensing and is not a reliable test of the dSPACE CodeMeter entitlement. To inspect local CodeMeter entries and their availability, run:

```powershell
& 'C:\Program Files (x86)\CodeMeter\Runtime\bin\cmu32.exe' --list-network --productcode 1344 --show-expiration
```

During recovery, CodeMeter showed one expired ROS Interface entry and another available entry; dSPACE then completed the update in the fresh session. This listing does not by itself prove that a particular entitlement covers the installed release. If the error returns, confirm the CodeMeter service is running and use dSPACE Installation Manager to check the activated ROS Interface license and its version coverage. Under **Licensing → License Administration → License Update → Local access**, no update was offered on this host. If the necessary entitlement is absent or its coverage is unclear, ask the dSPACE license administrator to verify the container and license source. dSPACE license activation requires the appropriate ticket; keep ticket IDs and passwords out of chat.

### Update and build errors found during recovery

- **No bus connected to ROSEncode:** The updater reads bus objects from the MATLAB base workspace. `deploy_ros_bridge` loads `Point` there. The model also specifies `Bus: Point` as a nonvirtual bus before its Bus Selector and Bus Creator; changing this path can prevent the updater from identifying the bus. If the target build reports a virtual/nonvirtual bus mismatch, check the signal specification's **Require nonvirtual bus** setting.
- **Cannot open `dsa_gen_tx_ROSEncode_sfun.mexw64`: permission denied:** Another MATLAB session can have a generated MEX file loaded. Close unused MATLAB sessions or clear the generated MEX functions in the session using them, then rerun the update. Save any work in those sessions first.
- **Old application still produces zeros or constant values:** Confirm the new SIC was built from the saved model, replaced in ConfigurationDesk, and downloaded and started on the target. A successful ROS package build alone does not update the SCALEXIO application.
