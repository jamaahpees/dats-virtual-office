'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict');
const fs=require('node:fs'),os=require('node:os'),path=require('node:path');
const {OfficeOrchestrator}=require('../scripts/office-orchestrator.cjs');
const healthy=()=>({status:'completed',summary:'Observed operational evidence',evidence:['http','service','errors','dependencies'].map(type=>({type,verified:true,source:'fixture'}))});
const analysis=(target,question='Review fixture')=>({skill:'agent_analysis',params:{target,question},depends:[]});
const health=target=>({skill:'application_health',params:{target},depends:[]});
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
