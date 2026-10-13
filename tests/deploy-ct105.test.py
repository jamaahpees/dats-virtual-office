import importlib.util
from pathlib import Path
import tempfile
import tarfile
import unittest

SPEC = importlib.util.spec_from_file_location("deploy_ct105", Path(__file__).parents[1] / "scripts" / "deploy-ct105.py")
DEPLOY = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(DEPLOY)


class DeployArchiveTests(unittest.TestCase):
    def test_release_archive_keeps_mosque_models_and_layout_assets(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "src"
            (root / "dist" / "assets" / "mosque" / "models").mkdir(parents=True)
            (root / "dist" / "assets" / "mosque" / "models" / "mosque-standard.glb").write_bytes(b"glb")
            (root / "dist" / "assets" / "office-layout.js").write_text("layout", encoding="utf-8")
            archive_path = Path(tmp) / "release.tgz"
            DEPLOY.build_archive(root, archive_path, include_glb=True)
            with tarfile.open(archive_path, "r:gz") as archive:
                names = set(archive.getnames())
            self.assertIn("dist/assets/mosque/models/mosque-standard.glb", names)
            self.assertIn("dist/assets/office-layout.js", names)

    def test_glb_excluded_by_default_but_included_when_requested(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "src"
            root.mkdir()
            (root / "app.js").write_text("ok", encoding="utf-8")
            (root / "mosque.glb").write_bytes(b"glb")
            excluded = Path(tmp) / "excluded.tgz"
            included = Path(tmp) / "included.tgz"
            DEPLOY.build_archive(root, excluded)
            DEPLOY.build_archive(root, included, include_glb=True)
            with tarfile.open(excluded, "r:gz") as archive:
                self.assertEqual(archive.getnames(), ["app.js"])
            with tarfile.open(included, "r:gz") as archive:
                self.assertEqual(archive.getnames(), ["app.js", "mosque.glb"])


    def test_release_archive_includes_approved_audio_and_excludes_other_mp3(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "src"
            (root / "playlist sound").mkdir(parents=True)
            (root / "adzan").mkdir(parents=True)
            (root / "other").mkdir(parents=True)
            (root / "playlist sound" / "song.mp3").write_bytes(b"mp3")
            (root / "adzan" / "mecca.mp3").write_bytes(b"mp3")
            (root / "other" / "random.mp3").write_bytes(b"mp3")
            archive_path = Path(tmp) / "audio-release.tgz"
            DEPLOY.build_archive(root, archive_path)
            with tarfile.open(archive_path, "r:gz") as archive:
                names = set(archive.getnames())
            self.assertIn("playlist sound/song.mp3", names)
            self.assertIn("adzan/mecca.mp3", names)
            self.assertNotIn("other/random.mp3", names)

    def test_private_env_keys_and_staging_are_never_in_release_archive(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "src"
            (root / "env").mkdir(parents=True)
            (root / "update" / "staging").mkdir(parents=True)
            (root / "env" / "DATS_SSH_KEY").write_text("private", encoding="utf-8")
            (root / "env" / "DATS_SSH_KEY.pub").write_text("public", encoding="utf-8")
            (root / "update" / "staging" / "package.json").write_text("{}", encoding="utf-8")
            (root / ".env.local").write_text("secret", encoding="utf-8")
            (root / "app.js").write_text("ok", encoding="utf-8")
            archive_path = Path(tmp) / "safe-release.tgz"
            DEPLOY.build_archive(root, archive_path)
            with tarfile.open(archive_path, "r:gz") as archive:
                names = set(archive.getnames())
            self.assertEqual(names, {"app.js"})


if __name__ == "__main__":
    unittest.main()
