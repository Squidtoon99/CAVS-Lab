$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'lab_config.ps1')
. (Resolve-CavsPath $CavsConfig.windows_ros_setup)
. (Resolve-CavsPath $CavsConfig.windows_interface_setup)
python -c 'import rclpy, cv2, PyQt5, pypylon, pupil_apriltags, win32com.client; from ips_interfaces.msg import DriveCommand, VehicleObservation'
exit $LASTEXITCODE
