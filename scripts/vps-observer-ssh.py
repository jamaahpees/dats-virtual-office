"""Read-only VPS observation runner over pinned SSH.

Fixed argv only. No shell interpolation beyond a validated token whitelist.
Credentials and host-key pins are read from environment variables named by the
caller; no secret is written to disk or included in the response.
"""
import base64
import hashlib
import ipaddress
import json
import os
import re
import shlex
import socket
import sys

NAME = re.compile(r'^[A-Za-z0-9@._-]{1,80}$')
DATASET = re.compile(r'^[A-Za-z0-9@._:/-]{1,120}$')
MAX_OUTPUT = 8192
MAX_CHECKS = 12

ALLOWED_RUNNERS = {'systemctl', 'docker', 'docker-logs', 'journalctl', 'zfs', 'ss', 'disk', 'docker-df', 'docker-size'}


def fail(code):
    print(json.dumps({'error': 'VPS observation failed', 'code': code}))
    sys.exit(1)


def build_argv(check):
    runner = check.get('runner')
    if runner not in ALLOWED_RUNNERS:
        raise ValueError('runner not allowed')
    if runner == 'systemctl':
        unit = check.get('unit')
        if not isinstance(unit, str) or not NAME.match(unit):
            raise ValueError('bad unit')
        return ['systemctl', 'is-active', unit]
    if runner == 'docker':
        name = check.get('container')
        if not isinstance(name, str) or not NAME.match(name):
            raise ValueError('bad container')
        return ['docker', 'inspect', '--format', '{{.State.Running}}', name]
    if runner == 'docker-logs':
        name = check.get('container')
        if not isinstance(name, str) or not NAME.match(name):
            raise ValueError('bad container')
        return ['docker', 'logs', '--since', '120s', '--tail', '200', name]
    if runner == 'journalctl':
        unit = check.get('unit')
        if not isinstance(unit, str) or not NAME.match(unit):
            raise ValueError('bad unit')
        return ['journalctl', '-u', unit, '--since', '2 minutes ago', '-n', '200', '--no-pager', '-o', 'cat']
    if runner == 'zfs':
        dataset = check.get('dataset')
        if not isinstance(dataset, str) or not DATASET.match(dataset):
            raise ValueError('bad dataset')
        return ['zfs', 'list', '-H', '-o', 'name,used,avail,health', dataset]
    if runner == 'ss':
        return ['ss', '-ltn']
    if runner == 'disk':
        if check.get('mount') != '/':
            raise ValueError('disk mount not allowed')
        return ['df', '-B1', '--output=size,used,avail,pcent', '/']
    if runner == 'docker-df':
        return ['docker', 'system', 'df', '--format', '{{.Type}}|{{.TotalCount}}|{{.Active}}|{{.Size}}|{{.Reclaimable}}']
    if runner == 'docker-size':
        name = check.get('container')
        if not isinstance(name, str) or name not in {'9router', '10router'}:
            raise ValueError('storage container not allowed')
        template = '{{.State.Running}}|{{.SizeRw}}|{{.SizeRootFs}}|{{range .Mounts}}{{.Type}}={{.Name}}@{{.Destination}};{{end}}'
        return ['docker', 'inspect', '--size', '--format', template, name]
    raise ValueError('unreachable')


def connect(payload):
    import paramiko
    host = payload.get('host')
    try:
        address = ipaddress.ip_address(host)
    except Exception:
        raise ValueError('host must be an IPv4 literal')
    if address not in ipaddress.ip_network('100.64.0.0/10'):
        raise ValueError('host must be a documented Tailscale address')
    user = payload.get('user') or 'root'
    if not NAME.match(user):
        raise ValueError('bad user')
    key_path = os.environ.get(payload.get('authEnv') or '', '')
    password = None
    if not key_path:
        password = os.environ.get((payload.get('authEnv') or '') + '_PASSWORD') or None
    if not key_path and not password:
        raise ValueError('no credential configured')
    expected = os.environ.get(payload.get('hostKeyEnv') or '', '')
    if expected and not re.fullmatch(r'SHA256:[A-Za-z0-9+/]{43}', expected):
        raise ValueError('invalid host key pin')

    class Pin(paramiko.MissingHostKeyPolicy):
        def missing_host_key(self, client, hostname, key):
            actual = 'SHA256:' + base64.b64encode(hashlib.sha256(key.asbytes()).digest()).decode().rstrip('=')
            if expected != actual:
                raise RuntimeError('host key mismatch')

    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(Pin())
    kwargs = dict(username=user, timeout=12, auth_timeout=12, banner_timeout=12,
                  allow_agent=False, look_for_keys=False)
    if key_path:
        kwargs['key_filename'] = key_path
    else:
        kwargs['password'] = password
    client.connect(host, **kwargs)
    key = client.get_transport().get_remote_server_key()
    actual = 'SHA256:' + base64.b64encode(hashlib.sha256(key.asbytes()).digest()).decode().rstrip('=')
    if expected and expected != actual:
        client.close()
        raise RuntimeError('host key mismatch')
    return client, actual


def run_check(client, check):
    runner = check['runner']
    if runner == 'tcp':
        argv = ['ss', '-ltn']
    else:
        argv = build_argv(check)
    stdin, stdout, _ = client.exec_command(shlex.join(argv), timeout=20)
    # Docker/cloudflared writes ordinary logs to stderr. Combine streams before
    # reading, including buffered stderr, so a failure cannot disappear.
    stdout.channel.set_combine_stderr(True)
    raw = stdout.read(MAX_OUTPUT + 1)
    truncated = len(raw) > MAX_OUTPUT
    if truncated:
        stdout.channel.close()
        code = -1
    else:
        code = stdout.channel.recv_exit_status()
    text = raw[:MAX_OUTPUT].decode('utf-8', errors='replace')
    return {'argv': argv, 'code': code, 'output': text, 'truncated': truncated}


def main():
    raw = sys.stdin.read(40001)
    if len(raw) > 40000:
        raise ValueError('payload too large')
    payload = json.loads(raw)
    if not isinstance(payload, dict) or set(payload) != {'host', 'user', 'authEnv', 'hostKeyEnv', 'checks'}:
        raise ValueError('bad payload')
    checks = payload['checks']
    if not isinstance(checks, list) or not 1 <= len(checks) <= MAX_CHECKS:
        raise ValueError('bad checks')
    client, pin = connect(payload)
    results = []
    try:
        listening = None
        for check in checks:
            if not isinstance(check, dict) or check.get('kind') not in {'service', 'errors', 'dependencies', 'storage'}:
                raise ValueError('bad check kind')
            if check.get('runner') == 'tcp':
                if listening is None:
                    listing = run_check(client, {'kind': 'dependencies', 'runner': 'ss'})
                    listening = listing['output'] if listing['code'] == 0 else ''
                port = check.get('port')
                if not isinstance(port, int) or not 1 <= port <= 65535:
                    raise ValueError('bad port')
                found = bool(re.search(r':%d\b' % port, listening))
                results.append({'kind': 'dependencies', 'runner': 'tcp', 'host': check.get('host'),
                                'port': port, 'listening': found})
                continue
            outcome = run_check(client, check)
            entry = {'kind': check['kind'], 'runner': check['runner'], 'code': outcome['code'],
                     'output': outcome['output'], 'truncated': outcome['truncated']}
            if 'unit' in check:
                entry['unit'] = check['unit']
            if 'container' in check:
                entry['container'] = check['container']
            if 'dataset' in check:
                entry['dataset'] = check['dataset']
            entry['args'] = outcome['argv']
            results.append(entry)
    finally:
        client.close()
    print(json.dumps({'hostKey': pin, 'checks': results}))


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print(json.dumps({'error': 'VPS observation failed',
                          'errorType': type(exc).__name__ if type(exc).__name__.isidentifier() else 'Failure'}))
        sys.exit(1)
