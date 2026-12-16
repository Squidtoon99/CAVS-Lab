$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'lab_config.ps1')
foreach ($key in @('scalexio_address','scalexio_host_address')) {
    $value = $null
    if (-not [Net.IPAddress]::TryParse([string]$CavsConfig.$key, [ref]$value) -or $value.AddressFamily -ne [Net.Sockets.AddressFamily]::InterNetwork) { throw "$key must be an IPv4 address." }
}
if ($CavsConfig.scalexio_interface -notmatch '^[A-Za-z0-9_.-]+$') { throw 'Invalid WSL interface name.' }
Write-Host "Setting WSL route for $($CavsConfig.scalexio_address) via $($CavsConfig.scalexio_interface), source $($CavsConfig.scalexio_host_address)."
& wsl.exe -d $CavsConfig.wsl_distribution -u root -- ip route replace "$($CavsConfig.scalexio_address)/32" dev $CavsConfig.scalexio_interface src $CavsConfig.scalexio_host_address
if ($LASTEXITCODE -ne 0) { throw 'Route update failed. Check the interface name and configured source address.' }
& wsl.exe -d $CavsConfig.wsl_distribution -u $CavsConfig.wsl_user -- ip route get $CavsConfig.scalexio_address
if ($LASTEXITCODE -ne 0) { throw 'Could not verify the route.' }
