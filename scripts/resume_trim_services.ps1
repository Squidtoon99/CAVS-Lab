$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'lab_config.ps1')
$expected = "$($CavsConfig.wifi_address):$($CavsConfig.discovery_port)"
if ($expected -notmatch '^\d{1,3}(\.\d{1,3}){3}:\d{1,5}$') { throw 'Invalid discovery address.' }
Write-Host 'Enter the PiRacer SSH password locally if prompted. The car must be stopped and disarmed.'
$remote = @"
set -e
expected='$expected'
actual=`$(docker inspect --format '{{range .Config.Env}}{{println .}}{{end}}' cavs-drive-windows-discovery | sed -n 's/^ROS_DISCOVERY_SERVER=//p')
if [ "`$actual" != "`$expected" ]; then echo "Car container discovery address is `$actual; expected `$expected. Recreate it before starting." >&2; exit 1; fi
for name in cavs-drive-discovery cavs-drive-hardware cavs-drive-strong-test cavs-drive-trim-test; do
  if docker inspect "`$name" >/dev/null 2>&1; then docker stop "`$name" >/dev/null; fi
done
docker start cavs-drive-windows-discovery
docker ps --filter name=cavs-drive
"@
$encoded = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($remote.Replace("`r`n", "`n")))
ssh -o StrictHostKeyChecking=accept-new "$($CavsConfig.car_user)@$($CavsConfig.car_address)" "echo $encoded | base64 -d | bash"
if ($LASTEXITCODE -ne 0) { throw 'Could not switch the car subscriber; inspect its containers before retrying.' }
