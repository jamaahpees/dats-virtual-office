import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('creator', ROOT / 'create_profiles.py')
creator = importlib.util.module_from_spec(spec)
spec.loader.exec_module(creator)
CATALOG = json.loads((ROOT / 'config/catalog.json').read_text())


class ProvisionerTests(unittest.TestCase):
    def test_selection(self):
        creator.validate_catalog(CATALOG)
        self.assertEqual(len(creator.select_agents(CATALOG)), 85)
        self.assertEqual(len(creator.select_agents(CATALOG, all_agents=True)), 100)
        self.assertEqual(len(creator.select_agents(CATALOG, division='Sosial Media')), 20)
        with self.assertRaises(ValueError): creator.select_agents(CATALOG, ids='unknown')

    def test_all_personas_present(self):
        for agent in CATALOG['agents']:
            self.assertIn(agent['displayName'], (ROOT/'personas'/(agent['id']+'.md')).read_text())

    def test_dry_run_never_invokes_cli(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(creator.subprocess, 'run') as run:
            result=creator.create_one(CATALOG['agents'][0], Path(tmp), 'hermes')
            self.assertEqual(result['status'], 'planned')
            run.assert_not_called()
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_existing_profile_unchanged(self):
        a=CATALOG['agents'][0]
        with tempfile.TemporaryDirectory() as tmp, patch.object(creator.subprocess,'run') as run:
            home=Path(tmp); profile=home/'profiles'/a['profileName']; profile.mkdir(parents=True)
            soul=profile/'SOUL.md'; soul.write_text('existing user persona')
            result=creator.create_one(a,home,'hermes',True)
            self.assertEqual(result['status'],'skipped-existing')
            self.assertEqual(soul.read_text(),'existing user persona'); run.assert_not_called()

    def test_create_uses_argument_array_and_initializes_only_new_profile(self):
        a=CATALOG['agents'][0]
        with tempfile.TemporaryDirectory() as tmp:
            home=Path(tmp)
            def fake_run(args, **kwargs):
                self.assertEqual(args,['hermes','profile','create',a['profileName']])
                self.assertEqual(kwargs['env']['HERMES_HOME'],str(home))
                profile=home/'profiles'/a['profileName']; profile.mkdir(parents=True)
                (profile/'SOUL.md').write_text('seeded identity')
                return SimpleNamespace(returncode=0)
            with patch.object(creator.subprocess,'run',side_effect=fake_run):
                result=creator.create_one(a,home,'hermes',True)
            self.assertEqual(result['status'],'created-unverified')
            profile=home/'profiles'/a['profileName']
            self.assertEqual((profile/'SOUL.before-dats.md').read_text(),'seeded identity')
            self.assertFalse(json.loads((profile/'dats-template.json').read_text())['runtimeVerified'])

    def test_failure_does_not_claim_creation(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(creator.subprocess,'run',return_value=SimpleNamespace(returncode=1)):
            self.assertEqual(creator.create_one(CATALOG['agents'][0],Path(tmp),'hermes',True)['status'],'failed')


if __name__ == '__main__': unittest.main()
