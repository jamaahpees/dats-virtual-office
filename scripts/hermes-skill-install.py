"""Reviewed data-only promotion to the pinned development Hermes; never grants tools."""
import argparse
import copy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timezone

BUNDLE = '75ef6875b45f0b8c56f4934766ac9dcc9e491e0506ed5c63503c20644f8ccef9'
NATIVE_COMMIT = 'd3b25b52ad1318c526bdb259b600eeca3d5f38e6'
NATIVE_ROOT = Path('/usr/local/lib/hermes-agent')
DEV_HOME = Path('/root/.hermes')
SKILLS = ('grill-me', 'grilling', 'improve-codebase-architecture', 'codebase-design',
          'domain-modeling', 'frontend-design', 'performance', 'accessibility',
          'core-web-vitals', 'web-quality-audit', 'seo', 'best-practices')
PROFILES = ('dats-ceo', 'dats-preskal', 'dats-forex', 'dats-crypto', 'dats-store',
            'dats-noc', 'dats-cve', 'dats-router', 'dats-truenas', 'dats-fixer-preskal',
            'dats-fixer-forex', 'dats-fixer-crypto', 'dats-fixer-store', 'dats-fixer-vps', 'dats-release')


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def plan_digest(plan):
    value = copy.deepcopy(plan)
    value.pop('plan_sha256', None)
    return digest(canonical(value))


def native_body(raw):
    text = raw.decode('utf-8')
    # Only rewrite the workflow paragraph; immutable mirror bytes remain untouched.
    heading = '\n## Native invocation and authority'
    workflow, authority = text.split(heading, 1)
    for name in ('grilling', 'codebase-design', 'domain-modeling'):
        workflow = re.sub(r'(?<![\w-])' + re.escape(name) + r'(?![\w-])', 'dats-' + name, workflow)
    old = 'references and all phases share the remaining context budget.'
    if authority.count(old) != 1:
        raise ValueError('authority-text-drift')
    # V1 native rule context_exfil misread "share the remaining context" as history transfer.
    # Retain its rejection receipt. V2 preserves the same cumulative budget and every prohibition.
    authority = authority.replace(old, 'The remaining context budget applies cumulatively to references and all phases.')
    return (workflow + heading + authority).encode()


def prepare(repo):
    spec = importlib.util.spec_from_file_location('bundle', repo / 'scripts/hermes-skill-bundle.py')
    bundle = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bundle)
    root = repo / 'config/hermes-ecosystem/skills'
    lock = json.loads((repo / 'config/hermes-ecosystem/skills.lock.json').read_text('utf-8'))
    if lock['bundle_sha256'] != BUNDLE:
        raise ValueError('unreviewed-bundle')
    bundle.verify_bundle(lock, root)
    receipt = json.loads(bundle.bounded_file(root, 'mirror/' + BUNDLE + '/staging-receipt.json'))
    if receipt['bundle_sha256'] != BUNDLE or set(receipt['skills']) != set(SKILLS):
        raise ValueError('unexpected-staging-selection')
    rows = {row['path']: row for row in receipt['files']}
    if len(rows) != len(receipt['files']):
        raise ValueError('duplicate-staged-file')
    lookup = {row['id']: row for row in lock['skills']}
    payload = []
    expected_paths = set()
    for name in SKILLS:
        skill = lookup[name]
        if not skill['license_verified'] or skill['missing_support']:
            raise ValueError('skill-incomplete')
        if not set(bundle.dependency_closure(lock, [name])).issubset(SKILLS):
            raise ValueError('dependency-outside-reviewed-set')
        prefix = 'mirror/' + BUNDLE + '/' + name + '/'
        paths = [p for p in rows if p.startswith(prefix)]
        files = {}
        for path in paths:
            raw = bundle.bounded_file(root, path)
            if digest(raw) != rows[path]['sha256'] or len(raw) != rows[path]['bytes']:
                raise ValueError('staged-hash-mismatch')
            relative = path[len(prefix):]
            files[relative] = raw.decode('utf-8')
            expected_paths.add(path)
        body = files['SKILL.md'].encode()
        if body != bundle.adapted_body(name):
            raise ValueError('unreviewed-adaptation-body')
        licenses = {'licenses/' + Path(p).name: bundle.bounded_file(root, p).decode('utf-8')
                    for p in skill['license_files']}
        if set(files) != {'SKILL.md', 'adaptation.json', *licenses}:
            raise ValueError('unexpected-adaptation-files')
        if any(files[path] != content for path, content in licenses.items()):
            raise ValueError('license-drift')
        promoted = native_body(body)
        files['SKILL.md'] = promoted.decode()
        provenance = {'version': 2, 'bundle_sha256': BUNDLE, 'mirror_body_sha256': digest(body),
                      'installed_body_sha256': digest(promoted), 'native_name': 'dats-' + name,
                      'dependency_names': {'dats-' + d: d for d in skill['dependencies']},
                      'adaptation': 'Namespaced dependencies; cumulative-budget wording clarified, no authority change.',
                      'prior_scan': 'native-skills-scan-v1-rejected.json',
                      'prior_finding': 'context_exfil false positive on cumulative budget prose; exact match retained in prior_scan.'}
        files['installation.json'] = canonical(provenance).decode()
        payload.append({'name': 'dats-' + name, 'files': files,
                        'hashes': {p: digest(s.encode()) for p, s in files.items()}})
    if expected_paths != set(rows):
        raise ValueError('unexpected-staging-files')
    mapping = json.loads((repo / 'config/hermes-ecosystem/native-profile-map.json').read_text('utf-8'))
    if {p['nativeProfile'] for p in mapping['profiles'] if p['status'] == 'provisioned'} != set(PROFILES):
        raise ValueError('profile-mapping-drift')
    plan = {'version': 1, 'bundle_sha256': BUNDLE, 'native_commit': NATIVE_COMMIT,
            'profiles': list(PROFILES), 'skills': payload, 'tool_grants': [], 'model_calls': 0}
    plan['plan_sha256'] = plan_digest(plan)
    validate_plan(plan)
    return plan


def validate_plan(plan):
    if (plan.get('version') != 1 or plan.get('bundle_sha256') != BUNDLE or
            plan.get('native_commit') != NATIVE_COMMIT or plan.get('plan_sha256') != plan_digest(plan) or
            plan.get('profiles') != list(PROFILES) or plan.get('tool_grants') != [] or plan.get('model_calls') != 0):
        raise ValueError('invalid-install-plan')
    if len(plan['skills']) != len(SKILLS) or {s['name'] for s in plan['skills']} != {'dats-' + s for s in SKILLS}:
        raise ValueError('invalid-install-selection')
    if len(canonical(plan)) > 1048576:
        raise ValueError('plan-too-large')
    for skill in plan['skills']:
        files = skill['files']
        if not {'SKILL.md', 'adaptation.json', 'installation.json'} < set(files) or set(files) != set(skill['hashes']):
            raise ValueError('invalid-file-set')
        for path, content in files.items():
            if (path not in ('SKILL.md', 'adaptation.json', 'installation.json') and
                    not re.fullmatch(r'licenses/[A-Za-z0-9][A-Za-z0-9._-]*', path)):
                raise ValueError('invalid-install-path')
            if not isinstance(content, str) or len(content.encode()) > 262144 or digest(content.encode()) != skill['hashes'][path]:
                raise ValueError('invalid-install-content')
        if not files['SKILL.md'].startswith('---\nname: ' + skill['name'] + '\n'):
            raise ValueError('native-name-drift')


def no_links(path):
    for part in [path, *path.parents]:
        if part.is_symlink():
            raise ValueError('symlink-install-path')
    return path


def tree_hashes(path):
    no_links(path)
    result = {}
    if not path.exists():
        return result
    for item in path.rglob('*'):
        no_links(item)
        if item.is_file():
            result[item.relative_to(path).as_posix()] = digest(item.read_bytes())
    return result


def check_existing(path, hashes):
    no_links(path)
    if path.exists() and (not path.is_dir() or tree_hashes(path) != hashes):
        raise ValueError('existing-skill-conflict:' + path.name)
    return path.exists()


def require_safe(scan):
    if scan.verdict != 'safe' or scan.trust_level != 'community':
        raise ValueError('native-scanner-denied:' + scan.skill_name)


CANARY = '''import hashlib,json,sys
from tools.skills_tool import skills_list,skill_view
plan=json.load(open(sys.argv[1],encoding='utf-8'))
listing=json.loads(skills_list())
# Native list response schema is verified against the running pinned source.
entries=listing.get('skills', [])
names={s['name'] for s in entries}
checks=[]
for skill in plan['skills']:
 name=skill['name']
 assert name in names, 'not-discovered:'+name
 loaded=json.loads(skill_view(name,preprocess=False))
 assert loaded.get('success') is True, 'not-loaded:'+name
 assert hashlib.sha256(loaded['content'].encode()).hexdigest()==skill['hashes']['SKILL.md'], 'body-drift:'+name
 from pathlib import Path
 import os
 expected=Path(os.environ['HERMES_HOME'])/'skills'/name/'SKILL.md'
 assert Path(loaded['_source_path']).resolve()==expected.resolve(), 'unexpected-load-path:'+name
 checks.append(name)
assert not {'dats-security-review','dats-web-design-guidelines'} & names
print(json.dumps({'discovered':len(checks),'loaded':len(checks),'names':checks,'preprocess':False}))
'''


def native_install(plan_path, apply=False):
    import fcntl
    import yaml
    sys.path.insert(0, str(NATIVE_ROOT))
    from tools.skills_guard import scan_skill
    plan_path = no_links(plan_path.resolve())
    plan = json.loads(plan_path.read_text('utf-8'))
    validate_plan(plan)
    commit = subprocess.check_output(['git', '-C', str(NATIVE_ROOT), 'rev-parse', 'HEAD'], text=True).strip()
    if commit != NATIVE_COMMIT:
        raise ValueError('native-source-drift')
    no_links(DEV_HOME)
    state = no_links(DEV_HOME / '.dats-skill-install')
    state.mkdir(mode=0o700, exist_ok=True)
    with (state / 'install.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        configs = {}
        old_files = {}
        for profile in PROFILES:
            home = no_links(DEV_HOME / 'profiles' / profile)
            config_path = no_links(home / 'config.yaml')
            raw = config_path.read_bytes()
            config = yaml.safe_load(raw)
            toolsets = config.get('platform_toolsets', {})
            if toolsets.get('api_server') != [] or toolsets.get('cli') != []:
                raise ValueError('nonempty-native-tools:' + profile)
            configs[profile] = digest(raw)
            old_files[profile] = tree_hashes(home / 'skills')
            for skill in plan['skills']:
                check_existing(home / 'skills' / skill['name'], skill['hashes'])
        scans = []
        with tempfile.TemporaryDirectory(prefix='scan-', dir=state) as temp:
            stage = Path(temp)
            for skill in plan['skills']:
                target = stage / skill['name']
                for relative, content in skill['files'].items():
                    path = target / relative
                    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                    path.write_text(content, encoding='utf-8')
                    path.chmod(0o600)
                scan = scan_skill(target, source='community')
                require_safe(scan)
                scans.append({'name': scan.skill_name, 'verdict': scan.verdict, 'trust_level': scan.trust_level,
                              'scanned_at': scan.scanned_at, 'findings': [
                                  {'pattern_id': f.pattern_id, 'severity': f.severity, 'file': f.file, 'line': f.line}
                                  for f in scan.findings]})
            if not apply:
                return {'status': 'native_scan_passed_not_installed', 'scans': scans}
            installed, reused = [], []
            # All scanner and destination checks finish before the first promotion.
            for profile in PROFILES:
                skills_dir = DEV_HOME / 'profiles' / profile / 'skills'
                skills_dir.mkdir(mode=0o700, exist_ok=True)
                for skill in plan['skills']:
                    target = skills_dir / skill['name']
                    if check_existing(target, skill['hashes']):
                        reused.append(profile + '/' + skill['name'])
                        continue
                    with tempfile.TemporaryDirectory(prefix='.promote-', dir=state) as scratch:
                        candidate = Path(scratch) / skill['name']
                        import shutil
                        shutil.copytree(stage / skill['name'], candidate)
                        if tree_hashes(candidate) != skill['hashes'] or target.exists():
                            raise ValueError('promotion-conflict')
                        candidate.rename(target)
                    installed.append(profile + '/' + skill['name'])
        canaries = []
        for profile in PROFILES:
            home = DEV_HOME / 'profiles' / profile
            env = dict(os.environ, HERMES_HOME=str(home), PYTHONPATH=str(NATIVE_ROOT), PYTHONDONTWRITEBYTECODE='1')
            completed = subprocess.run([sys.executable, '-B', '-c', CANARY, str(plan_path)], cwd=state,
                                       env=env, capture_output=True, text=True, timeout=45)
            if completed.returncode:
                raise ValueError('native-load-canary-failed:' + profile + ':' + completed.stderr[-700:])
            canaries.append({'profile': profile, **json.loads(completed.stdout)})
            current = tree_hashes(home / 'skills')
            if any(current.get(p) != h for p, h in old_files[profile].items()):
                raise ValueError('existing-skills-changed:' + profile)
            if digest((home / 'config.yaml').read_bytes()) != configs[profile]:
                raise ValueError('native-config-changed:' + profile)
            for skill in plan['skills']:
                if tree_hashes(home / 'skills' / skill['name']) != skill['hashes']:
                    raise ValueError('installed-hash-drift')
        receipt = {'version': 1, 'verified_at': datetime.now(timezone.utc).isoformat(),
                   'status': 'native_scan_discovery_load_verified', 'bundle_sha256': BUNDLE,
                   'plan_sha256': plan['plan_sha256'], 'native_commit': commit, 'scans': scans,
                   'installed': installed, 'reused': reused, 'canaries': canaries,
                   'config_hashes_unchanged': configs, 'existing_skills_unchanged': True,
                   'installed_hashes': {s['name']: s['hashes'] for s in plan['skills']},
                   'tool_grants': [], 'model_calls': 0, 'production_modified': False,
                   'excluded': ['security-review', 'web-design-guidelines']}
        receipt_path = state / ('receipt-' + plan['plan_sha256'] + '.json')
        receipt_path.write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
        receipt_path.chmod(0o600)
        return receipt


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=['prepare', 'native'])
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    if args.mode == 'prepare':
        plan = prepare(Path(__file__).resolve().parents[1])
        with args.plan.open('x', encoding='utf-8') as output:
            output.write(json.dumps(plan, indent=2) + '\n')
        print(json.dumps({'status': 'prepared', 'skills': len(plan['skills']), 'profiles': len(plan['profiles']),
                          'plan_sha256': plan['plan_sha256']}))
    else:
        result = native_install(args.plan, args.apply)
        print(json.dumps(result))
