"""Exercise local settings and deployment prerequisites without hardware."""
import json
import base64
import sys
import types
from unittest.mock import Mock

import pytest

from gui_visualizer import deploy_controller, lab_config


def test_local_config_override_accepts_windows_utf8_bom(tmp_path, monkeypatch):
    path = tmp_path / 'local.json'
    path.write_text(json.dumps({'vehicle_id': 8, 'wsl_user': 'operator'}), encoding='utf-8-sig')
    monkeypatch.setenv('CAVS_LAB_CONFIG', str(path))
    assert lab_config.load_config() == {'vehicle_id': 8, 'wsl_user': 'operator'}


def test_deployment_rejects_missing_dds_profile_before_starting_build(tmp_path, monkeypatch):
    model = tmp_path / 'controller.slx'
    model.write_bytes(b'placeholder')
    monkeypatch.setattr(deploy_controller.sys, 'argv', ['deploy_controller', str(model)])
    monkeypatch.setattr(deploy_controller, 'load_config', lambda: {'matlab_executable': 'unused'})
    monkeypatch.delenv('FASTRTPS_DEFAULT_PROFILES_FILE', raising=False)
    monkeypatch.setattr(deploy_controller.subprocess, 'run', lambda *a, **k: pytest.fail('build started'))
    with pytest.raises(RuntimeError, match='start_visualizer'):
        deploy_controller.main()


def test_deployment_uses_configured_network_and_workspace(tmp_path, monkeypatch):
    model_dir = tmp_path / 'training workspace'
    model_dir.mkdir()
    model = model_dir / 'controller.slx'
    model.write_bytes(b'placeholder')
    model.with_suffix('.sic').write_bytes(b'generated')
    profile = tmp_path / 'profile.xml'
    profile.write_text('<profiles/>')
    config = {
        'matlab_executable': 'matlab', 'wsl_distribution': 'LabDistro',
        'wsl_user': 'operator', 'wsl_bridge_workspace': '/home/operator/bridge',
        'wsl_control_workspace': '/home/operator/control workspace',
        'scalexio_address': '192.0.2.50', 'scalexio_host_address': '192.0.2.55',
        'scalexio_interface': 'eth9', 'configurationdesk_project': 'LabProject',
        'configurationdesk_application': 'LabApplication', 'car_address': '192.0.2.20',
        'discovery_port': 12345, 'wifi_address': '192.0.2.30',
    }
    monkeypatch.setattr(deploy_controller, 'load_config', lambda: config)
    monkeypatch.setattr(deploy_controller, 'WORKSPACE', tmp_path)
    monkeypatch.setattr(sys, 'argv', ['deploy_controller', str(model)])
    monkeypatch.setenv('FASTRTPS_DEFAULT_PROFILES_FILE', str(profile))
    monkeypatch.setattr(deploy_controller.subprocess, 'check_output',
                        lambda *a, **k: '/mnt/c/path with space/file\n')
    calls = []
    def fake_run(args, **kwargs):
        calls.append((args, kwargs))
        return types.SimpleNamespace(returncode=0, stderr='')
    monkeypatch.setattr(deploy_controller.subprocess, 'run', fake_run)
    app = Mock()
    app.ActiveProject.Name = 'LabProject'
    app.ActiveApplication.Name = 'LabApplication'
    topology = app.ActiveApplication.Components.Item.return_value
    topology.Count = 1
    topology.Item.return_value.Name = 'old_model'
    app.ActiveApplication.BuildManagement.Build.return_value.Success = True
    pythoncom = types.ModuleType('pythoncom')
    pythoncom.CoInitialize = Mock()
    pythoncom.CoUninitialize = Mock()
    pythoncom.com_error = Exception
    client = types.ModuleType('win32com.client')
    client.GetActiveObject = Mock(return_value=app)
    win32com = types.ModuleType('win32com')
    win32com.client = client
    monkeypatch.setitem(sys.modules, 'pythoncom', pythoncom)
    monkeypatch.setitem(sys.modules, 'win32com', win32com)
    monkeypatch.setitem(sys.modules, 'win32com.client', client)
    deploy_controller.main()
    assert calls[0][1]['env']['CAVS_WORKSPACE'] == str(model_dir)
    assert calls[0][1]['env']['CAVS_WSL_BRIDGE_WORKSPACE'] == '/home/operator/bridge'
    assert calls[1][0] == ['wsl', '-d', 'LabDistro', '-u', 'root', '--', 'ip', 'route',
                          'replace', '192.0.2.50/32', 'dev', 'eth9', 'src', '192.0.2.55']
    verify = calls[2][0]
    assert verify[:6] == ['wsl', '-d', 'LabDistro', '-u', 'operator', '--']
    script = base64.b64decode(verify[-1].split()[1]).decode()
    assert '192.0.2.30:12345' in script
    assert "'/home/operator/control workspace/install/setup.bash'" in script
    assert "'/mnt/c/path with space/file'" in script
