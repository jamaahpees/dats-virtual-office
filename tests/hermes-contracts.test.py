"""Contract and provenance negative cases; no executor or model calls."""
import copy
import importlib.util
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('contracts', ROOT / 'scripts/hermes-contracts.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class ContractTests(unittest.TestCase):
    def setUp(self):
        self.job = json.loads((ROOT / 'config/hermes-ecosystem/examples/job-code-plan.example.json').read_text())
        self.ledger = json.loads((ROOT / 'config/hermes-ecosystem/examples/question-ledger.example.json').read_text())

    def test_templates_validate_without_becoming_executable(self):
        result = module.validate_job(self.job)
        self.assertEqual(result['valid'], True)
        self.assertEqual(result['executable'], False)
        self.assertEqual(result['evidence_type'], 'static')

    def test_digest_is_order_independent_but_binds_scope_and_identity(self):
        expected = module.job_digest(self.job)
        self.assertEqual(expected, module.job_digest(dict(reversed(list(self.job.items())))))
        changed = copy.deepcopy(self.job)
        changed['authority']['approval_ref'] = 'opaque-approval-ref'
        changed['spec_digest'] = 'sha256:' + '0' * 64
        self.assertEqual(expected, module.job_digest(changed))
        for field in ['expected_revision', 'project_id', 'environment']:
            changed = copy.deepcopy(self.job)
            changed['target'][field] += '-changed'
            self.assertNotEqual(expected, module.job_digest(changed))
        changed = copy.deepcopy(self.job)
        changed['authority']['actor_ref'] = 'actor:other'
        self.assertNotEqual(expected, module.job_digest(changed))

    def test_invalid_schema_budget_review_and_digest_rejected(self):
        mutations = [
            lambda j: j.update(arbitrary_shell='id'),
            lambda j: j['operation']['params'].update(command='id'),
            lambda j: j['budget'].update(total_tokens=1),
            lambda j: j['reviewer'].update(profile_id=j['executor']['profile_id']),
            lambda j: j.update(spec_digest='sha256:' + '0' * 64),
            lambda j: j.update(deadline_at='2026-10-13T99:00:00Z'),
        ]
        for mutation in mutations:
            changed = copy.deepcopy(self.job)
            mutation(changed)
            with self.assertRaises(ValueError):
                module.validate_job(changed)

    def test_execute_shape_does_not_grant_authority(self):
        changed = copy.deepcopy(self.job)
        changed.update(template_only=False, execution_mode='execute')
        changed['spec_digest'] = module.job_digest(changed)
        self.assertFalse(module.validate_job(changed)['executable'])

    def test_ledger_rejects_cycles_duplicates_and_ungrounded_facts(self):
        self.assertTrue(module.validate_ledger(self.ledger)['valid'])
        for kind in ['observed_fact', 'derived_fact', 'commander_explicit']:
            changed = copy.deepcopy(self.ledger)
            changed['questions'][0].update(answer_kind=kind, answer='claimed', source_refs=[])
            with self.assertRaises(ValueError):
                module.validate_ledger(changed)
        changed = copy.deepcopy(self.ledger)
        changed['questions'].append(copy.deepcopy(changed['questions'][0]))
        with self.assertRaises(ValueError):
            module.validate_ledger(changed)
        changed = copy.deepcopy(self.ledger)
        changed['questions'][0]['depends_on'] = [changed['questions'][0]['id']]
        with self.assertRaises(ValueError):
            module.validate_ledger(changed)


if __name__ == '__main__':
    unittest.main()
