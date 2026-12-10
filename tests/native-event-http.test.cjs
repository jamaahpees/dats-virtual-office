'use strict';
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),os=require('node:os'),path=require('node:path');
const {createOfficeServer}=require('../scripts/dev-server.cjs'),{hashPassword}=require('../scripts/auth-gate.cjs');
test('HTTP event transport authenticates and validates before fixed native contact; completed events are not answers',async t=>{
 const directory=fs.mkdtempSync(path.join(os.tmpdir(),'dats-event-http-')),calls=[];
 const env={HEP_NATIVE_ADVISORY:'true',HEP_HERMES_BASE_URL:'http://100.67.150.84:8642',HEP_HERMES_CEO_KEY_REF:'CEO_KEY',CEO_KEY:'fixture-event-private-key'};
 const json=(body,status=200)=>new Response(JSON.stringify(body),{status,headers:{'Content-Type':'application/json'}});
 const app=createOfficeServer({officeOptions:{directory,autoStart:false},chatOptions:{directory:path.join(directory,'chat')},authOptions:{user:'event-http',passwordHash:hashPassword('fixture-password-only'),totpEnabled:false,totpSecret:'',settingsPath:path.join(directory,'auth.json'),publicOrigins:'',cookieDomain:'',tailscaleIp:''},nativeAdvisoryOptions:{env,fetch:async(url,options)=>{
  calls.push({url,options});
  if(url.endsWith('/toolsets'))return json({object:'list',platform:'api_server',data:[{name:'terminal',enabled:false}]});
  if(url.endsWith('/events'))return new Response('data: '+JSON.stringify({event:'run.completed',run_id:'run_http_events',output:'UNVERIFIED_ANSWER',reasoning:'PRIVATE_REASONING',api_key:env.CEO_KEY})+'\n\n',{headers:{'Content-Type':'text/event-stream'}});
  if(options.method==='POST')return json({run_id:'run_http_events',status:'started'},202);
  return json({object:'hermes.run',run_id:'run_http_events',status:'running',model:'dashboard-ceo-oracle'});
 }}});
 await new Promise(resolve=>app.server.listen(0,'127.0.0.1',resolve));const base='http://127.0.0.1:'+app.server.address().port;
 t.after(async()=>{app.server.closeAllConnections();await new Promise(resolve=>app.server.close(resolve));await app.office.close();await app.relay.close();fs.rmSync(directory,{recursive:true,force:true});});
 const endpoint='/api/office/hermes/discussions/http-events-0001/events';
 let response=await fetch(base+endpoint);assert.equal(response.status,401);assert.equal(calls.length,0);
 response=await fetch(base+'/api/auth/login',{method:'POST',headers:{Origin:base,'Content-Type':'application/json'},body:JSON.stringify({username:'event-http',password:'fixture-password-only'})});assert.equal(response.status,200);
 const cookie=response.headers.get('set-cookie').split(';')[0],csrf=(await response.json()).csrf;
 response=await fetch(base+'/api/office/discussion',{method:'POST',headers:{Cookie:cookie,Origin:base,'Content-Type':'application/json','X-DATS-CSRF':csrf,'X-DATS-Request-ID':'http-events-0001'},body:JSON.stringify({prompt:'Uji progres advisory'})});assert.equal(response.status,202);assert.equal((await response.json()).eventsAvailable,true);
 const before=calls.length;
 for(const [suffix,headers,status] of [['',{Origin:'https://foreign.example'},403],['?profile=admin',{},400],['',{'X-DATS-Event-Cursor':'../invalid'},400]]){
  response=await fetch(base+endpoint+suffix,{headers:{Cookie:cookie,...headers}});assert.equal(response.status,status);await response.body.cancel();
 }
 assert.equal(calls.length,before);
 response=await fetch(base+endpoint,{headers:{Cookie:cookie}});assert.equal(response.status,200);const batch=await response.json();
 assert.equal(batch.requestId,'http-events-0001');assert.equal(batch.runId,'run_http_events');assert.equal(batch.reconcile,true);assert.ok(batch.events.some(e=>e.type==='run.completed'));
 for(const event of batch.events)assert.deepEqual(Object.keys(event).sort(),['sequence','type']);
 const serialized=JSON.stringify(batch);for(const privateValue of ['UNVERIFIED_ANSWER','PRIVATE_REASONING',env.CEO_KEY])assert.ok(!serialized.includes(privateValue));
 assert.equal(response.headers.get('cache-control'),'no-store');
 const upstream=calls.find(c=>c.url.endsWith('/events'));assert.equal(upstream.url,'http://100.67.150.84:8642/p/dats-ceo/v1/runs/run_http_events/events');assert.equal(upstream.options.headers.Authorization,'Bearer '+env.CEO_KEY);assert.equal(upstream.options.redirect,'error');
 response=await fetch(base+'/api/office/hermes/discussions/http-events-0001',{headers:{Cookie:cookie}});assert.equal((await response.json()).status,'running');
 assert.equal(app.office.initialize().snapshot().tasks.length,0);
});
