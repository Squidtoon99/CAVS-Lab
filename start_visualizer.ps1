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
$env:CAVS_VEHICLE_ID = [string]$CavsConfig.vehicle_id
$env:FASTRTPS_DEFAULT_PROFILES_FILE = Initialize-CavsDdsProfile
. (Resolve-CavsPath $CavsConfig.windows_ros_setup)
. (Resolve-CavsPath $CavsConfig.windows_interface_setup)
$env:PYTHONPATH = (Join-Path $repo 'src/gui_visualizer') + ';' + $env:PYTHONPATH
python -m gui_visualizer.main
