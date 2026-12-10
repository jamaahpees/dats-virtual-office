"""Fixed, tool-free Hermes inference over the existing CT105 SSH/Tailscale route.

Credentials remain in the external VPS document. User text is stdin, never shell code.
No remote installer, gateway restart, network change, or config edit is performed.
"""
import base64
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import shlex
import socket
import sys

REMOTE = r'''
import contextlib, io, json, logging, os, sys, uuid
from pathlib import Path
logging.disable(logging.CRITICAL)
payload = json.load(sys.stdin)
try:
 with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
  os.environ['HERMES_SINGLE_QUERY_SESSION'] = '1'
  os.environ['HERMES_SESSION_SOURCE'] = 'dats_ceo'
  from dotenv import load_dotenv
  load_dotenv('/root/.hermes/.env', override=False)
  from hermes_cli.config import load_config_readonly
  from hermes_cli.runtime_provider import resolve_runtime_provider
  from run_agent import AIAgent
  cfg=load_config_readonly(); model=cfg.get('model', {}).get('default', '')
  runtime=resolve_runtime_provider(requested=cfg.get('model', {}).get('provider'), target_model=model)
  agent=AIAgent(model=model,base_url=runtime.get('base_url'),api_key=runtime.get('api_key'),
    provider=runtime.get('provider'),api_mode=runtime.get('api_mode'),
    enabled_toolsets=[],max_iterations=2,max_tokens=1800,quiet_mode=True,
    skip_context_files=True,load_soul_identity=False,skip_memory=True,
    skip_background_review=True,save_trajectories=False,run_budget_seconds=90,
    session_id='dats-ceo-'+uuid.uuid4().hex,platform='tool')
  agent._persist_disabled=True
  if agent.tools or agent.valid_tool_names: raise RuntimeError('Tools must be disabled')
  response=agent.run_conversation(payload['prompt'],system_message=payload['system'])
  text=response.get('final_response') or response.get('response') or ''
  if hasattr(agent,'close'): agent.close()
 print(json.dumps({'text':text,'model':model,'tools_enabled':False}))
except Exception as exc:
 print(json.dumps({'error':'Hermes inference failed','error_type':type(exc).__name__}))
 sys.exit(1)
'''


def documented_target(doc, transport='tailscale'):
    if transport == 'lan':
        match = re.search(r'^ssh\s+root@([0-9.]+)\s+(\S+)\s*$', doc, re.M)
        if not match:
            raise ValueError('LAN SSH document is invalid')
        host, password = match.groups()
        address = ipaddress.ip_address(host)
        if not any(address in ipaddress.ip_network(network) for network in ['10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16']):
            raise ValueError('LAN SSH target must be RFC1918 IPv4')
        return host, password
    if transport != 'tailscale':
        raise ValueError('Unknown Hermes SSH transport')
    match = re.search(r'\*\*SSH \(Tailscale Langsung\)\*\*\s*\|\s*`([^`]+)`', doc)
    if not match or ipaddress.ip_address(match.group(1)) not in ipaddress.ip_network('100.64.0.0/10'):
        raise ValueError('Documented Tailscale SSH host is missing')
    password_line = next((s for s in doc.splitlines() if re.search(r'password|sandi', s, re.I)), '')
    password_match = re.search(r'`([^`]+)`', password_line)
    password = password_match.group(1) if password_match else re.split(r'password\s*:', password_line, flags=re.I)[-1].strip()
    return match.group(1), password or None


def connect():
    import paramiko
    doc_path = os.environ.get('HERMES_SSH_DOC', '')
    if not doc_path:
        raise RuntimeError('HERMES_SSH_DOC is not configured')
    doc = Path(doc_path).read_text(encoding='utf-8-sig')
    host, fallback_password = documented_target(doc, os.environ.get('HERMES_SSH_TRANSPORT', 'tailscale'))
    expected = os.environ.get('HERMES_SSH_HOSTKEY_SHA256', '')
    if expected and not re.fullmatch(r'SHA256:[A-Za-z0-9+/]{43}', expected):
        raise RuntimeError('Invalid SSH host key pin')
    if not expected:
        if '--probe' not in sys.argv:
            raise RuntimeError('SSH host key must be pinned before inference')
        # Discovery is a handshake only. Never send credentials to an unpinned host.
        with socket.create_connection((host, 22), timeout=12) as sock:
            transport = paramiko.Transport(sock)
            try:
                transport.start_client(timeout=12)
                key = transport.get_remote_server_key()
                actual = 'SHA256:' + base64.b64encode(hashlib.sha256(key.asbytes()).digest()).decode().rstrip('=')
                return None, actual
            finally:
                transport.close()
    key_path = os.environ.get('HERMES_SSH_KEY', '')
    private_key = None
    if key_path:
        candidate = Path(key_path)
        if not candidate.is_absolute():
            candidate = Path(__file__).resolve().parents[1] / candidate
        if candidate.is_symlink() or not candidate.is_file():
            raise RuntimeError('Configured SSH key is missing or not a regular file')
        key_path = str(candidate.resolve())
        password = fallback_password
        key_error = None
        for key_type in (paramiko.RSAKey, paramiko.Ed25519Key, paramiko.ECDSAKey):
            try:
                private_key = key_type.from_private_key_file(key_path)
                break
            except paramiko.SSHException as exc:
                key_error = exc
        if private_key is None:
            raise RuntimeError('Configured SSH key could not be loaded') from key_error
    else:
        password = fallback_password
        if not password:
            raise RuntimeError('Documented SSH password is missing')
    class PinnedHostPolicy(paramiko.MissingHostKeyPolicy):
        def missing_host_key(self, client, hostname, key):
            actual = 'SHA256:' + base64.b64encode(hashlib.sha256(key.asbytes()).digest()).decode().rstrip('=')
            if expected != actual:
                raise RuntimeError('SSH host key mismatch')
    client = paramiko.SSHClient()
    # Paramiko calls this policy after handshake and before password authentication.
    client.set_missing_host_key_policy(PinnedHostPolicy())
    auth_method = 'publickey' if private_key is not None else 'password'
    try:
        try:
            client.connect(host, username='root', password=password, pkey=private_key, timeout=12,
                           auth_timeout=12, banner_timeout=12, allow_agent=False, look_for_keys=False)
        except paramiko.AuthenticationException:
            if private_key is None or not password:
                raise
            client.close()
            client = paramiko.SSHClient()
            client.set_missing_host_key_policy(PinnedHostPolicy())
            client.connect(host, username='root', password=password, timeout=12,
                           auth_timeout=12, banner_timeout=12, allow_agent=False, look_for_keys=False)
            auth_method = 'password'
    except Exception:
        client.close()
        raise
    key = client.get_transport().get_remote_server_key()
    actual = 'SHA256:' + base64.b64encode(hashlib.sha256(key.asbytes()).digest()).decode().rstrip('=')
    if expected and expected != actual:
        client.close()
        raise RuntimeError('SSH host key mismatch')
    if '--probe' not in sys.argv and not expected:
        client.close()
        raise RuntimeError('SSH host key must be pinned before inference')
    client._dats_authenticated_by = auth_method
    return client, actual


def main():
    payload = None
    if '--probe' not in sys.argv:
        raw = sys.stdin.read(80001)
        if len(raw) > 80000:
            raise RuntimeError('Inference input exceeds limit')
        payload = json.loads(raw)
        if not isinstance(payload, dict) or set(payload) != {'prompt', 'system'} or not all(isinstance(v, str) and len(v) <= 20000 for v in payload.values()):
            raise RuntimeError('Invalid inference payload')
    client, key = connect()
    if client is None:
        print(json.dumps({'available':False,'authenticated':False,'host_key':key,
                          'transport':'ssh-tailscale','tools_enabled':False}))
        return
    try:
        if '--probe' in sys.argv:
            _, stdout, _ = client.exec_command('/usr/local/lib/hermes-agent/venv/bin/hermes --version', timeout=15)
            version = stdout.read(65536).decode('utf-8', errors='replace').splitlines()
            if stdout.channel.recv_exit_status() != 0 or not version:
                raise RuntimeError('Hermes version probe failed')
            print(json.dumps({'available':True,'version':version[0] if version else '',
                              'host_key':key,'transport':'ssh-'+os.environ.get('HERMES_SSH_TRANSPORT','tailscale'),'tools_enabled':False}))
            return
        command = 'cd /usr/local/lib/hermes-agent && /usr/local/lib/hermes-agent/venv/bin/python -c ' + shlex.quote(REMOTE)
        stdin, stdout, _ = client.exec_command(command, timeout=110)
        stdin.write(json.dumps(payload)); stdin.flush(); stdin.channel.shutdown_write()
        output = stdout.read(1048576).decode('utf-8', errors='replace')
        # Only the fixed JSON response crosses the adapter, never remote stderr/config.
        data = json.loads(output)
        if not isinstance(data, dict) or ('error' not in data and (data.get('tools_enabled') is not False or not isinstance(data.get('text'), str) or not isinstance(data.get('model'), str))):
            raise RuntimeError('Invalid Hermes response')
        print(json.dumps(data))
        if stdout.channel.recv_exit_status() != 0 or 'error' in data:
            sys.exit(1)
    finally:
        client.close()


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print(json.dumps({'error':'Hermes SSH adapter unavailable','error_type':type(exc).__name__}))
        sys.exit(1)
