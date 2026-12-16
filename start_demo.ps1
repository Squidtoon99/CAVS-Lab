$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'scripts/lab_config.ps1')
. (Join-Path $PSScriptRoot 'scripts/lab_processes.ps1')
& (Join-Path $PSScriptRoot 'scripts/preflight.ps1')
if ($LASTEXITCODE -ne 0) { throw 'Preflight failed; fix the reported prerequisites before starting.' }
# Never start another camera, adapter or bridge on top of an existing session.
$running = Get-CimInstance Win32_Process | Where-Object { $_.Name -match '^python(\.exe)?$' -and ($_.CommandLine -match 'ips_publisher\.publisher|gui_visualizer\.main') }
if ($running) { throw 'Camera or visualizer is already running. Stop the existing session first.' }
if (Test-CavsWslProcesses) { throw 'A WSL bridge or track adapter is already running. Stop the existing session first.' }
if (Get-NetUDPEndpoint -LocalPort ([int]$CavsConfig.discovery_port) -ErrorAction SilentlyContinue) {
    throw 'The demo discovery port is already in use. Stop the existing server first.'
}
$session = [Guid]::NewGuid().ToString('N')
$env:CAVS_SESSION_ID = $session
$logDir = Join-Path $env:LOCALAPPDATA "CAVS-Lab/logs/$session"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$children = @()
try {
    foreach ($name in @('discovery','bridge','track_adapter','camera')) {
        $file = Join-Path $PSScriptRoot "scripts/launch/start_$name.ps1"
        $children += Start-CavsChild $file $name $logDir 2
    }
    Write-Host "Logs: $logDir"
    Write-Host 'Close the visualizer to stop the processes started by this command. The car starts disarmed.'
    & (Join-Path $PSScriptRoot 'scripts/launch/start_visualizer.ps1')
} finally {
    # The adapter handles SIGINT by publishing disable; only PIDs created by
    # this session are touched. The ROS launch process then shuts down bridge nodes.
    Stop-CavsWslChild $session 'adapter' 'piracer_control/track_adapter'
    Stop-CavsWslChild $session 'bridge' 'scalexio_ros_bridge_start_all.py'
    Stop-CavsChildren $children
    Remove-Item Env:CAVS_SESSION_ID -ErrorAction SilentlyContinue
}
