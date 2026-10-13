'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict');
const {runTunnelRepair,validateDecision,healthyTunnel}=require('../scripts/truenas-repair.cjs');
const {validatePlan}=require('../scripts/office-planner.cjs');
const clone=x=>JSON.parse(JSON.stringify(x));
const observation=(patch={})=>({exists:true,id:'a'.repeat(64),identityValid:true,running:true,state:'running',connections:4,logReadable:true,errorCount:0,originHealthy:true,...patch});
function fixture(patch={},options={}){
 let state=observation(patch),checkpoint=options.checkpoint||{},calls=[],decisions=[];
 const task={id:'fixture',target:'truenas',params:{target:'truenas',connector:'nas'},checkpoint};
 const run=()=>runTunnelRepair(task,{
  clock:()=>1000000,signal:options.signal,wait:async()=>{},
  save:value=>{task.checkpoint=clone(value);},
  adapter:async request=>{calls.push(request);if(request.action!=='inspect')state=observation();return clone(state);},
  decide:async request=>{decisions.push(request);return {action:state.running?'restart':'start',reason:'Fixture diagnosis'};},...options
 });
 return {run,calls,decisions,task};
}
test('planner permits only registered TrueNAS repair scope, never shell or another target',()=>{
 const step={skill:'infra_repair',params:{target:'truenas',connector:'all'},depends:[]};
 assert.deepEqual(validatePlan({reply:'Repair tunnels',steps:[step]}).steps,[step]);
 for(const params of [{target:'router',connector:'all'},{target:'truenas',connector:'nextcloud'},{target:'truenas',connector:'nas',command:'rm -rf /'}])assert.throws(()=>validatePlan({reply:'Invalid',steps:[{...step,params}]}));
});
test('healthy tunnel is a no-op and does not spend an Oracle call',async()=>{
 const f=fixture();const out=await f.run();assert.equal(out.status,'completed');assert.equal(f.calls.length,1);assert.equal(f.decisions.length,0);
 assert.equal(healthyTunnel(observation({connections:null})),false);
});
test('stopped tunnel is diagnosed, started once, and verified from fresh observations',async()=>{
 const f=fixture({running:false,state:'exited',connections:0});const out=await f.run();
 assert.equal(out.status,'completed');assert.deepEqual(f.calls.map(x=>x.action),['inspect','start','inspect']);assert.equal(f.decisions.length,1);
 assert.equal(f.task.checkpoint.repair.nas.attempts.length,1);assert.equal(f.task.checkpoint.repair.nas.attempts[0].state,'verified');
 assert.ok(out.evidence.some(e=>e.type==='repair-operation'&&e.action==='start'&&e.operationId));
});
test('unhealthy running tunnel can restart, healthy running tunnel cannot be restarted by a model',async()=>{
 const f=fixture({connections:0,errorCount:1});assert.equal((await f.run()).status,'completed');assert.equal(f.calls[1].action,'restart');
 assert.throws(()=>validateDecision({action:'restart',reason:'Force'},observation()),/sehat/);
 for(const value of [{action:'delete',reason:'x'},{action:'start',reason:'x',command:'reboot'}])assert.throws(()=>validateDecision(value,observation({running:false})),/keputusan/i);
});
test('missing or changed container identity never reaches the mutation adapter',async()=>{
 for(const patch of [{exists:false},{identityValid:false},{logReadable:false}]){
  const f=fixture(patch);assert.equal((await f.run()).status,'incapable');assert.equal(f.calls.filter(c=>c.action!=='inspect').length,0);assert.equal(f.decisions.length,0);
 }
});
test('a sent operation is reconciled after recovery, never replayed',async()=>{
 const checkpoint={repair:{nas:{attempts:[{action:'restart',state:'sent',operationId:'stored-operation',at:1}]}}};
 const f=fixture({connections:0,errorCount:1},{checkpoint});assert.equal((await f.run()).status,'incapable');assert.deepEqual(f.calls.map(x=>x.action),['inspect']);
 const recovered=fixture({}, {checkpoint});assert.equal((await recovered.run()).status,'completed');assert.equal(recovered.calls.length,1);
});
test('cooldown and unavailable tools block mutation without repeating analysis',async()=>{
 const f=fixture({running:false,state:'exited'},{lastMutationAt:999999});const out=await f.run();assert.equal(out.status,'incapable');assert.match(out.summary,/cooldown/i);assert.equal(f.decisions.length,0);
 const missing=fixture({}, {adapter:async()=>{throw Error('Credential missing');}});assert.equal((await missing.run()).status,'incapable');assert.equal(missing.decisions.length,0);
});
test('abort after Oracle decision prevents sending a production action',async()=>{
 const controller=new AbortController();const f=fixture({running:false},{signal:controller.signal,decide:async()=>{controller.abort();return {action:'start',reason:'Fixture'};}});
 await assert.rejects(f.run(),/dibatalkan/i);assert.equal(f.calls.length,1);
});
test('unverified postcondition does not become a successful repair or cause repeated mutation',async()=>{
 const calls=[];const f=fixture({running:false},{adapter:async request=>{calls.push(request.action);return observation({running:false,connections:0});}});
 const out=await f.run();assert.equal(out.status,'incapable');assert.equal(calls.filter(x=>x==='start').length,1);assert.equal(calls.filter(x=>x==='restart').length,0);
});
test('replacement container cannot satisfy the original operation postcondition',async()=>{
 let changed=false;const f=fixture({running:false},{adapter:async request=>{
  if(request.action!=='inspect')changed=true;
  return changed?observation({id:'b'.repeat(64)}):observation({running:false,connections:0});
 }});assert.equal((await f.run()).status,'incapable');
});
test('malformed observations cannot trigger production mutation',async()=>{
 for(const patch of [{id:'not-a-container'},{connections:-1},{connections:99},{errorCount:-1},{state:'<script>'}]){
  const f=fixture({...patch,running:false});assert.equal((await f.run()).status,'incapable');assert.equal(f.calls.length,1);assert.equal(f.decisions.length,0);
 }
});
