"""Build and deploy a selected compatible controller while the car is disarmed."""
import base64
import os
from pathlib import Path
import shlex
import subprocess
import sys
import time
from datetime import datetime

from .lab_config import load_config

WORKSPACE = Path(__file__).resolve().parents[4]
BUILD_SCRIPT = Path(__file__).with_name('build_controller.m')


def wsl_path(wsl, path):
    """Translate a Windows path before putting it in a WSL command."""
    windows_path = str(path).replace('\\', '/')
    return subprocess.check_output(wsl + ['wslpath', '-a', '--', windows_path], text=True).strip()


def build_controller(model, config):
    env = os.environ.copy()
    env['CAVS_CONTROLLER_MODEL'] = str(model)
    # Keep each model, its Point bus file and its generated SIC together.
    env['CAVS_WORKSPACE'] = str(model.parent)
    env['CAVS_WSL_USER'] = config['wsl_user']
    env['CAVS_TARGET_HOST_ADDRESS'] = config['scalexio_host_address']
    env['CAVS_WSL_BRIDGE_WORKSPACE'] = config['wsl_bridge_workspace']
    expression = "run('" + str(BUILD_SCRIPT).replace("'", "''") + "')"
    print('Building selected Simulink model...', flush=True)
    subprocess.run([str(Path(config['matlab_executable'])), '-batch', expression], env=env, check=True)
    sic = model.with_suffix('.sic')
    if not sic.is_file():
        raise RuntimeError('SIC output missing; deployment stopped.')
    return sic


def load_controller(sic, config):
    """Back up the open project, replace its model and download the build."""
    import pythoncom
    import win32com.client

    print('Replacing controller and building SCALEXIO application...', flush=True)
    pythoncom.CoInitialize()
    try:
        try:
            app = win32com.client.GetActiveObject('ConfigurationDesk.Application')
        except pythoncom.com_error:
            app = win32com.client.Dispatch('ConfigurationDesk.Application')
        active = app.ActiveApplication
        try:
            app_name = str(active.Name)
        except AttributeError:
            app_name = str(active.Application.Name)
        if (str(app.ActiveProject.Name) != config['configurationdesk_project'] or
                app_name != config['configurationdesk_application']):
            raise RuntimeError('Open the configured project and application in ConfigurationDesk first.')
        topology = app.ActiveApplication.Components.Item('ModelTopology')
        names = [str(topology.Item(i).Name) for i in range(topology.Count)]
        if len(names) != 1:
            raise RuntimeError('Expected exactly one model in Application_001.')
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        backup = WORKSPACE / 'ConfigurationDesk_backups' / f'controller_{timestamp}.zip'
        backup.parent.mkdir(parents=True, exist_ok=True)
        print('Saving ConfigurationDesk project backup...', flush=True)
        app.ActiveProject.Backup(str(backup))
        topology.Configure('ReplaceModel', [str(sic), True, '', names[0]])
        build = app.ActiveApplication.BuildManagement
        build.Properties.Item('UnloadLoadedApplication').Value = True
        build.Properties.Item('DownloadAfterBuild').Value = True
        build.Properties.Item('StartAfterDownload').Value = True
        if not build.Build().Success:
            raise RuntimeError('ConfigurationDesk build/download did not succeed.')
        app.ActiveProject.Save()
    finally:
        pythoncom.CoUninitialize()


def restore_target_route(config):
    print('Restoring SCALEXIO network route...', flush=True)
    command = ['wsl', '-d', config['wsl_distribution'], '-u', 'root', '--', 'ip', 'route',
               'replace', config['scalexio_address'] + '/32', 'dev',
               config['scalexio_interface'], 'src', config['scalexio_host_address']]
    deadline = time.monotonic() + 45
    while True:
        result = subprocess.run(command, capture_output=True, text=True)
        if result.returncode == 0:
            return
        if time.monotonic() >= deadline:
            raise RuntimeError('Could not restore WSL target route: ' + result.stderr.strip())
        time.sleep(2)


def verify_controller(wsl, verify_script, profile, config):
    print('Verifying disarmed controller heartbeat...', flush=True)
    discovery = f"{config['wifi_address']}:{config['discovery_port']}"
    setup = config['wsl_control_workspace'].rstrip('/') + '/install/setup.bash'
    shell = ('set -e; source /opt/ros/jazzy/setup.bash; source ' + shlex.quote(setup) + '; '
             'export ROS_DISCOVERY_SERVER=' + shlex.quote(discovery) + ' '
             'FASTRTPS_DEFAULT_PROFILES_FILE=' + shlex.quote(profile) + '; '
             'exec /usr/bin/python3 ' + shlex.quote(verify_script))
    # Encoding prevents Windows/WSL argument handling from changing shell quotes.
    encoded = base64.b64encode(shell.encode('utf-8')).decode('ascii')
    result = subprocess.run(wsl + ['bash', '-c', f'echo {encoded} | base64 -d | bash'])
    if result.returncode:
        raise RuntimeError('SCALEXIO was loaded, but its disarmed ROS heartbeat could not be verified. '
                           'Check PiRacer power, discovery, and the WSL bridge.')


def main():
    if len(sys.argv) != 2:
        raise ValueError('Select one Simulink model.')
    model = Path(sys.argv[1]).resolve(strict=True)
    if model.suffix.lower() != '.slx':
        raise ValueError('Select a .slx model.')
    config = load_config()
    profile = os.environ.get('FASTRTPS_DEFAULT_PROFILES_FILE')
    if not profile or not Path(profile).is_file():
        raise RuntimeError('Start the visualizer using scripts/launch/start_visualizer.ps1 so its DDS profile is configured.')
    wsl = ['wsl', '-d', config['wsl_distribution'], '-u', config['wsl_user'], '--']
    verify_script = wsl_path(wsl, Path(__file__).with_name('verify_controller_live.py'))
    wsl_profile = wsl_path(wsl, profile)

    sic = build_controller(model, config)
    load_controller(sic, config)
    restore_target_route(config)
    verify_controller(wsl, verify_script, wsl_profile, config)
    print('DEPLOYED ' + str(model), flush=True)


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print('Deployment failed: ' + str(exc), file=sys.stderr, flush=True)
        sys.exit(1)
