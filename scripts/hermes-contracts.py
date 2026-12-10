"""Pure ecosystem serialization checks; never authority, queue or an executor."""
import hashlib
import json
from pathlib import Path
import sys
from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[1] / 'config/hermes-ecosystem'


def read_json(file):
    def unique(pairs):
        value = {}
        for key, item in pairs:
            if key in value:
                raise ValueError('duplicate-json-key')
            value[key] = item
        return value
    raw = Path(file).read_bytes()
    if len(raw) > 262144:
        raise ValueError('contract-size-limit')
    return json.loads(raw, object_pairs_hook=unique,
                      parse_constant=lambda _: (_ for _ in ()).throw(ValueError('nonfinite-json')))


def job_digest(job):
    # HEP canonical-json-v1: sorted keys, UTF-8, compact separators, arrays ordered.
    data = json.loads(json.dumps(job, allow_nan=False))
    data.pop('spec_digest', None)
    data['authority'].pop('approval_ref', None)
    encoded = json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode('utf-8')
    return 'sha256:' + hashlib.sha256(encoded).hexdigest()


def check_schema(value, filename):
    schema = read_json(ROOT / 'schemas' / filename)
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    if not validator.is_valid(value):
        raise ValueError('invalid-contract-schema')


def validate_job(job):
    check_schema(job, 'job-spec.schema.json')
    budget = job['budget']
    if sum(budget[k] for k in ['max_input_tokens', 'max_output_tokens', 'max_reasoning_tokens']) > budget['total_tokens']:
        raise ValueError('aggregate-budget-exceeded')
    if job['executor']['profile_id'] == job['reviewer']['profile_id']:
        raise ValueError('independent-reviewer-required')
    digest = job_digest(job)
    if job['spec_digest'] != digest:
        raise ValueError('spec-digest-mismatch')
    return {'valid': True, 'spec_digest': digest, 'executable': False, 'evidence_type': 'static',
            'authority_verified': False, 'runtime_bound': False}


def validate_ledger(ledger):
    check_schema(ledger, 'question-ledger.schema.json')
    rows = ledger['questions']
    if len(rows) > 100:
        raise ValueError('question-limit')
    lookup = {row['id']: row for row in rows}
    if len(lookup) != len(rows):
        raise ValueError('duplicate-question')
    visiting, done = set(), set()

    def visit(identifier):
        if identifier not in lookup or identifier in visiting:
            raise ValueError('invalid-question-dependency')
        if identifier in done:
            return
        visiting.add(identifier)
        row = lookup[identifier]
        if row['answer_kind'] in ['observed_fact', 'derived_fact', 'commander_explicit']:
            if not row['source_refs'] or not isinstance(row['answer'], str) or not row['answer'].strip():
                raise ValueError('ungrounded-answer')
        if row['answer_kind'] == 'needs_commander' and row['answer'] is not None:
            raise ValueError('unresolved-answer-claimed')
        for dependency in row['depends_on']:
            visit(dependency)
        visiting.remove(identifier)
        done.add(identifier)

    for identifier in lookup:
        visit(identifier)
    return {'valid': True, 'evidence_type': 'static', 'authority_verified': False,
            'question_count': len(rows), 'blocking_questions': [row['id'] for row in rows if row['blocking']]}


if __name__ == '__main__':
    try:
        if len(sys.argv) != 3 or sys.argv[1] not in ['job', 'ledger']:
            raise ValueError('usage: hermes-contracts.py job|ledger file.json')
        value = read_json(sys.argv[2])
        result = validate_job(value) if sys.argv[1] == 'job' else validate_ledger(value)
        print(json.dumps(result))
    except (OSError, ValueError) as error:
        print(json.dumps({'valid': False, 'executable': False, 'error': 'contract-validation-failed'}))
        sys.exit(1)
