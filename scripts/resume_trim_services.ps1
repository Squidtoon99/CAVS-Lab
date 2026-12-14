Write-Host 'Enter the PiRacer SSH password locally if prompted. This restores the trimmed, bounded drive subscriber.'
. (Join-Path $PSScriptRoot 'lab_config.ps1')
$remote = 'docker stop cavs-drive-hardware cavs-drive-strong-test; docker start cavs-drive-discovery cavs-drive-trim-test; docker ps -a --filter name=cavs-drive'
ssh -o StrictHostKeyChecking=accept-new "$($CavsConfig.car_user)@$($CavsConfig.car_address)" $remote
