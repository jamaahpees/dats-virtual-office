"""Fixed TrueNAS tunnel operations. No caller-supplied host, credentials or argv."""
import importlib.util
import json
import os
from pathlib import Path
import re
import shlex
import sys

CONNECTORS = {'nas': 'dats-nas-truenas-root-tunnel', 'docker': 'dats-docker-trunas-tunnel'}


def validate(payload):
    if not isinstance(payload, dict) or set(payload) != {'connector', 'action', 'expectedId', 'operationId'}:
        raise ValueError('Invalid repair payload')
    if payload['connector'] not in CONNECTORS or payload['action'] not in {'inspect', 'start', 'restart'}:
        raise ValueError('Invalid repair scope')
    if payload['action'] == 'inspect':
        if payload['expectedId'] != '' or payload['operationId'] != '':
            raise ValueError('Invalid observation')
    elif not isinstance(payload['expectedId'], str) or not re.fullmatch(r'[a-f0-9]{64}', payload['expectedId']) or not isinstance(payload['operationId'], str) or not re.fullmatch(r'[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}', payload['operationId']):
        raise ValueError('Invalid operation identity')


# This program is constant. Requests cannot supply commands or filesystem paths.
REMOTE = r'''
import datetime, fcntl, json, os, re, selectors, signal, stat, subprocess, sys, time, urllib.request
from pathlib import Path
image='cloudflare/cloudflared@sha256:9b49eed8f62806d5d45ddf59ecefb5710429598ea6d3fcccd2af938f621b2b07'
def run(argv,timeout=10):
 # Drain merged streams with fixed memory and time limits.
 process=subprocess.Popen(argv,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
 output=bytearray();deadline=min(time.monotonic()+timeout,operation_deadline-1)
 try:
  with selectors.DefaultSelector() as selector:
   selector.register(process.stdout,selectors.EVENT_READ)
   while selector.get_map():
    remaining=deadline-time.monotonic()
    if remaining<=0:raise TimeoutError('Command deadline')
    for key,_ in selector.select(min(remaining,0.5)):
     chunk=os.read(key.fd,4096)
     if not chunk:selector.unregister(key.fileobj);continue
     output.extend(chunk)
     if len(output)>65536:raise ValueError('Output limit')
  return process.wait(timeout=max(0.01,deadline-time.monotonic())),output.decode('utf-8',errors='replace')
 finally:
  if process.poll() is None:process.kill();process.wait()
  process.stdout.close()
def inspect():
 template='{{json .Id}}|{{json .Config.Image}}|{{json .State}}|{{json .HostConfig.ReadonlyRootfs}}|{{json .HostConfig.CapDrop}}|{{json .Mounts}}'
 code,text=run(['docker','inspect','--format',template,name])
 if code:return {'exists':False,'identityValid':False,'running':False,'connections':None,'logReadable':False,'originHealthy':False,'errorCount':0}
 ident,ref,state,readonly,caps,mounts=[json.loads(x) for x in text.strip().split('|')]
 token_mounts=[]
 for mount in mounts:
  source=Path(mount.get('Source',''))
  try:
   info=source.lstat()
   token_mounts.append(mount.get('Type')=='bind' and mount.get('RW') is False and stat.S_ISREG(info.st_mode) and info.st_uid==0 and info.st_nlink==1 and info.st_mode&0o077==0)
  except OSError:token_mounts.append(False)
 identity=ref==image and readonly is True and caps==['ALL'] and len(token_mounts)==1 and all(token_mounts) and bool(re.fullmatch(r'[a-f0-9]{64}',ident))
 started=state.get('StartedAt','')
 if not isinstance(started,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{1,9}Z',started):raise ValueError('Missing process incarnation')
 started_at=datetime.datetime.fromisoformat(started.replace('Z','+00:00')).timestamp()
 # Docker IDs survive restarts. Read only the current process incarnation.
 log_code,logs=run(['docker','logs','--since',started,'--tail','200',ident])
 recent_since=str(max(started_at,time.time()-120))
 error_code,recent=run(['docker','logs','--since',recent_since,'--tail','200',ident])
 registered={};known=False
 for line in logs.splitlines():
  match=re.search(r'connIndex=(\d+)\b',line)
  if not match:continue
  index=int(match.group(1))
  if index not in range(4):continue
  if 'Registered tunnel connection' in line:registered[index]=True;known=True
  elif re.search(r'Unregistered tunnel connection|Unregistering tunnel connection|Connection terminated|failed to serve tunnel connection|Tunnel server stopped',line,re.I):registered[index]=False;known=True
 errors=sum(bool(re.search(r'\b(?:ERR|ERROR|FATAL|PANIC)\b|exception|failed to serve|unable to connect',line,re.I)) for line in recent.splitlines())
 origin=False
 try:
  class NoRedirect(urllib.request.HTTPRedirectHandler):
   def redirect_request(self,*args,**kwargs):return None
  with urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect).open('http://127.0.0.1:30027/status.php',timeout=5) as response:
   data=json.loads(response.read(4096));origin=response.status==200 and data.get('installed') is True and data.get('maintenance') is False and data.get('needsDbUpgrade') is False
  code,deps=run(['docker','inspect','--format','{{.State.Running}}','ix-nextcloud-nextcloud-1','ix-nextcloud-postgres-1','ix-nextcloud-redis-1'])
  origin=origin and code==0 and deps.split()==['true','true','true']
 except Exception:origin=False
 running=state.get('Running') is True and state.get('Status')=='running' and state.get('Paused') is not True and state.get('Restarting') is not True
 return {'exists':True,'id':ident,'identityValid':identity,'running':running,'state':state.get('Status'),'connections':sum(registered.values()) if known else None,'logReadable':log_code==0 and error_code==0 and bool(logs.strip()),'errorCount':errors,'originHealthy':origin}
def healthy(o):return o.get('identityValid') is True and o.get('running') is True and isinstance(o.get('connections'),int) and o['connections']>0 and o.get('logReadable') is True and o.get('errorCount')==0 and o.get('originHealthy') is True
def private_dir(path):
 try:path.mkdir(mode=0o700)
 except FileExistsError:pass
 info=path.lstat()
 if not stat.S_ISDIR(info.st_mode) or info.st_uid!=0 or info.st_mode&0o077:raise ValueError('Unsafe ledger directory')
def safe_file(info):
 return stat.S_ISREG(info.st_mode) and info.st_uid==0 and info.st_nlink==1 and info.st_mode&0o077==0

def read_private(path):
 try:fd=os.open(str(path),os.O_RDONLY|os.O_NOFOLLOW)
 except FileNotFoundError:return None
 with os.fdopen(fd,'r') as stream:
  if not safe_file(os.fstat(stream.fileno())):raise ValueError('Unsafe ledger file')
  text=stream.read(4097)
  if len(text)>4096:raise ValueError('Ledger size')
  return json.loads(text)

def write_private(path,data,exclusive=False):
 # Validate the opened inode before truncation. Never follow receipt links.
 flags=os.O_WRONLY|os.O_CREAT|os.O_NOFOLLOW|(os.O_EXCL if exclusive else 0)
 fd=os.open(str(path),flags,0o600)
 with os.fdopen(fd,'w') as stream:
  if not safe_file(os.fstat(stream.fileno())):raise ValueError('Unsafe ledger file')
  os.ftruncate(stream.fileno(),0)
  json.dump(data,stream);stream.flush();os.fsync(stream.fileno())

def sync_directory(path):
 fd=os.open(str(path),os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
 try:os.fsync(fd)
 finally:os.close(fd)
def execute(p):
 o=inspect()
 if p['action']=='inspect':return o
 if not o.get('exists') or not o.get('identityValid') or not o.get('logReadable') or o.get('id')!=p['expectedId']:raise ValueError('Container identity or logs changed')
 if healthy(o) or p['action']=='start' and o.get('running'):return {**o,'applied':False}
 ledger=Path('/var/lib/dats-tunnel-repair');private_dir(ledger)
 receipt=ledger/(p['operationId']+'.json')
 last_file=ledger/(p['connector']+'-last.json')
 previous=read_private(receipt)
 if previous is not None:
  if previous['connector']!=p['connector'] or previous['action']!=p['action'] or previous['expectedId']!=p['expectedId']:raise ValueError('Operation scope changed')
  return {**o,'reconciled':True}
 if p['action']=='restart' and (not o.get('running') or not (o.get('connections')==0 or o.get('errorCount',0)>0)):raise ValueError('Restart unsupported by evidence')
 if p['action']=='start' and o.get('state') not in ('exited','created'):raise ValueError('Container not safely stopped')
 last=read_private(last_file)
 if last is not None and time.time()-last['at']<600:raise ValueError('Cooldown active')
 if operation_deadline-time.monotonic()<26:raise ValueError('Insufficient mutation deadline')
 stamp={'connector':p['connector'],'action':p['action'],'expectedId':p['expectedId'],'at':time.time(),'state':'sent'}
 write_private(receipt,stamp,exclusive=True)
 write_private(last_file,{'at':stamp['at']})
 sync_directory(ledger)
 if operation_deadline-time.monotonic()<26:raise ValueError('Insufficient mutation deadline')
 # Immutable ID avoids mutating a same-name replacement after inspection.
 args=['docker','start',o['id']] if p['action']=='start' else ['docker','restart','--time','10',o['id']]
 code,_=run(args,timeout=25)
 # A sent receipt is retained on timeout/failure. Future invocations only inspect.
 # This receipt is not verification. The coordinator performs fresh inspections.
 return {'applied':code==0,'operationId':p['operationId']}

def acquire_lock():
 fd=os.open('/run/lock/dats-truenas-tunnel.lock',os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
 if not safe_file(os.fstat(fd)):os.close(fd);raise ValueError('Unsafe lock')
 deadline=time.monotonic()+5
 while True:
  try:fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB);return fd
  except BlockingIOError:
   if time.monotonic()>=deadline:os.close(fd);raise ValueError('Lock timeout')
   time.sleep(0.05)

p=json.load(sys.stdin)
names={'nas':'dats-nas-truenas-root-tunnel','docker':'dats-docker-trunas-tunnel'}
name=names[p['connector']]
operation_deadline=time.monotonic()+45
def deadline_expired(*args):raise TimeoutError('Executor deadline')
signal.signal(signal.SIGALRM,deadline_expired);signal.alarm(45)
lock=acquire_lock()
try:print(json.dumps(execute(p)))
finally:os.close(lock)
'''


def main():
    raw = sys.stdin.read(4097)
    if len(raw) > 4096:
        raise ValueError('Payload too large')
    payload = json.loads(raw)
    validate(payload)
    config = json.loads(Path(__file__).resolve().parent.parent.joinpath('config/vps-targets.json').read_text())['targets']['truenas']
    expected = os.environ.get(config['hostKeyEnv'], '')
    if not re.fullmatch(r'SHA256:[A-Za-z0-9+/]{43}', expected):
        raise ValueError('Pinned host key required')
    spec = importlib.util.spec_from_file_location('observer', Path(__file__).with_name('vps-observer-ssh.py'))
    observer = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(observer)
    client, _ = observer.connect({'host': os.environ.get(config['hostEnv'], config['hostDefault']), 'user': config['user'], 'authEnv': config['authEnv'], 'hostKeyEnv': config['hostKeyEnv']})
    try:
        wrapped = 'try:\n' + ''.join(' '+line+'\n' for line in REMOTE.splitlines()) + 'except Exception:\n print(json.dumps({"error":"Tunnel operation blocked or uncertain; reconcile before retry"}))\n sys.exit(1)\n'
        command = 'python3 -c ' + shlex.quote(wrapped)
        stdin, stdout, _ = client.exec_command(command, timeout=50)
        stdout.channel.set_combine_stderr(True)
        stdin.write(json.dumps(payload)); stdin.flush(); stdin.channel.shutdown_write()
        raw = stdout.read(8193)
        if len(raw) > 8192:
            stdout.channel.close()
            raise ValueError('Executor output limit')
        if stdout.channel.recv_exit_status() != 0:
            raise ValueError('Executor blocked')
        print(json.dumps(json.loads(raw)))
    finally:
        client.close()


if __name__ == '__main__':
    try:
        main()
    except Exception:
        print(json.dumps({'error': 'TrueNAS executor unavailable or blocked; inspect state before retry'}))
        sys.exit(1)
