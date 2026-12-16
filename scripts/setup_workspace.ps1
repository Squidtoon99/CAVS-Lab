param([switch]$BuildWsl)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'lab_config.ps1')
$local = Join-Path $CavsRepo 'config/lab.local.json'
if ($CavsConfigPath -eq (Join-Path $CavsRepo 'config/lab.example.json') -and -not (Test-Path $local)) {
    Copy-Item -LiteralPath $CavsConfigPath -Destination $local
    Write-Host "Created $local. Edit it for your lab and rerun this command."
    exit 0
}
$workspace = Split-Path $CavsRepo -Parent
foreach ($name in @('scalexio_path_demo.slx','scalexio_bus.mat')) {
    $source = Join-Path $CavsRepo "dspace/full_loop/$name"
    $target = Join-Path $workspace $name
    if (Test-Path -LiteralPath $target) {
        if ((Get-FileHash -LiteralPath $source).Hash -ne (Get-FileHash -LiteralPath $target).Hash) { Write-Warning "Existing $target differs; it was not replaced." }
        else { Write-Host "Already present: $target" }
    } else { Copy-Item -LiteralPath $source -Destination $target; Write-Host "Copied $target" }
}
if ($BuildWsl) {
    $repo = ConvertTo-CavsWslPath $CavsRepo
    $repo64 = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($repo))
    $ws64 = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes([string]$CavsConfig.wsl_control_workspace))
    $scriptText = [IO.File]::ReadAllText((Join-Path $PSScriptRoot 'setup_wsl.sh')).Replace("`r`n", "`n")
    $script64 = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($scriptText))
    & wsl.exe -d $CavsConfig.wsl_distribution -u $CavsConfig.wsl_user -- bash -c "echo $script64 | base64 -d | bash -s -- $repo64 $ws64"
    if ($LASTEXITCODE -ne 0) { throw 'WSL workspace build failed.' }
}
Write-Host 'Next: configure the PiRacer services, generate the dSPACE ROS bridge, build Windows interfaces, then run scripts/preflight.ps1. See START_HERE.md.'
