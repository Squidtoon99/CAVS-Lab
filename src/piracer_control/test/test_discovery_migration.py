"""Check that migration preserves the existing car driver without starting it."""
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

spec = importlib.util.spec_from_file_location(
    'prepare_windows_discovery', Path(__file__).parents[3] / 'scripts/car/prepare_windows_discovery.py')
migration = importlib.util.module_from_spec(spec)
spec.loader.exec_module(migration)


def test_clone_preserves_settings_and_changes_only_discovery(monkeypatch):
    old = {'Config': {'Image': 'car', 'User': '1000:1000', 'WorkingDir': '/workspace',
                      'Entrypoint': ['/bin/bash'], 'Cmd': ['-c', 'run driver'],
                      'Env': ['HOME=/tmp', 'ROS_DISCOVERY_SERVER=old:11812']},
           'HostConfig': {'NetworkMode': 'host', 'IpcMode': 'host', 'Privileged': False,
                          'Binds': ['/home/car/ws:/workspace'], 'CapAdd': None,
                          'SecurityOpt': ['label=disable'], 'GroupAdd': ['988'],
                          'Devices': [{'PathOnHost': '/dev/i2c-1', 'PathInContainer': '/dev/i2c-1',
                                       'CgroupPermissions': 'rwm'}], 'RestartPolicy': {'Name': 'no'}},
           'Mounts': [{'Type': 'bind'}]}
    calls = []
    monkeypatch.setattr(migration.subprocess, 'run', lambda *args, **kwargs: SimpleNamespace(returncode=1))
    def fake_docker(*args, **kwargs):
        calls.append(args)
        return SimpleNamespace(stdout=json.dumps([old]))
    monkeypatch.setattr(migration, 'docker', fake_docker)
    migration.prepare('10.0.0.7', 11812)
    created = calls[1]
    assert created[0] == 'create'
    assert 'ROS_DISCOVERY_SERVER=10.0.0.7:11812' in created
    assert 'ROS_DISCOVERY_SERVER=old:11812' not in created
    assert '/home/car/ws:/workspace' in created
    assert '/dev/i2c-1:/dev/i2c-1:rwm' in created
    assert 'label=disable' in created
    assert created[-3:] == ('car', '-c', 'run driver')
    assert all(call[0] != 'start' for call in calls)


def test_existing_new_container_is_never_replaced(monkeypatch):
    monkeypatch.setattr(migration.subprocess, 'run', lambda *args, **kwargs: SimpleNamespace(returncode=0))
    with pytest.raises(RuntimeError, match='already exists'):
        migration.prepare('10.0.0.7', 11812)
