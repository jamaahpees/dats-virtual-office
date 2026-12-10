'use strict';
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),os=require('node:os'),path=require('node:path');
const {createNativeAdvisory,createNativeRunClient}=require('../scripts/hermes-native-advisory.cjs');
const env={HEP_NATIVE_ADVISORY:'true',HEP_HERMES_BASE_URL:'http://100.67.150.84:8642',HEP_HERMES_CEO_KEY_REF:'CEO_NATIVE_KEY',CEO_NATIVE_KEY:'test-only-private-profile-key'};
const profile=()=>({enabled:true,version:1,role:'CEO Oracle'});
const response=(body,status=200)=>new Response(JSON.stringify(body),{status,headers:{'Content-Type':'application/json'}});
function harness(t,extra={}){
 const directory=fs.mkdtempSync(path.join(os.tmpdir(),'dats-native-'));
 const requests=[];let status='running';
 const fetch=async(url,options)=>{requests.push({url,options});if(url.endsWith('/toolsets'))return response({object:'list',platform:'api_server',data:[{name:'terminal',enabled:false}]});if(url.endsWith('/stop')){status='stopping';return response({status:'stopping'});}if(options.method==='POST')return response({run_id:'run_test',status:'started'},202);return response({object:'hermes.run',run_id:'run_test',status,model:'dashboard-ceo-oracle',runtime:{model:'dashboard-ceo-oracle',provider:'custom'},output:status==='completed'?'Jawaban terverifikasi.':''});};
 const service=createNativeAdvisory({directory,env,profile,fetch,...extra});
 t.after(()=>{service.close();fs.rmSync(directory,{recursive:true,force:true});});
 return {service,requests,directory,setStatus:value=>{status=value;}};
}
test('native run transport fixes private profile, combo, credentials and rejects redirects/raw errors',async()=>{
 const calls=[];const client=createNativeRunClient({env,fetch:async(url,options)=>{if(url.endsWith('/toolsets'))return response({object:'list',platform:'api_server',data:[{name:'terminal',enabled:false}]});calls.push({url,options});return response({run_id:'run_a',status:'started'},202);}});
 await client.submit({input:'Ide',instructions:'Advisory only',session_id:'session_a'},'stable-key');
 assert.equal(calls[0].url,'http://100.67.150.84:8642/p/dats-ceo/v1/runs');
 assert.equal(calls[0].options.headers.Authorization,'Bearer '+env.CEO_NATIVE_KEY);assert.equal(calls[0].options.redirect,'error');
 assert.equal(calls[0].options.headers['Idempotency-Key'],'stable-key');
 assert.equal(JSON.parse(calls[0].options.body).model,'dashboard-ceo-oracle');
 for(const target of ['http://8.8.8.8:8642','http://192.168.1.38:8642','http://user:pass@100.67.150.84:8642','http://100.67.150.84:8642/p/other']){
  let hits=0;const bad=createNativeRunClient({env:{...env,HEP_HERMES_BASE_URL:target},fetch:()=>{hits++;}});
  await assert.rejects(()=>bad.submit({input:'Ide'},'key'));assert.equal(hits,0);
 }
 const failed=createNativeRunClient({env,fetch:async()=>response({error:env.CEO_NATIVE_KEY},401)});
 await assert.rejects(()=>failed.status('run_test'),error=>!error.message.includes(env.CEO_NATIVE_KEY));
});
test('reservation is durable before dispatch; concurrent/reloaded retry uses one immutable invocation',async t=>{
 const h=harness(t);const id='discussion-request-0001';
 const [first,retry]=await Promise.all([h.service.submit('commander',id,'Rancang aplikasi'),h.service.submit('commander',id,'Rancang aplikasi')]);
 assert.equal(first.requestId,id);assert.equal(retry.runId,first.runId);assert.equal(h.requests.filter(x=>x.options.method==='POST').length,1);
 assert.equal(h.requests.find(x=>x.options.method==='POST').options.headers['Idempotency-Key'].length,64);
 const saved=fs.readFileSync(path.join(h.directory,'bindings.json'),'utf8');assert.ok(!saved.includes(env.CEO_NATIVE_KEY));
 h.service.close();const reload=createNativeAdvisory({directory:h.directory,env,profile,fetch:async()=>{throw Error('Should not submit again');}});t.after(()=>reload.close());
 assert.equal((await reload.submit('commander',id,'Rancang aplikasi')).runId,first.runId);
 await assert.rejects(()=>reload.submit('commander',id,'Prompt berubah'),{status:409});
 await assert.rejects(()=>reload.get('other-commander',id),{status:404});
});
test('uncertain submission retries the same native key after reload; never falls back to another engine',async t=>{
 const h=harness(t,{fetch:async()=>{throw Error('Network failure with secret');}});
 await assert.rejects(()=>h.service.submit('commander','uncertain-request-01','Ide'),{status:503});
 const before=JSON.parse(fs.readFileSync(path.join(h.directory,'bindings.json')));h.service.close();
 const calls=[];const reload=createNativeAdvisory({directory:h.directory,env,profile,fetch:async(url,o)=>{if(url.endsWith('/toolsets'))return response({object:'list',platform:'api_server',data:[{name:'terminal',enabled:false}]});calls.push(o);return response({run_id:'run_reconciled',status:'started'},202);}});t.after(()=>reload.close());
 await reload.submit('commander','uncertain-request-01','Ide');
 assert.equal(calls.length,1);assert.equal(calls[0].headers['Idempotency-Key'],Object.values(before.requests)[0].digest);
});
test('run status and cancellation are native projections; busy visual state cannot block polling',async t=>{
 const h=harness(t);const id='native-status-0001';await h.service.submit('commander',id,'Analisis');
 assert.equal((await h.service.get('commander',id)).status,'running');
 assert.equal((await h.service.stop('commander',id)).status,'stopping');
 assert.equal((await h.service.get('commander',id)).status,'stopping');
 h.setStatus('cancelled');assert.equal((await h.service.get('commander',id)).status,'cancelled');
 h.setStatus('completed');const final=await h.service.get('commander',id);assert.equal(final.reply,'Jawaban terverifikasi.');assert.equal(final.combo,'dashboard-ceo-oracle');
 assert.ok(!JSON.stringify(final).includes('provider'));assert.ok(!JSON.stringify(final).includes('api_key'));
});
test('unknown/invalid/secret results and changed model never become success',async t=>{
 for(const bad of [{status:'invented'}, {status:'completed',output:''}, {status:'completed',output:'sk-abcdefghijklmnopqrstuvwxyz123456'}, {status:'completed',output:'ok',runtime:{model:'other-model'}}]){
  const h=harness(t);await h.service.submit('commander','invalid-result-0001','Ide');h.service.close();
  const service=createNativeAdvisory({directory:h.directory,env,profile,fetch:async()=>response({object:'hermes.run',run_id:'run_test',model:'dashboard-ceo-oracle',runtime:{model:'dashboard-ceo-oracle'},...bad})});t.after(()=>service.close());
  await assert.rejects(()=>service.get('commander','invalid-result-0001'),{status:502});
 }
});
test('standby, unknown fields, secret prompts and owner active limits stop submission',async t=>{
 const off=harness(t,{profile:()=>({...profile(),enabled:false})});await assert.rejects(()=>off.service.submit('commander','request-standby-01','Ide'),{status:409});assert.equal(off.requests.length,0);
 const h=harness(t);await assert.rejects(()=>h.service.submit('commander','../path','Ide'),{status:400});
 await assert.rejects(()=>h.service.submit('commander','request-secret-01','sk-abcdefghijklmnopqrstuvwxyz123456'),{status:400});
 await h.service.submit('commander','request-active-01','Ide');await assert.rejects(()=>h.service.submit('commander','request-active-02','Ide lain'),{status:429});
});
test('gateway requires server-bound actor and CSRF before reading body or contacting Hermes',async t=>{
 let authenticated=false,mutating=false;const h=harness(t,{authorize:(req,options)=>{mutating=options.mutating;if(!authenticated)throw Object.assign(Error('Login'),{status:401});if(options.mutating&&!req.headers['x-dats-csrf'])throw Object.assign(Error('CSRF'),{status:403});return {user:'commander'};}});
 const invoke=async(method,url,body={},headers={})=>{const req=require('node:stream').Readable.from([JSON.stringify(body)]);Object.assign(req,{method,url,headers:{host:'127.0.0.1:12801','content-type':'application/json',...headers},socket:{remoteAddress:'127.0.0.1'}});const res={writeHead(status){this.status=status;},end(body){this.body=JSON.parse(body);}};await h.service.handle(req,res);return res;};
 assert.equal((await invoke('POST','/api/office/discussion',{prompt:'Ide'})).status,401);assert.equal(mutating,true);assert.equal(h.requests.length,0);
 authenticated=true;assert.equal((await invoke('POST','/api/office/discussion',{prompt:'Ide'})).status,403);assert.equal(h.requests.length,0);
 const headers={'x-dats-csrf':'fixture','x-dats-request-id':'gateway-request-01'};
 assert.equal((await invoke('POST','/api/office/discussion',{prompt:'Ide',model:'other'},headers)).status,400);assert.equal(h.requests.length,0);
 const accepted=await invoke('POST','/api/office/discussion',{prompt:'Ide'},headers);assert.equal(accepted.status,202);
 assert.equal((await invoke('GET','/api/office/hermes/discussions/gateway-request-01')).status,200);
 assert.equal((await invoke('POST','/api/office/hermes/discussions/gateway-request-01/stop',{},headers)).status,200);
});
test('native submit fails closed when profile API toolsets are enabled or cannot be verified',async()=>{
 for(const tools of [{object:'list',platform:'api_server',data:[{name:'terminal',enabled:true}]},{object:'list',platform:'api_server',data:[]},{data:[{name:'terminal',enabled:'false'}]}]){
  let writes=0;const client=createNativeRunClient({env,fetch:async(url,o)=>{if(o.method==='POST')writes++;return response(tools);}});
  await assert.rejects(()=>client.submit({input:'Ide'},'stable-key'),{status:503});assert.equal(writes,0);
 }
});
