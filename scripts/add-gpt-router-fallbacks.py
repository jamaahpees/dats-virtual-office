"""Add tier-appropriate GPT fallbacks to two CT101 dashboard combos atomically."""
import datetime
import json
from pathlib import Path
import shlex
import subprocess

REMOTE = r'''
import datetime,json,sqlite3,sys
payload=json.load(sys.stdin)
db=sqlite3.connect('/var/lib/docker/volumes/9router-data/_data/db/data.sqlite',timeout=8)
try:
 db.execute('BEGIN IMMEDIATE')
 settings_row=db.execute('SELECT data FROM settings WHERE id=1').fetchone()
 if not settings_row: raise ValueError('Settings row missing')
 settings=json.loads(settings_row[0])
 if settings.get('comboStrategy')!='round-robin': raise ValueError('Global strategy changed')
 strategies=settings.get('comboStrategies') or {}
 for name,change in payload['changes'].items():
  if strategies.get(name)!={'fallbackStrategy':'fallback'}: raise ValueError('Fallback override changed: '+name)
  row=db.execute('SELECT id,kind,models,updatedAt FROM combos WHERE name=?',(name,)).fetchone()
  if not row or row[0]!=change['id'] or row[1] is not None or json.loads(row[2])!=change['before'] or row[3]!=change['updatedAt']:
   raise ValueError('Combo precondition changed: '+name)
  if len(change['after'])!=len(set(change['after'])): raise ValueError('Duplicate model: '+name)
 for name,change in payload['changes'].items():
  timestamp=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='milliseconds').replace('+00:00','Z')
  result=db.execute('UPDATE combos SET models=?,updatedAt=? WHERE id=? AND name=? AND models=? AND updatedAt=?',
   (json.dumps(change['after'],separators=(',',':')),timestamp,change['id'],name,
    json.dumps(change['before'],separators=(',',':')),change['updatedAt']))
  if result.rowcount!=1: raise ValueError('Compare-and-swap failed: '+name)
 db.commit()
 print(json.dumps({'ok':True,'counts':{name:len(change['after']) for name,change in payload['changes'].items()}}))
except Exception as exc:
 db.rollback()
 print(json.dumps({'ok':False,'reason':str(exc) if isinstance(exc,ValueError) else 'database operation failed'}))
 sys.exit(1)
finally: db.close()
'''


def main():
    state = json.loads(Path('logs/router-combo-current.json').read_text(encoding='utf-8'))
    rows = {row['name']: row for row in state['combos']}
    inserts = {
        'dashboard-medium': [('cx/gpt-6-luna', 1), ('cx/gpt-6-sol', 2)],
        'dashboard-high': [('cx/gpt-6-sol', 2)],
    }
    changes = {}
    for name, additions in inserts.items():
        row = rows[name]
        before = row['models']
        after = before.copy()
        for model, position in additions:
            if model in after:
                raise ValueError(f'{model} already in {name}')
            after.insert(position, model)
        changes[name] = {'id': row['id'], 'updatedAt': row['updatedAt'], 'before': before, 'after': after}
    if any(state['combo_strategies'][name] != {'fallbackStrategy': 'fallback'} for name in changes):
        raise ValueError('Fallback override missing')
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
