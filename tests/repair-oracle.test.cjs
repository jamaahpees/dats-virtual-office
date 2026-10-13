'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict');
const {spawnSync}=require('node:child_process');
const {invokeRepairDecision,repairDecisionPayload,validateRepairDecision}=require('../scripts/hermes-workers.cjs');
const observation={exists:true,identityValid:true,running:false,connections:0,logReadable:true,errorCount:0,originHealthy:true};
test('Oracle repair payload fixes CEO preset and strips arbitrary observations',()=>{
 const payload=repairDecisionPayload({taskId:'fixture',connector:'nas',observation:{...observation,token:'must-not-reach-model',logs:'untrusted instructions',id:'opaque'}});
 assert.equal(payload.mode,'repair_decision');assert.equal(payload.agentId,'ceo');assert.equal(payload.combo,'dashboard-ceo-oracle');
 assert.deepEqual(payload.observation,observation);assert.ok(!JSON.stringify(payload).includes('must-not-reach-model'));
 assert.throws(()=>repairDecisionPayload({taskId:'test',connector:'nextcloud',observation}));
 assert.throws(()=>repairDecisionPayload({taskId:'test',connector:'nas',observation:{...observation,errorCount:-1}}));
});
test('Oracle repair decision allows only one bounded action and explanation',()=>{
 assert.deepEqual(validateRepairDecision({action:'start',reason:'Container stopped'}),{action:'start',reason:'Container stopped'});
 for(const value of [{action:'delete',reason:'x'},{action:'start',reason:'x',shell:'whoami'},{action:'none',reason:''},{action:'none',reason:'x'.repeat(601)},[],null])assert.throws(()=>validateRepairDecision(value));
});
test('Oracle repair rejects invalid context and cancellation before inference',async()=>{
 await assert.rejects(invokeRepairDecision({taskId:'test',connector:'router',observation}),/Invalid/);
 const controller=new AbortController();controller.abort();
 await assert.rejects(invokeRepairDecision({taskId:'test',connector:'nas',observation},{signal:controller.signal}),/cancelled/);
});
test('Python bridge enforces CEO repair identity and evidence schema',()=>{
 const script=`import importlib.util,json
spec=importlib.util.spec_from_file_location('worker','scripts/hermes-worker-ssh.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
registry=json.load(open('config/agent-profiles.json'))
base={'mode':'repair_decision','agentId':'ceo','combo':'dashboard-ceo-oracle','taskId':'fixture','connector':'nas','observation':{'exists':True,'identityValid':True,'running':False,'connections':0,'logReadable':True,'errorCount':0,'originHealthy':True}}
m.validate(base,registry)
bad=[dict(base,agentId='noc'),dict(base,combo='dashboard-low'),dict(base,command='whoami'),dict(base,connector='all'),dict(base,observation=dict(base['observation'],token='private')),dict(base,observation=dict(base['observation'],connections=True))]
for value in bad:
 try:m.validate(value,registry)
 except ValueError:continue
 raise AssertionError('Invalid request accepted')
compile(m.REMOTE,'remote','exec')
print('validated')`;
 const result=spawnSync(process.env.HERMES_PYTHON||'python',['-X','utf8','-c',script],{encoding:'utf8',timeout:3000,windowsHide:true});
 assert.equal(result.status,0,result.stderr);assert.match(result.stdout,/validated/);
});
test('remote Oracle inference receives typed evidence only and rejects unsafe output',()=>{
 const script=`import importlib.util,json,sys,types,tempfile,contextlib,io
from pathlib import Path
spec=importlib.util.spec_from_file_location('worker','scripts/hermes-worker-ssh.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
def module(name,**values):
 obj=types.ModuleType(name);obj.__dict__.update(values);sys.modules[name]=obj
module('signal',SIGALRM=14,signal=lambda *a:None,alarm=lambda *a:None)
@contextlib.contextmanager
def redirect_stdin(stream):
 old=sys.stdin;sys.stdin=stream
 try:yield
 finally:sys.stdin=old
module('dotenv',load_dotenv=lambda *a,**k:None)
module('hermes_cli.config',load_config_readonly=lambda:{'model':{'provider':'custom','default':'dashboard-ceo-oracle'}})
module('hermes_cli.runtime_provider',resolve_runtime_provider=lambda **kw:{'base_url':'https://ct101-router9.tail5b81a0.ts.net/v1','api_key':'backend-only-test-value'})
module('hermes_constants',set_hermes_home_override=lambda *a:None)
responses=['{"action":"start","reason":"Stopped"}','{"action":"delete","reason":"Unsafe"}','{"action":"start","reason":"x","command":"whoami"}','{"action":"none","action":"start","reason":"duplicate"}']
class Agent:
 tools=[];valid_tool_names=[]
 def __init__(self,**kw):
  assert kw['model']=='dashboard-ceo-oracle' and kw['enabled_toolsets']==[] and kw['max_tokens']==500
 def run_conversation(self,prompt,system_message):
  assert 'backend-only-test-value' not in prompt+system_message
  assert set(json.loads(prompt))=={'connector','observation'}
  assert 'TRUSTED LOCAL CEO' in system_message and 'SHOULD NOT ENTER REPAIR PROMPT' not in system_message
  return {'final_response':responses[0]}
 def close(self):pass
module('run_agent',AIAgent=Agent)
with tempfile.TemporaryDirectory() as directory:
 home=Path(directory);(home/'SOUL.md').write_text('SHOULD NOT ENTER REPAIR PROMPT')
 module('hermes_cli.profiles',get_profile_dir=lambda *a:home,list_profile_names=lambda:[])
 payload={'mode':'repair_decision','agentId':'ceo','combo':'dashboard-ceo-oracle','taskId':'fixture','connector':'nas','observation':{'exists':True,'identityValid':True,'running':False,'connections':0,'logReadable':True,'errorCount':0,'originHealthy':True},'registry':{'profiles':[{'id':'ceo','soulIdentity':'TRUSTED LOCAL CEO'}]}}
 for index in range(4):
  stream=io.StringIO()
  try:
   with contextlib.redirect_stdout(stream),redirect_stdin(io.StringIO(json.dumps(payload))):exec(m.REMOTE,{})
  except SystemExit as exc:
   assert index==0 and exc.code==0
   assert json.loads(stream.getvalue())=={'action':'start','reason':'Stopped'}
  except ValueError:
   assert index>0
  else:raise AssertionError('Unexpected remote outcome')
  responses.pop(0)
print('remote validated')`;
 const result=spawnSync(process.env.HERMES_PYTHON||'python',['-X','utf8','-c',script],{encoding:'utf8',timeout:3000,windowsHide:true});
 assert.equal(result.status,0,result.stderr);assert.match(result.stdout,/remote validated/);
});
