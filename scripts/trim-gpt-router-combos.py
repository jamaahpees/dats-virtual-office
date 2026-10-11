"""Keep a small non-1m, non-review GPT shortlist in three CT101 combos."""
import json
from pathlib import Path
import runpy
import shlex
import subprocess

REMOTE = runpy.run_path('scripts/add-gpt-router-fallbacks.py')['REMOTE']
KEEP = {
    'dashboard-low': {'cx/gpt-6-luna', 'cx/gpt-5.6-luna'},
    'dashboard-medium': {'cx/gpt-6.1-sol', 'cx/gpt-6-luna', 'cx/gpt-6-sol'},
    'dashboard-high': {'cx/gpt-6.1-sol', 'cx/gpt-6-sol', 'cx/gpt-5.6-sol'},
}


def main():
    state = json.loads(Path('logs/router-combo-before-gpt-trim.json').read_text(encoding='utf-8'))
    rows = {row['name']: row for row in state['combos']}
    changes = {}
    for name, keep in KEEP.items():
        row = rows[name]
        before = row['models']
        if not keep.issubset(before):
            raise ValueError(f'Selected GPT missing from {name}')
        if state['combo_strategies'][name] != {'fallbackStrategy': 'fallback'}:
            raise ValueError(f'Fallback override changed: {name}')
        after = [model for model in before if 'gpt' not in model.lower() or model in keep]
        if set(model for model in after if 'gpt' in model.lower()) != keep:
            raise ValueError(f'Unexpected GPT shortlist in {name}')
        changes[name] = {'id': row['id'], 'updatedAt': row['updatedAt'], 'before': before, 'after': after}
    key = Path.home() / '.ssh' / 'id_ed25519'
    ssh = ['ssh', '-i', str(key), '-o', 'BatchMode=yes', '-o', 'StrictHostKeyChecking=yes',
           '-o', 'ConnectTimeout=10', 'root@100.112.195.84', 'python3 -c ' + shlex.quote(REMOTE)]
    result = subprocess.run(ssh, input=json.dumps({'changes': changes}), capture_output=True, text=True, timeout=35)
    output = json.loads(result.stdout)
    print(json.dumps(output, ensure_ascii=False))
    if result.returncode or not output.get('ok'):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
