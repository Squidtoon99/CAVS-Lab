$ErrorActionPreference = 'Stop'
$repo = $PSScriptRoot
. (Join-Path $repo 'scripts/lab_config.ps1')
$lab = Split-Path $repo -Parent
if (-not $env:CAVS_PIXI_ACTIVE) {
    $env:CAVS_PIXI_ACTIVE = '1'
    & pixi run --manifest-path (Resolve-CavsPath $CavsConfig.pixi_manifest) powershell -NoProfile -ExecutionPolicy Bypass -File $PSCommandPath
    exit $LASTEXITCODE
}
$env:ROS_DISCOVERY_SERVER = "$($CavsConfig.wifi_address):$($CavsConfig.discovery_port)"
$env:FASTRTPS_DEFAULT_PROFILES_FILE = Initialize-CavsDdsProfile
. (Resolve-CavsPath $CavsConfig.windows_ros_setup)
. (Resolve-CavsPath $CavsConfig.windows_interface_setup)
$env:PYTHONPATH = (Join-Path $repo 'src/ips_publisher') + ';' + $env:PYTHONPATH
$vehicleCount = [Math]::Max(20, [int]$CavsConfig.vehicle_id + 1)
$rosArgs = @(
    '--ros-args'
    '-p', "system.number_vehicles:=$vehicleCount"
    '-p', "system.tag_front_edge:=$($CavsConfig.camera_front_edge)"
    '-p', "system.target_tag_id:=$($CavsConfig.vehicle_id)"
    '-p', "camera.exposure:=$($CavsConfig.camera_exposure_us)"
    '-p', "camera.gain:=$($CavsConfig.camera_gain_db)"
    '-p', 'apriltag.fallback_sharpen_strength:=2.0'
)
python -u -m ips_publisher.publisher @rosArgs
