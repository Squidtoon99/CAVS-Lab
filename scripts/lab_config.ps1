# Shared, non-secret settings for the launchers and setup checks.
$script:CavsRepo = Split-Path $PSScriptRoot -Parent
$localConfig = Join-Path $script:CavsRepo 'config/lab.local.json'
if ($env:CAVS_LAB_CONFIG) {
    $script:CavsConfigPath = $env:CAVS_LAB_CONFIG
} elseif (Test-Path -LiteralPath $localConfig) {
    $script:CavsConfigPath = $localConfig
} else {
    $script:CavsConfigPath = Join-Path $script:CavsRepo 'config/lab.example.json'
}
$script:CavsConfigPath = (Resolve-Path -LiteralPath $script:CavsConfigPath).Path
$script:CavsConfig = Get-Content -LiteralPath $script:CavsConfigPath -Raw | ConvertFrom-Json
$env:CAVS_LAB_CONFIG = $script:CavsConfigPath

function Resolve-CavsPath([string]$Path) {
    if ([IO.Path]::IsPathRooted($Path)) { return $Path }
    return [IO.Path]::GetFullPath((Join-Path $script:CavsRepo $Path))
}

function ConvertTo-CavsBashLiteral([string]$Value) {
    $q = [string][char]39
    return $q + $Value.Replace($q, $q + '"' + $q + '"' + $q) + $q
}

function Invoke-CavsWslBash([string]$Command) {
    # wsl.exe may pass -c arguments through a shell on Windows. Encoding the
    # script preserves quotes, dollar signs and paths containing spaces.
    $encoded = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($Command.Replace("`r`n", "`n")))
    & wsl.exe -d $script:CavsConfig.wsl_distribution -u $script:CavsConfig.wsl_user -- bash -c "echo $encoded | base64 -d | bash"
}

function ConvertTo-CavsWslPath([string]$Path) {
    $result = & wsl.exe -d $script:CavsConfig.wsl_distribution -u $script:CavsConfig.wsl_user -- wslpath -a -- $Path.Replace('\','/')
    if ($LASTEXITCODE -ne 0 -or -not $result) { throw "Cannot translate path to WSL: $Path" }
    return $result.Trim()
}

function Initialize-CavsDdsProfile {
    $address = $null
    $validAddress = [System.Net.IPAddress]::TryParse([string]$script:CavsConfig.wifi_address, [ref]$address)
    if (-not $validAddress -or $address.AddressFamily -ne [System.Net.Sockets.AddressFamily]::InterNetwork) {
        throw 'wifi_address must be an IPv4 address.'
    }
    $folder = Join-Path $env:LOCALAPPDATA 'CAVS-Lab'
    New-Item -ItemType Directory -Force -Path $folder | Out-Null
    $path = Join-Path $folder 'fastdds_wifi.xml'
    $xml = @"
<?xml version="1.0" encoding="UTF-8"?>
<profiles xmlns="http://www.eprosima.com/XMLSchemas/fastRTPS_Profiles">
  <transport_descriptors>
    <transport_descriptor>
      <transport_id>wifi_udp</transport_id>
      <type>UDPv4</type>
      <interfaceWhiteList><address>$address</address></interfaceWhiteList>
    </transport_descriptor>
  </transport_descriptors>
  <participant profile_name="wifi_only" is_default_profile="true">
    <rtps>
      <userTransports><transport_id>wifi_udp</transport_id></userTransports>
      <useBuiltinTransports>false</useBuiltinTransports>
    </rtps>
  </participant>
</profiles>
"@
    [IO.File]::WriteAllText($path, $xml, [Text.UTF8Encoding]::new($false))
    return $path
}
