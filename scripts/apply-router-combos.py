"""Check, apply, or roll back the Commander-reviewed CT101 combo plan.

Default mode is read-only. --apply writes four empty combos plus their explicit
fallback overrides in one SQLite transaction after strict state preconditions.
--rollback restores only these four rows/overrides if they still match the plan.
No credential is stored locally or emitted by this script.
"""
import argparse
import json
from pathlib import Path
import shlex
import subprocess

REMOTE = r'''
import datetime,json,sqlite3,sys
payload=json.load(sys.stdin)
mode=payload['mode']
path='file:/var/lib/docker/volumes/9router-data/_data/db/data.sqlite?mode='+('rw' if mode!='check' else 'ro')
db=sqlite3.connect(path,uri=True,timeout=8)
try:
 if mode!='check': db.execute('BEGIN IMMEDIATE')
 else: db.execute('PRAGMA query_only=ON')
 changes=payload['plan']['combos']
 if len(changes)!=4: raise ValueError('Expected exactly four combos')
 rows=db.execute('SELECT id,name,kind,models,updatedAt FROM combos WHERE name IN (?,?,?,?)',tuple(changes)).fetchall()
 byname={row[1]:row for row in rows}
 if set(byname)!=set(changes): raise ValueError('A target combo is missing')
 for name,change in changes.items():
  row=byname[name]
  expected_models=change['models'] if mode=='rollback' else change['expected_models']
  if row[0]!=change['id'] or row[2] is not None or json.loads(row[3])!=expected_models or (mode!='rollback' and row[4]!=change['expected_updated_at']):
   raise ValueError('Combo precondition changed: '+name)
  if any('/' not in item or item==name for item in change['models']): raise ValueError('Non-provider or self-referential model: '+name)
  if len(set(change['models']))!=len(change['models']): raise ValueError('Duplicate model: '+name)
 settings_row=db.execute('SELECT data FROM settings WHERE id=1').fetchone()
 if not settings_row: raise ValueError('Settings row missing')
 settings=json.loads(settings_row[0]); strategies=settings.get('comboStrategies') or {}
 if settings.get('comboStrategy')!='round-robin': raise ValueError('Global strategy changed')
 if not isinstance(strategies,dict): raise ValueError('Invalid strategy map')
 expected_strategy={'fallbackStrategy':'fallback'} if mode=='rollback' else None
 if any(strategies.get(name)!=expected_strategy for name in changes): raise ValueError('Target strategy changed')
 if mode!='check':
  timestamp=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='milliseconds').replace('+00:00','Z')
  for name,change in changes.items():
   next_models=change['expected_models'] if mode=='rollback' else change['models']
   prev_models=change['models'] if mode=='rollback' else change['expected_models']
   if mode=='rollback':
    result=db.execute('UPDATE combos SET models=?,updatedAt=? WHERE id=? AND name=? AND models=?',
      (json.dumps(next_models,separators=(',',':')),timestamp,change['id'],name,json.dumps(prev_models,ensure_ascii=False,separators=(',',':'))))
   else:
    result=db.execute('UPDATE combos SET models=?,updatedAt=? WHERE id=? AND name=? AND models=? AND updatedAt=?',
      (json.dumps(next_models,ensure_ascii=False,separators=(',',':')),timestamp,change['id'],name,
       json.dumps(prev_models,separators=(',',':')),change['expected_updated_at']))
   if result.rowcount!=1: raise ValueError('Combo compare-and-swap failed: '+name)
   if mode=='rollback': strategies.pop(name,None)
   else: strategies[name]={'fallbackStrategy':'fallback'}
  settings['comboStrategies']=strategies
  result=db.execute('UPDATE settings SET data=? WHERE id=1 AND data=?',
    (json.dumps(settings,ensure_ascii=False,separators=(',',':')),settings_row[0]))
  if result.rowcount!=1: raise ValueError('Settings compare-and-swap failed')
  db.commit()
 print(json.dumps({'ok':True,'mode':mode,'counts':{name:len(change['models']) for name,change in changes.items()},
  'fallback_override':'fallback' if mode=='apply' else 'removed' if mode=='rollback' else 'planned'}))
except Exception as exc:
 if mode!='check': db.rollback()
 print(json.dumps({'ok':False,'mode':mode,'error_type':type(exc).__name__,'reason':str(exc) if isinstance(exc,ValueError) else 'database operation failed'}))
 sys.exit(1)
finally: db.close()
'''


def main():
    parser = argparse.ArgumentParser()
    action = parser.add_mutually_exclusive_group()
    action.add_argument('--apply', action='store_true', help='Write the reviewed plan to production CT101')
    action.add_argument('--rollback', action='store_true', help='Restore four combos if they still match the plan')
    args = parser.parse_args()
    plan = json.loads(Path('docs/9ROUTER-COMBO-CHANGE.json').read_text(encoding='utf-8'))
    live = json.loads(Path('logs/9router-model-inventory-current.json').read_text(encoding='utf-8'))
    available = {item['id']: item for item in live['models']}
    assert plan['status'] == 'prepared_for_commander_review_not_applied'
    assert set(plan['combos']) == {'dashboard-low', 'dashboard-medium', 'dashboard-high', 'dashboard-ceo-oracle'}
    assert all(item in available and available[item]['owned_by'] != 'combo'
               for change in plan['combos'].values() for item in change['models'])
    key = Path.home() / '.ssh' / 'id_ed25519'
    ssh = ['ssh', '-i', str(key), '-o', 'BatchMode=yes', '-o', 'StrictHostKeyChecking=yes',
           '-o', 'ConnectTimeout=10', 'root@100.112.195.84', 'python3 -c ' + shlex.quote(REMOTE)]
    mode = 'apply' if args.apply else 'rollback' if args.rollback else 'check'
    result = subprocess.run(ssh, input=json.dumps({'mode': mode, 'plan': plan}),
                            capture_output=True, text=True, timeout=35)
    data = json.loads(result.stdout)
    print(json.dumps(data, ensure_ascii=False))
    if result.returncode or not data.get('ok'):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
