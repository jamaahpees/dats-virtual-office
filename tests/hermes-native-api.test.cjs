'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
const {createHermesNativeClient,createHermesNativeGateway}=require('../scripts/hermes-native-api.cjs');
const valid={object:'hermes.api_server.capabilities',auth:{type:'bearer',required:true},features:{run_submission:true,run_status:true,run_events_sse:true,run_stop:true,responses_api:true,reasoning_streaming:true,untrusted_payload:'not forwarded'}};
const fixture=value=>new Response(JSON.stringify(value),{headers:{'Content-Type':'application/json'}});
const {createOfficeServer}=require('../scripts/dev-server.cjs');

async function localServer(t,options){
 const {server,office,relay}=createOfficeServer({officeOptions:{autoStart:false},...options});
 await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
 t.after(async()=>{server.closeAllConnections();await new Promise(resolve=>server.close(resolve));await office.close();await relay.close();});
 return 'http://127.0.0.1:'+server.address().port;
}

test('HTTP gateway exposes blocked native status without starting legacy tasks',async t=>{
 const base=await localServer(t,{authOptions:{passwordHash:''},hermesNativeOptions:{env:{}}});
 const response=await fetch(base+'/api/office/hermes/capabilities');
 assert.equal(response.status,503);assert.equal(response.headers.get('cache-control'),'no-store');
 assert.deepEqual(await response.json(),{status:'blocked',reason:'native-api-not-configured',authority:'legacy-dats',features:{}});
 assert.equal((await fetch(base+'/')).status,200);
});

test('HTTP Commander authentication rejects native probe before upstream contact',async t=>{
 let calls=0;
 const base=await localServer(t,{authOptions:{passwordHash:'test-only-invalid-hash'},hermesNativeOptions:{client:{capabilities:async()=>{calls++;return {status:'live'};}}}});
 const response=await fetch(base+'/api/office/hermes/capabilities');
 assert.equal(response.status,401);assert.equal(calls,0);
});
test('unconfigured native bridge is blocked; no fabricated fallback or request',async()=>{
 let calls=0;const client=createHermesNativeClient({env:{},fetch:()=>{calls++;}});
 assert.deepEqual(await client.capabilities(),{status:'blocked',reason:'native-api-not-configured',authority:'legacy-dats',features:{}});
 assert.equal(calls,0);
});
test('native bridge rejects public targets, URL credentials, paths and bad references',async()=>{
 for(const baseUrl of ['http://8.8.8.8:8642','https://example.com','http://127.0.0.1:8642/redirect','http://user:pass@127.0.0.1:8642','http://127.0.0.1:8642/?x=1','ftp://100.64.0.1:8642']){
  let calls=0;const client=createHermesNativeClient({env:{HEP_HERMES_BASE_URL:baseUrl,HEP_HERMES_KEY_REF:'NATIVE_KEY',NATIVE_KEY:'fixture-key'},fetch:()=>{calls++;}});
  assert.equal((await client.capabilities()).status,'blocked');assert.equal(calls,0);
 }
});
test('capability requests are fixed, authenticated, coalesced and sanitized',async()=>{
 let calls=0;const requests=[];
 const client=createHermesNativeClient({env:{HEP_HERMES_BASE_URL:'http://100.64.0.1:8642',HEP_HERMES_KEY_REF:'NATIVE_KEY',NATIVE_KEY:'fixture-key'},fetch:async(url,options)=>{calls++;requests.push({url,options});return fixture(valid);}});
 const [a,b]=await Promise.all([client.capabilities(),client.capabilities()]);
 assert.equal(calls,1);assert.deepEqual(a,b);assert.equal(a.status,'live');assert.equal(a.authority,'legacy-dats');
 assert.equal(a.features.run_submission,true);assert.equal(a.features.untrusted_payload,undefined);
 assert.equal(requests[0].url,'http://100.64.0.1:8642/v1/capabilities');
 assert.equal(requests[0].options.headers.Authorization,'Bearer fixture-key');assert.equal(requests[0].options.redirect,'error');
 assert.ok(!JSON.stringify(a).includes('fixture-key'));assert.ok(!JSON.stringify(a).includes('100.64.0.1'));
});
test('unavailable, unauthenticated and malformed servers never become live',async()=>{
 for(const [response,reason] of [[new Response('',{status:401}),'native-auth-required'],[new Response('',{status:404}),'native-capability-unsupported'],[fixture({...valid,auth:{required:false}}),'native-auth-contract-invalid'],[fixture({...valid,features:{run_status:'true'}}),'native-capability-invalid'],[new Response('x'.repeat(65537),{headers:{'content-type':'application/json'}}),'native-capability-invalid']]){
  const client=createHermesNativeClient({env:{HEP_HERMES_BASE_URL:'http://127.0.0.1:8642',HEP_HERMES_KEY_REF:'NATIVE_KEY',NATIVE_KEY:'fixture-key'},fetch:async()=>response});
  const value=await client.capabilities();assert.notEqual(value.status,'live');assert.equal(value.reason,reason);assert.deepEqual(value.features,{});
 }
 const client=createHermesNativeClient({env:{HEP_HERMES_BASE_URL:'http://127.0.0.1:8642',HEP_HERMES_KEY_REF:'NATIVE_KEY',NATIVE_KEY:'fixture-key'},fetch:async()=>{throw Error('secret internal URL');}});
 assert.deepEqual(await client.capabilities(),{status:'offline',reason:'native-api-unavailable',authority:'legacy-dats',features:{}});
});
test('gateway authenticates before probing; only exact GET route is allowed',async()=>{
 let calls=0;const gateway=createHermesNativeGateway({client:{capabilities:async()=>{calls++;return {status:'blocked',features:{}};}},authorize:()=>{throw Object.assign(Error('Unauthorized'),{status:401});}});
 const invoke=async(url,method='GET')=>{const res={writeHead(status){this.status=status;},end(body){this.body=JSON.parse(body);}};await gateway.handle({url,method},res);return res;};
 assert.equal((await invoke('/api/office/hermes/capabilities')).status,401);assert.equal(calls,0);
 assert.equal((await invoke('/api/office/hermes/capabilities?target=public')).status,400);
 assert.equal((await invoke('/api/office/hermes/capabilities','POST')).status,405);
});
