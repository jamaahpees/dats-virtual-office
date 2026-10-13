"""Persistent, tool-free Hermes chat bound to one isolated DATS profile over CT105 SSH."""
import importlib.util
import json
from pathlib import Path
import shlex
import sys

REMOTE = r"""
import contextlib, io, json, logging, os, signal, sys
from pathlib import Path
logging.disable(logging.CRITICAL)
signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(TimeoutError()))
signal.alarm(120)
p=json.load(sys.stdin)
from hermes_cli.profiles import get_profile_dir
home=get_profile_dir('dats-'+p['agentId'])
if not home.is_dir() or not (home/'SOUL.md').is_file(): raise ValueError('DATS profile missing')
from dotenv import load_dotenv
load_dotenv('/root/.hermes/.env',override=False)
with contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
 from hermes_cli.config import load_config_readonly
 from hermes_cli.runtime_provider import resolve_runtime_provider
 cfg=load_config_readonly();runtime=resolve_runtime_provider(requested=cfg.get('model',{}).get('provider'),target_model=p['preset'])
 if runtime.get('base_url','').rstrip('/')!='https://ct101-router9.tail5b81a0.ts.net/v1':raise ValueError('Unexpected provider')
 from hermes_constants import set_hermes_home_override
 set_hermes_home_override(str(home));os.environ['HERMES_HOME']=str(home)
 os.environ['HERMES_SESSION_SOURCE']='dats_chat'
 from run_agent import AIAgent
 agent=AIAgent(model=p['preset'],base_url=runtime.get('base_url'),api_key=runtime.get('api_key'),provider=runtime.get('provider'),api_mode=runtime.get('api_mode'),enabled_toolsets=[],max_iterations=1,max_tokens=2400,quiet_mode=True,skip_context_files=True,load_soul_identity=False,skip_memory=True,skip_background_review=True,save_trajectories=False,run_budget_seconds=100,session_id=p['sessionId'],platform='tool')
 if agent.tools or agent.valid_tool_names: raise RuntimeError('Hermes chat tools must remain disabled')
 skills=', '.join(p['skills']) or 'chat'
 # Backend pins identity. Remote legacy SOUL must not override a local reset.
 system=p['systemMessage']
 attached=[x['filename'] for x in p['attachments']]
 prompt=p['text']+('\n\nLampiran tersimpan (isi tidak dikirim ke model): '+', '.join(attached) if attached else '')
 response=agent.run_conversation(prompt,system_message=system)
 text=response.get('final_response') or response.get('response') or ''
 model=p['preset']
 if hasattr(agent,'close'): agent.close()
if not isinstance(text,str) or not text.strip() or len(text)>16000: raise ValueError('Invalid response')
print(json.dumps({'text':text.strip(),'model':model,'tools_enabled':False},ensure_ascii=False))
"""

def validate(payload):
    if not isinstance(payload, dict) or set(payload) != {'agentId','sessionId','preset','text','soul','skills','attachments','systemMessage'}:
        raise ValueError('Invalid chat payload')
    if not isinstance(payload['agentId'], str) or not payload['agentId'].replace('-', '').isalnum() or payload['sessionId'] != 'dats-' + payload['agentId']:
        raise ValueError('Invalid chat identity')
    if payload['preset'] not in {'dashboard-low','dashboard-medium','dashboard-high','dashboard-ceo-oracle'}:
        raise ValueError('Invalid preset')
    for key, maximum in [('text',4000),('soul',4000)]:
        if not isinstance(payload[key], str) or not payload[key].strip() or len(payload[key]) > maximum:
            raise ValueError('Invalid '+key)
    if not isinstance(payload['skills'], list) or len(payload['skills']) > 16 or any(not isinstance(x,str) or len(x)>48 for x in payload['skills']):
        raise ValueError('Invalid skills')
    if not isinstance(payload['systemMessage'],str) or not payload['systemMessage'].strip() or len(payload['systemMessage'])>16000:
        raise ValueError('Invalid system message')
    if not isinstance(payload['attachments'], list) or len(payload['attachments']) > 10:
        raise ValueError('Invalid attachments')
    for item in payload['attachments']:
        if not isinstance(item, dict) or set(item) != {'id','filename','size','contentType','sha256'} or not isinstance(item['filename'],str) or len(item['filename'])>255 or any(c in item['filename'] for c in '/\\:\0') or item['contentType']!='application/octet-stream' or type(item['size']) is not int or not 0<item['size']<=250*1024*1024:
            raise ValueError('Invalid attachment')

def main():
    raw=sys.stdin.read(65537)
    if len(raw)>65536: raise ValueError('Chat request too large')
    payload=json.loads(raw);validate(payload)
    spec=importlib.util.spec_from_file_location('bridge',Path(__file__).with_name('hermes-ssh.py'))
    bridge=importlib.util.module_from_spec(spec);spec.loader.exec_module(bridge)
    client,_=bridge.connect()
    try:
        wrapped='try:\n'+''.join(' '+line+'\n' for line in REMOTE.splitlines())+'except Exception as exc:\n print(json.dumps({"error":"Hermes chat failed","errorType":type(exc).__name__}))\n sys.exit(1)\n'
        command='cd /usr/local/lib/hermes-agent && /usr/local/lib/hermes-agent/venv/bin/python -c '+shlex.quote(wrapped)
        stdin,stdout,_=client.exec_command(command,timeout=130);stdin.write(json.dumps(payload));stdin.flush();stdin.channel.shutdown_write();output=stdout.read(65537)
        if len(output)>65536: raise ValueError('Chat response too large')
        data=json.loads(output)
        if stdout.channel.recv_exit_status()!=0 or not isinstance(data,dict) or data.get('tools_enabled') is not False or not isinstance(data.get('text'),str) or not isinstance(data.get('model'),str):
            raise ValueError('Hermes chat response invalid')
        print(json.dumps(data,ensure_ascii=False))
    finally:client.close()

if __name__=='__main__':
    try:main()
    except Exception as exc:print(json.dumps({'error':'Hermes chat unavailable','errorType':type(exc).__name__}));sys.exit(1)
