"""Explicit read-only inventory through the configured pinned SSH bridge.

No provider/config/secret values, DB content, model calls or remote writes.
Source presence is intentionally distinct from a running native capability.
"""
import importlib.util
import inspect
import json
import os
from pathlib import Path
import shlex
import sys

SOURCE_FILES = {
    'profiles': 'hermes_cli/profiles.py',
    'sessions': 'hermes_state.py',
    'skills': 'tools/skills_tool.py',
    'api_server': 'gateway/platforms/api_server.py',
    'runs': 'gateway/platforms/api_server_runs.py',
    'kanban': 'hermes_cli/kanban_db.py',
    'dispatcher': 'gateway/kanban_watchers_dispatcher.py',
    'delegation': 'tools/delegate_tool.py',
}


def inspect_source(root, home):
    import ast
    import hashlib
    import re

    capabilities = {}
    for name, relative in SOURCE_FILES.items():
        file = root / relative
        value = {'source_path': relative, 'source_status': 'absent', 'runtime_status': 'not_probed'}
        if file.is_file() and not file.is_symlink() and file.stat().st_size <= 2 * 1024 * 1024:
            content = file.read_bytes()
            tree = ast.parse(content)
            value.update(source_status='present', sha256=hashlib.sha256(content).hexdigest(),
                         symbols=[node.name for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))][:100])
        capabilities[name] = value
    profiles_root = home / 'profiles'
    profiles = sorted(p.name for p in profiles_root.iterdir()
                      if re.fullmatch(r'dats-[a-z0-9-]{1,80}', p.name)
                      and p.is_dir() and not p.is_symlink()
                      and any((p / name).is_file() for name in ['SOUL.md', 'config.yaml', 'profile.yaml']))[:200] if profiles_root.is_dir() else []
    return {'schema_version': 1, 'evidence_type': 'live_observation', 'capabilities': capabilities,
            'profiles': profiles, 'model_invoked': False, 'remote_mutation': False,
            'queue_inspected': False, 'secret_values_exported': False}


def inspect_host():
    import datetime
    import os
    import platform
    import subprocess
    import urllib.error
    import urllib.request

    root = Path('/usr/local/lib/hermes-agent')
    result = inspect_source(root, Path('/root/.hermes'))
    result['observed_at'] = datetime.datetime.now(datetime.timezone.utc).isoformat()
    result['transport'] = 'ssh-tailscale-pinned'
    result['host'] = {'os': platform.system(), 'architecture': platform.machine(),
                      'python': platform.python_version(), 'uid': os.getuid(), 'cpu_count': os.cpu_count()}
    for field, argv in [('revision', ['git', '--no-optional-locks', '-C', str(root), 'rev-parse', 'HEAD']),
                        ('version', [str(root / 'venv/bin/hermes'), '--version'])]:
        try:
            value = subprocess.run(argv, capture_output=True, text=True, timeout=5, check=True).stdout.strip()
            result[field] = value[:160] if len(value.splitlines()) == 1 else None
        except (OSError, subprocess.SubprocessError):
            result[field] = None
    try:
        stats = os.statvfs(str(root))
        result['host']['disk_free_bytes'] = stats.f_bavail * stats.f_frsize
        for line in Path('/proc/meminfo').read_text().splitlines():
            key, value = line.split(':', 1)
            if key in ['MemTotal', 'MemAvailable']:
                result['host'][key] = int(value.strip().split()[0]) * 1024
        for filename in ['memory.max', 'cpu.max', 'pids.max']:
            file = Path('/sys/fs/cgroup') / filename
            if file.is_file():
                result['host']['cgroup_' + filename.replace('.', '_')] = file.read_text().strip()[:80]
    except (OSError, ValueError):
        result['host']['resource_probe_incomplete'] = True
    # Exact documented native endpoint. No redirects, authentication changes or retries.
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None
    status = None
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
        with opener.open('http://127.0.0.1:8642/v1/capabilities', timeout=3) as response:
            status = response.status
            data = json.loads(response.read(32769))
            if data.get('object') == 'hermes.api_server.capabilities':
                result['api_features'] = {k: v for k, v in data.get('features', {}).items()
                                          if isinstance(k, str) and len(k) < 80 and type(v) is bool}
    except urllib.error.HTTPError as error:
        status = error.code
    except (OSError, ValueError):
        pass
    result['api_probe'] = {'endpoint': 'http://127.0.0.1:8642/v1/capabilities',
                           'http_status': status, 'authenticated': False,
                           'status': 'reachable_auth_required' if status in [401, 403] else
                                     'reachable_unverified' if status else 'unavailable_at_documented_default'}
    return result


def validate_arguments(args):
    if args != ['--live']:
        raise ValueError('Use --live for the fixed read-only capability probe')


def main():
    validate_arguments(sys.argv[1:])
    spec = importlib.util.spec_from_file_location('bridge', Path(__file__).with_name('hermes-ssh.py'))
    bridge = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bridge)
    client, _ = bridge.connect()
    if client is None:
        raise RuntimeError('Pinned authenticated SSH is required')
    remote = ('from pathlib import Path\nimport json\nSOURCE_FILES = ' + repr(SOURCE_FILES) + '\n' +
              inspect.getsource(inspect_source) + '\n' + inspect.getsource(inspect_host) +
              '\nprint(json.dumps(inspect_host()))\n')
    try:
        command = '/usr/local/lib/hermes-agent/venv/bin/python -B -c ' + shlex.quote(remote)
        _, stdout, _ = client.exec_command(command, timeout=25)
        output = stdout.read(65537)
        if len(output) > 65536 or stdout.channel.recv_exit_status() != 0:
            raise RuntimeError('Capability probe failed')
        value = json.loads(output)
        if value.get('remote_mutation') is not False or value.get('model_invoked') is not False:
            raise RuntimeError('Invalid capability receipt')
        value['transport'] = 'ssh-' + os.environ.get('HERMES_SSH_TRANSPORT', 'tailscale') + '-pinned'
        print(json.dumps(value, indent=2))
    finally:
        client.close()


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        print(json.dumps({'status': 'unavailable', 'error_type': type(error).__name__,
                          'model_invoked': False, 'remote_mutation': False}))
        sys.exit(1)
