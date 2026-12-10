'use strict';
// Extension state only: Hermes remains the owner of tasks, runs and completion.
const {DatabaseSync}=require('node:sqlite');
const {createHash,randomUUID}=require('node:crypto');
const ID=/^[a-zA-Z0-9][a-zA-Z0-9._:-]{0,95}$/;
const DIGEST=/^(?:sha256:)?[a-f0-9]{64}$/;
const BINDING=['action','connector','profile','project','specDigest','targetDigest','version'];
const reject=(code,status=409)=>{throw Object.assign(Error(code),{code,status});};
const record=value=>value&&typeof value==='object'&&!Array.isArray(value)&&Object.getPrototypeOf(value)===Object.prototype;
function exact(value,keys){if(!record(value)||Object.keys(value).sort().join(',')!==keys.slice().sort().join(','))reject('POLICY_INVALID_INPUT',400);}
function id(value){if(typeof value!=='string'||!ID.test(value)||/^(?:sk-|gh[pousr]_)/i.test(value))reject('POLICY_INVALID_ID',400);return value;}
function integer(value,min,max){if(!Number.isSafeInteger(value)||value<min||value>max)reject('POLICY_INVALID_LIMIT',400);return value;}
const hash=value=>createHash('sha256').update(value).digest('hex');
function createPolicyStore({filename=':memory:',actions={},authenticateCommander=()=>null,reconcile=()=>false,now=Date.now,maxActiveLeases=3,maxGrants=10000,maxLeases=10000,maxAudit=50000,maxStops=1000}={}){
 if(typeof authenticateCommander!=='function'||typeof reconcile!=='function'||typeof now!=='function')reject('POLICY_INVALID_ADAPTER',400);
 integer(maxActiveLeases,1,100);
 for(const limit of [maxGrants,maxLeases,maxAudit,maxStops])integer(limit,1,100000);
 if(!record(actions)||Object.keys(actions).length>100)reject('POLICY_INVALID_ACTIONS',400);
 const registry=new Map();
 for(const [name,definition]of Object.entries(actions)){
  id(name);exact(definition,['risk']);if(!['low','medium','high'].includes(definition.risk))reject('POLICY_INVALID_RISK',400);
  registry.set(name,Object.freeze({...definition}));
 }
 const db=new DatabaseSync(filename);let closed=false;
 db.exec('PRAGMA busy_timeout=5000; PRAGMA foreign_keys=ON;');
 db.exec(`CREATE TABLE IF NOT EXISTS policy_grants(id TEXT PRIMARY KEY,binding TEXT NOT NULL,digest TEXT NOT NULL,actor TEXT NOT NULL,risk TEXT NOT NULL,expires INTEGER NOT NULL,state TEXT NOT NULL);
 CREATE TABLE IF NOT EXISTS policy_leases(id TEXT PRIMARY KEY,profile TEXT NOT NULL,binding TEXT NOT NULL,owner TEXT NOT NULL,expires INTEGER NOT NULL,state TEXT NOT NULL);
 CREATE UNIQUE INDEX IF NOT EXISTS one_active_profile_writer ON policy_leases(profile) WHERE state='active';
 CREATE TABLE IF NOT EXISTS policy_stops(scope TEXT NOT NULL,scope_id TEXT NOT NULL,active INTEGER NOT NULL,actor TEXT NOT NULL,PRIMARY KEY(scope,scope_id));
 CREATE TABLE IF NOT EXISTS policy_audit(sequence INTEGER PRIMARY KEY AUTOINCREMENT,at INTEGER NOT NULL,event TEXT NOT NULL,ref TEXT NOT NULL,actor TEXT NOT NULL);
 CREATE TABLE IF NOT EXISTS policy_meta(key TEXT PRIMARY KEY,value TEXT NOT NULL);`);
 // All connections to one extension DB must agree on the global capacity.
 db.exec('BEGIN IMMEDIATE');
 try{
  const settings={maxActiveLeases:String(maxActiveLeases),maxGrants:String(maxGrants),maxLeases:String(maxLeases),maxAudit:String(maxAudit),maxStops:String(maxStops),actionRegistry:hash(JSON.stringify([...registry].sort(([a],[b])=>a.localeCompare(b))))};
  for(const [key,value]of Object.entries(settings)){
   const existing=db.prepare('SELECT value FROM policy_meta WHERE key=?').get(key);
   if(existing&&existing.value!==value)reject(key==='actionRegistry'?'POLICY_REGISTRY_MISMATCH':'POLICY_CAPACITY_MISMATCH',400);
   db.prepare('INSERT OR IGNORE INTO policy_meta(key,value) VALUES(?,?)').run(key,value);
  }
  db.exec('COMMIT');
 }catch(error){db.exec('ROLLBACK');db.close();throw error;}
 const handles=new WeakMap();
 function clock(){return integer(now(),0,Number.MAX_SAFE_INTEGER);}
 function alive(){if(closed)reject('POLICY_CLOSED',503);}
 function tx(fn){alive();db.exec('BEGIN IMMEDIATE');try{const value=fn();db.exec('COMMIT');return value;}catch(error){db.exec('ROLLBACK');throw error;}}
 function audit(event,ref,actor='system'){
  db.prepare('INSERT INTO policy_audit(at,event,ref,actor) VALUES(?,?,?,?)').run(clock(),event,ref,actor);
  const excess=db.prepare('SELECT count(*) AS n FROM policy_audit').get().n-maxAudit;
  if(excess>0){db.prepare('DELETE FROM policy_audit WHERE sequence IN (SELECT sequence FROM policy_audit ORDER BY sequence LIMIT ?)').run(excess);db.prepare("INSERT INTO policy_meta(key,value) VALUES('auditPruned',?) ON CONFLICT(key) DO UPDATE SET value=CAST(CAST(value AS INTEGER)+? AS TEXT)").run(String(excess),excess);}
 }
 function commander(context){alive();const actor=authenticateCommander(context);if(!record(actor)||actor.human!==true||actor.role!=='commander')reject('POLICY_COMMANDER_REQUIRED',403);id(actor.id);const handle=Object.freeze({});handles.set(handle,{id:actor.id,context});return handle;}
 function authority(handle){alive();const saved=handle&&handles.get(handle);if(!saved)reject('POLICY_COMMANDER_REQUIRED',403);const actor=authenticateCommander(saved.context);if(!record(actor)||actor.human!==true||actor.role!=='commander'||actor.id!==saved.id)reject('POLICY_COMMANDER_REQUIRED',403);return saved.id;}
 function binding(value){exact(value,BINDING);for(const key of ['action','connector','profile','project'])id(value[key]);integer(value.version,1,Number.MAX_SAFE_INTEGER);
  for(const key of ['specDigest','targetDigest'])if(typeof value[key]!=='string'||!DIGEST.test(value[key]))reject('POLICY_INVALID_DIGEST',400);
  const action=registry.get(value.action);if(!action)reject('POLICY_ACTION_DENIED',403);
  const normalized={};for(const key of BINDING)normalized[key]=value[key];
  const encoded=JSON.stringify(normalized);return {encoded,digest:hash(encoded),value:normalized,risk:action.risk};
 }
 function expire(){db.prepare("UPDATE policy_leases SET state='expired' WHERE state='active' AND expires<=?").run(clock());}
 function unstopped(b){const row=db.prepare(`SELECT scope FROM policy_stops WHERE active=1 AND ((scope='global' AND scope_id='*') OR (scope='profile' AND scope_id=?) OR (scope='project' AND scope_id=?) OR (scope='connector' AND scope_id=?)) LIMIT 1`).get(b.profile,b.project,b.connector);if(row)reject('POLICY_EMERGENCY_STOP',423);}
 function scope(input){if(!record(input)||Object.keys(input).some(k=>!['scope','id'].includes(k))||!['global','project','profile','connector'].includes(input.scope))reject('POLICY_INVALID_SCOPE',400);if(input.scope==='global'){if(input.id!==undefined&&input.id!=='*')reject('POLICY_INVALID_SCOPE',400);return {scope:input.scope,id:'*'};}return {scope:input.scope,id:id(input.id)};}
 function grant(handle,input){const actor=authority(handle);exact(input,['binding','ttlMs']);const b=binding(input.binding),ttl=integer(input.ttlMs,1,3600000);return tx(()=>{unstopped(b.value);if(db.prepare('SELECT count(*) AS n FROM policy_grants').get().n>=maxGrants)reject('POLICY_GRANT_QUOTA',429);const grantId=randomUUID();db.prepare('INSERT INTO policy_grants VALUES(?,?,?,?,?,?,?)').run(grantId,b.encoded,b.digest,actor,b.risk,clock()+ttl,'pending');audit('grant',grantId,actor);return {grantId,digest:b.digest,risk:b.risk,expiresAt:clock()+ttl};});}
 function revoke(handle,{grantId}={}){const actor=authority(handle);id(grantId);return tx(()=>{const result=db.prepare("UPDATE policy_grants SET state='revoked' WHERE id=? AND state='pending'").run(grantId);if(!result.changes)reject('POLICY_GRANT_UNAVAILABLE');audit('revoke',grantId,actor);return {revoked:true};});}
 function acquireLease(input){exact(input,['binding','owner','ttlMs']);const b=binding(input.binding),owner=id(input.owner),ttl=integer(input.ttlMs,1,300000);return tx(()=>{expire();unstopped(b.value);
  if(db.prepare("SELECT id FROM policy_leases WHERE profile=? AND state='active'").get(b.value.profile))reject('POLICY_PROFILE_BUSY',423);
  if(db.prepare("SELECT count(*) AS n FROM policy_leases WHERE state='active'").get().n>=maxActiveLeases)reject('POLICY_GLOBAL_CAPACITY',429);
  if(db.prepare('SELECT count(*) AS n FROM policy_leases').get().n>=maxLeases)reject('POLICY_LEASE_QUOTA',429);
  const leaseId=randomUUID(),expiresAt=clock()+ttl;db.prepare('INSERT INTO policy_leases VALUES(?,?,?,?,?,?)').run(leaseId,b.value.profile,b.encoded,owner,expiresAt,'active');audit('lease',leaseId);return {leaseId,expiresAt};});}
 function owned(leaseId,owner){id(leaseId);id(owner);expire();const lease=db.prepare("SELECT * FROM policy_leases WHERE id=? AND owner=? AND state='active'").get(leaseId,owner);if(!lease)reject('POLICY_LEASE_UNAVAILABLE',423);return lease;}
 function releaseLease({leaseId,owner}={}){return tx(()=>{owned(leaseId,owner);db.prepare("UPDATE policy_leases SET state='released' WHERE id=?").run(leaseId);audit('release',leaseId);return {released:true};});}
 function renewLease({leaseId,owner,ttlMs}={}){integer(ttlMs,1,300000);return tx(()=>{const lease=owned(leaseId,owner);unstopped(JSON.parse(lease.binding));const expiresAt=clock()+ttlMs;db.prepare('UPDATE policy_leases SET expires=? WHERE id=?').run(expiresAt,leaseId);audit('renew',leaseId);return {leaseId,expiresAt};});}
 function assertEffect(input){exact(input,['binding','grantId','leaseId','owner']);const b=binding(input.binding);id(input.grantId);return tx(()=>{unstopped(b.value);const lease=owned(input.leaseId,input.owner);if(lease.binding!==b.encoded)reject('POLICY_LEASE_BINDING_MISMATCH',403);
  const g=db.prepare('SELECT * FROM policy_grants WHERE id=?').get(input.grantId);
  if(!g||g.state!=='pending'||g.expires<=clock())reject('POLICY_GRANT_UNAVAILABLE',403);
  if(g.binding!==b.encoded||g.digest!==b.digest||g.risk!==b.risk)reject('POLICY_GRANT_BINDING_MISMATCH',403);
  db.prepare("UPDATE policy_grants SET state='consumed' WHERE id=? AND state='pending'").run(g.id);audit('effect',g.id,g.actor);
  return Object.freeze({authorized:true,receiptId:g.id,bindingDigest:b.digest,risk:b.risk,leaseId:lease.id});});}
 function stop(handle,input){const actor=authority(handle),s=scope(input);return tx(()=>{
  const existing=db.prepare('SELECT scope FROM policy_stops WHERE scope=? AND scope_id=?').get(s.scope,s.id);
  if(!existing&&s.scope!=='global'&&db.prepare("SELECT count(*) AS n FROM policy_stops WHERE scope<>'global'").get().n>=maxStops)reject('POLICY_STOP_QUOTA',429);
  db.prepare('INSERT INTO policy_stops VALUES(?,?,1,?) ON CONFLICT(scope,scope_id) DO UPDATE SET active=1,actor=excluded.actor').run(s.scope,s.id,actor);
  const leases=db.prepare("SELECT id,binding FROM policy_leases WHERE state='active'").all();let cancelled=0;
  for(const lease of leases){const b=JSON.parse(lease.binding);if(s.scope==='global'||b[s.scope]===s.id){db.prepare("UPDATE policy_leases SET state='stopped' WHERE id=?").run(lease.id);cancelled++;}}
  // Grants matching a stopped scope cannot be resurrected by resume.
  for(const g of db.prepare("SELECT id,binding FROM policy_grants WHERE state='pending'").all()){const b=JSON.parse(g.binding);if(s.scope==='global'||b[s.scope]===s.id)db.prepare("UPDATE policy_grants SET state='revoked' WHERE id=?").run(g.id);}
  audit('stop',s.scope+':'+s.id,actor);return {stopped:true,cancelledLeases:cancelled};});}
 function resume(handle,input){const actor=authority(handle),s=scope(input);return tx(()=>{const current=db.prepare('SELECT active FROM policy_stops WHERE scope=? AND scope_id=?').get(s.scope,s.id);if(!current?.active)reject('POLICY_STOP_NOT_ACTIVE');
  // Synchronous trusted reconciliation runs while a write lock prevents new leases.
  if(reconcile(Object.freeze({...s}))!==true)reject('POLICY_RECONCILIATION_REQUIRED',423);
  db.prepare('UPDATE policy_stops SET active=0,actor=? WHERE scope=? AND scope_id=?').run(actor,s.scope,s.id);audit('resume',s.scope+':'+s.id,actor);return {resumed:true};});}
 function snapshot(){return tx(()=>{expire();return {activeLeases:db.prepare("SELECT id AS leaseId,profile,expires AS expiresAt FROM policy_leases WHERE state='active' ORDER BY id").all(),stops:db.prepare('SELECT scope,scope_id AS id,active FROM policy_stops ORDER BY scope,scope_id').all(),grants:db.prepare('SELECT id AS grantId,digest,risk,expires AS expiresAt,state FROM policy_grants ORDER BY rowid DESC LIMIT 100').all(),audit:db.prepare('SELECT sequence,at,event,ref FROM policy_audit ORDER BY sequence DESC LIMIT 100').all(),maxActiveLeases,quotas:{maxGrants,maxLeases,maxAudit,maxStops},auditPruned:Number(db.prepare("SELECT value FROM policy_meta WHERE key='auditPruned'").get()?.value||0)};});}
 function close(){if(!closed){db.close();closed=true;}}
 return Object.freeze({commander,grant,revoke,acquireLease,releaseLease,renewLease,assertEffect,stop,resume,snapshot,close});
}
module.exports={createPolicyStore};
