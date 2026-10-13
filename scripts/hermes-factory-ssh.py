"""On-demand, tool-free Hermes inference. No persistent profile or secret provisioning."""
import importlib.util
import json
from pathlib import Path
import re
import shlex
import sys

COMBOS = {'dashboard-low', 'dashboard-medium', 'dashboard-high', 'dashboard-ceo-oracle'}
REMOTE = r'''
import contextlib, io, json, logging, os, signal, sys, tempfile, uuid
from pathlib import Path
logging.disable(logging.CRITICAL)
signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(TimeoutError()))
signal.alarm(120)
p=json.load(sys.stdin)
import fcntl
lockroot=Path('/root/.hermes/dats-office-runtime');lockroot.mkdir(mode=0o700,exist_ok=True)
profile_lock=open(lockroot/('factory-'+p['agentId']+'.lock'),'a')
try:fcntl.flock(profile_lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
except BlockingIOError:raise RuntimeError('Profile busy')
slot=None
if p['agentId']!='ceo':
 for index in range(3):
  candidate=open(lockroot/('worker-'+str(index)+'.lock'),'a')
  try:fcntl.flock(candidate,fcntl.LOCK_EX|fcntl.LOCK_NB);slot=candidate;break
  except BlockingIOError:candidate.close()
 if slot is None:raise RuntimeError('Worker slots busy')
with contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
 from dotenv import load_dotenv
 load_dotenv('/root/.hermes/.env',override=False)
 from hermes_cli.config import load_config_readonly
 from hermes_cli.runtime_provider import resolve_runtime_provider
 cfg=load_config_readonly();runtime=resolve_runtime_provider(requested=cfg.get('model',{}).get('provider'),target_model=p['combo'])
 if runtime.get('base_url','').rstrip('/')!='https://ct101-router9.tail5b81a0.ts.net/v1' or not runtime.get('api_key'):raise ValueError('Unexpected provider')
 # A temporary home isolates sessions/memory from every deployed Hermes profile.
 with tempfile.TemporaryDirectory(prefix='dats-factory-') as temporary:
  from hermes_constants import set_hermes_home_override
  set_hermes_home_override(temporary);os.environ['HERMES_HOME']=temporary
  os.environ['HERMES_SINGLE_QUERY_SESSION']='1';os.environ['HERMES_SESSION_SOURCE']='dats_factory'
  from run_agent import AIAgent
  agent=AIAgent(model=p['combo'],base_url=runtime.get('base_url'),api_key=runtime.get('api_key'),provider=runtime.get('provider'),api_mode=runtime.get('api_mode'),enabled_toolsets=[],max_iterations=1,max_tokens=6000 if p['mode']=='fixer' else 2600,quiet_mode=True,skip_context_files=True,load_soul_identity=False,skip_memory=True,skip_background_review=True,save_trajectories=False,run_budget_seconds=95,session_id='dats-factory-'+p['agentId']+'-'+uuid.uuid4().hex,platform='tool')
  agent._persist_disabled=True
  try:
   if agent.tools or agent.valid_tool_names:raise ValueError('Tools must stay disabled')
   response=agent.run_conversation(json.dumps(p['input'],ensure_ascii=False),system_message=p['system'])
   text=response.get('final_response') or response.get('response') or ''
  finally:
   if hasattr(agent,'close'):agent.close()
if not isinstance(text,str) or not text.strip() or len(text)>128000:raise ValueError('Invalid output')
print(json.dumps({'text':text,'model':p['combo'],'tools_enabled':False},ensure_ascii=False))
'''

def validate(payload):
    if not isinstance(payload, dict) or set(payload) != {'agentId', 'combo', 'mode', 'system', 'input'}:
        raise ValueError('Invalid factory payload')
    if not isinstance(payload['agentId'], str) or not re.fullmatch(r'[a-z][a-z0-9-]{1,39}', payload['agentId']):
        raise ValueError('Invalid agent id')
    if payload['combo'] not in COMBOS or payload['mode'] not in {'analysis', 'review', 'chat', 'fixer', 'proposal'}:
        raise ValueError('Invalid factory routing')
    if payload['agentId'] == 'ceo' and payload['combo'] != 'dashboard-ceo-oracle':
        raise ValueError('CEO combo locked')
    if not isinstance(payload['system'], str) or not 0 < len(payload['system']) <= 20000 or not isinstance(payload['input'], dict):
        raise ValueError('Invalid factory prompt')
    if len(json.dumps(payload)) > 160000:
        raise ValueError('Factory request exceeds limit')
    return payload

def main():
    raw=sys.stdin.read(160001)
    if len(raw)>160000:raise ValueError('Factory request exceeds limit')
    payload=validate(json.loads(raw))
    spec=importlib.util.spec_from_file_location('bridge',Path(__file__).with_name('hermes-ssh.py'))
    bridge=importlib.util.module_from_spec(spec);spec.loader.exec_module(bridge)
    client,_=bridge.connect()
    try:
        wrapped='try:\n'+''.join(' '+line+'\n' for line in REMOTE.splitlines())+'except Exception as exc:\n import re,traceback\n symbol=getattr(exc,"name","") or ""\n frame=traceback.extract_tb(exc.__traceback__)[-1]\n site=frame.filename.rsplit("/",1)[-1]+":"+str(frame.lineno)\n print(json.dumps({"error":"Factory Hermes unavailable","errorType":type(exc).__name__,"errorSite":site,"errorSymbol":symbol if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,79}",symbol) else ""}))\n sys.exit(1)\n'
        command='cd /usr/local/lib/hermes-agent && /usr/local/lib/hermes-agent/venv/bin/python -c '+shlex.quote(wrapped)
        stdin,stdout,_=client.exec_command(command,timeout=130)
        stdin.write(json.dumps(payload));stdin.flush();stdin.channel.shutdown_write()
        output=stdout.read(160001)
        if len(output)>160000:raise ValueError('Factory response exceeds limit')
        result=json.loads(output)
        exit_status=stdout.channel.recv_exit_status()
        if exit_status or result.get('error'):
            remote_type=result.get('errorType','RemoteError')
            if not isinstance(remote_type,str) or not re.fullmatch(r'[A-Za-z]{1,80}',remote_type):remote_type='RemoteError'
            symbol=result.get('errorSymbol','')
            if not isinstance(symbol,str) or not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]{0,79}',symbol):symbol=''
            site=result.get('errorSite','')
            if not isinstance(site,str) or not re.fullmatch(r'[A-Za-z0-9_.-]{1,80}:\d{1,6}',site):site=''
            print(json.dumps({'error':'Factory Hermes unavailable','errorType':remote_type,'errorSymbol':symbol,'errorSite':site,'stage':'remote'}))
            return 1
        if result.get('tools_enabled') is not False or not isinstance(result.get('text'),str):raise ValueError('Factory invocation failed')
        print(json.dumps(result,ensure_ascii=False))
        return 0
    finally:client.close()

if __name__=='__main__':
    try:sys.exit(main())
    except Exception as exc:print(json.dumps({'error':'Factory Hermes unavailable','errorType':type(exc).__name__}));sys.exit(1)
