"""LAN routing is explicit, private, pinned; no network calls in these tests."""
import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('bridge', ROOT / 'scripts/hermes-ssh.py')
bridge = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bridge)


class LanRoutingTests(unittest.TestCase):
    def test_explicit_lan_document(self):
        host, password = bridge.documented_target('ssh root@192.168.1.38 fixture-only\n', 'lan')
        self.assertEqual(host, '192.168.1.38')
        self.assertEqual(password, 'fixture-only')

    def test_lan_never_accepts_public_loopback_or_tailnet(self):
        for host in ['8.8.8.8', '127.0.0.1', '100.64.0.1', '169.254.1.1']:
            with self.assertRaises(ValueError):
                bridge.documented_target('ssh root@'+host+' fixture-only', 'lan')

    def test_transport_is_explicit_and_tailscale_is_preserved(self):
        doc = '**SSH (Tailscale Langsung)** | `100.64.0.1`\npassword: `fixture-only`'
        self.assertEqual(bridge.documented_target(doc, 'tailscale')[0], '100.64.0.1')
        for mode in ['auto', 'public', '', 'LAN']:
            with self.assertRaises(ValueError):
                bridge.documented_target(doc, mode)
        with self.assertRaises(ValueError):
            bridge.documented_target('ssh root@192.168.1.38 fixture-only', 'tailscale')


if __name__ == '__main__':
    unittest.main()
