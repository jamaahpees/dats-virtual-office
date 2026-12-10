'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict');
const {mkdtempSync,rmSync}=require('node:fs'),{tmpdir}=require('node:os'),{join}=require('node:path');
const {createReleaseContract,validateContract,createReceiptStore,createDryRunGate,validateReadiness,nextOccurrence,aggregateReceiptMetrics}=require('../scripts/hermes-release-gates.cjs');
const H='sha256:'+'a'.repeat(64),OTHER='sha256:'+'b'.repeat(64),NOW=Date.parse('2026-10-14T04:00:00Z');
function spec(){return {sourceDigest:H,artifactDigest:H,environmentSchemaDigest:H,testDigest:H,reviewDigest:H,target:'dev',expectedRevision:H,rollback:{codeDigest:H,database:{migration:'none',backupDigest:null,restoreTestDigest:null}}};}
function input(contract=createReleaseContract(spec())){return {contract,action:'staging.noop',target:'dev',expectedRevision:H,requestId:'request-1',approvalRef:'approval-1'};}
function options(extra={}){return {targets:{dev:{revision:H,actions:['staging.noop','production.noop','rollback.noop']}},clock:()=>NOW,verifyApproval:async(id,binding)=>({approvalId:id,...binding,approved:true,expiresAt:NOW+1000}),...extra};}
test('contract is deterministic, deeply immutable and binds every release input',()=>{
 const contract=createReleaseContract(spec());assert.equal(contract.digest,createReleaseContract({...spec()}).digest);assert.ok(Object.isFrozen(contract.rollback.database));
 for(const field of ['sourceDigest','artifactDigest','environmentSchemaDigest','testDigest','reviewDigest','expectedRevision'])assert.notEqual(createReleaseContract({...spec(),[field]:OTHER}).digest,contract.digest);
 assert.throws(()=>{contract.rollback.database.migration='irreversible';},TypeError);
 assert.throws(()=>createReleaseContract({...spec(),password:'secret'}),/invalid-contract/);
 assert.throws(()=>createReleaseContract({...spec(),sourceDigest:'latest'}),/invalid-hash/);
});
test('database rollback requires backup and restore test independently of code rollback',()=>{
 const original=spec();original.rollback.database.migration='irreversible';assert.throws(()=>createReleaseContract(original),/invalid-hash/);
 original.rollback.database.backupDigest=H;assert.throws(()=>createReleaseContract(original),/invalid-hash/);
 original.rollback.database.restoreTestDigest=OTHER;assert.ok(createReleaseContract(original));
 const invalid=spec();invalid.rollback.database.backupDigest=H;assert.throws(()=>createReleaseContract(invalid),/invalid-migration/);
});
test('tampered contract fails digest validation',()=>{
 const contract=createReleaseContract(spec());assert.throws(()=>validateContract({...contract,artifactDigest:OTHER}),/contract-changed/);
});
test('dry run only emits receipt and replays the exact same request',async()=>{
 const gate=createDryRunGate(options());try{const first=await gate.run(input());assert.equal(first.effectsApplied,false);assert.equal(first.externalCalls,0);assert.equal(first.mode,'dry-run');assert.deepEqual(await gate.run(input()),first);assert.equal(gate.reconcile('request-1').state,'completed');}finally{gate.close();}
});
test('unknown actions and targets never reach approval callback',async()=>{
 let called=0;const gate=createDryRunGate(options({verifyApproval:async()=>{called++;return null;}}));
 try{for(const change of [{action:'shell.exec'},{target:'production'},{action:'deploy'}])await assert.rejects(gate.run({...input(),...change}),/denied|changed/);assert.equal(called,0);}finally{gate.close();}
});
test('no trusted verifier and JSON role claims cannot grant release permission',async()=>{
 let gate=createDryRunGate(options({verifyApproval:undefined}));await assert.rejects(gate.run(input()),/approval-unavailable/);gate.close();
 gate=createDryRunGate(options({verifyApproval:async()=>({approved:true,role:'Commander'})}));await assert.rejects(gate.run(input()),/approval-denied/);gate.close();
 gate=createDryRunGate(options());await assert.rejects(gate.run({...input(),role:'Commander'}),/invalid-contract/);gate.close();
});
test('approval binding checks digest action target revision and expiration',async()=>{
 for(const change of [{digest:OTHER},{action:'production.noop'},{target:'other'},{expectedRevision:OTHER},{expiresAt:NOW},{expiresAt:NaN},{approvalId:'other'},{approved:false}]){
  const gate=createDryRunGate(options({verifyApproval:async(id,b)=>({approvalId:id,...b,approved:true,expiresAt:NOW+1000,...change})}));
  await assert.rejects(gate.run(input()),/approval-denied/);gate.close();
 }
});
test('stale expected revision is rejected before approval',async()=>{
 const gate=createDryRunGate(options({targets:{dev:{revision:OTHER,actions:['staging.noop']}}}));await assert.rejects(gate.run(input()),/revision-or-target-changed/);gate.close();
});
test('revocation prevents receipt replay and approval cannot authorize second request',async()=>{
 const gate=createDryRunGate(options());await gate.run(input());await assert.rejects(gate.run({...input(),requestId:'request-2'}),/approval-replayed/);
 gate.revoke('approval-1');await assert.rejects(gate.run(input()),/approval-revoked/);gate.close();
});
test('request id cannot be rebound to changed release or approval',async()=>{
 const gate=createDryRunGate(options());await gate.run(input());
 await assert.rejects(gate.run({...input(),approvalRef:'approval-2'}),/request-conflict/);
 await assert.rejects(gate.run(input(createReleaseContract({...spec(),reviewDigest:OTHER}))),/request-conflict/);gate.close();
});
test('receipt persistence survives restart and incomplete reservation requires reconciliation',async()=>{
 const folder=mkdtempSync(join(tmpdir(),'dats-release-'));const path=join(folder,'receipts.sqlite');
 try{let gate=createDryRunGate(options({receiptStore:createReceiptStore({filePath:path})}));const receipt=await gate.run(input());gate.close();
  gate=createDryRunGate(options({receiptStore:createReceiptStore({filePath:path})}));assert.deepEqual(await gate.run(input()),receipt);gate.close();
  const store=createReceiptStore({filePath:path});store.reserve('uncertain','not-known','approval-uncertain');
  gate=createDryRunGate(options({receiptStore:store}));assert.deepEqual(gate.reconcile('uncertain'),{state:'reserved',receipt:null,retryAllowed:false});assert.equal(gate.reconcile('missing').retryAllowed,false);gate.close();
 }finally{rmSync(folder,{recursive:true,force:true});}
});
test('receipt-write loss cannot repeat reserved operation',async()=>{
 const store=createReceiptStore();const finish=store.finish;store.finish=()=>{throw Error('disk failure');};
 const gate=createDryRunGate(options({receiptStore:store}));await assert.rejects(gate.run(input()),/disk failure/);store.finish=finish;
 await assert.rejects(gate.run(input()),/reconciliation-required/);assert.equal(gate.reconcile('request-1').state,'reserved');gate.close();
});
test('uncertain operation retains target lock across independent store handles',async()=>{
 const folder=mkdtempSync(join(tmpdir(),'dats-release-lock-')),path=join(folder,'receipts.sqlite');
 try{const store=createReceiptStore({filePath:path});store.reserve('lost','binding','lost-approval','dev');
  const gate=createDryRunGate(options({receiptStore:createReceiptStore({filePath:path})}));
  await assert.rejects(gate.run(input()),/target-locked/);assert.equal(gate.reconcile('request-1').state,'unknown');gate.close();store.close();
 }finally{rmSync(folder,{recursive:true,force:true});}
});
test('trusted just-in-time target inventory rejects revision and environment drift',async()=>{
 for(const current of [null,{revision:OTHER,environmentSchemaDigest:H},{revision:H,environmentSchemaDigest:OTHER}]){
  const gate=createDryRunGate(options({readTarget:async()=>current}));await assert.rejects(gate.run(input()),/target-state-changed/);gate.close();
 }
 const gate=createDryRunGate(options({readTarget:async()=>({revision:H,environmentSchemaDigest:H})}));assert.equal((await gate.run(input())).effectsApplied,false);gate.close();
});
test('production readiness requires each exact live attested gate and cannot authorize execution',()=>{
 const kinds=['source','artifact','environment','tests','review','staging','approval','rollback','operations'];
 const receipts=kinds.map(kind=>({kind,status:'passed',origin:'live',target:'dev',contractDigest:H,receiptDigest:H}));
 const opts={target:'dev',contractDigest:H,verifyEvidence:()=>true};
 assert.equal(validateReadiness(receipts,opts).ready,true);assert.equal(validateReadiness(receipts,opts).executionAuthorized,false);
 assert.equal(validateReadiness(receipts,{...opts,verifyEvidence:undefined}).ready,false);
 for(const field of ['status','origin','target','contractDigest','receiptDigest']){const changed=structuredClone(receipts);changed[0][field]='fixture';assert.equal(validateReadiness(changed,opts).ready,false);}
 assert.equal(validateReadiness([...receipts,receipts[0]],opts).ready,false);
 assert.equal(validateReadiness(receipts.slice(1),opts).ready,false);
 assert.equal(validateReadiness([],opts).ready,false);
 assert.throws(()=>validateReadiness(receipts,{...opts,required:['source']}),/cannot-be-weakened/);
});
function schedule(extra={}){return {id:'daily',timeZone:'Asia/Makassar',hour:12,minute:0,missedPolicy:'skip',maxCatchUpMs:0,...extra};}
test('WITA schedule handles UTC date boundary and keeps stable idempotency keys',()=>{
 const now=Date.parse('2026-10-14T16:00:00Z');
 const next=nextOccurrence(schedule({hour:0,minute:30}),{now});assert.equal(next.at,'2026-10-14T16:30:00.000Z');assert.equal(next.dispatch,false);assert.equal(next.owner,'hermes-native-dispatcher');
 assert.equal(next.idempotencyKey,nextOccurrence(schedule({hour:0,minute:30}),{now}).idempotencyKey);
});
test('missed job skips or catches latest within bound without rerunning completed occurrence',()=>{
 const now=NOW+60000,catchup=schedule({missedPolicy:'latest',maxCatchUpMs:120000});
 assert.equal(nextOccurrence(schedule(),{now}).at,'2026-10-15T04:00:00.000Z');
 assert.equal(nextOccurrence(catchup,{now}).catchUp,true);
 assert.equal(nextOccurrence(catchup,{now,lastScheduledAt:NOW}).at,'2026-10-15T04:00:00.000Z');
 assert.equal(nextOccurrence(catchup,{now:NOW+180000}).catchUp,false);
 assert.throws(()=>nextOccurrence(schedule({timeZone:'UTC'})),/invalid-schedule/);
 assert.throws(()=>nextOccurrence(schedule({hour:24})),/invalid-schedule/);
 assert.throws(()=>nextOccurrence(schedule(),{now,lastScheduledAt:now+1}),/cursor/);
});
test('metrics use only bounded receipt counters and never echo prompts keys or cost guesses',()=>{
 const metrics=aggregateReceiptMetrics([{status:'failed',mode:'live',prompt:'secret-prompt',apiKey:'secret-key',usage:{inputTokens:3,outputTokens:5}},{status:'reserved',mode:'dry-run'},{usage:{inputTokens:-1,outputTokens:0}},null]);
 assert.deepEqual(metrics.counters,{receipts:3,dryRuns:1,liveReceipts:1,failed:1,pending:1,unknownUsage:2,inputTokens:3,outputTokens:5});
 assert.equal(JSON.stringify(metrics).includes('secret'),false);assert.equal(metrics.alerts.length,2);
 assert.throws(()=>aggregateReceiptMetrics(new Array(10001)),/invalid-receipts/);
});
