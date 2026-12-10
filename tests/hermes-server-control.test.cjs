'use strict';
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),os=require('node:os'),path=require('node:path'),crypto=require('node:crypto');
const {createOfficeServer}=require('../scripts/dev-server.cjs');
const {hashPassword}=require('../scripts/auth-gate.cjs');

test('actual dashboard login and CSRF protect durable HEP routes without starting a model or task',async t=>{
 const directory=fs.mkdtempSync(path.join(os.tmpdir(),'hep-server-')),password=crypto.randomUUID();
 const runtime=createOfficeServer({officeOptions:{directory,autoStart:false},authOptions:{user:'hep-smoke',passwordHash:hashPassword(password),totpSecret:'',totpEnabled:false,settingsPath:path.join(directory,'auth.json'),publicOrigins:'',cookieDomain:'',tailscaleIp:''},nativeAdvisoryOptions:{enabled:false},chatOptions:{env:{}}});
 const {server,office,relay}=runtime;
 await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));const origin='http://127.0.0.1:'+server.address().port;
 t.after(async()=>{server.closeAllConnections();await new Promise(resolve=>server.close(resolve));await office.close();await relay.close();fs.rmSync(directory,{recursive:true,force:true});});
 const anonymous=await fetch(origin+'/api/office/hep/status');assert.equal(anonymous.status,401);assert.equal(fs.existsSync(path.join(directory,'hep-extension')),false);
 const login=await fetch(origin+'/api/auth/login',{method:'POST',headers:{origin,'content-type':'application/json'},body:JSON.stringify({username:'hep-smoke',password})});assert.equal(login.status,200);
 const cookie=login.headers.get('set-cookie').split(';')[0],loginBody=await login.json();assert.equal(loginBody.authenticated,true);
 const session=await fetch(origin+'/api/auth/session',{headers:{cookie}}),sessionBody=await session.json();assert.equal(sessionBody.user,'hep-smoke');assert(sessionBody.csrf);
 async function request(route,body,csrf=sessionBody.csrf){const response=await fetch(origin+'/api/office/hep/'+route,{method:body?'POST':'GET',headers:{cookie,origin,'content-type':'application/json','x-dats-csrf':csrf},...(body?{body:JSON.stringify(body)}:{})});return {status:response.status,data:await response.json()};}
 assert.equal((await fetch(origin+'/',{headers:{cookie}})).status,200);
 assert.equal((await request('readiness')).data.nativeLifecycleActive,false);
 assert.equal((await request('decisions',{projectId:'development',text:'Inspect local source without deployment.'},'incorrect')).status,403);
 const plan=await request('decisions',{projectId:'development',text:'Inspect local source without deployment.'});assert.equal(plan.status,201);assert.equal(plan.data.owner,'hep-smoke');
 const artifact=await request('artifacts',{projectId:'development',text:'Startup smoke evidence only',classification:'internal'});assert.equal(artifact.status,201);assert.equal(artifact.data.policyReceipt.authorized,true);
 assert.equal((await request('artifacts?project=development')).data.artifacts.length,1);
 const status=await request('status');assert.equal(status.data.planningRecords,1);assert.equal(status.data.policy.activeLeases.length,0);
 const migration=await request('migration');assert.equal(migration.data.owner,'legacy-dats');assert.equal(migration.data.runtimeInitialized,false);assert.equal(migration.data.dispatchAllowed,false);assert.equal(migration.data.taskCount,null);assert.equal(migration.data.historyDigest,null);assert(migration.data.blockers.includes('legacy-runtime-not-initialized'));assert.equal(office.runtime,null);assert.equal(fs.existsSync(path.join(directory,'state.json')),false);assert.equal(fs.existsSync(path.join(directory,'runtime.lock')),false);
 assert.equal((await request('migration/freeze',{frozen:true},'incorrect')).status,403);
 assert.equal((await request('migration/freeze',{frozen:'true'})).status,400);
 const frozen=await request('migration/freeze',{frozen:true});assert.equal(frozen.status,200);assert.equal(frozen.data.frozen,true);assert.equal(frozen.data.approvalImported,false);
 assert.equal((await request('migration')).data.blockers.includes('legacy-scheduler-not-frozen'),false);
 assert.equal((await request('migration/freeze',{frozen:false})).data.frozen,false);
 const state=await fetch(origin+'/api/office/state',{headers:{cookie}});assert.equal(state.status,200);const body=await state.json();assert.equal(body.tasks.length,0);
 const logout=await fetch(origin+'/api/auth/logout',{method:'POST',headers:{cookie,origin,'x-dats-csrf':sessionBody.csrf}});assert.equal(logout.status,200);
 assert.equal((await request('status')).status,401);
});
