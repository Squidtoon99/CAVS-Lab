$ErrorActionPreference = 'Stop'
. (Join-Path (Split-Path $PSScriptRoot -Parent) 'lab_config.ps1')
if (-not $env:CAVS_PIXI_ACTIVE) {
    $env:CAVS_PIXI_ACTIVE = '1'
    & pixi run --manifest-path (Resolve-CavsPath $CavsConfig.pixi_manifest) powershell -NoProfile -ExecutionPolicy Bypass -File $PSCommandPath
    exit $LASTEXITCODE
}
. (Resolve-CavsPath $CavsConfig.windows_ros_setup)
& fastdds discovery -i 0 -l 127.0.0.1 -p ([int]$CavsConfig.round_trip_discovery_port)
exit $LASTEXITCODE
