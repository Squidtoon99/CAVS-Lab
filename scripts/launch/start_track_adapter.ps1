$ErrorActionPreference = 'Stop'
. (Join-Path (Split-Path $PSScriptRoot -Parent) 'lab_config.ps1')
$profile = ConvertTo-CavsBashLiteral (ConvertTo-CavsWslPath (Initialize-CavsDdsProfile))
$routePath = if ($env:CAVS_ROUTE_FILE) { $env:CAVS_ROUTE_FILE } else { Join-Path $CavsRepo 'config/candidate_route.json' }
if (-not (Test-Path -LiteralPath $routePath -PathType Leaf)) { throw "Route file not found: $routePath" }
$route = ConvertTo-CavsBashLiteral (ConvertTo-CavsWslPath (Resolve-Path -LiteralPath $routePath).Path)
$setup = ConvertTo-CavsBashLiteral ($CavsConfig.wsl_control_workspace.TrimEnd('/') + '/install/setup.bash')
$executable = ConvertTo-CavsBashLiteral ($CavsConfig.wsl_control_workspace.TrimEnd('/') + '/install/piracer_control/lib/piracer_control/track_adapter')
$discovery = ConvertTo-CavsBashLiteral "$($CavsConfig.wifi_address):$($CavsConfig.discovery_port)"
$id = [int]$CavsConfig.vehicle_id
$parameters = @(
    "vehicle_id:=$id"
    'drive_throttle_sign:=-1'
    'drive_steering_sign:=-1'
    'drive_throttle_gain:=2.0'
    'esc_reverse_prime:=true'
    'drive_duty_cycle:=1.0'
    'drive_sustain_ratio:=0.875'
    'speed_limit_pixels_per_second:=40.0'
    'freshness_seconds:=0.2'
    'maximum_run_seconds:=0.0'
    'repeat_laps:=true'
    "route_guard_file:=$route"
)
$arguments = ($parameters | ForEach-Object { "-p $_" }) -join ' '
$command = @(
    'set -e'
    'source /opt/ros/jazzy/setup.bash'
    "source $setup"
    "export ROS_DISCOVERY_SERVER=$discovery FASTRTPS_DEFAULT_PROFILES_FILE=$profile"
    "exec $executable --ros-args $arguments"
) -join '; '
if ($env:CAVS_SESSION_ID -match '^[a-f0-9]{32}$') { $command = 'echo $$ > /tmp/cavs-' + $env:CAVS_SESSION_ID + '-adapter.pid; ' + $command }
Invoke-CavsWslBash $command
exit $LASTEXITCODE
