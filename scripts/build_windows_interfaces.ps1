$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'lab_config.ps1')
$vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio/Installer/vswhere.exe'
if (-not (Test-Path $vswhere)) { throw 'Visual Studio Installer (vswhere.exe) was not found. Install VS 2022 C++ build tools.' }
$installation = & $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
if (-not $installation) { throw 'Visual Studio C++ build tools were not found.' }
$env:CAVS_VS_DEV_CMD = Join-Path $installation 'Common7/Tools/VsDevCmd.bat'
$env:CAVS_ROS_SETUP_BAT = Join-Path (Split-Path (Resolve-CavsPath $CavsConfig.windows_ros_setup) -Parent) 'local_setup.bat'
$env:CAVS_INTERFACE_SOURCE = Join-Path $CavsRepo 'src/ips_interfaces'
$setupPs = Resolve-CavsPath $CavsConfig.windows_interface_setup
$env:CAVS_INTERFACE_WORKSPACE = Split-Path (Split-Path $setupPs -Parent) -Parent
New-Item -ItemType Directory -Force -Path $env:CAVS_INTERFACE_WORKSPACE | Out-Null
$batch = Join-Path $env:TEMP 'cavs_build_interfaces.cmd'
@'
@echo off
call "%CAVS_VS_DEV_CMD%" -arch=x64 -host_arch=x64
if errorlevel 1 exit /b %errorlevel%
call "%CAVS_ROS_SETUP_BAT%"
if errorlevel 1 exit /b %errorlevel%
cd /d "%CAVS_INTERFACE_WORKSPACE%"
colcon --log-base log build --base-paths "%CAVS_INTERFACE_SOURCE%" --packages-select ips_interfaces --cmake-args -DBUILD_TESTING=OFF
exit /b %errorlevel%
'@ | Set-Content -Encoding Ascii -LiteralPath $batch
try {
    & pixi run --manifest-path (Resolve-CavsPath $CavsConfig.pixi_manifest) cmd /c $batch
    if ($LASTEXITCODE -ne 0) { throw 'Windows ROS interface build failed.' }
} finally { Remove-Item -LiteralPath $batch -ErrorAction SilentlyContinue }
Write-Host "Built Windows interfaces at $env:CAVS_INTERFACE_WORKSPACE"
