#!/usr/bin/env python3
"""Create a stopped copy of the existing car driver for Windows discovery.

The original container is left unchanged. Run this on the PiRacer, with the
car disarmed, then use the startup guide to switch to the new container.
"""
import ipaddress
import json
import subprocess
import sys

OLD = 'cavs-drive-trim-test'
NEW = 'cavs-drive-windows-discovery'


def docker(*args, **kwargs):
    return subprocess.run(['docker', *args], check=True, text=True, **kwargs)


def prepare(address, port):
    ipaddress.IPv4Address(address)
    port = int(port)
    if not 1 <= port <= 65535:
        raise ValueError('Discovery port must be between 1 and 65535')
    existing = subprocess.run(['docker', 'container', 'inspect', NEW],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if existing.returncode == 0:
        raise RuntimeError(f'{NEW} already exists; inspect it before replacing it')
    old = json.loads(docker('inspect', OLD, capture_output=True).stdout)[0]
    config, host = old['Config'], old['HostConfig']
    if host['NetworkMode'] != 'host' or host['IpcMode'] != 'host':
        raise RuntimeError('Expected host network and IPC; inspect this container manually')
    if (host.get('Privileged') or host.get('CapAdd')
            or host.get('RestartPolicy', {}).get('Name') not in ('', 'no')
            or any(mount['Type'] != 'bind' for mount in old['Mounts'])
            or len(old['Mounts']) != len(host.get('Binds') or [])):
        raise RuntimeError('Unsupported container settings; inspect this container manually')
    command = ['create', '--name', NEW, '--network', 'host', '--ipc', 'host']
    for bind in host.get('Binds') or []:
        command += ['--volume', bind]
    for device in host.get('Devices') or []:
        mapping = f"{device['PathOnHost']}:{device['PathInContainer']}:{device['CgroupPermissions']}"
        command += ['--device', mapping]
    for option in host.get('SecurityOpt') or []:
        command += ['--security-opt', option]
    for group in host.get('GroupAdd') or []:
        command += ['--group-add', group]
    for value in config.get('Env') or []:
        if not value.startswith('ROS_DISCOVERY_SERVER='):
            command += ['--env', value]
    command += ['--env', f'ROS_DISCOVERY_SERVER={address}:{port}']
    if config.get('User'):
        command += ['--user', config['User']]
    if config.get('WorkingDir'):
        command += ['--workdir', config['WorkingDir']]
    entrypoint = config.get('Entrypoint') or []
    if len(entrypoint) != 1:
        raise RuntimeError('Expected a single executable entrypoint; inspect this container manually')
    command += ['--entrypoint', entrypoint[0], config['Image'], *(config.get('Cmd') or [])]
    docker(*command, stdout=subprocess.DEVNULL)
    print(f'Created {NEW}, stopped. The original {OLD} was not changed.')


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit('Usage: python3 prepare_windows_discovery.py WINDOWS_IPV4 DISCOVERY_PORT')
    try:
        prepare(sys.argv[1], sys.argv[2])
    except (ValueError, RuntimeError, subprocess.CalledProcessError) as error:
        sys.exit(str(error))
