$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'scripts/lab_config.ps1')
. (Join-Path $PSScriptRoot 'scripts/lab_processes.ps1')
$port = [int]$CavsConfig.round_trip_discovery_port
if ($port -lt 1 -or $port -gt 65535) { throw 'Invalid round-trip discovery port.' }
if (Get-NetUDPEndpoint -LocalPort $port -ErrorAction SilentlyContinue) { throw "UDP $port is already in use; stop the existing discovery server first." }
& wsl.exe -d $CavsConfig.wsl_distribution -u $CavsConfig.wsl_user -- true
if ($LASTEXITCODE -ne 0) { throw 'The configured WSL distribution/account is not available.' }
if (Test-CavsWslProcesses) { throw 'Stop the existing WSL bridge and track adapter before the echo test.' }
$session = [Guid]::NewGuid().ToString('N')
$env:CAVS_SESSION_ID = $session
$logs = Join-Path $env:LOCALAPPDATA "CAVS-Lab/logs/$session"
New-Item -ItemType Directory -Force -Path $logs | Out-Null
$children = @()
try {
    foreach ($name in @('round_trip_discovery','round_trip_bridge')) {
        $file = Join-Path $PSScriptRoot "scripts/round_trip/$name.ps1"
        $children += Start-CavsChild $file $name $logs 3
    }
    Write-Host "Logs: $logs"
    Write-Host 'The SCALEXIO echo application must already be running; this command does not change the target.'
    & (Join-Path $PSScriptRoot 'scripts/round_trip/round_trip_sample.ps1')
    if ($LASTEXITCODE -ne 0) { throw 'Round-trip test failed; check the target application, discovery, bridge and logs.' }
    Write-Host 'PASS: five distinct Points returned matching values.'
} finally {
    Stop-CavsWslChild $session 'echo' 'scalexio_ros_bridge_start_all.py'
    Stop-CavsChildren $children
    Remove-Item Env:CAVS_SESSION_ID -ErrorAction SilentlyContinue
}
