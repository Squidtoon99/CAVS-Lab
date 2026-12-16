$ErrorActionPreference = 'Stop'
. (Join-Path (Split-Path $PSScriptRoot -Parent) 'lab_config.ps1')
$profile = ConvertTo-CavsBashLiteral (ConvertTo-CavsWslPath (Initialize-CavsDdsProfile))
$setup = ConvertTo-CavsBashLiteral ($CavsConfig.wsl_bridge_workspace.TrimEnd('/') + '/install/setup.bash')
$discovery = ConvertTo-CavsBashLiteral "$($CavsConfig.wifi_address):$($CavsConfig.discovery_port)"
$command = "set -e; source /opt/ros/jazzy/setup.bash; source $setup; export ROS_DISCOVERY_SERVER=$discovery FASTRTPS_DEFAULT_PROFILES_FILE=$profile; exec ros2 launch scalexio_ros_bridge scalexio_ros_bridge_start_all.py"
if ($env:CAVS_SESSION_ID -match '^[a-f0-9]{32}$') { $command = 'echo $$ > /tmp/cavs-' + $env:CAVS_SESSION_ID + '-bridge.pid; ' + $command }
Invoke-CavsWslBash $command
exit $LASTEXITCODE
