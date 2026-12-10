'use strict';
// Local release planning only. This module has no network, shell or deploy adapter.
const {createHash}=require('node:crypto');
const HASH=/^sha256:[a-f0-9]{64}$/;
const ID=/^[a-zA-Z0-9][a-zA-Z0-9._:-]{0,127}$/;
const ACTIONS=new Set(['staging.noop','production.noop','rollback.noop']);
const REQUIRED=['source','artifact','environment','tests','review','staging','approval','rollback','operations'];
function fail(code){const error=Error(code);error.code=code;throw error;}
function canonical(value){
 if(value===null||typeof value==='boolean'||typeof value==='string')return JSON.stringify(value);
 if(typeof value==='number'&&Number.isFinite(value))return JSON.stringify(value);
 if(Array.isArray(value))return '['+value.map(canonical).join(',')+']';
 if(value&&typeof value==='object'&&[Object.prototype,null].includes(Object.getPrototypeOf(value)))return '{'+Object.keys(value).sort().map(k=>JSON.stringify(k)+':'+canonical(value[k])).join(',')+'}';
 fail('invalid-json');
}
function digest(value){return 'sha256:'+createHash('sha256').update(canonical(value)).digest('hex');}
function exact(object,keys){if(!object||typeof object!=='object'||Array.isArray(object)||Object.keys(object).some(k=>!keys.includes(k))||keys.some(k=>!Object.hasOwn(object,k)))fail('invalid-contract');}
function identifier(value){if(typeof value!=='string'||!ID.test(value))fail('invalid-identifier');return value;}
function hash(value){if(typeof value!=='string'||!HASH.test(value))fail('invalid-hash');return value;}
function deepFreeze(value){Object.freeze(value);for(const item of Object.values(value))if(item&&typeof item==='object')deepFreeze(item);return value;}
function createReleaseContract(spec){
 exact(spec,['sourceDigest','artifactDigest','environmentSchemaDigest','testDigest','reviewDigest','target','expectedRevision','rollback']);
 for(const name of ['sourceDigest','artifactDigest','environmentSchemaDigest','testDigest','reviewDigest'])hash(spec[name]);
 identifier(spec.target);hash(spec.expectedRevision);
 exact(spec.rollback,['codeDigest','database']);hash(spec.rollback.codeDigest);
 const db=spec.rollback.database;exact(db,['migration','backupDigest','restoreTestDigest']);
 if(!['none','reversible','irreversible'].includes(db.migration))fail('invalid-migration');
 if(db.migration==='none'){if(db.backupDigest!==null||db.restoreTestDigest!==null)fail('invalid-migration');}
 else {hash(db.backupDigest);hash(db.restoreTestDigest);}
 const copy=JSON.parse(canonical(spec));
 return deepFreeze({...copy,digest:digest(copy)});
}
function validateContract(contract){
 if(!contract||!HASH.test(contract.digest||''))fail('invalid-contract');
 const {digest:expected,...spec}=contract,checked=createReleaseContract(spec);
 if(checked.digest!==expected)fail('contract-changed');return checked;
}
function createReceiptStore({filePath}={}){
 // :memory: is explicitly ephemeral. Production would require a dedicated durable executor store.
 const {DatabaseSync}=require('node:sqlite');
 const db=new DatabaseSync(filePath||':memory:');
 db.exec('PRAGMA busy_timeout=5000; CREATE TABLE IF NOT EXISTS release_receipts (request_id TEXT PRIMARY KEY, binding TEXT NOT NULL, approval_id TEXT NOT NULL UNIQUE, state TEXT NOT NULL, receipt TEXT); CREATE TABLE IF NOT EXISTS release_revocations (approval_id TEXT PRIMARY KEY); CREATE TABLE IF NOT EXISTS release_target_locks (target TEXT PRIMARY KEY, request_id TEXT NOT NULL UNIQUE)');
 return {
  get(id){const row=db.prepare('SELECT binding,approval_id,state,receipt FROM release_receipts WHERE request_id=?').get(id);return row?{binding:row.binding,approvalId:row.approval_id,state:row.state,receipt:row.receipt?JSON.parse(row.receipt):null}:null;},
  revoked(id){return !!db.prepare('SELECT 1 FROM release_revocations WHERE approval_id=?').get(id);},
  revoke(id){identifier(id);db.prepare('INSERT OR IGNORE INTO release_revocations VALUES (?)').run(id);},
  reserve(id,binding,approvalId,target){
   db.exec('BEGIN IMMEDIATE');
   try{
    if(target&&db.prepare('SELECT 1 FROM release_target_locks WHERE target=?').get(target))fail('target-locked');
    db.prepare('INSERT INTO release_receipts VALUES (?,?,?,?,NULL)').run(id,binding,approvalId,'reserved');
    if(target)db.prepare('INSERT INTO release_target_locks VALUES (?,?)').run(target,id);
    db.exec('COMMIT');return true;
   }catch(e){db.exec('ROLLBACK');if(String(e.code).startsWith('ERR_SQLITE')&&/UNIQUE constraint/.test(e.message))return false;throw e;}
  },
  finish(id,binding,receipt){
   db.exec('BEGIN IMMEDIATE');
   try{const result=db.prepare("UPDATE release_receipts SET state='completed',receipt=? WHERE request_id=? AND binding=? AND state='reserved'").run(JSON.stringify(receipt),id,binding);if(Number(result.changes)!==1)fail('receipt-state-conflict');db.prepare('DELETE FROM release_target_locks WHERE request_id=?').run(id);db.exec('COMMIT');}catch(e){db.exec('ROLLBACK');throw e;}
  },
  close(){db.close();}
 };
}
function createDryRunGate({targets={},verifyApproval,readTarget,receiptStore,clock=Date.now}={}){
 const store=receiptStore||createReceiptStore();
 const targetMap=new Map(Object.entries(targets).map(([id,value])=>{
  identifier(id);hash(value.revision);
  if(!Array.isArray(value.actions)||value.actions.some(a=>!ACTIONS.has(a)))fail('invalid-target');
  return [id,deepFreeze(JSON.parse(canonical(value)))];
 }));
 async function run(input){
  exact(input,['contract','action','target','expectedRevision','requestId','approvalRef']);
  const contract=validateContract(input.contract),{action,target,requestId,approvalRef,expectedRevision}=input;
  identifier(requestId);identifier(approvalRef);identifier(target);hash(expectedRevision);
  const registered=targetMap.get(target);
  if(!ACTIONS.has(action)||!registered||!registered.actions.includes(action))fail('action-denied');
  if(target!==contract.target||expectedRevision!==contract.expectedRevision||registered.revision!==expectedRevision)fail('revision-or-target-changed');
  if(typeof verifyApproval!=='function')fail('approval-unavailable');
  const approval=await verifyApproval(approvalRef,{digest:contract.digest,target,action,expectedRevision});
  // Optional trusted local inventory recheck, never supplied by the request body.
  if(readTarget){const current=await readTarget(target);if(!current||current.revision!==expectedRevision||current.environmentSchemaDigest!==contract.environmentSchemaDigest)fail('target-state-changed');}
  const now=clock();
  if(!Number.isFinite(now)||!approval||approval.approved!==true||approval.approvalId!==approvalRef||approval.digest!==contract.digest||approval.target!==target||approval.action!==action||approval.expectedRevision!==expectedRevision||!Number.isFinite(approval.expiresAt)||approval.expiresAt<=now)fail('approval-denied');
  if(store.revoked(approvalRef))fail('approval-revoked');
  const binding=digest({contractDigest:contract.digest,action,target,expectedRevision,approvalRef});
  const prior=store.get(requestId);
  if(prior){if(prior.binding!==binding)fail('request-conflict');if(prior.state!=='completed'||!prior.receipt)fail('reconciliation-required');return prior.receipt;}
  if(!store.reserve(requestId,binding,approvalRef,target))fail('approval-replayed');
  // A reservation survives a process failure. Never repeat an uncertain operation automatically.
  const receipt=deepFreeze({schemaVersion:1,requestId,contractDigest:contract.digest,target,action,expectedRevision,mode:'dry-run',status:'passed',externalCalls:0,effectsApplied:false,completedAt:new Date(now).toISOString()});
  store.finish(requestId,binding,receipt);return receipt;
 }
 return {run,revoke:ref=>store.revoke(identifier(ref)),reconcile:id=>{
  const row=store.get(identifier(id));return row?{state:row.state,receipt:row.receipt,retryAllowed:false}:{state:'unknown',receipt:null,retryAllowed:false};
 },close:()=>store.close()};
}
function validateReadiness(evidence,{required=REQUIRED,mode='production',target,contractDigest,verifyEvidence}={}){
 if(!Array.isArray(evidence)||evidence.length>256||!Array.isArray(required)||required.some(k=>!REQUIRED.includes(k))||!['staging','production'].includes(mode))fail('invalid-evidence');
 if(mode==='production'&&(required.length!==REQUIRED.length||REQUIRED.some(k=>!required.includes(k))))fail('production-gates-cannot-be-weakened');
 if(target!==undefined)identifier(target);if(contractDigest!==undefined)hash(contractDigest);
 const gates=required.map(kind=>{
  const matches=evidence.filter(item=>item&&item.kind===kind);
  const valid=matches.length===1&&matches[0].status==='passed'&&matches[0].origin==='live'&&matches[0].target===target&&matches[0].contractDigest===contractDigest&&HASH.test(matches[0].receiptDigest||'')&&typeof verifyEvidence==='function'&&verifyEvidence(matches[0])===true;
  return {kind,passed:valid,reason:valid?'verified-live-evidence':'missing-or-unverified-live-evidence'};
 });
 const ready=required.length>0&&gates.every(g=>g.passed)&&!!target&&!!contractDigest;
 return {mode,ready,gates,executionAuthorized:false,executorActive:false};
}
function nextOccurrence(schedule,{now=Date.now(),lastScheduledAt=null}={}){
 exact(schedule,['id','timeZone','hour','minute','missedPolicy','maxCatchUpMs']);identifier(schedule.id);
 if(schedule.timeZone!=='Asia/Makassar'||!Number.isInteger(schedule.hour)||schedule.hour<0||schedule.hour>23||!Number.isInteger(schedule.minute)||schedule.minute<0||schedule.minute>59||!['skip','latest'].includes(schedule.missedPolicy)||!Number.isSafeInteger(schedule.maxCatchUpMs)||schedule.maxCatchUpMs<0||schedule.maxCatchUpMs>86400000||!Number.isFinite(now)||!Number.isFinite(new Date(now).getTime()))fail('invalid-schedule');
 if(lastScheduledAt!==null&&(!Number.isFinite(lastScheduledAt)||lastScheduledAt>now))fail('invalid-schedule-cursor');
 const offset=8*3600000,day=86400000,local=new Date(now+offset);
 const today=Date.UTC(local.getUTCFullYear(),local.getUTCMonth(),local.getUTCDate(),schedule.hour,schedule.minute)-offset;
 let candidate=today;
 if(candidate<now){if(!(schedule.missedPolicy==='latest'&&now-candidate<=schedule.maxCatchUpMs&&(lastScheduledAt===null||lastScheduledAt<candidate)))candidate+=day;}
 if(lastScheduledAt!==null&&candidate<=lastScheduledAt)candidate+=day;
 const at=new Date(candidate).toISOString();
 return {at,timeZone:'Asia/Makassar',idempotencyKey:digest({scheduleId:schedule.id,at}),catchUp:candidate<now,dispatch:false,owner:'hermes-native-dispatcher'};
}
function aggregateReceiptMetrics(receipts){
 if(!Array.isArray(receipts)||receipts.length>10000)fail('invalid-receipts');
 const counters={receipts:0,dryRuns:0,liveReceipts:0,failed:0,pending:0,unknownUsage:0,inputTokens:0,outputTokens:0};
 for(const item of receipts){
  if(!item||typeof item!=='object')continue;
  counters.receipts++;
  if(item.mode==='dry-run')counters.dryRuns++;else if(item.mode==='live')counters.liveReceipts++;
  if(item.status==='failed')counters.failed++;
  if(['reserved','running','pending'].includes(item.status))counters.pending++;
  const usage=item.usage;
  if(!usage||!Number.isSafeInteger(usage.inputTokens)||usage.inputTokens<0||!Number.isSafeInteger(usage.outputTokens)||usage.outputTokens<0||!Number.isSafeInteger(counters.inputTokens+usage.inputTokens)||!Number.isSafeInteger(counters.outputTokens+usage.outputTokens))counters.unknownUsage++;
  else {counters.inputTokens+=usage.inputTokens;counters.outputTokens+=usage.outputTokens;}
 }
 return {schemaVersion:1,counters,alerts:[...(counters.failed?[{code:'receipt-failure',count:counters.failed}]:[]),...(counters.unknownUsage?[{code:'usage-unavailable',count:counters.unknownUsage}]:[])]};
}
module.exports={createReleaseContract,validateContract,createReceiptStore,createDryRunGate,validateReadiness,nextOccurrence,aggregateReceiptMetrics};
