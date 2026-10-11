"""Remove GPT review variants and keep GPT models only in documented tiers."""
import json
from pathlib import Path
import runpy
import shlex
import subprocess

REMOTE = runpy.run_path('scripts/add-gpt-router-fallbacks.py')['REMOTE']
TIERS = {
    'dashboard-low': {
        'free/fb/openai/gpt-5.6-luna',
        'cx/gpt-6-luna', 'cx/gpt-6-luna[1m]',
        'cx/gpt-5.6-luna', 'cx/gpt-5.6-luna[1m]',
    },
    'dashboard-medium': {
        'ag/gpt-oss-120b-medium', 'ollama/gpt-oss:120b',
        'free/fb/openai/gpt-5.6-luna',
        'cx/gpt-6.1-sol', 'cx/gpt-6-sol', 'cx/gpt-6-sol[1m]',
        'cx/gpt-6-luna', 'cx/gpt-6-luna[1m]',
        'cx/gpt-5.6-sol', 'cx/gpt-5.6-sol[1m]',
        'cx/gpt-5.6-terra', 'cx/gpt-5.6-terra[1m]',
        'cx/gpt-5.6-luna', 'cx/gpt-5.6-luna[1m]',
        'cx/gpt-5.5', 'cx/gpt-reserve',
    },
    'dashboard-high': {
        'ag/gpt-oss-120b-medium', 'ollama/gpt-oss:120b',
        'cx/gpt-6.1-sol', 'cx/gpt-6-astra', 'cx/gpt-6-astra[1m]',
        'cx/gpt-6-sol', 'cx/gpt-6-sol[1m]',
        'cx/gpt-5.6-sol', 'cx/gpt-5.6-sol[1m]',
        'cx/gpt-5.6-terra', 'cx/gpt-5.6-terra[1m]',
        'cx/gpt-5.5', 'cx/gpt-daybreak-blue-latest',
    },
}


def main():
    state = json.loads(Path('logs/router-combo-before-tier-fix.json').read_text(encoding='utf-8'))
    inventory = json.loads(Path('logs/9router-model-inventory-current.json').read_text(encoding='utf-8'))
    gpt_ids = {item['id'] for item in inventory['models'] if 'gpt' in item['id'].lower() and item['owned_by'] != 'combo'}
    assert len(gpt_ids) == 23
    rows = {row['name']: row for row in state['combos']}
    changes = {}
    for name, allowed in TIERS.items():
        row = rows[name]
        before = row['models']
        assert set(model for model in before if 'gpt' in model.lower()).issubset(gpt_ids)
        assert allowed.issubset(gpt_ids)
        assert not any('review' in model.lower() for model in allowed)
        assert state['combo_strategies'][name] == {'fallbackStrategy': 'fallback'}
        after = [model for model in before if model not in gpt_ids or model in allowed]
        changes[name] = {'id': row['id'], 'updatedAt': row['updatedAt'], 'before': before, 'after': after}
    key = Path.home() / '.ssh' / 'id_ed25519'
    ssh = ['ssh', '-i', str(key), '-o', 'BatchMode=yes', '-o', 'StrictHostKeyChecking=yes',
           '-o', 'ConnectTimeout=10', 'root@100.112.195.84', 'python3 -c ' + shlex.quote(REMOTE)]
    result = subprocess.run(ssh, input=json.dumps({'changes': changes}), capture_output=True, text=True, timeout=35)
    output = json.loads(result.stdout)
    print(json.dumps({'gpt_counts': {name: len(allowed) for name, allowed in TIERS.items()}, **output}, ensure_ascii=False))
    if result.returncode or not output.get('ok'):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
