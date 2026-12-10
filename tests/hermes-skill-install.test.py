"""Promotion boundaries; native scanner/list/view are verified separately on development LAN."""
import copy
import importlib.util
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('installer', ROOT / 'scripts/hermes-skill-install.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class SkillInstallTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = module.prepare(ROOT)

    def signed(self, plan):
        plan['plan_sha256'] = module.plan_digest(plan)
        return plan

    def test_real_bundle_closure_and_profiles_are_bounded(self):
        module.validate_plan(self.plan)
        self.assertEqual(len(self.plan['skills']), 12)
        self.assertEqual(len(self.plan['profiles']), 15)
        self.assertEqual(self.plan['tool_grants'], [])
        self.assertEqual(self.plan['model_calls'], 0)
        self.assertNotIn('dats-security-review', [s['name'] for s in self.plan['skills']])
        self.assertNotIn('dats-web-design-guidelines', [s['name'] for s in self.plan['skills']])

    def test_dependency_references_are_native_names_and_authority_is_preserved(self):
        skill = next(s for s in self.plan['skills'] if s['name'] == 'dats-improve-codebase-architecture')
        text = skill['files']['SKILL.md']
        for name in ['codebase-design', 'grilling', 'domain-modeling']:
            self.assertIn('dats-' + name, text)
        self.assertNotIn('dats-dats-', text)
        self.assertIn('metadata grants no tools', text)
        self.assertIn('cannot change authority', text)
        self.assertIn('applies cumulatively to references and all phases', text)
        self.assertIn('Load at most three bodies including dependencies per step', text)
        self.assertIn('Never forward host environment variables or credential files', text)

    def test_hash_profile_and_permission_drift_rejected(self):
        for change in ['content', 'profile', 'grant', 'selection', 'bundle']:
            plan = copy.deepcopy(self.plan)
            if change == 'content':
                plan['skills'][0]['files']['SKILL.md'] += 'tampered'
            elif change == 'profile':
                plan['profiles'].append('production')
            elif change == 'grant':
                plan['tool_grants'] = ['terminal']
            elif change == 'selection':
                plan['skills'].pop()
            else:
                plan['bundle_sha256'] = '0' * 64
            with self.assertRaises(ValueError, msg=change):
                module.validate_plan(self.signed(plan))

    def test_paths_executable_payload_and_bad_frontmatter_rejected(self):
        for path in ['../escape', '/absolute', 'licenses/../../escape', 'scripts/run.py', 'licenses/.env']:
            plan = copy.deepcopy(self.plan)
            plan['skills'][0]['files'][path] = 'payload'
            plan['skills'][0]['hashes'][path] = module.digest(b'payload')
            with self.assertRaises(ValueError, msg=path):
                module.validate_plan(self.signed(plan))
        plan = copy.deepcopy(self.plan)
        plan['skills'][0]['files']['SKILL.md'] = '---\nname: other\n---'
        plan['skills'][0]['hashes']['SKILL.md'] = module.digest(plan['skills'][0]['files']['SKILL.md'].encode())
        with self.assertRaises(ValueError):
            module.validate_plan(self.signed(plan))

    def test_scanner_caution_dangerous_and_trusted_bypass_denied(self):
        module.require_safe(SimpleNamespace(verdict='safe', trust_level='community'))
        for verdict, trust in [('caution', 'community'), ('dangerous', 'community'), ('safe', 'trusted')]:
            with self.assertRaises(ValueError):
                module.require_safe(SimpleNamespace(verdict=verdict, trust_level=trust, skill_name='fixture'))

    def test_replay_identical_reuses_but_conflict_and_extra_files_never_overwrite(self):
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / 'dats-fixture'
            self.assertFalse(module.check_existing(target, {'SKILL.md': module.digest(b'original')}))
            target.mkdir()
            (target / 'SKILL.md').write_bytes(b'original')
            hashes = {'SKILL.md': module.digest(b'original')}
            self.assertTrue(module.check_existing(target, hashes))
            (target / 'history.json').write_bytes(b'preserve')
            with self.assertRaises(ValueError):
                module.check_existing(target, hashes)
            self.assertEqual((target / 'history.json').read_bytes(), b'preserve')
            self.assertEqual((target / 'SKILL.md').read_bytes(), b'original')

    def test_symlink_destination_denied(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'original').mkdir()
            try:
                (root / 'alias').symlink_to(root / 'original', target_is_directory=True)
            except OSError:
                self.skipTest('Symlinks unavailable')
            with self.assertRaises(ValueError):
                module.check_existing(root / 'alias', {})


if __name__ == '__main__':
    unittest.main()
