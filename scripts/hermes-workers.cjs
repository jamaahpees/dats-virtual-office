'use strict';
const PYTHON=process.env.HERMES_PYTHON||(process.platform==='win32'?'python':'python3');
const {spawn}=require('node:child_process');
const path=require('node:path');
const config=require('../config/agent-profiles.json');
const profiles=new Map(config.profiles.map(p=>[p.id,p]));
const COMBOS=['dashboard-low','dashboard-medium','dashboard-high','dashboard-ceo-oracle'];
function validateOutcome(data){
 if(!data||!['completed','incapable'].includes(data.status)||typeof data.summary!=='string'||!data.summary.trim()||data.summary.length>8000||!Array.isArray(data.evidence)||data.evidence.length>30||Buffer.byteLength(JSON.stringify(data.evidence))>16000)throw Error('Invalid worker outcome');
 if(data.nextAgent!==undefined&&!profiles.has(data.nextAgent))throw Error('Invalid escalation agent');
 return data;
}
function invoke(payload,{signal}={},validate=validateOutcome){
 return new Promise((resolve,reject)=>{
  if(signal?.aborted){reject(Error('Worker cancelled'));return;}
  const child=spawn(PYTHON,['-X','utf8',path.join(__dirname,'hermes-worker-ssh.py')],{windowsHide:true,stdio:['pipe','pipe','pipe']});
  let done=false,size=0;const chunks=[];
  const finish=(err,value)=>{if(done)return;done=true;clearTimeout(timer);signal?.removeEventListener('abort',abort);err?reject(err):resolve(value);};
  const abort=()=>{child.kill();finish(Error('Worker cancelled'));};
  const timer=setTimeout(()=>{child.kill();finish(Error('Worker deadline exceeded'));},135000);
  signal?.addEventListener('abort',abort,{once:true});
  child.stdout.on('data',p=>{size+=p.length;if(size>65536){child.kill();finish(Error('Worker response exceeds limit'));}else chunks.push(p);});
  child.stderr.resume();child.stdin.on('error',()=>{});
  child.on('error',()=>finish(Error('Hermes worker unavailable')));
  child.on('close',code=>{if(done)return;try{const data=JSON.parse(Buffer.concat(chunks).toString('utf8'));if(code||data.error)throw Error('Hermes worker unavailable'+(data.errorType?` (${data.errorType})`:''));finish(null,validate(data));}catch(e){finish(e);}});
  child.stdin.end(JSON.stringify(payload));
 });
}
function invokeWorker(task,options={}){
 const agentId=task.agentId||task.agent||task.target||task.params?.target;
 if(!profiles.has(agentId))return Promise.reject(Error('Unknown worker profile'));
 const kind=task.kind||task.skill;
 if(!['application_health','analysis'].includes(kind))return Promise.resolve({status:'incapable',summary:'Skill tidak tersedia pada adapter worker baca-saja.',evidence:[],agentId});
 const target=task.target||task.params?.target||agentId;
 const combo=task.combo||profiles.get(agentId).combo;
 if(!COMBOS.includes(combo))return Promise.reject(Error('Unknown worker preset'));
 const payload={mode:'run',agentId,kind,target,combo,taskId:String(task.id||'').slice(0,160),objective:String(task.objective||task.title||kind).slice(0,4000),evidence:task.evidence||[]};
 if(Buffer.byteLength(JSON.stringify(payload))>24000)return Promise.reject(Error('Worker request exceeds limit'));
 return invoke(payload,options);
}
function invokeOracle(payload,options={}){return invokeWorker({...payload,agentId:'ceo',kind:'analysis',combo:'dashboard-ceo-oracle'},options);}
function invokeFixerModel({taskId,target,instruction,files,signal,combo='dashboard-high'}){
 if(!['preskal','vps','forex','crypto','store'].includes(target)||!['dashboard-low','dashboard-medium','dashboard-high'].includes(combo)||typeof instruction!=='string'||instruction.length>4000||!Array.isArray(files)||!files.length||files.length>12)return Promise.reject(Error('Invalid fixer context'));
 const payload={mode:'fixer',agentId:'fixer-'+target,target,taskId:String(taskId||'').slice(0,160),objective:instruction,files:files.map(f=>({path:f.path,content:f.content})),combo};
 if(payload.files.some(f=>typeof f.path!=='string'||typeof f.content!=='string'||f.path.length>240||f.path.includes('\\')||f.path.includes(':')||f.path.startsWith('/')||f.path.split('/').some(p=>!p||p==='.'||p==='..'))||Buffer.byteLength(JSON.stringify(payload))>128000)return Promise.reject(Error('Fixer context exceeds limit'));
 return invoke(payload,{signal},data=>{
  if(data?.retryable===true&&data.code==='busy')throw Object.assign(Error('Hermes worker slots busy'),{retryable:true,code:'busy'});
  if(!data||typeof data.summary!=='string'||data.summary.length>4000||!Array.isArray(data.edits)||data.edits.length>12||data.edits.some(e=>typeof e.content!=='string'||!payload.files.some(f=>f.path===e.path)))throw Error('Invalid fixer proposal');
  return {summary:data.summary,edits:data.edits};
 });
}
module.exports={invokeWorker,invokeOracle,invokeFixerModel,validateOutcome,profiles:config.profiles};
if(require.main===module){
 try{process.loadEnvFile(path.resolve(__dirname,'../.env.local'));}catch(e){if(e.code!=='ENOENT')throw e;}
 const mode=process.argv.includes('--provision')?'provision':'probe';
 const child=spawn(PYTHON,['-X','utf8',path.join(__dirname,'hermes-worker-ssh.py')],{windowsHide:true,stdio:['pipe','inherit','ignore']});
 child.stdin.end(JSON.stringify({mode}));child.on('exit',code=>{process.exitCode=code||0;});
}
