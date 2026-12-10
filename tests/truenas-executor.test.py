"""Offline regression tests. No SSH or production commands are dispatched."""
import ast
import importlib.util
import io
import json
import os
import sys
from pathlib import Path
import tempfile
import time
import types
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parents[1]


def load_script(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / 'scripts' / name)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


bridge = load_script('truenas-tunnel-ssh.py')
observer = load_script('vps-observer-ssh.py')


def remote_functions():
    # Execute only declarations; the remote entrypoint never runs in these tests.
    tree = ast.parse(bridge.REMOTE)
    tree.body = [node for node in tree.body if isinstance(node, (ast.Import, ast.ImportFrom, ast.FunctionDef))]
    namespace = {'operation_deadline': time.monotonic() + 45}
    with patch.dict(sys.modules, {'fcntl': types.SimpleNamespace()}):
        exec(compile(tree, '<remote-declarations>', 'exec'), namespace)
    return namespace


class ExecutorTests(unittest.TestCase):
    def test_observer_error_logs_use_a_recent_window(self):
        docker = observer.build_argv({'runner': 'docker-logs', 'container': 'tunnel'})
        journal = observer.build_argv({'runner': 'journalctl', 'unit': 'cloudflared'})
        self.assertEqual(docker, ['docker', 'logs', '--since', '120s', '--tail', '200', 'tunnel'])
        self.assertIn('--since', journal)
        self.assertIn('2 minutes ago', journal)

    def test_storage_observer_uses_fixed_read_only_router_checks(self):
        disk = observer.build_argv({'runner': 'disk', 'mount': '/'})
        docker_df = observer.build_argv({'runner': 'docker-df'})
        router = observer.build_argv({'runner': 'docker-size', 'container': '9router'})
        router10 = observer.build_argv({'runner': 'docker-size', 'container': '10router'})
        self.assertEqual(disk, ['df', '-B1', '--output=size,used,avail,pcent', '/'])
        self.assertEqual(docker_df[:3], ['docker', 'system', 'df'])
        self.assertIn('--size', router)
        self.assertEqual(router[-1], '9router')
        self.assertEqual(router10[-1], '10router')
        with self.assertRaises(ValueError):
            observer.build_argv({'runner': 'disk', 'mount': '/var/lib/docker'})
        with self.assertRaises(ValueError):
            observer.build_argv({'runner': 'docker-size', 'container': 'other'})

    def execute_fixture(self, action='restart', receipt=None, last=None):
        funcs = remote_functions()
        state = dict(exists=True, id='a' * 64, identityValid=True, running=True, state='running', connections=0, logReadable=True, errorCount=1, originHealthy=True)
        payload = dict(connector='nas', action=action, expectedId=state['id'], operationId='aaaaaaaa-aaaa-4aaa-aaaa-aaaaaaaaaaaa')
        ledger = {}
        writes, commands = [], []
        if receipt is not None: ledger[payload['operationId'] + '.json'] = receipt
        if last is not None: ledger['nas-last.json'] = {'at': last}
        funcs.update(inspect=lambda: state.copy(), private_dir=lambda path: None,
                     read_private=lambda path: ledger.get(path.name),
                     write_private=lambda path, data, exclusive=False: (writes.append((path.name, data)), ledger.update({path.name: data})),
                     sync_directory=lambda path: None,
                     run=lambda argv, timeout=10: (commands.append(argv) or (0, '')),
                     name='dats-nas-truenas-root-tunnel')
        return funcs, payload, state, writes, commands

    def test_mutation_targets_inspected_id_and_persists_receipt_first(self):
        funcs, payload, state, writes, commands = self.execute_fixture()
        def command(argv, timeout=10):
            self.assertEqual(len(writes), 2)
            commands.append(argv)
            return 0, ''
        funcs['run'] = command
        funcs['execute'](payload)
        self.assertEqual(commands, [['docker', 'restart', '--time', '10', state['id']]])
        self.assertEqual(writes[0][1]['state'], 'sent')

    def test_uncertain_receipt_reconciles_without_replay(self):
        receipt = dict(connector='nas', action='restart', expectedId='a' * 64, at=1, state='sent')
        funcs, payload, _, writes, commands = self.execute_fixture(receipt=receipt)
        result = funcs['execute'](payload)
        self.assertTrue(result['reconciled'])
        self.assertEqual(commands, [])
        self.assertEqual(writes, [])

    def test_cooldown_blocks_new_operation(self):
        import time
        funcs, payload, _, writes, commands = self.execute_fixture(last=time.time())
        with self.assertRaisesRegex(ValueError, 'Cooldown'):
            funcs['execute'](payload)
        self.assertEqual(commands, [])
        self.assertEqual(writes, [])

    def test_healthy_connector_is_never_mutated(self):
        funcs, payload, state, writes, commands = self.execute_fixture()
        state.update(connections=4, errorCount=0)
        result = funcs['execute'](payload)
        self.assertFalse(result['applied'])
        self.assertEqual(commands, [])
        self.assertEqual(writes, [])

    def test_changed_identity_blocks_operation(self):
        funcs, payload, state, writes, commands = self.execute_fixture()
        state['id'] = 'b' * 64
        with self.assertRaises(ValueError): funcs['execute'](payload)
        self.assertEqual(commands, [])

    def test_slow_preinspection_cannot_dispatch_mutation(self):
        funcs, payload, state, writes, commands = self.execute_fixture()
        funcs['operation_deadline'] = time.monotonic() + 20
        with self.assertRaisesRegex(ValueError, 'deadline'):
            funcs['execute'](payload)
        self.assertEqual(commands, [])
        self.assertEqual(writes, [])

    def test_registration_logs_only_cover_current_incarnation(self):
        funcs = remote_functions()
        started = '2026-10-12T01:00:00.123456789Z'
        reference = 'cloudflare/cloudflared@sha256:9b49eed8f62806d5d45ddf59ecefb5710429598ea6d3fcccd2af938f621b2b07'
        container = '|'.join(json.dumps(value) for value in ['a' * 64, reference,
                            {'Running': True, 'Status': 'running', 'StartedAt': started}, True, ['ALL'], []])
        calls = []
        def command(argv, timeout=10):
            calls.append(argv)
            if argv[1] == 'inspect': return 0, container
            if argv[1] == 'logs':
                # A previous process registered; the restarted process has not.
                if '--since' not in argv: return 0, 'Registered tunnel connection connIndex=0'
                return 0, 'INFO current process started' if argv[3] == started else ''
            raise AssertionError('Unexpected command')
        funcs.update(run=command, name='fixed-container', image=reference)
        with patch('urllib.request.build_opener', side_effect=RuntimeError('offline fixture')):
            state = funcs['inspect']()
        self.assertIsNone(state['connections'])
        self.assertTrue(state['logReadable'])
        logs = [argv for argv in calls if argv[1] == 'logs']
        self.assertEqual(logs[0][3], started)
        self.assertGreaterEqual(float(logs[1][3]), 1791766800)

    def test_missing_process_incarnation_is_not_observed_as_healthy(self):
        funcs = remote_functions()
        reference = 'pinned-image'
        text = '|'.join(json.dumps(value) for value in ['a' * 64, reference,
                        {'Running': True, 'Status': 'running'}, True, ['ALL'], []])
        funcs.update(run=lambda *args: (0, text), name='fixed', image=reference)
        with self.assertRaisesRegex(ValueError, 'incarnation'):
            funcs['inspect']()

    def test_paused_container_is_not_running_evidence(self):
        funcs = remote_functions()
        reference = 'pinned-image'
        text = '|'.join(json.dumps(value) for value in ['a' * 64, reference,
                        {'Running': True, 'Paused': True, 'Status': 'paused', 'StartedAt': '2026-10-12T01:00:00.000000000Z'}, True, ['ALL'], []])
        funcs.update(run=lambda argv, timeout=10: (0, text if argv[1] == 'inspect' else 'Registered tunnel connection connIndex=0'), name='fixed', image=reference)
        with patch('urllib.request.build_opener', side_effect=RuntimeError('offline fixture')):
            state = funcs['inspect']()
        self.assertFalse(state['running'])

    def test_payload_rejects_arbitrary_scope_before_connect(self):
        for payload in [
            {'connector': 'nas', 'action': 'delete', 'expectedId': '', 'operationId': ''},
            {'connector': 'nas;rm -rf /', 'action': 'inspect', 'expectedId': '', 'operationId': ''},
            {'connector': 'nas', 'action': 'start', 'expectedId': 'a' * 64, 'operationId': 'invalid'},
        ]:
            with self.assertRaises(ValueError):
                bridge.validate(payload)

    def test_healthy_requires_verified_identity(self):
        funcs = remote_functions()
        state = dict(running=True, connections=4, logReadable=True, errorCount=0, originHealthy=True, identityValid=False)
        self.assertFalse(funcs['healthy'](state))

    @unittest.skipUnless(hasattr(os, 'O_NOFOLLOW'), 'Remote ledger uses Linux O_NOFOLLOW')
    def test_existing_receipt_permissions_are_checked_before_overwrite(self):
        funcs = remote_functions()
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'receipt.json'
            target.write_text('original')
            target.chmod(0o644)
            with self.assertRaises(ValueError):
                funcs['write_private'](target, {'at': 1})
            self.assertEqual(target.read_text(), 'original')

    def test_observer_captures_stderr_and_flags_truncation(self):
        class Channel:
            def recv_exit_status(self): return 0
            def close(self): pass
        class Stream(io.BytesIO):
            channel = Channel()
        class Client:
            def exec_command(self, command, timeout):
                self.combined = False
                channel = Channel()
                channel.set_combine_stderr = lambda enabled: setattr(self, 'combined', enabled)
                stream = Stream(b'ERROR token=private-value\n' + b'x' * observer.MAX_OUTPUT)
                stream.channel = channel
                return None, stream, Stream(b'')
        client = Client()
        outcome = observer.run_check(client, {'runner': 'docker-logs', 'container': 'tunnel'})
        self.assertTrue(client.combined)
        self.assertTrue(outcome['truncated'])
        self.assertLessEqual(len(outcome['output']), observer.MAX_OUTPUT)


if __name__ == '__main__':
    unittest.main()
