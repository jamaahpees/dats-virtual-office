'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const {mkdtempSync,rmSync}=require('node:fs');
const {tmpdir}=require('node:os');
const path=require('node:path');
const {Worker}=require('node:worker_threads');
const {createPolicyStore}=require('../scripts/hermes-policy-store.cjs');
const base=()=>({action:'development.patch',profile:'dats-fixer',project:'dev-office',connector:'sandbox',specDigest:'a'.repeat(64),targetDigest:'b'.repeat(64),version:1});
function setup(t,options={}){
 let time=10000,valid=true;const context=Object.freeze({session:'trusted-test-session'});
 const store=createPolicyStore({actions:{'development.patch':{risk:'medium'},'production.deploy':{risk:'high'}},authenticateCommander:x=>x===context&&valid?{id:'commander',human:true,role:'commander'}:null,now:()=>time,...options});
 t.after(()=>store.close());return {store,context,actor:store.commander(context),tick:n=>time+=n,invalidate:()=>valid=false};
}
function effect(s,b=base()){
 const grant=s.store.grant(s.actor,{binding:b,ttlMs:5000});
 const lease=s.store.acquireLease({binding:b,owner:'executor-1',ttlMs:4000});
 return {binding:b,grantId:grant.grantId,leaseId:lease.leaseId,owner:'executor-1'};
}
test('default deny, opaque Commander authority and revalidation',t=>{
 const deny=createPolicyStore();t.after(()=>deny.close());assert.throws(()=>deny.commander({id:'commander',role:'commander',human:true}),{code:'POLICY_COMMANDER_REQUIRED'});
 const s=setup(t);assert.throws(()=>s.store.commander({role:'commander',human:true}),{code:'POLICY_COMMANDER_REQUIRED'});
 assert.throws(()=>s.store.grant({id:'commander'},{binding:base(),ttlMs:5}),{code:'POLICY_COMMANDER_REQUIRED'});
 s.invalidate();assert.throws(()=>s.store.grant(s.actor,{binding:base(),ttlMs:5}),{code:'POLICY_COMMANDER_REQUIRED'});
});
test('approved effect consumes exactly once and metadata contains no raw context',t=>{
 const s=setup(t),input=effect(s);assert.equal(s.store.assertEffect(input).authorized,true);
 assert.throws(()=>s.store.assertEffect(input),{code:'POLICY_GRANT_UNAVAILABLE'});
 const snapshot=s.store.snapshot();assert.equal(snapshot.grants[0].state,'consumed');assert.equal(snapshot.audit[0].event,'effect');assert.equal(JSON.stringify(snapshot).includes('trusted-test-session'),false);
});
test('immutable action, target, spec, version and all scope bindings',t=>{
 for(const [key,value]of Object.entries({action:'production.deploy',profile:'other',project:'other',connector:'other',specDigest:'c'.repeat(64),targetDigest:'d'.repeat(64),version:2})){
  const s=setup(t);const input=effect(s);assert.throws(()=>s.store.assertEffect({...input,binding:{...input.binding,[key]:value}}),{code:'POLICY_LEASE_BINDING_MISMATCH'});
  assert.equal(s.store.assertEffect(input).authorized,true);
 }
});
test('unknown actions, fields, secret-like IDs and malformed digests rejected',t=>{
 const s=setup(t);for(const b of [{...base(),action:'unknown'},{...base(),risk:'low'},{...base(),project:'https://user:secret@example.test'},{...base(),specDigest:'bad'}])assert.throws(()=>s.store.grant(s.actor,{binding:b,ttlMs:10}));
 assert.throws(()=>s.store.grant(s.actor,{binding:base(),ttlMs:Infinity}));
});
test('grant expires just in time; revoke is durable and cannot replay',t=>{
 const s=setup(t);let input=effect(s);s.tick(5000);assert.throws(()=>s.store.assertEffect(input),{code:'POLICY_LEASE_UNAVAILABLE'});
 input=effect(s);s.store.revoke(s.actor,{grantId:input.grantId});assert.throws(()=>s.store.assertEffect(input),{code:'POLICY_GRANT_UNAVAILABLE'});
 assert.throws(()=>s.store.revoke(s.actor,{grantId:input.grantId}),{code:'POLICY_GRANT_UNAVAILABLE'});
});
test('grant expiry denied while lease remains alive',t=>{
 const s=setup(t),binding=base(),g=s.store.grant(s.actor,{binding,ttlMs:10}),l=s.store.acquireLease({binding,owner:'worker',ttlMs:1000});s.tick(10);
 assert.throws(()=>s.store.assertEffect({binding,grantId:g.grantId,leaseId:l.leaseId,owner:'worker'}),{code:'POLICY_GRANT_UNAVAILABLE'});
});
test('lease ownership, renew, expiry and single profile writer',t=>{
 const s=setup(t),input=effect(s);
 assert.throws(()=>s.store.acquireLease({binding:base(),owner:'worker-2',ttlMs:100}),{code:'POLICY_PROFILE_BUSY'});
 assert.throws(()=>s.store.renewLease({leaseId:input.leaseId,owner:'worker-2',ttlMs:100}),{code:'POLICY_LEASE_UNAVAILABLE'});
 s.store.renewLease({leaseId:input.leaseId,owner:input.owner,ttlMs:100});s.tick(100);
 assert.throws(()=>s.store.assertEffect(input),{code:'POLICY_LEASE_UNAVAILABLE'});
 const next=s.store.acquireLease({binding:base(),owner:'worker-2',ttlMs:100});s.store.releaseLease({leaseId:next.leaseId,owner:'worker-2'});
 assert.equal(s.store.snapshot().activeLeases.length,0);
});
test('all emergency stop scopes revoke grants and leases, resume requires reconciliation',t=>{
 for(const scope of ['global','profile','project','connector']){
  let reconciled=false;const s=setup(t,{reconcile:()=>reconciled}),input=effect(s),stop={scope,...(scope==='global'?{}:{id:input.binding[scope]})};
  assert.equal(s.store.stop(s.actor,stop).cancelledLeases,1);
  assert.throws(()=>s.store.assertEffect(input),{code:'POLICY_EMERGENCY_STOP'});
  assert.throws(()=>s.store.acquireLease({binding:base(),owner:'worker',ttlMs:10}),{code:'POLICY_EMERGENCY_STOP'});
  assert.throws(()=>s.store.resume(s.actor,stop),{code:'POLICY_RECONCILIATION_REQUIRED'});
  reconciled=true;s.store.resume(s.actor,stop);
  const lease=s.store.acquireLease({binding:base(),owner:'worker',ttlMs:10});
  assert.throws(()=>s.store.assertEffect({...input,leaseId:lease.leaseId,owner:'worker'}),{code:'POLICY_GRANT_UNAVAILABLE'});
 }
});
test('stopping one profile leaves unrelated writer available',t=>{
 const s=setup(t);s.store.stop(s.actor,{scope:'profile',id:'other'});assert.equal(s.store.assertEffect(effect(s)).authorized,true);
});
test('two stores contend on the same durable global cap and profile writer',t=>{
 const directory=mkdtempSync(path.join(tmpdir(),'dats-policy-'));t.after(()=>rmSync(directory,{recursive:true,force:true}));
 const filename=path.join(directory,'policy.sqlite'),a=setup(t,{filename,maxActiveLeases:1}),b=setup(t,{filename,maxActiveLeases:1});
 const l=a.store.acquireLease({binding:base(),owner:'one',ttlMs:1000});
 assert.throws(()=>b.store.acquireLease({binding:base(),owner:'two',ttlMs:1000}),{code:'POLICY_PROFILE_BUSY'});
 assert.throws(()=>b.store.acquireLease({binding:{...base(),profile:'dats-review'},owner:'two',ttlMs:1000}),{code:'POLICY_GLOBAL_CAPACITY'});
 a.store.releaseLease({leaseId:l.leaseId,owner:'one'});assert.ok(b.store.acquireLease({binding:base(),owner:'two',ttlMs:1000}).leaseId);
 a.store.close();b.store.close();
});
test('approval, consumed state and emergency stop survive close/reopen',t=>{
 const directory=mkdtempSync(path.join(tmpdir(),'dats-policy-'));t.after(()=>rmSync(directory,{recursive:true,force:true}));
 const filename=path.join(directory,'policy.sqlite'),a=setup(t,{filename}),input=effect(a);a.store.assertEffect(input);a.store.stop(a.actor,{scope:'global'});a.store.close();
 const b=setup(t,{filename});assert.equal(b.store.snapshot().grants[0].state,'consumed');assert.equal(b.store.snapshot().stops[0].active,1);
 assert.throws(()=>b.store.assertEffect(input),{code:'POLICY_EMERGENCY_STOP'});b.store.close();
});
test('cross-store actor handles and capacity drift denied',t=>{
 const a=setup(t),b=setup(t);assert.throws(()=>b.store.grant(a.actor,{binding:base(),ttlMs:1}),{code:'POLICY_COMMANDER_REQUIRED'});
 const directory=mkdtempSync(path.join(tmpdir(),'dats-policy-'));t.after(()=>rmSync(directory,{recursive:true,force:true}));const filename=path.join(directory,'policy.sqlite');const c=setup(t,{filename,maxActiveLeases:2});
 assert.throws(()=>createPolicyStore({filename,maxActiveLeases:3}),{code:'POLICY_CAPACITY_MISMATCH'});c.store.close();
});
test('parallel worker connections cannot exceed the global cap',async t=>{
 const directory=mkdtempSync(path.join(tmpdir(),'dats-policy-race-'));t.after(()=>rmSync(directory,{recursive:true,force:true}));
 const filename=path.join(directory,'policy.sqlite'),actions={'development.patch':{risk:'medium'}};
 createPolicyStore({filename,actions,maxActiveLeases:1}).close();
 const gate=new SharedArrayBuffer(4),workers=[],ready=[],results=[];
 for(let i=0;i<2;i++){
  const worker=new Worker(`const {workerData,parentPort}=require('node:worker_threads');
   const {createPolicyStore}=require(workerData.module);
   const store=createPolicyStore({filename:workerData.filename,actions:workerData.actions,maxActiveLeases:1});
   parentPort.postMessage({ready:true});Atomics.wait(new Int32Array(workerData.gate),0,0);
   try{store.acquireLease({binding:workerData.binding,owner:'worker-'+workerData.index,ttlMs:10000});parentPort.postMessage({ok:true});}
   catch(error){parentPort.postMessage({ok:false,code:error.code});}finally{store.close();}`,{eval:true,workerData:{module:require.resolve('../scripts/hermes-policy-store.cjs'),filename,actions,gate,index:i,binding:{...base(),profile:'worker-'+i}}});
  workers.push(worker);ready.push(new Promise((resolve,reject)=>{worker.on('message',m=>{if(m.ready)resolve();});worker.once('error',reject);}));
  results.push(new Promise((resolve,reject)=>{worker.on('message',m=>{if(Object.hasOwn(m,'ok'))resolve(m);});worker.once('error',reject);}));
 }
 t.after(async()=>{await Promise.all(workers.map(worker=>worker.terminate()));});
 await Promise.all(ready);Atomics.store(new Int32Array(gate),0,1);Atomics.notify(new Int32Array(gate),0);
 const observed=await Promise.all(results);assert.equal(observed.filter(r=>r.ok).length,1);assert.equal(observed.find(r=>!r.ok).code,'POLICY_GLOBAL_CAPACITY');
 await Promise.all(workers.map(worker=>worker.terminate()));
});
test('a reopened store cannot silently redefine action risk',t=>{
 const directory=mkdtempSync(path.join(tmpdir(),'dats-policy-registry-'));t.after(()=>rmSync(directory,{recursive:true,force:true}));
 const filename=path.join(directory,'policy.sqlite'),s=setup(t,{filename});s.store.close();
 assert.throws(()=>createPolicyStore({filename,actions:{'development.patch':{risk:'low'}}}),{code:'POLICY_REGISTRY_MISMATCH'});
});
test('grant and lease history quotas fail closed without deleting approval evidence',t=>{
 const s=setup(t,{maxGrants:1,maxLeases:1}),input=effect(s);s.store.assertEffect(input);s.store.releaseLease(input);
 assert.throws(()=>s.store.grant(s.actor,{binding:base(),ttlMs:10}),{code:'POLICY_GRANT_QUOTA'});
 assert.throws(()=>s.store.acquireLease({binding:base(),owner:'one',ttlMs:10}),{code:'POLICY_LEASE_QUOTA'});
 assert.equal(s.store.snapshot().grants[0].state,'consumed');
 // History saturation must not block emergency global stop.
 assert.equal(s.store.stop(s.actor,{scope:'global'}).stopped,true);
});
test('bounded audit retains newest events and reports how much was pruned',t=>{
 const s=setup(t,{maxAudit:2});const input=effect(s);s.store.assertEffect(input);s.store.releaseLease(input);
 const snapshot=s.store.snapshot();assert.equal(snapshot.audit.length,2);assert.equal(snapshot.auditPruned,2);assert.deepEqual(snapshot.audit.map(row=>row.event),['release','effect']);
 s.store.stop(s.actor,{scope:'global'});assert.equal(s.store.snapshot().auditPruned,3);
});
test('scoped stop quota reserves an unconditional global emergency stop',t=>{
 const s=setup(t,{maxStops:1});s.store.stop(s.actor,{scope:'profile',id:'one'});
 assert.throws(()=>s.store.stop(s.actor,{scope:'project',id:'two'}),{code:'POLICY_STOP_QUOTA'});
 s.store.stop(s.actor,{scope:'global'});assert.equal(s.store.snapshot().stops.length,2);
});
