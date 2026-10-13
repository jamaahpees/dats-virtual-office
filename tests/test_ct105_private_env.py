import importlib.util
import os
from pathlib import Path
import tempfile
import unittest


MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "ct105_private_env.py"
SPEC = importlib.util.spec_from_file_location("ct105_private_env", MODULE_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class Ct105PrivateEnvTests(unittest.TestCase):
    def test_loopback_binding_preserves_auth_and_sets_exact_public_origin(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / ".env.local"
            path.write_text(
                "DATS_AUTH_USER=commander\n"
                "DATS_AUTH_PASSWORD_HASH=scrypt$hash\n"
                "DATS_AUTH_TOTP_SECRET=BASE32SECRET\n"
                "DATS_PORT=9999\n"
                "DATS_HOST=127.0.0.1\n"
                "DATS_PUBLIC_ORIGIN=https://old.example\n"
                "DATS_PUBLIC_ORIGINS=https://old.example,https://other.example\n"
                "HERMES_SSH_DOC=/root/vps.md\n",
                encoding="utf-8",
            )
            os.chmod(path, 0o600)

            MODULE.configure(path, "https://dats.hanzserver.web.id")

            result = path.read_text(encoding="utf-8")
            self.assertIn("DATS_AUTH_PASSWORD_HASH=scrypt$hash\n", result)
            self.assertIn("DATS_AUTH_TOTP_SECRET=BASE32SECRET\n", result)
            self.assertIn("DATS_AUTH_TOTP_ENABLED=false\n", result)
            self.assertIn("HERMES_SSH_DOC=/root/vps.md\n", result)
            self.assertIn("DATS_HOST=127.0.0.1\n", result)
            self.assertIn("DATS_PORT=12801\n", result)
            self.assertIn("DATS_PUBLIC_ORIGINS=https://dats.hanzserver.web.id\n", result)
            self.assertNotIn("old.example", result)
            if os.name == "posix":
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    def test_rejects_non_https_origin_without_changing_file(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / ".env.local"
            original = "DATS_AUTH_PASSWORD_HASH=hash\nDATS_AUTH_TOTP_SECRET=totp\n"
            path.write_text(original, encoding="utf-8")
            os.chmod(path, 0o600)
            with self.assertRaises(ValueError):
                MODULE.configure(path, "http://dats.hanzserver.web.id")
            self.assertEqual(path.read_text(encoding="utf-8"), original)

    def test_requires_username_and_password_but_not_totp_for_initial_login(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / ".env.local"
            path.write_text("DATS_AUTH_USER=commander\nDATS_AUTH_PASSWORD_HASH=hash\n", encoding="utf-8")
            os.chmod(path, 0o600)
            MODULE.configure(path, "https://dats.hanzserver.web.id")
            self.assertIn("DATS_AUTH_TOTP_ENABLED=false\n", path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
