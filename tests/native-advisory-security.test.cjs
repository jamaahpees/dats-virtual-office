'use strict';
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),os=require('node:os'),path=require('node:path');
const {Readable}=require('node:stream');
const {createNativeAdvisory,createNativeRunClient}=require('../scripts/hermes-native-advisory.cjs');
const env={HEP_NATIVE_ADVISORY:'true',HEP_HERMES_BASE_URL:'http://127.0.0.1:8642',HEP_HERMES_CEO_KEY_REF:'CEO_FIXTURE_KEY',CEO_FIXTURE_KEY:'fixture-private-ceo-key'};
const profile=()=>({enabled:true,version:1,role:'CEO Oracle'});
const response=value=>new Response(JSON.stringify(value),{headers:{'Content-Type':'application/json'}});
function fixture(t,extra={}){
 const directory=fs.mkdtempSync(path.join(os.tmpdir(),'dats-native-security-'));
 const calls=[];
 const client={configured:true,submit:async(body,key)=>{calls.push({method:'submit',body,key});return {run_id:'run_owner',status:'started'};},status:async id=>{calls.push({method:'status',id});return {object:'hermes.run',run_id:id,status:'running',model:'dashboard-ceo-oracle'};},stop:async id=>{calls.push({method:'stop',id});return {status:'stopping'};}};
 const service=createNativeAdvisory({directory,env,profile,client,...extra});
 t.after(()=>{service.close();fs.rmSync(directory,{recursive:true,force:true});});
 return {directory,service,calls,client};
}
async function invoke(service,method,url,body,headers={}){
 const req=Readable.from([JSON.stringify(body)]);
 Object.assign(req,{method,url,headers:{host:'127.0.0.1:12801','content-type':'application/json',...headers}});
 const res={writeHead(status){this.status=status;},end(value){this.value=JSON.parse(value);}};
 await service.handle(req,res);return res;
}

test('owner isolation rejects status and stop before contacting the native API',async t=>{
 const h=fixture(t);await h.service.submit('commander-a','private-request-01','Advisory');h.calls.length=0;
 await assert.rejects(()=>h.service.get('commander-b','private-request-01'),{status:404});
 await assert.rejects(()=>h.service.stop('commander-b','private-request-01'),{status:404});
 assert.equal(h.calls.length,0);
});

test('gateway rejects cross-origin, queries and caller-supplied authority fields before native contact',async t=>{
 const h=fixture(t,{authorize:()=>({user:'commander'})});
 const headers={'x-dats-request-id':'security-request-01'};
 assert.equal((await invoke(h.service,'POST','/api/office/discussion',{prompt:'Advisory'},{...headers,origin:'http://attacker.invalid'})).status,403);
 assert.equal((await invoke(h.service,'POST','/api/office/discussion?profile=other',{prompt:'Advisory'},headers)).status,400);
 for(const name of ['owner','profile','model','provider','session_id','run_id','tools','instructions']){
  assert.equal((await invoke(h.service,'POST','/api/office/discussion',{prompt:'Advisory',[name]:'attacker-value'},headers)).status,400,name);
 }
 assert.equal(h.calls.length,0);
});

test('two concurrent IDs for one owner cannot create two native runs',async t=>{
 let release;const barrier=new Promise(resolve=>{release=resolve;});
 const h=fixture(t);h.client.submit=async()=>{await barrier;return {run_id:'run_once',status:'started'};};
 const first=h.service.submit('commander','concurrent-request-01','First');
 await assert.rejects(()=>h.service.submit('commander','concurrent-request-02','Second'),{status:429});
 release();await first;
 assert.equal(Object.keys(JSON.parse(fs.readFileSync(path.join(h.directory,'bindings.json'),'utf8')).requests).length,1);
});

test('a competing process lock fails closed without deleting its lock or rewriting bindings',async t=>{
 const h=fixture(t);await h.service.submit('commander','locked-request-01','Advisory');
 const filename=path.join(h.directory,'bindings.json'),before=fs.readFileSync(filename,'utf8');
 const competing=createNativeAdvisory({directory:h.directory,env,profile,client:h.client});t.after(()=>competing.close());
 await assert.rejects(()=>competing.submit('commander','locked-request-02','Another'),{status:503});
 competing.close();assert.ok(fs.existsSync(path.join(h.directory,'bindings.lock')));
 assert.equal(fs.readFileSync(filename,'utf8'),before);assert.equal(h.calls.length,1);
});

test('expired uncertain reservation is not resubmitted and retains its immutable payload',async t=>{
 let now=1000;const h=fixture(t,{clock:()=>now});h.client.submit=async()=>{throw Object.assign(Error('Uncertain'),{status:503});};
 await assert.rejects(()=>h.service.submit('commander','uncertain-expiry-01','Advisory'),{status:503});
 const filename=path.join(h.directory,'bindings.json'),before=fs.readFileSync(filename,'utf8');
 let resubmits=0;h.client.submit=async()=>{resubmits++;};now+=23*3600000;
 await assert.rejects(()=>h.service.submit('commander','uncertain-expiry-01','Advisory'),{status:409});
 assert.equal(resubmits,0);assert.equal(fs.readFileSync(filename,'utf8'),before);
});

test('tool preflight rejects any enabled toolset even when another entry is disabled',async()=>{
 let writes=0;const client=createNativeRunClient({env,fetch:async(url,options)=>{
  if(options.method==='POST')writes++;
  return response({object:'list',platform:'api_server',data:[{name:'terminal',enabled:false},{name:'browser',enabled:true}]});
 }});
 await assert.rejects(()=>client.submit({input:'Advisory'},'fixture-idempotency-key'),{status:503});assert.equal(writes,0);
});

test('wrong native run IDs and oversized output never cross the public result boundary',async t=>{
 const h=fixture(t);await h.service.submit('commander','result-binding-01','Advisory');
 for(const snapshot of [
  {object:'hermes.run',run_id:'run_other',status:'completed',model:'dashboard-ceo-oracle',runtime:{model:'dashboard-ceo-oracle'},output:'Wrong run'},
  {object:'hermes.run',run_id:'run_owner',status:'completed',model:'dashboard-ceo-oracle',runtime:{model:'dashboard-ceo-oracle'},output:'x'.repeat(8001)}
 ]){h.client.status=async()=>snapshot;await assert.rejects(()=>h.service.get('commander','result-binding-01'),{status:502});}
});

test('dead process lock recovers the same reservation ledger without resubmitting',async t=>{
 const {spawnSync}=require('node:child_process');
 const h=fixture(t);
 const child=spawnSync(process.execPath,['-e',`
  const {createNativeAdvisory}=require(process.argv[1]);
  const service=createNativeAdvisory({directory:process.argv[2],env:{HEP_NATIVE_ADVISORY:'true'},profile:()=>({enabled:true,version:1}),client:{configured:true,submit:async()=>({run_id:'run_crash',status:'started'})}});
  service.submit('commander','crashed-request-01','Advisory').then(()=>process.exit(0),()=>process.exit(1));
 `,require.resolve('../scripts/hermes-native-advisory.cjs'),h.directory],{encoding:'utf8',timeout:10000});
 assert.equal(child.status,0,child.stderr);
 const filename=path.join(h.directory,'bindings.json'),before=fs.readFileSync(filename,'utf8');
 const result=await h.service.get('commander','crashed-request-01');assert.equal(result.runId,'run_crash');assert.equal(result.status,'running');
 assert.equal(fs.readFileSync(filename,'utf8'),before);
 assert.ok(fs.existsSync(path.join(h.directory,'bindings.lock')));assert.equal(h.calls.filter(c=>c.method==='submit').length,0);
});

test('profile version changes reject uncertain replay while preserving a status pointer',async t=>{
 let version=1;const h=fixture(t,{profile:()=>({enabled:true,version})});
 h.client.submit=async()=>{throw Object.assign(Error('Uncertain'),{status:503});};
 await assert.rejects(()=>h.service.submit('commander','version-retry-01','Advisory'),{status:503});
 const filename=path.join(h.directory,'bindings.json'),before=fs.readFileSync(filename,'utf8');version=2;
 let retries=0;h.client.submit=async()=>{retries++;return {run_id:'run_wrong_version',status:'started'};};
 await assert.rejects(()=>h.service.submit('commander','version-retry-01','Advisory'),{status:409});
 assert.equal((await h.service.get('commander','version-retry-01')).status,'submission_unknown');
 assert.equal(retries,0);assert.equal(fs.readFileSync(filename,'utf8'),before);
});

test('closing an instance prevents its pending submit from rewriting bindings after lock release',async t=>{
 let release;const deferred=new Promise(resolve=>{release=resolve;});
 const h=fixture(t);h.client.submit=()=>deferred;
 const pending=h.service.submit('commander','closing-request-01','Advisory');
 const filename=path.join(h.directory,'bindings.json');
 h.service.close();assert.ok(!fs.existsSync(path.join(h.directory,'bindings.lock')));
 const reopened=createNativeAdvisory({directory:h.directory,env,profile,client:{
  configured:true,
  submit:async body=>({run_id:body.input==='Advisory'?'run_after_close':'run_new_receipt',status:'started'}),
  status:async id=>({object:'hermes.run',run_id:id,status:'completed',model:'dashboard-ceo-oracle',runtime:{model:'dashboard-ceo-oracle'},output:'Verified advisory'})
 }});t.after(()=>reopened.close());
 await reopened.submit('commander','closing-request-01','Advisory');
 await reopened.get('commander','closing-request-01');
 await reopened.submit('commander','next-request-01','Next advisory');
 const before=fs.readFileSync(filename,'utf8');assert.equal(Object.keys(JSON.parse(before).requests).length,2);
 release({run_id:'run_after_close',status:'started'});
 const result=await Promise.allSettled([pending]);
 assert.equal(fs.readFileSync(filename,'utf8'),before,'closed instance wrote bindings after releasing its exclusive lock');
 assert.equal(result[0].status,'rejected');assert.equal(result[0].reason.status,503);
});

test('unverified lock metadata and acquisition guards fail closed without deleting foreign files',async t=>{
 for(const metadata of [
  {version:1,pid:process.pid,host:os.hostname(),token:'live-owner'},
  {version:1,pid:2147483647,host:os.hostname()+'-other',token:'foreign-host'},
  {version:1,pid:-1,host:os.hostname(),token:'invalid-pid'},
  {version:1,pid:2147483647,host:os.hostname()},
  null
 ]){
  const h=fixture(t),lockFile=path.join(h.directory,'bindings.lock'),serialized=JSON.stringify(metadata);
  fs.writeFileSync(lockFile,serialized);
  await assert.rejects(()=>h.service.submit('commander','unverified-lock-01','Advisory'),{status:503});
  h.service.close();assert.equal(fs.readFileSync(lockFile,'utf8'),serialized);assert.equal(h.calls.length,0);
  assert.ok(!fs.existsSync(path.join(h.directory,'bindings.json')));
 }
 const h=fixture(t),guardFile=path.join(h.directory,'bindings-acquire.lock');fs.writeFileSync(guardFile,'foreign-guard');
 await assert.rejects(()=>h.service.submit('commander','guarded-request-01','Advisory'),{status:503});
 assert.equal(fs.readFileSync(guardFile,'utf8'),'foreign-guard');assert.equal(h.calls.length,0);
});

test('a replaced lock token prevents pending writes and close preserves the replacement lock',async t=>{
 let release;const deferred=new Promise(resolve=>{release=resolve;});
 const h=fixture(t);h.client.submit=()=>deferred;
 const pending=h.service.submit('commander','replaced-lock-01','Advisory');
 const filename=path.join(h.directory,'bindings.json'),before=fs.readFileSync(filename,'utf8');
 const lockFile=path.join(h.directory,'bindings.lock'),replacement=JSON.stringify({version:1,pid:process.pid,host:os.hostname(),token:'replacement-owner'});
 fs.writeFileSync(lockFile,replacement);release({run_id:'run_lost_ownership',status:'started'});
 await assert.rejects(()=>pending,{status:503});assert.equal(fs.readFileSync(filename,'utf8'),before);
 h.service.close();assert.equal(fs.readFileSync(lockFile,'utf8'),replacement);
});

test('symbolic process locks are rejected without touching their target',async t=>{
 const h=fixture(t),target=path.join(h.directory,'outside-lock-target'),lockFile=path.join(h.directory,'bindings.lock');
 fs.writeFileSync(target,'protected-target');
 try{fs.symlinkSync(target,lockFile,'file');}catch(error){if(error.code==='EPERM'||error.code==='EACCES'){t.skip('Filesystem does not permit symbolic links');return;}throw error;}
 await assert.rejects(()=>h.service.submit('commander','symlink-request-01','Advisory'),{status:503});
 h.service.close();assert.ok(fs.lstatSync(lockFile).isSymbolicLink());assert.equal(fs.readFileSync(target,'utf8'),'protected-target');assert.equal(h.calls.length,0);
});
