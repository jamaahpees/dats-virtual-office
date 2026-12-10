'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict');
const fs=require('node:fs'),os=require('node:os'),path=require('node:path');
const {OfficeOrchestrator,storageAuditVerified}=require('../scripts/office-orchestrator.cjs');
const healthy=()=>({status:'completed',summary:'Observed operational evidence',evidence:['http','service','errors','dependencies'].map(type=>({type,verified:true,source:'fixture'}))});
const analysis=(target,question='Review fixture')=>({skill:'agent_analysis',params:{target,question},depends:[]});
const health=target=>({skill:'application_health',params:{target},depends:[]});
const storageAudit=()=>({skill:'storage_audit',params:{target:'router'},depends:[]});
const fixer=()=>({skill:'development_fix',params:{target:'preskal',instruction:'Fix fixture defect'},depends:[]});
function deferred(){let resolve,reject;const promise=new Promise((a,b)=>{resolve=a;reject=b;});return {promise,resolve,reject};}
async function settle(predicate=()=>true){for(let i=0;i<100;i++){await new Promise(resolve=>setImmediate(resolve));if(predicate())return;}throw Error('Asynchronous orchestrator did not reach expected state');}
function setup(t,options={}){
 const directory=fs.mkdtempSync(path.join(os.tmpdir(),'dats-orchestrator-'));
 const planner=async({prompt})=>({reply:'Confirm proposed work',steps:JSON.parse(prompt.slice(prompt.indexOf('{'))).steps,model:'fixture'});
 const office=new OfficeOrchestrator({directory,autoStart:false,planner,worker:async()=>healthy(),oracle:async()=>({status:'incapable',summary:'Need specialist evidence'}),...options});
 t.after(async()=>{await office.close();fs.rmSync(directory,{recursive:true,force:true});});
 return {office,directory};
}
async function propose(office,steps,label=''){return office.plan(label+JSON.stringify({steps}));}
async function submit(office,steps,label=''){const plan=await propose(office,steps,label);return office.confirm(plan.planId).taskIds;}
function gatedWorker(){const calls=[];return {calls,worker:(request,options)=>{const gate=deferred();calls.push({request,options,...gate});return gate.promise;}};}

test('migration freeze drains existing work, blocks new dispatch and retains history and queued approval',async t=>{
 const worker=gatedWorker(),{office}=setup(t,worker),[first,second]=await submit(office,[analysis('preskal','first'),analysis('preskal','second')]);office.pump();assert.equal(worker.calls.length,1);
 const approval=JSON.stringify(office.task(second).approval),pending=await propose(office,[analysis('forex')]);
 const frozen=office.setMigrationFreeze(true);assert.equal(frozen.inFlightPolicy,'drain-existing-only');assert.equal(worker.calls[0].options.signal.aborted,false);
 assert.throws(()=>office.confirm(pending.planId),{status:423});await assert.rejects(propose(office,[analysis('crypto')]),{status:423});
 worker.calls[0].resolve(healthy());await settle(()=>office.active.size===0);office.pump();assert.equal(worker.calls.length,1);assert.equal(office.task(first).status,'completed');assert.equal(office.task(second).status,'queued');assert.equal(JSON.stringify(office.task(second).approval),approval);
 office.setMigrationFreeze(false);office.pump();assert.equal(worker.calls.length,2);assert.equal(office.task(second).status,'running');
});

test('migration freeze survives restart without replay and cannot be bypassed by delayed planning',async t=>{
 const gate=deferred(),{office,directory}=setup(t,{planner:()=>gate.promise});const pending=office.plan('Read only fixture source');office.setMigrationFreeze(true);gate.resolve({reply:'No steps',steps:[]});await assert.rejects(pending,{status:423});assert.equal(office.s.plans.length,0);
 await office.close();const restarted=new OfficeOrchestrator({directory,autoStart:false});
 try{assert.equal(restarted.migrationStatus().frozen,true);assert.equal(restarted.snapshot().migration.nativeCutoverComplete,false);restarted.pump();assert.equal(restarted.active.size,0);await assert.rejects(restarted.plan('No effects'),{status:423});assert.throws(()=>restarted.setMigrationFreeze('false'),{status:400});}finally{await restarted.close();}
});

test('migration freeze and unavailable runtime reject direct dispatch and planning before effects',async t=>{
 let calls=0;const {office}=setup(t,{planner:async()=>{calls++;return {reply:'No steps',steps:[]};}});
 const plan=await propose(office,[]);assert.equal(calls,1);
 for(const condition of ['frozen','storageError','closed']){
  office.s.migrationFreeze=condition==='frozen';office.storageError=condition==='storageError';office.closed=condition==='closed';const status=condition==='frozen'?423:503;
  await assert.rejects(office.plan('No effects'),{status});
  assert.throws(()=>office.confirm(plan.planId),{status});assert.throws(()=>office.resume('missing'),{status});
  assert.throws(()=>office.startWorker({},'preskal'),{status});assert.throws(()=>office.startOracle({}),{status});
  assert.equal(office.active.size,0);assert.equal(office.oracleJob,null);assert.equal(calls,1);
 }
 office.closed=false;office.storageError=false;office.s.migrationFreeze=false;
});

test('migration planning cannot persist after runtime storage becomes unavailable',async t=>{
 const gate=deferred(),{office}=setup(t,{planner:()=>gate.promise}),pending=office.plan('Fixture');office.storageError=true;
 gate.resolve({reply:'No steps',steps:[]});await assert.rejects(pending,{status:503});assert.equal(office.s.plans.length,0);
});
test('every delegation requires Commander confirmation; identical plans and confirms are idempotent',async t=>{
 const worker=gatedWorker(),{office}=setup(t,worker);
 const first=await propose(office,[health('preskal')]);office.pump();assert.equal(worker.calls.length,0);assert.equal(office.snapshot().tasks.length,0);
 const duplicate=await propose(office,[health('preskal')]);assert.equal(first.planId,duplicate.planId);
 const confirmation=office.confirm(first.planId),again=office.confirm(first.planId);assert.deepEqual(again.taskIds,confirmation.taskIds);assert.equal(again.alreadyConfirmed,true);
 const runningDuplicate=await propose(office,[health('preskal')]);assert.equal(runningDuplicate.duplicateTaskId,confirmation.taskIds[0]);
 office.pump();assert.equal(worker.calls.length,1);assert.equal(office.snapshot().tasks.length,1);
});
test('only three workers run; production incidents get the next slot without preempting active tasks',async t=>{
 const worker=gatedWorker(),{office}=setup(t,worker);
 const initial=await submit(office,[analysis('preskal'),analysis('forex'),analysis('crypto')]);office.pump();assert.equal(worker.calls.length,3);
 const [normal]=await submit(office,[analysis('truenas')]);const [urgent]=await submit(office,[health('store')],'urgent production down ');
 office.pump();assert.equal(worker.calls.length,3);assert.ok(initial.every(id=>office.task(id).status==='running'));
 worker.calls[0].resolve(healthy());await settle(()=>office.active.size===2);office.pump();
 assert.equal(worker.calls.length,4);assert.equal(worker.calls[3].request.id,urgent);assert.equal(office.task(normal).status,'queued');assert.equal(office.snapshot().activeWorkers,3);
});
test('tasks for the same specialist run serially while another specialist runs concurrently',async t=>{
 const worker=gatedWorker(),{office}=setup(t,worker);
 const [first,second,other]=await submit(office,[analysis('preskal','First'),analysis('preskal','Second'),analysis('forex')]);office.pump();
 assert.deepEqual(worker.calls.map(call=>call.request.id),[first,other]);assert.equal(office.task(second).status,'queued');
 worker.calls[0].resolve(healthy());await settle(()=>office.active.size===1);office.pump();assert.equal(worker.calls[2].request.id,second);
});
test('idle presets are editable, busy presets are locked, and standby blocks planning and queued execution',async t=>{
 const worker=gatedWorker(),{office}=setup(t,worker);
 office.updateAgent('preskal',{preset:'dashboard-low'});const [id]=await submit(office,[health('preskal')]);office.pump();
 assert.equal(worker.calls[0].request.combo,'dashboard-low');assert.throws(()=>office.updateAgent('preskal',{preset:'dashboard-high'}),/idle/);
 office.updateAgent('forex',{enabled:false});await assert.rejects(propose(office,[health('forex')]),/standby/);
 const [queued]=await submit(office,[health('crypto')]);office.updateAgent('crypto',{enabled:false});office.pump();assert.equal(office.task(queued).status,'queued');
 assert.throws(()=>office.updateAgent('ceo',{enabled:false}),/tersedia/);assert.throws(()=>office.updateAgent('forex',{preset:'dashboard-ceo-oracle'}),/role/);
 assert.equal(office.task(id).status,'running');
});
test('scope tampering invalidates plan confirmation and approved task execution',async t=>{
 const worker=gatedWorker(),{office}=setup(t,worker);
 const plan=await propose(office,[health('preskal')]);office.s.plans[0].steps[0].params.target='store';assert.throws(()=>office.confirm(plan.planId),/Scope/);
 const [id]=await submit(office,[health('forex')]);office.task(id).params.target='crypto';office.pump();
 assert.equal(worker.calls.length,0);assert.equal(office.task(id).status,'awaiting_commander');
});
test('dependencies wait for real completion and cancellation blocks dependent work',async t=>{
 const worker=gatedWorker(),{office}=setup(t,worker);
 const dependent=analysis('forex');dependent.depends=[0];const [first,second]=await submit(office,[analysis('preskal'),dependent]);office.pump();
 assert.equal(worker.calls.length,1);assert.equal(office.task(second).status,'queued');office.cancel(first);office.pump();assert.equal(office.task(second).status,'awaiting_commander');
 worker.calls[0].resolve(healthy());await settle();assert.equal(office.task(first).status,'cancelled');
});
test('cancelled worker ignores late completion and aborts its signal',async t=>{
 const worker=gatedWorker(),{office}=setup(t,worker);const [id]=await submit(office,[health('preskal')]);office.pump();office.cancel(id);
 assert.equal(worker.calls[0].options.signal.aborted,true);worker.calls[0].resolve(healthy());await settle(()=>office.active.size===0);
 assert.equal(office.task(id).status,'cancelled');assert.equal(office.snapshot().events.some(event=>event.type==='task.completed'&&event.taskId===id),false);
});
test('restart reconciles approved unfinished work with same operation and no repeated confirmation',async t=>{
 const worker=gatedWorker(),{office,directory}=setup(t,worker);const [id]=await submit(office,[health('preskal')]);office.pump();
 const before=JSON.parse(JSON.stringify(office.task(id)));await office.close();
 const recoveredWorker=gatedWorker(),recovered=new OfficeOrchestrator({directory,autoStart:false,worker:recoveredWorker.worker});t.after(()=>fs.existsSync(directory)?recovered.close():undefined);
 assert.equal(recovered.task(id).status,'reconciling');assert.equal(recovered.task(id).approval.fingerprint,before.approval.fingerprint);recovered.pump();
 assert.equal(recoveredWorker.calls.length,1);assert.equal(recovered.task(id).checkpoint.operationId,before.checkpoint.operationId);
 recoveredWorker.calls[0].resolve(healthy());await settle(()=>recovered.task(id).status==='completed');
 assert.equal(recovered.snapshot().plans.length,0);await recovered.close();
});
test('Oracle escalation is separate from three worker slots and stops after three specialist rounds',async t=>{
 const worker=gatedWorker(),oracleCalls=[],oracleGates=[],{office}=setup(t,{worker:worker.worker,oracle:request=>{oracleCalls.push(request);const gate=deferred();oracleGates.push(gate);return gate.promise;}});
 const [id]=await submit(office,[health('preskal')]);office.pump();worker.calls[0].resolve({status:'incapable',summary:'Service evidence unavailable',evidence:[]});await settle(()=>office.active.size===0);
 await submit(office,[analysis('forex'),analysis('crypto'),analysis('store')]);office.pump();assert.equal(office.active.size,3);assert.equal(oracleCalls.length,1);assert.equal(office.snapshot().oracleBusy,true);
 for(let round=0;round<3;round++){
  oracleGates[round].resolve({status:'incapable',summary:'Ask appropriate specialist',nextAgent:'noc'});await settle(()=>office.task(id).status==='peer_queued');
  const unrelated=worker.calls.find(call=>['forex','crypto','store'].includes(call.request.agentId)&&!call.released);if(unrelated){unrelated.released=true;unrelated.resolve(healthy());await settle(()=>office.active.size<3);}
  office.pump();const peer=worker.calls.findLast(call=>call.request.id===id);assert.equal(peer.request.kind,'analysis');peer.resolve({status:'incapable',summary:'Still lacks evidence'});await settle(()=>office.task(id).status==='escalating');office.pump();
 }
 assert.equal(oracleCalls.length,4);oracleGates[3].resolve({status:'incapable',summary:'Unresolved'});await settle(()=>office.task(id).status==='awaiting_commander');
 assert.equal(office.task(id).escalationRound,3);assert.equal(worker.calls.filter(call=>call.request.id===id).length,4);
});
test('health cannot complete from model confidence without verified HTTP, service, errors and dependencies',async t=>{
 const {office}=setup(t,{worker:async()=>({status:'completed',summary:'Everything safe',evidence:[{type:'http',verified:true}]})});
 const [id]=await submit(office,[health('preskal')]);office.pump();await settle(()=>office.task(id).status==='escalating');assert.notEqual(office.task(id).status,'completed');
});
test('development needing verification cannot become complete through a peer opinion',async t=>{
 const {office}=setup(t,{development:async()=>({status:'incapable',reason:'Patch prepared, tests unavailable',needsVerification:true,evidence:{verification:{testsExecuted:false}},artifacts:[]}),worker:async()=>({status:'completed',summary:'Looks good',evidence:[]})});
 const [id]=await submit(office,[fixer()]);office.pump();await settle(()=>office.task(id).status==='escalating');office.pump();await settle(()=>office.task(id).status==='peer_queued');office.pump();await settle(()=>!office.active.size);
 assert.notEqual(office.task(id).status,'completed');
});
test('retryable busy workers stay queued without escalation until retry time',async t=>{
 let now=10000,calls=0;const {office}=setup(t,{clock:()=>now,worker:async()=>{calls++;return {status:'incapable',summary:'Busy',retryable:true};}});
 const [id]=await submit(office,[health('preskal')]);office.pump();await settle(()=>office.active.size===0);assert.equal(office.task(id).status,'queued');assert.equal(office.task(id).escalationRound,0);office.pump();assert.equal(calls,1);
 now+=2100;office.pump();await settle(()=>office.active.size===0);assert.equal(calls,2);assert.equal(office.task(id).status,'queued');
});
test('runtime lease prevents concurrent orchestrators and persisted scope tampering fails closed',async t=>{
 const {office,directory}=setup(t);assert.throws(()=>new OfficeOrchestrator({directory,autoStart:false}),/berjalan/);
 const [id]=await submit(office,[health('preskal')]);await office.close();const file=path.join(directory,'state.json'),stored=JSON.parse(fs.readFileSync(file,'utf8'));stored.tasks.find(task=>task.id===id).params.target='store';fs.writeFileSync(file,JSON.stringify(stored));
 assert.throws(()=>new OfficeOrchestrator({directory,autoStart:false}),/Scope/);assert.equal(fs.existsSync(path.join(directory,'runtime.lock')),false);
});

test('observer evidence is merged before worker invocation and enables application_health completion',async t=>{
 const observerCalls=[];
 const mockObserver=async(target)=>{
  observerCalls.push(target);
  return [
   {type:'service',verified:true,name:'nginx'},
   {type:'errors',verified:true,name:'nginx'},
   {type:'dependencies',verified:true,port:22999}
  ];
 };
 const {office}=setup(t,{
  observer:mockObserver,
  worker:async(req)=>{
   // Worker sees HTTP + observer evidence
   return {status:'completed',summary:'All checks verified',evidence:[{type:'http',verified:true,url:'https://preskal.example/'}]};
  }
 });
 const [id]=await submit(office,[health('preskal')]);
 office.pump();
 await settle(()=>office.task(id).status==='completed');
 assert.equal(observerCalls.length,1);
 assert.equal(observerCalls[0],'preskal');
 assert.equal(office.task(id).status,'completed');
 assert.ok(office.task(id).evidence.some(e=>e.type==='service'&&e.verified===true));
 assert.ok(office.task(id).evidence.some(e=>e.type==='dependencies'&&e.verified===true));
});

test('Router storage audit reaches Hermes with fresh read-only evidence and completes only after all four checks',async t=>{
 const calls=[];let received;
 const observer=async(target,options)=>{calls.push({target,scope:options.scope});return [
  {type:'storage-host',target:'router',verified:true,availableBytes:300},
  {type:'docker-storage',target:'router',verified:true},
  {type:'container-storage',target:'router',container:'9router',verified:true},
  {type:'container-storage',target:'router',container:'10router',verified:true}
 ];};
 const {office}=setup(t,{observer,worker:async request=>{received=request;return {status:'completed',summary:'Audit storage selesai; tidak ada data dihapus.',evidence:[]};}});
 const [id]=await submit(office,[storageAudit()]);office.pump();await settle(()=>office.task(id).status==='completed');
 assert.deepEqual(calls,[{target:'router',scope:'storage_audit'}]);
 assert.equal(received.kind,'storage_audit');assert.equal(received.agentId,'router');
 assert.equal(storageAuditVerified(office.task(id).evidence),true);
});

test('Router storage audit cannot complete from worker claims when any live observation is missing',async t=>{
 const {office}=setup(t,{observer:async()=>[{type:'storage-host',target:'router',verified:true}],worker:async()=>({status:'completed',summary:'Storage is safe.',evidence:[]})});
 const [id]=await submit(office,[storageAudit()]);office.pump();await settle(()=>office.active.size===0);
 assert.equal(storageAuditVerified(office.task(id).evidence),false);assert.equal(office.task(id).status,'escalating');
});

test('every latest health check must pass; model claims cannot hide authoritative observer failures',async t=>{
 const observer=async()=>[
  {type:'service',name:'nextcloud',verified:true},
  {type:'service',name:'postgres',verified:false},
  {type:'errors',name:'nextcloud',verified:true},
  {type:'dependencies',port:30027,verified:true}
 ];
 const {office}=setup(t,{observer,worker:async()=>({status:'completed',summary:'Model claims safe',evidence:[
  {type:'http',verified:true},{type:'service',name:'postgres',verified:true}
 ]})});
 const [id]=await submit(office,[health('truenas')]);office.pump();await settle(()=>!office.active.size);
 assert.equal(office.task(id).status,'escalating');
});

test('missing fresh observer results cannot reuse stale passing evidence',async t=>{
 const {office}=setup(t,{observer:async()=>null});
 const [id]=await submit(office,[health('truenas')]);office.task(id).evidence=healthy().evidence;office.pump();await settle(()=>!office.active.size);
 assert.equal(office.task(id).status,'escalating');
});
test('recovered health without observer cannot reuse old checks or finish through peer analysis',async t=>{
 let received;const {office}=setup(t,{observer:null,worker:async request=>{received=request.evidence;return {status:'completed',summary:'HTTP only',evidence:[{type:'http',verified:true}]};}});
 const [id]=await submit(office,[health('truenas')]);office.task(id).evidence=healthy().evidence;office.pump();await settle(()=>!office.active.size);
 assert.equal(received.length,0);assert.equal(office.task(id).status,'escalating');
 office.task(id).phase='peer';office.task(id).peerAgent='noc';office.task(id).status='peer_queued';office.worker=async()=>healthy();office.pump();await settle(()=>!office.active.size);
 assert.equal(office.task(id).status,'escalating');
});

const repair=connector=>({skill:'infra_repair',params:{target:'truenas',connector},depends:[]});
const tunnel=(overrides={})=>({exists:true,id:'a'.repeat(64),identityValid:true,running:true,state:'running',connections:4,logReadable:true,errorCount:0,originHealthy:true,...overrides});

test('confirmed repair persists receipt and cross-task cooldown before dispatch; successful verification completes',async t=>{
 let now=1000000,running=false,officeRef,calls=[];
 const {office,directory}=setup(t,{
  clock:()=>now,repairWait:async()=>{},repairDecision:async()=>({action:'start',reason:'Stopped connector'}),
  repairAdapter:async request=>{
   calls.push(request);
   if(request.action==='inspect')return tunnel({running,connections:running?4:0});
   const stored=JSON.parse(fs.readFileSync(path.join(directory,'state.json'),'utf8'));
   const operation=stored.tasks.find(task=>task.id===officeRef.snapshot().tasks[0].id).checkpoint.repair.nas.attempts[0];
   assert.equal(operation.operationId,request.operationId);assert.equal(operation.state,'sent');assert.equal(stored.repairCooldowns.nas,now);
   running=true;return {ok:true};
  }
 });officeRef=office;
 const proposed=await propose(office,[repair('nas')]);office.pump();assert.equal(calls.length,0);
 const [id]=office.confirm(proposed.planId).taskIds;office.pump();await settle(()=>!office.active.size);
 assert.equal(office.task(id).status,'completed');assert.equal(office.task(id).checkpoint.repair.nas.attempts[0].state,'verified');
 assert.equal(calls.filter(call=>call.action==='start').length,1);
 running=false;const [next]=await submit(office,[repair('nas')]);office.pump();await settle(()=>!office.active.size);
 assert.equal(office.task(next).status,'awaiting_commander');assert.match(office.task(next).summary,/Cooldown/);assert.equal(calls.filter(call=>call.action==='start').length,1);
});

test('uncertain repair recovers through inspection without replay or extra model analysis',async t=>{
 let calls=[],oracleCalls=0;
 const {office,directory}=setup(t,{
  repairDecision:async()=>({action:'start',reason:'Stopped connector'}),
  repairAdapter:async request=>{calls.push(request);if(request.action==='inspect')return tunnel({running:false,connections:0});throw Error('Connection lost after dispatch');},
  oracle:async()=>{oracleCalls++;return healthy();}
 });
 const [id]=await submit(office,[repair('docker')]);office.pump();await settle(()=>!office.active.size);
 assert.equal(office.task(id).status,'awaiting_commander');assert.equal(office.task(id).checkpoint.repair.docker.attempts[0].state,'sent');office.pump();assert.equal(oracleCalls,0);
 // Simulate a process interruption after the durable send checkpoint.
 office.task(id).status='running';office.persist();await office.close();
 const recovered=new OfficeOrchestrator({directory,autoStart:false,repairAdapter:async request=>{calls.push(request);return tunnel({running:false,connections:0});},repairDecision:async()=>{throw Error('Must not ask Oracle to replay');}});
 t.after(async()=>{if(fs.existsSync(directory))await recovered.close();});
 assert.equal(recovered.s.repairCooldowns.docker,office.s.repairCooldowns.docker);
 recovered.pump();await settle(()=>!recovered.active.size);
 assert.equal(recovered.task(id).status,'awaiting_commander');assert.equal(calls.filter(call=>call.action!=='inspect').length,1);await recovered.close();
});

test('pause persists, blocks late work, resumes without another confirmation, and rejects an overlapping invocation',async t=>{
 const gate=deferred();let decisions=0,calls=[];
 const {office}=setup(t,{
  repairAdapter:async request=>{calls.push(request);return tunnel({running:false,connections:0});},
  repairDecision:async()=>{decisions++;return gate.promise;}
 });
 const [id]=await submit(office,[repair('nas')]);office.pump();await settle(()=>decisions===1);
 assert.equal(office.snapshot().oracleBusy,true);assert.equal(office.snapshot().agents.find(a=>a.id==='ceo').busy,true);
 const fingerprint=office.task(id).approval.fingerprint;office.pause(id);assert.equal(office.task(id).status,'paused');
 assert.throws(()=>office.resume(id),/belum berhenti/);office.pump();assert.equal(decisions,1);
 gate.resolve({action:'start',reason:'Stopped'});await settle(()=>!office.active.size);
 assert.equal(office.task(id).status,'paused');assert.equal(calls.filter(call=>call.action!=='inspect').length,0);
 office.resume(id);assert.equal(office.task(id).status,'reconciling');assert.equal(office.task(id).approval.fingerprint,fingerprint);
 office.pause(id);assert.equal(office.task(id).status,'paused');
});

test('paused tasks survive process restart and scope changes prevent resumption',async t=>{
 const {office,directory}=setup(t);const [id]=await submit(office,[analysis('truenas')]);office.pause(id);await office.close();
 const recovered=new OfficeOrchestrator({directory,autoStart:false});t.after(async()=>{if(fs.existsSync(directory))await recovered.close();});
 assert.equal(recovered.task(id).status,'paused');recovered.pump();assert.equal(recovered.active.size,0);
 recovered.task(id).params.question='Changed scope';assert.throws(()=>recovered.resume(id),/Scope/);await recovered.close();
});

test('pause after dispatch resumes by reconciling the same receipt without another mutation',async t=>{
 const gate=deferred();let running=false,mutations=0,decisions=0;
 const {office}=setup(t,{
  repairDecision:async()=>{decisions++;return {action:'start',reason:'Stopped connector'};},
  repairAdapter:async request=>{
   if(request.action==='inspect')return tunnel({running,connections:running?4:0});
   mutations++;running=true;return gate.promise;
  }
 });
 const [id]=await submit(office,[repair('nas')]);office.pump();await settle(()=>mutations===1);
 const operationId=office.task(id).checkpoint.repair.nas.attempts[0].operationId;
 office.pause(id);assert.equal(office.task(id).checkpoint.repair.nas.attempts[0].state,'sent');
 gate.resolve({ok:true});await settle(()=>!office.active.size);office.resume(id);office.pump();await settle(()=>!office.active.size);
 assert.equal(office.task(id).status,'completed');assert.equal(mutations,1);assert.equal(decisions,1);
 assert.equal(office.task(id).checkpoint.repair.nas.attempts[0].operationId,operationId);assert.equal(office.task(id).checkpoint.repair.nas.attempts[0].state,'verified');
});

test('repair cannot complete from a worker claim without valid fresh connector evidence',async t=>{
 const {office}=setup(t,{repair:async()=>({status:'completed',summary:'Trust me',evidence:[]})});
 const [id]=await submit(office,[repair('all')]);office.pump();await settle(()=>!office.active.size);
 assert.equal(office.task(id).status,'awaiting_commander');
});

test('failed durable checkpoint prevents sending a production mutation',async t=>{
 let mutations=0;
 const {office}=setup(t,{
  repairDecision:async()=>({action:'start',reason:'Stopped connector'}),
  repairAdapter:async request=>{if(request.action!=='inspect')mutations++;return tunnel({running:false,connections:0});}
 });
 const [id]=await submit(office,[repair('nas')]);const persist=office.persist.bind(office);
 office.persist=()=>{if(office.task(id).checkpoint.stage==='executing'){office.storageError=true;throw Error('Disk write failed');}persist();};
 office.pump();await settle(()=>!office.active.size);await new Promise(resolve=>setImmediate(resolve));
 assert.equal(mutations,0);assert.equal(office.storageError,true);
 office.persist=persist;
});
