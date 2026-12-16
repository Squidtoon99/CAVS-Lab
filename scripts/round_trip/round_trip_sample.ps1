$ErrorActionPreference = 'Stop'
. (Join-Path (Split-Path $PSScriptRoot -Parent) 'lab_config.ps1')
if (-not $env:CAVS_PIXI_ACTIVE) {
    $env:CAVS_PIXI_ACTIVE = '1'
    & pixi run --manifest-path (Resolve-CavsPath $CavsConfig.pixi_manifest) powershell -NoProfile -ExecutionPolicy Bypass -File $PSCommandPath
    exit $LASTEXITCODE
}
$env:ROS_DISCOVERY_SERVER = "127.0.0.1:$($CavsConfig.round_trip_discovery_port)"
Remove-Item Env:FASTRTPS_DEFAULT_PROFILES_FILE -ErrorAction SilentlyContinue
. (Resolve-CavsPath $CavsConfig.windows_ros_setup)
python (Join-Path $CavsRepo 'dspace/round_trip/windows_sample.py') --count 5 --timeout 15
exit $LASTEXITCODE
