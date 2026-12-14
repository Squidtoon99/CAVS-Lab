# Process helpers for the demo and echo-test launchers. The caller loads
# lab_config.ps1 first and owns the session and children it creates.

function Test-CavsWslProcesses {
    Invoke-CavsWslBash 'pgrep -f "[s]calexio_ros_bridge_start_all.py|[p]iracer_control/track_adapter" >/dev/null'
    return $LASTEXITCODE -eq 0
}

function Start-CavsChild([string]$File, [string]$Name, [string]$LogDir, [int]$WaitSeconds) {
    $arguments = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', ('"' + $File + '"'))
    $process = Start-Process -FilePath 'powershell.exe' -ArgumentList $arguments `
        -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput (Join-Path $LogDir "$Name.out.log") `
        -RedirectStandardError (Join-Path $LogDir "$Name.err.log")
    Start-Sleep -Seconds $WaitSeconds
    if ($process.HasExited) { throw "$Name exited during startup. Check $LogDir." }
    return $process
}

function Stop-CavsWslChild([string]$Session, [string]$Kind, [string]$ExpectedCommand) {
    if ($Session -notmatch '^[a-f0-9]{32}$') { throw 'Invalid session ID.' }
    $pidFile = ConvertTo-CavsBashLiteral "/tmp/cavs-$Session-$Kind.pid"
    $expected = ConvertTo-CavsBashLiteral $ExpectedCommand
    # Verify both the session PID file and process command before signalling.
    $command = @'
if [ -f PID_FILE ]; then
    read -r pid < PID_FILE
    case "$pid" in *[!0-9]*|'') exit 1;; esac
    if ps -p "$pid" -o args= | grep -F -- EXPECTED_COMMAND >/dev/null; then
        kill -INT "$pid" 2>/dev/null || true
    fi
    rm -f -- PID_FILE
fi
'@
    $command = $command.Replace('PID_FILE', $pidFile).Replace('EXPECTED_COMMAND', $expected)
    Invoke-CavsWslBash $command
}

function Stop-CavsChildren($Children) {
    Start-Sleep -Seconds 2
    foreach ($child in $Children) {
        if (-not $child.HasExited) { & taskkill.exe /PID $child.Id /T /F | Out-Null }
    }
}
