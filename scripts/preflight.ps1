param([switch]$Offline)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'lab_config.ps1')
$failed = 0
function Check-Cavs([string]$Name, [bool]$Ok, [string]$Detail) {
    if ($Ok) {
        Write-Host "[OK]   $Name`: $Detail"
    } else {
        Write-Host "[NEED] $Name`: $Detail"
        $script:failed++
    }
}
Write-Host "Configuration: $CavsConfigPath"
Check-Cavs 'Pixi' ([bool](Get-Command pixi -ErrorAction SilentlyContinue)) 'pixi must be on PATH'
$requiredPaths = @(
    @{ Name = 'Pixi manifest'; Path = $CavsConfig.pixi_manifest }
    @{ Name = 'Windows ROS setup'; Path = $CavsConfig.windows_ros_setup }
    @{ Name = 'Windows interface workspace'; Path = $CavsConfig.windows_interface_setup }
    @{ Name = 'MATLAB'; Path = $CavsConfig.matlab_executable }
)
foreach ($item in $requiredPaths) {
    $path = Resolve-CavsPath $item.Path
    Check-Cavs $item.Name (Test-Path -LiteralPath $path -PathType Leaf) $path
}
$manifest = Resolve-CavsPath $CavsConfig.pixi_manifest
if ((Get-Command pixi -ErrorAction SilentlyContinue) -and (Test-Path -LiteralPath $manifest) -and
        (Test-Path -LiteralPath (Resolve-CavsPath $CavsConfig.windows_ros_setup)) -and
        (Test-Path -LiteralPath (Resolve-CavsPath $CavsConfig.windows_interface_setup))) {
    & pixi run --manifest-path $manifest --no-install powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot 'check_windows_ros.ps1') 2>$null
    Check-Cavs 'Windows ROS and Python imports' ($LASTEXITCODE -eq 0) 'ROS messages, OpenCV, PyQt5, pypylon, pupil-apriltags and pywin32'
}
Write-Host 'Select a controller model in the GUI; keep scalexio_bus.mat beside it.'
$routePath = if ($env:CAVS_ROUTE_FILE) { $env:CAVS_ROUTE_FILE } else { Join-Path $CavsRepo 'config/candidate_route.json' }
Check-Cavs 'Route file' (Test-Path -LiteralPath $routePath -PathType Leaf) $routePath
$ip = $null
Check-Cavs 'Wi-Fi address' ([System.Net.IPAddress]::TryParse([string]$CavsConfig.wifi_address,[ref]$ip) -and $ip.AddressFamily -eq [Net.Sockets.AddressFamily]::InterNetwork) $CavsConfig.wifi_address
Check-Cavs 'Vehicle ID' ([int]$CavsConfig.vehicle_id -ge 0 -and [int]$CavsConfig.vehicle_id -le 255) ([string]$CavsConfig.vehicle_id)
Check-Cavs 'Discovery port' ([int]$CavsConfig.discovery_port -ge 1 -and [int]$CavsConfig.discovery_port -le 65535) ([string]$CavsConfig.discovery_port)
if (Get-Command wsl.exe -ErrorAction SilentlyContinue) {
    $bridge = ConvertTo-CavsBashLiteral ($CavsConfig.wsl_bridge_workspace.TrimEnd('/') + '/install/setup.bash')
    $control = ConvertTo-CavsBashLiteral ($CavsConfig.wsl_control_workspace.TrimEnd('/') + '/install/setup.bash')
    $adapter = ConvertTo-CavsBashLiteral ($CavsConfig.wsl_control_workspace.TrimEnd('/') + '/install/piracer_control/lib/piracer_control/track_adapter')
    Invoke-CavsWslBash "test -r /opt/ros/jazzy/setup.bash -a -r $bridge -a -r $control -a -x $adapter"
    Check-Cavs 'WSL ROS and installed workspaces' ($LASTEXITCODE -eq 0) "$($CavsConfig.wsl_distribution) / $($CavsConfig.wsl_user)"
    if (-not $Offline) {
        $route = & wsl.exe -d $CavsConfig.wsl_distribution -u $CavsConfig.wsl_user -- ip route get $CavsConfig.scalexio_address 2>$null
        $routeText = $route -join ' '
        $routeOk = $LASTEXITCODE -eq 0 -and
            $routeText -match [regex]::Escape("dev $($CavsConfig.scalexio_interface)") -and
            $routeText -match [regex]::Escape("src $($CavsConfig.scalexio_host_address)")
        Check-Cavs 'SCALEXIO WSL route' $routeOk $routeText
    }
} else {
    Check-Cavs 'WSL' $false 'wsl.exe not found'
}
if (-not $Offline) {
    $assigned = Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue | Where-Object { $_.IPAddress -eq $CavsConfig.wifi_address }
    Check-Cavs 'Wi-Fi address assigned to Windows' ([bool]$assigned) $CavsConfig.wifi_address
    Check-Cavs 'PiRacer reachability' (Test-Connection -ComputerName $CavsConfig.car_address -Count 1 -Quiet) $CavsConfig.car_address
    Check-Cavs 'SCALEXIO reachability' (Test-Connection -ComputerName $CavsConfig.scalexio_address -Count 1 -Quiet) $CavsConfig.scalexio_address
}
Write-Host 'Also verify ConfigurationDesk project/application, car containers, camera, and ROS bridge as described in START_HERE.md.'
if ($failed) { Write-Host "$failed prerequisite(s) need attention."; exit 1 }
Write-Host 'Preflight passed. This check does not start or move the car.'
