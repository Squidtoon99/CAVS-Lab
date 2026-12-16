$ErrorActionPreference = 'Stop'
. (Join-Path (Split-Path $PSScriptRoot -Parent) 'lab_config.ps1')
$setup = ConvertTo-CavsBashLiteral ($CavsConfig.wsl_bridge_workspace.TrimEnd('/') + '/install/setup.bash')
$discovery = ConvertTo-CavsBashLiteral "127.0.0.1:$($CavsConfig.round_trip_discovery_port)"
$command = "set -e; source /opt/ros/jazzy/setup.bash; source $setup; export ROS_DISCOVERY_SERVER=$discovery; unset FASTRTPS_DEFAULT_PROFILES_FILE; exec ros2 launch scalexio_ros_bridge scalexio_ros_bridge_start_all.py"
if ($env:CAVS_SESSION_ID -match '^[a-f0-9]{32}$') { $command = 'echo $$ > /tmp/cavs-' + $env:CAVS_SESSION_ID + '-echo.pid; ' + $command }
Invoke-CavsWslBash $command
exit $LASTEXITCODE
