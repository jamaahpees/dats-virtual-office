"""Read-only capability collector; fixtures do not contact Hermes."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
import contextlib
import io
import types

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('capabilities', ROOT / 'scripts/hermes-capability-ssh.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class CapabilityTests(unittest.TestCase):
    def test_source_presence_is_not_runtime_readiness(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'hermes_cli').mkdir()
            (root / 'hermes_cli/kanban_db.py').write_text('def list_tasks(): pass\n')
            (root / 'profiles/dats-ceo').mkdir(parents=True)
            (root / 'profiles/dats-ceo/SOUL.md').write_text('secret fixture not exported')
            before = sorted(str(p.relative_to(root)) for p in root.rglob('*'))
            value = module.inspect_source(root, root)
            self.assertEqual(value['capabilities']['kanban']['source_status'], 'present')
            self.assertEqual(value['capabilities']['kanban']['runtime_status'], 'not_probed')
            self.assertEqual(value['capabilities']['api_server']['source_status'], 'absent')
            self.assertEqual(value['profiles'], ['dats-ceo'])
            self.assertNotIn('secret fixture', json.dumps(value))
            self.assertEqual(before, sorted(str(p.relative_to(root)) for p in root.rglob('*')))

    def test_missing_sources_remain_unverified(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            value = module.inspect_source(root, root)
            self.assertEqual(value['profiles'], [])
            self.assertTrue(all(c['runtime_status'] == 'not_probed' for c in value['capabilities'].values()))
            self.assertFalse(value['model_invoked'])
            self.assertFalse(value['remote_mutation'])

    def test_outer_bridge_requires_explicit_mode_and_no_payload(self):
        self.assertEqual(module.validate_arguments(['--live']), None)
        for args in [[], ['--live', '--command', 'id'], ['--provision'], ['--live', '--live']]:
            with self.assertRaises(ValueError):
                module.validate_arguments(args)

    def test_live_receipt_reports_selected_ssh_transport_and_closes_connection(self):
        for transport in ['lan', 'tailscale']:
            client = Mock()
            stdout = Mock()
            stdout.read.return_value = json.dumps({'transport': 'ssh-tailscale-pinned',
                                                  'remote_mutation': False, 'model_invoked': False}).encode()
            stdout.channel.recv_exit_status.return_value = 0
            client.exec_command.return_value = (None, stdout, None)
            bridge = types.SimpleNamespace(connect=lambda: (client, 'pin'))
            loader = Mock()
            output = io.StringIO()
            with patch.object(module.sys, 'argv', ['probe', '--live']), \
                 patch.dict('os.environ', {'HERMES_SSH_TRANSPORT': transport}), \
                 patch.object(module.importlib.util, 'spec_from_file_location', return_value=types.SimpleNamespace(loader=loader)), \
                 patch.object(module.importlib.util, 'module_from_spec', return_value=bridge), \
                 contextlib.redirect_stdout(output):
                module.main()
            receipt = json.loads(output.getvalue())
            self.assertEqual(receipt['transport'], 'ssh-' + transport + '-pinned')
            self.assertFalse(receipt['model_invoked'])
            client.close.assert_called_once()


if __name__ == '__main__':
    unittest.main()
