'use strict';
// Extension accounting only. Native Hermes remains the execution/task owner.
const {DatabaseSync}=require('node:sqlite');
const {createHash}=require('node:crypto');
const COMBOS=Object.freeze(['dashboard-ceo-oracle','dashboard-low','dashboard-medium','dashboard-high']);
const fail=(message,status=409)=>{throw Object.assign(new Error(message),{status});};
const id=value=>{if(typeof value!=='string'||!/^[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,159}$/.test(value))fail('Invalid accounting identifier.',400);return value;};
const amount=value=>{if(!Number.isSafeInteger(value)||value<0)fail('Accounting amount must be a nonnegative safe integer.',400);return value;};
const canonical=value=>{if(Array.isArray(value))return '['+value.map(canonical).join(',')+']';if(value&&typeof value==='object')return '{'+Object.keys(value).sort().map(key=>JSON.stringify(key)+':'+canonical(value[key])).join(',')+'}';if(value===undefined||typeof value==='number'&&!Number.isFinite(value))fail('Invalid digest input.',400);return JSON.stringify(value);};
const digest=value=>'sha256:'+createHash('sha256').update(canonical(value)).digest('hex');
// Preserve evidence and freeze even when multiple honest overages exceed JS safe totals.
const sum=values=>{const total=values.reduce((a,b)=>a+BigInt(b),0n);return Number(total>BigInt(Number.MAX_SAFE_INTEGER)?BigInt(Number.MAX_SAFE_INTEGER):total);};
function createBudgetLedger({filename=':memory:',verifyReceipt=()=>false}={}){
 if(typeof verifyReceipt!=='function')fail('Trusted receipt verifier required.',400);
 const db=new DatabaseSync(filename);db.exec(`PRAGMA busy_timeout=5000; PRAGMA foreign_keys=ON; PRAGMA journal_mode=WAL;
 CREATE TABLE IF NOT EXISTS hep_budget_parent(id TEXT PRIMARY KEY,spec_digest TEXT NOT NULL,token_limit INTEGER NOT NULL,cost_limit INTEGER NOT NULL,frozen INTEGER NOT NULL DEFAULT 0);
 CREATE TABLE IF NOT EXISTS hep_budget_reservation(id TEXT PRIMARY KEY,parent_id TEXT NOT NULL REFERENCES hep_budget_parent(id),request_digest TEXT NOT NULL,binding TEXT NOT NULL,tokens INTEGER NOT NULL,cost INTEGER NOT NULL,role TEXT NOT NULL,state TEXT NOT NULL DEFAULT 'reserved',charged_tokens INTEGER,charged_cost INTEGER,receipt_id TEXT UNIQUE,receipt_digest TEXT,receipt_json TEXT,usage_verified INTEGER NOT NULL DEFAULT 0);`);
 function tx(fn){db.exec('BEGIN IMMEDIATE');try{const result=fn();db.exec('COMMIT');return result;}catch(error){db.exec('ROLLBACK');throw error;}}
 function parent(parentId){const row=db.prepare('SELECT * FROM hep_budget_parent WHERE id=?').get(id(parentId));if(!row)fail('Budget parent not found.',404);return row;}
 function snapshot(parentId){const p=parent(parentId),rows=db.prepare('SELECT * FROM hep_budget_reservation WHERE parent_id=? ORDER BY id').all(p.id);
  const committedTokens=sum(rows.map(r=>r.state==='settled'?r.charged_tokens:r.tokens)),committedCostMicros=sum(rows.map(r=>r.state==='settled'?r.charged_cost:r.cost));
  return {id:p.id,specDigest:p.spec_digest,tokenLimit:p.token_limit,costLimitMicros:p.cost_limit,frozen:!!p.frozen,committedTokens,committedCostMicros,remainingTokens:Math.max(0,p.token_limit-committedTokens),remainingCostMicros:Math.max(0,p.cost_limit-committedCostMicros),reservations:rows.map(r=>({id:r.id,role:r.role,state:r.state,tokens:r.tokens,costMicros:r.cost,chargedTokens:r.charged_tokens,chargedCostMicros:r.charged_cost,usageVerified:!!r.usage_verified,receiptId:r.receipt_id}))};
 }
 function createParent({id:parentId,specDigest,tokenLimit,costLimitMicros}){id(parentId);if(typeof specDigest!=='string'||!/^sha256:[a-f0-9]{64}$/.test(specDigest))fail('Immutable spec digest required.',400);amount(tokenLimit);amount(costLimitMicros);return tx(()=>{const old=db.prepare('SELECT * FROM hep_budget_parent WHERE id=?').get(parentId);if(old){if(old.spec_digest!==specDigest||old.token_limit!==tokenLimit||old.cost_limit!==costLimitMicros)fail('Budget parent is immutable.');}else db.prepare('INSERT INTO hep_budget_parent(id,spec_digest,token_limit,cost_limit) VALUES(?,?,?,?)').run(parentId,specDigest,tokenLimit,costLimitMicros);return snapshot(parentId);});}
 function assertEffectAllowed(parentId){const p=parent(parentId);if(p.frozen)fail('Budget overage freezes future effects.',423);return snapshot(parentId);}
 function reserve({id:reservationId,parentId,tokens,costMicros,role,requestDigest}){
  id(reservationId);id(parentId);amount(tokens);amount(costMicros);if(tokens===0||costMicros===0)fail('Conservative positive token and cost reserve required.',400);if(!['oracle','worker','reviewer','reserve'].includes(role))fail('Unknown budget role.',400);if(typeof requestDigest!=='string'||!/^sha256:[a-f0-9]{64}$/.test(requestDigest))fail('Request digest required.',400);
  const binding=canonical({parentId,tokens,costMicros,role,requestDigest});return tx(()=>{const existing=db.prepare('SELECT * FROM hep_budget_reservation WHERE id=?').get(reservationId);if(existing){if(existing.binding!==binding)fail('Reservation idempotency conflict.');return snapshot(parentId);}const p=assertEffectAllowed(parentId);if(tokens>p.remainingTokens||costMicros>p.remainingCostMicros)fail('Aggregate parent budget exceeded.',429);db.prepare('INSERT INTO hep_budget_reservation(id,parent_id,request_digest,binding,tokens,cost,role) VALUES(?,?,?,?,?,?,?)').run(reservationId,parentId,requestDigest,binding,tokens,costMicros,role);return snapshot(parentId);});
 }
 function settle({reservationId,receiptId,receiptDigest,usage=null,provenance='live',runId=null}){
  id(reservationId);id(receiptId);if(!['live','fixture'].includes(provenance))fail('Receipt provenance required.',400);if(runId!==null)id(runId);
  if(usage!==null){if(!usage||typeof usage!=='object'||Object.keys(usage).sort().join(',')!=='costMicros,totalTokens')fail('Normalized total tokens and billed cost required.',400);amount(usage.totalTokens);amount(usage.costMicros);}
  const receipt={reservationId,receiptId,usage,provenance,runId};if(receiptDigest!==digest(receipt))fail('Receipt digest mismatch.',400);
  return tx(()=>{const r=db.prepare('SELECT * FROM hep_budget_reservation WHERE id=?').get(reservationId);if(!r)fail('Reservation not found.',404);if(r.state==='settled'){if(r.receipt_id!==receiptId||r.receipt_digest!==receiptDigest)fail('Receipt replay conflict.');return snapshot(r.parent_id);}if(db.prepare('SELECT id FROM hep_budget_reservation WHERE receipt_id=?').get(receiptId))fail('Receipt already charged to another reservation.');
   let verified=false;try{verified=usage!==null&&verifyReceipt(Object.freeze({...receipt,usage:usage&&Object.freeze({...usage})}),{parentId:r.parent_id,specDigest:parent(r.parent_id).spec_digest,requestDigest:r.request_digest})===true;}catch{verified=false;}
   const chargedTokens=verified?usage.totalTokens:r.tokens,chargedCost=verified?usage.costMicros:r.cost;
   db.prepare("UPDATE hep_budget_reservation SET state='settled',charged_tokens=?,charged_cost=?,receipt_id=?,receipt_digest=?,receipt_json=?,usage_verified=? WHERE id=?").run(chargedTokens,chargedCost,receiptId,receiptDigest,canonical(receipt),Number(verified),reservationId);
   const state=snapshot(r.parent_id);if(chargedTokens>r.tokens||chargedCost>r.cost||state.committedTokens>state.tokenLimit||state.committedCostMicros>state.costLimitMicros)db.prepare('UPDATE hep_budget_parent SET frozen=1 WHERE id=?').run(r.parent_id);return snapshot(r.parent_id);
  });
 }
 return {createParent,reserve,settle,snapshot,assertEffectAllowed,close:()=>db.close()};
}
function selectRoute({inventory,combo,requirements,binding,excludeModels=[]}){
 if(!COMBOS.includes(combo)||!Array.isArray(inventory)||inventory.length>1000)fail('Trusted combo inventory required.',400);
 if(!binding||typeof binding!=='object'||['specDigest','authorityDigest','targetDigest'].some(key=>typeof binding[key]!=='string'||!/^sha256:[a-f0-9]{64}$/.test(binding[key]))||typeof binding.policyVersion!=='string'||!/^[a-zA-Z0-9._:-]{1,120}$/.test(binding.policyVersion))fail('Immutable authority/target/spec/policy binding required.',400);
 if(!requirements||!Array.isArray(requirements.capabilities)||requirements.capabilities.some(x=>typeof x!=='string')||!Number.isSafeInteger(requirements.contextTokens)||requirements.contextTokens<1||!['public','internal','restricted'].includes(requirements.classification))fail('Explicit capabilities, context and data classification required.',400);
 const excluded=new Set(excludeModels),bound=digest({combo,requirements,binding});
 for(const candidate of inventory){if(!candidate||candidate.combo!==combo||candidate.status!=='verified'||excluded.has(candidate.model)||!Array.isArray(candidate.capabilities)||!Array.isArray(candidate.classifications)||!Number.isSafeInteger(candidate.contextTokens)||typeof candidate.evidenceDigest!=='string'||!/^sha256:[a-f0-9]{64}$/.test(candidate.evidenceDigest))continue;
  if(!requirements.capabilities.every(cap=>candidate.capabilities.includes(cap))||candidate.contextTokens<requirements.contextTokens||!candidate.classifications.includes(requirements.classification))continue;
  if(typeof candidate.model!=='string'||!/^[A-Za-z0-9][A-Za-z0-9._:/-]{0,159}$/.test(candidate.model))continue;return Object.freeze({combo,model:candidate.model,evidenceDigest:candidate.evidenceDigest,bindingDigest:bound});
 }fail('No verified model satisfies immutable route requirements.',503);
}
function compareUsageReceipts(baseline,candidate){
 const fields=['datasetDigest','specDigest','acceptanceDigest','providerMeterRevision','provenance'];
 for(const r of [baseline,candidate]){if(!r||r.usageVerified!==true||!['live','fixture'].includes(r.provenance)||fields.slice(0,4).some(k=>typeof r[k]!=='string'||!r[k])||!r.usage)fail('Actual verified comparable usage required.',400);amount(r.usage.totalTokens);amount(r.usage.costMicros);if(r.qualityPassed!==true||r.criticalBypasses!==0)fail('Quality non-regression and zero critical bypass required.',409);}
 if(fields.some(k=>baseline[k]!==candidate[k]))fail('Benchmark receipts are not comparable.',409);
 return {provenance:baseline.provenance,tokenDelta:candidate.usage.totalTokens-baseline.usage.totalTokens,costDeltaMicros:candidate.usage.costMicros-baseline.usage.costMicros,qualityPassed:true};
}
function validateProviderResponse({payload,route,readiness,quota,validateOutput,normalizeUsage=()=>null}){
 if(!route||!readiness||readiness.ready!==true||typeof readiness.evidenceDigest!=='string'||!/^sha256:[a-f0-9]{64}$/.test(readiness.evidenceDigest)||!quota||quota.canCall!==true)fail('Verified provider readiness and available quota required.',503);
 if(typeof validateOutput!=='function'||typeof normalizeUsage!=='function')fail('Backend output and metering contracts required.',400);
 if(!payload||typeof payload!=='object'||payload.model!==route.model||typeof payload.providerReceiptId!=='string')fail('Provider model/receipt mismatch.',502);id(payload.providerReceiptId);
 let output;try{output=typeof payload.output==='string'?JSON.parse(payload.output):JSON.parse(JSON.stringify(payload.output));if(Buffer.byteLength(JSON.stringify(output))>65536||validateOutput(output)!==true)fail('Malformed structured provider output.',502);}catch{fail('Malformed structured provider output.',502);}
 let usage=null;try{const normalized=normalizeUsage(payload.usage);if(normalized!==null){if(!normalized||Object.keys(normalized).sort().join(',')!=='costMicros,totalTokens')throw Error();amount(normalized.totalTokens);amount(normalized.costMicros);usage={...normalized};}}catch{usage=null;}
 return {model:route.model,providerReceiptId:payload.providerReceiptId,output,usage,usageKnown:usage!==null,routeBindingDigest:route.bindingDigest};
}
module.exports={createBudgetLedger,selectRoute,compareUsageReceipts,validateProviderResponse,digest,COMBOS};
