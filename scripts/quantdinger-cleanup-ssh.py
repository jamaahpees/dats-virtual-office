"""Scoped QuantDinger removal on documented CT105, after Commander approval.

Default mode is inspect. --execute requires the exact approved scope marker.
The remote program never uses global prune, force image deletion, or shell input.
"""
import argparse
import importlib.util
import json
import shlex
import sys
from pathlib import Path

APPROVAL = 'REMOVE_QUANTDINGER_CT105_WITH_DATA'
REMOTE = r'''
import json,os,shutil,subprocess,sys,time
from pathlib import Path
execute=json.load(sys.stdin)['execute']
ROOT=Path('/root/quantdinger')
NAMES=set('quantdinger-frontend quantdinger-mobile quantdinger-kafka-audit-worker quantdinger-strategy-evaluator-worker-1 quantdinger-strategy-dispatcher-worker-1 quantdinger-celery-beat quantdinger-backend quantdinger-scheduler-worker quantdinger-celery-worker quantdinger-trading-worker-1 quantdinger-kafka-init quantdinger-migration quantdinger-redis-jobs quantdinger-db quantdinger-redis quantdinger-env-sync quantdinger-kafka'.split())
VOLUMES=set('quantdinger_backend_data quantdinger_backend_logs quantdinger_postgres_data quantdinger_celery_redis_data quantdinger_kafka_data ab67a2fb979e83592e9f0596de32123774175e4c2fa69851906bd76429431eb7 50ae32247be56b4134de18973950a132ccc0f08e69a740439652fc62f076bb7b 34d8317224eb49fdb5af37b49488ade0adb699ea2365c60a3dcea1b257a05cc2'.split())
NETWORK='quantdinger_quantdinger-network'
receipt={'mode':'execute' if execute else 'inspect','at':int(time.time()),'steps':[]}
def run(args,timeout=40):
 p=subprocess.run(args,capture_output=True,text=True,timeout=timeout)
 if p.returncode:raise RuntimeError('Command failed: '+args[0]+' '+args[1]+' (exit '+str(p.returncode)+')')
 return p.stdout
def all_containers():
 ids=run(['docker','ps','-aq']).split()
 return json.loads(run(['docker','inspect',*ids])) if ids else []
def in_root(path):
 p=Path(path)
 return p==ROOT or ROOT in p.parents
def check_root():
 if ROOT.is_symlink() or ROOT.resolve()!=ROOT:raise RuntimeError('Target canonical path differs from approved /root/quantdinger')
 if ROOT.exists() and not ROOT.is_dir():raise RuntimeError('Target is not a directory')
 for line in Path('/proc/self/mountinfo').read_text().splitlines():
  mount=Path(line.split()[4].replace('\\040',' '))
  if in_root(mount):raise RuntimeError('Mount point inside deletion target')
def inspect():
 check_root();rows=all_containers();targets=[];others=[];volumes=set()
 for row in rows:
  labels=row.get('Config',{}).get('Labels') or {};name=row['Name'].lstrip('/')
  if name in NAMES or labels.get('com.docker.compose.project')=='quantdinger':
   if name not in NAMES or labels.get('com.docker.compose.project')!='quantdinger' or labels.get('com.docker.compose.project.working_dir')!=str(ROOT) or labels.get('com.docker.compose.project.config_files')!='/root/quantdinger/docker-compose.ghcr.yml':raise RuntimeError('Container scope changed')
   for m in row.get('Mounts',[]):
    if m['Type']=='volume':
     if m['Name'] not in VOLUMES:raise RuntimeError('Volume scope changed')
     volumes.add(m['Name'])
    elif m['Type']=='bind':
     if not in_root(m['Source']) or not in_root(Path(m['Source']).resolve()):raise RuntimeError('Bind mount outside approved root')
    else:raise RuntimeError('Unexpected mount type')
   if set(row.get('NetworkSettings',{}).get('Networks',{}))!={NETWORK}:raise RuntimeError('Network scope changed')
   targets.append(row)
  else:others.append(row)
 for row in others:
  if any(m.get('Name') in VOLUMES for m in row.get('Mounts',[])) or NETWORK in row.get('NetworkSettings',{}).get('Networks',{}):raise RuntimeError('Resource is shared with another application')
 existing_volumes=set(run(['docker','volume','ls','-q']).split())&VOLUMES
 # A previous partial run may have removed containers. Only exact approved volumes remain eligible.
 for name in sorted(existing_volumes):
  volume=json.loads(run(['docker','volume','inspect',name]))[0]
  if name.startswith('quantdinger_') and (volume.get('Labels') or {}).get('com.docker.compose.project')!='quantdinger':raise RuntimeError('Named volume ownership changed')
 networks=json.loads(run(['docker','network','inspect',NETWORK])) if NETWORK in run(['docker','network','ls','--format','{{.Name}}']).splitlines() else []
 if networks:
  net=networks[0]
  if (net.get('Labels') or {}).get('com.docker.compose.project')!='quantdinger':raise RuntimeError('Network ownership changed')
  if set(net.get('Containers',{}))-set(x['Id'] for x in targets):raise RuntimeError('Network used outside target project')
 image_refs=[]
 for line in run(['docker','image','ls','--format','{{json .}}']).splitlines():
  image=json.loads(line);repo=image['Repository'];tag=image['Tag']
  if repo in ['ghcr.io/openbyteinc/quantdinger-backend','ghcr.io/openbyteinc/quantdinger-frontend','ghcr.io/openbyteinc/quantdinger-mobile'] and tag!='<none>':image_refs.append(repo+':'+tag)
 for ref in image_refs:
  image_id=json.loads(run(['docker','image','inspect',ref]))[0]['Id']
  if any(row.get('Image')==image_id for row in others):raise RuntimeError('QuantDinger image is used by another container')
 return targets,others,existing_volumes,bool(networks),sorted(set(image_refs))
try:
 targets,others,volumes,has_network,images=inspect()
 receipt['before']={'containers':[r['Name'].lstrip('/') for r in targets],'preserved_containers':[r['Name'].lstrip('/') for r in others],'volumes':sorted(volumes),'network':NETWORK if has_network else None,'images':images,'directory_exists':ROOT.exists(),'hermes_home_exists':Path('/root/.hermes').is_dir(),'hermes_runtime_exists':Path('/usr/local/lib/hermes-agent').is_dir()}
 if execute:
  ids=[r['Id'] for r in targets]
  if ids:
   run(['docker','stop','--time','30',*ids],timeout=90);receipt['steps'].append({'operation':'stop_containers','count':len(ids)})
   # Reconcile before removing: containers must remain the same inspected project.
   current,_,_,_,_=inspect()
   if set(r['Id'] for r in current)!=set(ids):raise RuntimeError('Container set changed after stop')
   run(['docker','rm',*ids]);receipt['steps'].append({'operation':'remove_containers','count':len(ids)})
  for name in sorted(volumes):
   if any(any(m.get('Name')==name for m in r.get('Mounts',[])) for r in all_containers()):raise RuntimeError('Volume acquired a new user')
   run(['docker','volume','rm',name]);receipt['steps'].append({'operation':'remove_volume','name':name})
  if has_network:run(['docker','network','rm',NETWORK]);receipt['steps'].append({'operation':'remove_network','name':NETWORK})
  for ref in images:
   run(['docker','image','rm',ref],timeout=60);receipt['steps'].append({'operation':'remove_image','name':ref})
  check_root()
  if ROOT.exists():shutil.rmtree(ROOT);receipt['steps'].append({'operation':'remove_directory','path':str(ROOT)})
  remaining,after_other,after_vols,after_net,after_images=inspect()
  version=run(['hermes','--version'],timeout=20).splitlines()
  receipt['after']={'remaining_containers':len(remaining),'remaining_volumes':sorted(after_vols),'remaining_network':after_net,'remaining_images':after_images,'directory_exists':ROOT.exists(),'preserved_container_ids_match':set(r['Id'] for r in others)==set(r['Id'] for r in after_other),'hermes_home_exists':Path('/root/.hermes').is_dir(),'hermes_runtime_exists':Path('/usr/local/lib/hermes-agent').is_dir(),'hermes_version':version[0] if version else ''}
  if remaining or after_vols or after_net or after_images or ROOT.exists() or not receipt['after']['preserved_container_ids_match'] or not receipt['after']['hermes_home_exists'] or not receipt['after']['hermes_runtime_exists']:raise RuntimeError('Post-removal verification failed')
 receipt['ok']=True
except Exception as exc:
 receipt['ok']=False;receipt['error']=str(exc)[:300]
print(json.dumps(receipt));sys.exit(0 if receipt['ok'] else 1)
'''


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--execute', action='store_true')
    parser.add_argument('--approval')
    parser.add_argument('--receipt', required=True)
    args = parser.parse_args()
    if args.execute and args.approval != APPROVAL:
        parser.error('Exact Commander-approved scope marker required')
    spec = importlib.util.spec_from_file_location('bridge', Path(__file__).with_name('hermes-ssh.py'))
    bridge = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bridge)
    client, _ = bridge.connect()
    try:
        stdin, stdout, _ = client.exec_command('python3 -c ' + shlex.quote(REMOTE), timeout=210)
        stdin.write(json.dumps({'execute': args.execute}))
        stdin.flush()
        stdin.channel.shutdown_write()
        raw = stdout.read(65537)
        if len(raw) > 65536:
            raise RuntimeError('Receipt exceeded limit')
        result = json.loads(raw.decode('utf-8'))
        code = stdout.channel.recv_exit_status()
        receipt = Path(args.receipt)
        receipt.parent.mkdir(parents=True, exist_ok=True)
        receipt.write_text(json.dumps(result, indent=2), encoding='utf-8')
        print(json.dumps(result))
        return code
    finally:
        client.close()


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception as exc:
        print(json.dumps({'ok': False, 'error_type': type(exc).__name__}))
        sys.exit(1)
