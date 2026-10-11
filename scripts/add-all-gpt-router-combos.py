"""Add every live GPT-named model to Low, Medium, and High on CT101."""
import json
from pathlib import Path
import runpy
import shlex
import subprocess

REMOTE = runpy.run_path('scripts/add-gpt-router-fallbacks.py')['REMOTE']
NAMES = ('dashboard-low', 'dashboard-medium', 'dashboard-high')


def main():
    state = json.loads(Path('logs/router-combo-gpt-expanded.json').read_text(encoding='utf-8'))
    inventory = json.loads(Path('logs/9router-model-inventory-current.json').read_text(encoding='utf-8'))
    gpt_models = [item['id'] for item in inventory['models']
                  if 'gpt' in item['id'].lower() and item['owned_by'] != 'combo']
    if len(gpt_models) < 20 or len(gpt_models) != len(set(gpt_models)):
        raise ValueError('Unexpected GPT inventory')
    rows = {row['name']: row for row in state['combos']}
    changes = {}
    for name in NAMES:
        row = rows[name]
        if state['combo_strategies'][name] != {'fallbackStrategy': 'fallback'}:
            raise ValueError(f'Fallback override changed: {name}')
        before = row['models']
        after = before + [model for model in gpt_models if model not in before]
        changes[name] = {'id': row['id'], 'updatedAt': row['updatedAt'], 'before': before, 'after': after}
    key = Path.home() / '.ssh' / 'id_ed25519'
    ssh = ['ssh', '-i', str(key), '-o', 'BatchMode=yes', '-o', 'StrictHostKeyChecking=yes',
           '-o', 'ConnectTimeout=10', 'root@100.112.195.84', 'python3 -c ' + shlex.quote(REMOTE)]
    result = subprocess.run(ssh, input=json.dumps({'changes': changes}), capture_output=True, text=True, timeout=35)
    output = json.loads(result.stdout)
    print(json.dumps({'gpt_count': len(gpt_models), **output}, ensure_ascii=False))
    if result.returncode or not output.get('ok'):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
