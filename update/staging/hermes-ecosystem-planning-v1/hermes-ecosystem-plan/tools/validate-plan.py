from pathlib import Path
import json,sys,csv,hashlib,copy
from jsonschema import Draft202012Validator,FormatChecker
p=Path(__file__).resolve().parents[1]
for f in p.rglob('*.json'):json.loads(f.read_text())
schema=json.loads((p/'schemas/job-spec.schema.json').read_text());Draft202012Validator.check_schema(schema);v=Draft202012Validator(schema,format_checker=FormatChecker())
qs=json.loads((p/'schemas/question-ledger.schema.json').read_text());Draft202012Validator.check_schema(qs);qv=Draft202012Validator(qs)
for f in p.glob('examples/job-*.json'):
 j=json.loads(f.read_text());v.validate(j)
 assert j['template_only'] and j['execution_mode']=='plan_only'
 assert j['executor']['profile_id']!=j['reviewer']['profile_id']
 b=j['budget'];assert b['max_input_tokens']+b['max_output_tokens']+b['max_reasoning_tokens']<=b['total_tokens']
 assert j['authority']['approval_ref'] is None
q=json.loads((p/'examples/question-ledger.example.json').read_text());qv.validate(q)
base=json.loads((p/'examples/job-code-plan.example.json').read_text())
for mutation in ['unknown_top','unknown_param','unknown_operation','negative_budget','execute_L3_no_approval']:
 j=copy.deepcopy(base)
 if mutation=='unknown_top':j['arbitrary_shell']='do-anything'
 if mutation=='unknown_param':j['operation']['params']['command']='free command'
 if mutation=='unknown_operation':j['operation']['name']='shell.production'
 if mutation=='negative_budget':j['budget']['total_tokens']=-1
 if mutation=='execute_L3_no_approval':j['execution_mode']='execute';j['risk_level']='L3'
 assert list(v.iter_errors(j)),mutation
rows=json.loads((p/'todo.json').read_text())['tasks'];assert len(rows)==80
assert json.loads((p/'todo.json').read_text())['task_count']==len(rows)
ids={r['id'] for r in rows};assert len(ids)==80
visiting=set();done=set();lookup={r['id']:r for r in rows}
def visit(i):
 if i in done:return
 assert i not in visiting,'cycle '+i
 visiting.add(i)
 for d in lookup[i]['depends_on']:
  assert d in ids,'missing dependency '+d;visit(d)
 visiting.remove(i);done.add(i)
for i in ids:visit(i)
assert all(r['status']=='planned' and r['owner_role'] and r['acceptance'] and r['evidence'] for r in rows)
with (p/'TODO.csv').open(encoding='utf-8-sig') as f:csvrows=list(csv.DictReader(f))
assert len(csvrows)==80
for jr,cr in zip(rows,csvrows):
 assert cr['id']==jr['id'] and cr['depends_on']==';'.join(jr['depends_on'])
 for field in ['phase','owner_role','title','acceptance','evidence','effort','status']:assert cr[field]==jr[field]
skill=json.loads((p/'examples/skills-lock-proposal.json').read_text());assert all(not r['install_ready'] and r['pinned_commit'] is None for r in skill['repos'])
routing=json.loads((p/'examples/seven-skills-routing-proposal.json').read_text())
assert routing['template_only'] and not routing['runtime_enabled']
assert routing['native_queue_authoritative'] and routing['registry_not_a_scheduler']
assert routing['max_skill_bodies_per_step']==3 and routing['dependency_bodies_count_toward_limit']
expected={'grill-me','improve-codebase-architecture','frontend-design','performance','security-review','web-design-guidelines','accessibility'}
catalog=routing['catalog'];assert len(catalog)==7 and {s['id'] for s in catalog}==expected
for c in catalog:
 assert c['status']=='mapped_not_installed' and not c['enabled'] and not c['install_ready']
 assert c['pinned_commit'] is None and c['runtime_audit_receipt'] is None
 repo=next(r for r in skill['repos'] if r['repo']==c['upstream_repo'])
 assert c['upstream_path'] in repo['requested_paths']
rules=routing['routing_rules'];assert len({r['id'] for r in rules})==len(rules)
assert {sid for rule in rules for sid in rule['skills']}==expected
for r in rules:
 for sid in r['skills']:
  c=next(c for c in catalog if c['id']==sid)
  assert r['role'] in c['owner_roles'] and set(r['any_tags'])<=set(c['trigger_tags'])
cases=json.loads((p/'examples/seven-skills-routing-cases.json').read_text())
assert cases['template_only'] and not cases['runtime_test']
assert len(cases['cases'])==12 and len({c['id'] for c in cases['cases']})==12
for c in cases['cases']:
 selected=sorted({sid for rule in rules if rule['role']==c['role'] and set(rule['any_tags'])&set(c['trusted_tags']) for sid in rule['skills']})
 assert selected==sorted(c['expected_candidate_skills']),c['id']
inc=skill['remote_includes'];assert len(inc)==1
assert not inc[0]['runtime_floating_fetch_allowed'] and not inc[0]['verified_snapshot_available']
assert inc[0]['pinned_commit'] is None and inc[0]['sha256'] is None
assert not json.loads((p/'examples/policy-proposal.json').read_text())['production_executor_enabled']
assert all(not r['enabled'] for r in json.loads((p/'examples/connectors.example.json').read_text())['connectors'])
for f in p.rglob('*.md'):
 assert f.read_text().count('```')%2==0,'unclosed fence '+str(f)
required=['MASTER-PLAN.md','ORACLE-GRILL-SYNTHESIS.md','SAFEGUARD.md','WORKER-VPS-ENV.md','DATA-API.md','BACKTEST-DEPLOY.md','SKILLS-SETUP.md','TODO-ROADMAP.md','CODEX-HANDOFF.md','SOURCES.md','GLOSSARY.md','ADR-DECISIONS.md','TOKEN-BUDGET.md','SEVEN-SKILLS-HERMES.md','CHANGELOG.md']
assert all((p/n).is_file() for n in required)
report={'status':'static_planning_validation_pass','date':'2026-10-13','todo_count':80,'dag_acyclic':True,'json_schema':'2020-12','schema_validator':'jsonschema 4.26.0','example_jobs_valid':3,'negative_schema_cases_rejected':5,'question_ledger_valid':True,'budget_examples_consistent':True,'config_templates_not_executable':True,'runtime_or_security_enforcement_tested':False,'hermes_or_vps_or_skill_install_or_deploy_executed':False,'seven_skills_mapped':7,'static_routing_cases_passed':12,'runtime_skill_routing_tested':False,'remote_guideline_floating_fetch_disabled_in_proposal':True}
(p/'PLAN-VALIDATION.json').write_text(json.dumps(report,indent=2)+'\n')
(p/'PLAN-VALIDATION.md').write_text('''# Validasi paket planning

Lulus pemeriksaan statis pada 13 Oktober 2026:

- Semua JSON dapat diparse; dua schema JSON Schema 2020-12 valid.
- Tiga contoh job plan-only dan question ledger valid; reviewer berbeda dan budget contoh konsisten.
- Lima input kontrak tidak valid ditolak: unknown field, unknown parameter, unknown operation, budget negatif dan execute L3 tanpa approval ref.
- Backlog 80 TODO: ID unik, seluruh dependensi ada, DAG tidak melingkar, owner/acceptance/evidence terisi dan status planned.
- CSV memiliki 80 TODO; seluruh repo skill/connector/production executor masih not-installed/not-enabled.
- Tujuh skill terpetakan; 12 kasus routing statis sesuai role/trigger, manifest tetap disabled/not-installed; remote guideline floating fetch disabled dalam proposal.
- Fence Markdown dan keberadaan dokumen inti diperiksa.

Validator: jsonschema 4.26.0. Schema/format validation bukan cryptographic authority, izin OS, policy enforcement, provider compatibility, live connectivity atau kualitas model. Tidak ada Hermes/VPS/skill installation, backtest, test app, sandbox, deployment atau transaksi yang dijalankan. Field yang belum diverifikasi harus diisi/dibuktikan pada P0 dan gate berikutnya.
''')
print(json.dumps(report,indent=2))
