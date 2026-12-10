'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const {spawnSync}=require('node:child_process');
const {invokeWorker,invokeFixerModel,invokePlannerModel,validateOutcome,profiles}=require('../scripts/hermes-workers.cjs');
test('worker rejects unknown agents and exposes unsupported skills as incapable',async()=>{
 await assert.rejects(invokeWorker({agentId:'../../default',kind:'analysis'}),/Unknown/);
 const result=await invokeWorker({agentId:'release',kind:'deploy'});
 assert.equal(result.status,'incapable');assert.deepEqual(result.evidence,[]);
});
test('worker outcome validates escalation roster and bounded evidence',()=>{
 assert.throws(()=>validateOutcome({status:'completed',summary:'OK',evidence:[],nextAgent:'shell'}));
 assert.throws(()=>validateOutcome({status:'completed',summary:'OK',evidence:['x'.repeat(20000)]}));
 assert.equal(validateOutcome({status:'incapable',summary:'Need service observations',evidence:[],nextAgent:'noc'}).nextAgent,'noc');
 assert.equal(new Set(profiles.map(p=>p.id)).size,profiles.length);
 assert.ok(profiles.filter(p=>p.division==='development').every(p=>p.id.startsWith('fixer-')));
});
test('fixer rejects unauthorized repositories, path traversal and oversized context before SSH',async()=>{
 const base={target:'preskal',instruction:'Fix sum',files:[{path:'src/add.js',content:'export const x=1'}]};
 await assert.rejects(invokeFixerModel({...base,target:'production-shell'}),/Invalid/);
 await assert.rejects(invokeFixerModel({...base,combo:'dashboard-ceo-oracle'}),/Invalid/);
 await assert.rejects(invokeFixerModel({...base,files:[{path:'../.env',content:'x'}]}),/limit/);
 await assert.rejects(invokeFixerModel({...base,files:[{path:'src/add.js',content:'x'.repeat(128000)}]}),/limit/);
});
test('CEO planner uses Hermes with the fixed Oracle combo and rejects unbounded requests before SSH',async()=>{
 const request={prompt:'Plan a read-only task',system:'CEO system'};
 await assert.rejects(invokePlannerModel({...request,combo:'dashboard-low'}),/Oracle combo/);
 await assert.rejects(invokePlannerModel({...request,system:'x'.repeat(25001)}),/limit/);
 await assert.rejects(invokePlannerModel({...request,extra:'ignored'}),/Invalid/);
});
test('Python bridge rejects caller registry, commands, URL and credential injection before SSH',()=>{
 const base={mode:'run',agentId:'preskal',kind:'application_health',target:'preskal',combo:'dashboard-medium',taskId:'test',objective:'check',evidence:[]};
 for(const extra of [{registry:{}},{command:'whoami'},{url:'http://127.0.0.1/'},{apiKey:'not-a-secret'}]){
  const result=spawnSync(process.env.HERMES_PYTHON||'python',['-X','utf8','scripts/hermes-worker-ssh.py'],{input:JSON.stringify({...base,...extra}),encoding:'utf8',timeout:3000,windowsHide:true});
  assert.equal(result.status,1);assert.equal(JSON.parse(result.stdout).error,'Hermes worker unavailable; no production mutation performed.');
 }
});
test('Python Hermes bridge rejects malformed planner requests before SSH',()=>{
 const base={mode:'planner',agentId:'ceo',combo:'dashboard-ceo-oracle',prompt:'Plan',system:'CEO system'};
 for(const extra of [{combo:'dashboard-medium'},{agentId:'router'},{command:'whoami'},{apiKey:'not-a-secret'}]){
  const result=spawnSync(process.env.HERMES_PYTHON||'python',['-X','utf8','scripts/hermes-worker-ssh.py'],{input:JSON.stringify({...base,...extra}),encoding:'utf8',timeout:3000,windowsHide:true});
  assert.equal(result.status,1);assert.equal(JSON.parse(result.stdout).error,'Hermes worker unavailable; no production mutation performed.');
 }
});
