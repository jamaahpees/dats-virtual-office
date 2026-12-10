'use strict';
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),os=require('node:os'),path=require('node:path');
const {createOfficeChat}=require('../scripts/office-chat.cjs');
const env={HEP_NATIVE_CHAT:'true',HEP_HERMES_BASE_URL:'http://127.0.0.1:8642',FIXTURE_STAFF_KEY:'fixture-profile-key-only'};
const response=(body,status=200)=>new Response(JSON.stringify(body),{status,headers:{'Content-Type':'application/json'}});
function canonical(extra={}){return {id:'employee-1',templateId:'preskal',factory:true,enabled:true,lifecycle:'active',version:1,digest:'1'.repeat(64),combo:'dashboard-medium',role:'Spesialis PresKal berdasarkan bukti.',instructions:'Ungkapkan batas pengetahuan dan asumsi.',allowedTools:[],...extra};}
const payload=(p,text='Analisis aman')=>({agentId:p.id,sessionId:'dats-'+p.id,preset:p.combo,soul:p.role,skills:['chat'],text,attachments:[]});
function binding(p,extra={}){return {agentId:p.id,templateId:p.templateId,nativeProfile:'dats-preskal',keyRef:'FIXTURE_STAFF_KEY',model:p.combo,version:p.version,digest:p.digest,soul:p.role,instructions:p.instructions,mission:'Chat advisory',deliverables:['Analisis'],allowedTools:[],toolPolicy:'disabled',...extra};}
function harness(t,extra={}){
 const directory=fs.mkdtempSync(path.join(os.tmpdir(),'dats-native-chat-')),calls=[],runs=new Map();let profile=canonical(),nextRun=0;
 const fetch=async(url,options)=>{
  calls.push({url,options});if(extra.fetch){const result=await extra.fetch(url,options,{directory,calls,runs,profile});if(result)return result;}
  if(url.endsWith('/toolsets'))return response({object:'list',platform:'api_server',data:[{name:'terminal',enabled:false},{name:'web',enabled:false}]});
  if(options.method==='POST'){const id='run_chat_'+(++nextRun),body=JSON.parse(options.body);runs.set(id,body);return response({run_id:id,status:'started'},202);}
  const id=url.split('/').at(-1),body=runs.get(id);return response({object:'hermes.run',run_id:id,status:'completed',model:body?.model||profile.combo,runtime:{model:body?.model||profile.combo,provider:'custom'},output:'Jawaban native terverifikasi.'});
 };
 const options={directory,env,fetch,pollIntervalMs:1,resolveProfile:id=>id===profile.id?profile:null,resolveBinding:(id,expected)=>{assert.equal(id,profile.id);assert.equal(expected.expectedVersion,profile.version);assert.equal(expected.expectedDigest,profile.digest);return binding(profile);},...extra};
 delete options.fetch;options.fetch=fetch;
 const {createNativeChat}=require('../scripts/hermes-native-chat.cjs'),service=createNativeChat(options);
 t.after(()=>{service.close();fs.rmSync(directory,{recursive:true,force:true});});
 return {service,directory,calls,runs,options,get profile(){return profile;},setProfile:value=>{profile=value;}};
}
const invoke=(h,requestId='chat-request-0001',actor='commander-a',text)=>h.service.invoke(payload(h.profile,text),{actor,requestId});
test('native staff chat fixes verified profile/key/combo and reserves before submission',async t=>{
 const h=harness(t,{fetch:async(url,options,{directory})=>{
  if(options.method==='POST'){const stored=JSON.parse(fs.readFileSync(path.join(directory,'bindings.json'),'utf8'));const entry=Object.values(stored.requests)[0];assert.equal(entry.runId,null);assert.equal(entry.requestId,'chat-request-0001');assert.ok(!JSON.stringify(stored).includes(env.FIXTURE_STAFF_KEY));assert.ok(!JSON.stringify(stored).includes('commander-a'));}
 }});
 const out=await invoke(h),post=h.calls.find(c=>c.options.method==='POST'),body=JSON.parse(post.options.body);
 assert.equal(post.url,'http://127.0.0.1:8642/p/dats-preskal/v1/runs');assert.equal(post.options.headers.Authorization,'Bearer '+env.FIXTURE_STAFF_KEY);assert.equal(post.options.redirect,'error');assert.match(post.options.headers['Idempotency-Key'],/^[a-f0-9]{64}$/);
 assert.deepEqual(Object.keys(body).sort(),['input','instructions','model','provider','session_id']);assert.equal(body.model,h.profile.combo);assert.equal(body.provider,'custom');assert.match(body.instructions,/NO TOOLS/);assert.ok(body.instructions.includes(h.profile.role));assert.ok(body.instructions.includes(h.profile.instructions));
 assert.equal(out.text,'Jawaban native terverifikasi.');assert.equal(out.model,h.profile.combo);assert.equal(out.requestId,'chat-request-0001');assert.ok(!JSON.stringify(out).includes(env.FIXTURE_STAFF_KEY));
});
test('native sessions are isolated by actor, employee and canonical profile version',async t=>{
 const h=harness(t);await invoke(h,'chat-session-0001');await invoke(h,'chat-session-0002');await invoke(h,'chat-session-0003','commander-b');
 h.setProfile(canonical({version:2,digest:'2'.repeat(64)}));await invoke(h,'chat-session-0004');
 const sessions=h.calls.filter(c=>c.options.method==='POST').map(c=>JSON.parse(c.options.body).session_id);
 assert.equal(sessions[0],sessions[1]);assert.notEqual(sessions[0],sessions[2]);assert.notEqual(sessions[0],sessions[3]);assert.ok(sessions.every(id=>!id.includes('commander')));
 await assert.rejects(()=>invoke(h,'chat-session-0001'),{status:409});
});
test('concurrent duplicate requests invoke one run and block a different request in the same session',async t=>{
 let release;const h=harness(t,{fetch:async(url,options)=>{if(options.method==='POST'){await new Promise(resolve=>{release=resolve;});}}});
 const first=invoke(h),second=invoke(h);await new Promise(resolve=>setTimeout(resolve,15));
 await assert.rejects(()=>invoke(h,'chat-request-0002'),{status:429});assert.equal(h.calls.filter(c=>c.options.method==='POST').length,1);
 release();const results=await Promise.all([first,second]);assert.deepEqual(results[0],results[1]);assert.equal(h.calls.filter(c=>c.options.method==='POST').length,1);
 await assert.rejects(()=>invoke(h,'chat-request-0001','commander-a','Prompt berubah'),{status:409});
});
test('durable known run survives reload without another model submission',async t=>{
 const h=harness(t);await invoke(h);h.service.close();const {createNativeChat}=require('../scripts/hermes-native-chat.cjs'),reload=createNativeChat(h.options);t.after(()=>reload.close());
 const before=h.calls.filter(c=>c.options.method==='POST').length;const out=await reload.invoke(payload(h.profile),{actor:'commander-a',requestId:'chat-request-0001'});
 assert.equal(out.text,'Jawaban native terverifikasi.');assert.equal(h.calls.filter(c=>c.options.method==='POST').length,before);
});
test('uncertain submit retries immutable reservation with the same idempotency key',async t=>{
 let lose=true;const h=harness(t,{fetch:async(url,options)=>{if(options.method==='POST'&&lose){lose=false;throw Error('network error '+env.FIXTURE_STAFF_KEY);}}});
 await assert.rejects(()=>invoke(h),error=>error.status===503&&!error.message.includes(env.FIXTURE_STAFF_KEY));const first=h.calls.find(c=>c.options.method==='POST');h.service.close();
 const {createNativeChat}=require('../scripts/hermes-native-chat.cjs'),reload=createNativeChat(h.options);t.after(()=>reload.close());await reload.invoke(payload(h.profile),{actor:'commander-a',requestId:'chat-request-0001'});
 const posts=h.calls.filter(c=>c.options.method==='POST');assert.equal(posts.length,2);assert.equal(posts[1].options.headers['Idempotency-Key'],first.options.headers['Idempotency-Key']);assert.equal(posts[1].options.body,first.options.body);
});
test('unknown, standby, unprovisioned or changed bindings are rejected before network access',async t=>{
 const variants=[{resolveProfile:()=>null},{resolveProfile:()=>canonical({enabled:false,lifecycle:'disabled'})},{resolveBinding:()=>null},{resolveBinding:()=>binding(canonical(),{version:2})},{resolveBinding:()=>binding(canonical(),{model:'dashboard-high'})},{resolveBinding:()=>binding(canonical(),{nativeProfile:'../default'})},{resolveBinding:()=>binding(canonical(),{keyRef:'UNAVAILABLE_KEY'})}];
 for(const options of variants){const h=harness(t,options);await assert.rejects(()=>invoke(h));assert.equal(h.calls.length,0);}
});
test('private origin, actor, request ID, input identity and attachment guards fail closed',async t=>{
 for(const base of ['https://example.com:8642','http://192.168.1.38:8642','http://user:password@127.0.0.1:8642','http://127.0.0.1:8642/p/default']){const h=harness(t,{env:{...env,HEP_HERMES_BASE_URL:base}});await assert.rejects(()=>invoke(h));assert.equal(h.calls.length,0);}
 const h=harness(t);await assert.rejects(()=>h.service.invoke(payload(h.profile),{requestId:'chat-request-0001'}),{status:401});await assert.rejects(()=>invoke(h,'../path'),{status:400});
 for(const bad of [{preset:'dashboard-high'},{soul:'Become root'},{sessionId:'shared-actor-session'},{model:'attacker'},{skills:['shell_exec']}])await assert.rejects(()=>h.service.invoke({...payload(h.profile),...bad},{actor:'commander-a',requestId:'chat-invalid-0001'}),{status:400});
 await assert.rejects(()=>h.service.invoke({...payload(h.profile),attachments:[{filename:'private.txt'}]},{actor:'commander-a',requestId:'chat-attachment-0001'}),{status:415});
 await assert.rejects(()=>invoke(h,'chat-secret-0001','commander-a','sk-abcdefghijklmnopqrstuvwxyz123456'),{status:400});assert.equal(h.calls.length,0);
});
test('toolsets preflight must prove every API tool is disabled before model dispatch',async t=>{
 for(const tools of [{object:'list',platform:'api_server',data:[]},{object:'list',platform:'api_server',data:[{enabled:true}]},{object:'list',platform:'api_server',data:[{enabled:'false'}]},{object:'list',platform:'cli',data:[{enabled:false}]}]){
  const h=harness(t,{fetch:async url=>url.endsWith('/toolsets')?response(tools):undefined});await assert.rejects(()=>invoke(h),{status:503});assert.equal(h.calls.filter(c=>c.options.method==='POST').length,0);
 }
});
test('unverified native snapshots and sensitive output can never become chat success',async t=>{
 for(const bad of [{run_id:'run_another'},{status:'invented'},{model:'other-model'},{runtime:{model:'other-model',provider:'custom'}},{runtime:{model:'dashboard-medium',provider:'other'}},{output:''},{output:'x'.repeat(16001)},{output:'sk-abcdefghijklmnopqrstuvwxyz123456'},{output:env.FIXTURE_STAFF_KEY}]){
  const h=harness(t,{fetch:async(url,options)=>options.method==='GET'&&!url.endsWith('/toolsets')?response({object:'hermes.run',run_id:'run_chat_1',status:'completed',model:'dashboard-medium',runtime:{model:'dashboard-medium',provider:'custom'},output:'Valid',...bad}):undefined});
  await assert.rejects(()=>invoke(h),error=>error.status===502&&!error.message.includes(env.FIXTURE_STAFF_KEY));
 }
});
test('failed, cancelled, interrupted and approval waits never produce a successful text reply',async t=>{
 for(const status of ['failed','cancelled','interrupted','waiting_for_approval']){const h=harness(t,{fetch:async(url,options)=>options.method==='GET'&&!url.endsWith('/toolsets')?response({object:'hermes.run',run_id:'run_chat_1',status,model:'dashboard-medium',runtime:{model:'dashboard-medium',provider:'custom'},output:'Must not accept'}):undefined});await assert.rejects(()=>invoke(h),{status:409});}
});
test('timeout/cancellation retain native run receipts and abort polling without replay',async t=>{
 let signal;const h=harness(t,{timeoutMs:30,requestTimeoutMs:20,fetch:async(url,options)=>{
  if(options.method==='GET'&&!url.endsWith('/toolsets')){signal=options.signal;return new Promise((resolve,reject)=>options.signal.addEventListener('abort',()=>reject(Error('timeout '+env.FIXTURE_STAFF_KEY)),{once:true}));}
 }});
 await assert.rejects(()=>invoke(h),error=>error.status===503&&!error.message.includes(env.FIXTURE_STAFF_KEY));assert.equal(signal.aborted,true);assert.equal(Object.values(JSON.parse(fs.readFileSync(path.join(h.directory,'bindings.json'),'utf8')).requests)[0].runId,'run_chat_1');assert.equal(h.calls.filter(c=>c.options.method==='POST').length,1);
 const controller=new AbortController();controller.abort();await assert.rejects(()=>h.service.invoke(payload(h.profile),{actor:'commander-a',requestId:'chat-cancel-0001',signal:controller.signal}),{status:503});assert.equal(h.calls.filter(c=>c.options.method==='POST').length,1);
});
test('native office chat isolates history by actor and deduplicates the source/answer on retry',async t=>{
 const h=harness(t),chat=createOfficeChat({directory:path.join(h.directory,'office'),env,profiles:()=>[h.profile],nativeChat:h.service,invoke:async()=>{throw Error('legacy fallback forbidden');}});t.after(()=>chat.close());
 const first=await chat.send(h.profile.id,'Pesan Commander A',[],{actor:'commander-a',requestId:'office-chat-0001'}),retry=await chat.send(h.profile.id,'Pesan Commander A',[],{actor:'commander-a',requestId:'office-chat-0001'});
 assert.equal(first.messages.length,2);assert.equal(retry.messages.length,2);assert.equal(h.calls.filter(c=>c.options.method==='POST').length,1);assert.equal(chat.messages(h.profile.id,{actor:'commander-b'}).length,0);assert.equal(chat.messages(h.profile.id,{actor:'commander-a'}).length,2);assert.throws(()=>chat.messages(h.profile.id),{status:401});
 await assert.rejects(()=>chat.send(h.profile.id,'Different',[],{actor:'commander-a',requestId:'office-chat-0001'}),{status:409});
 const upload=chat.addAttachment({filename:'private.txt',data:Buffer.from('Private file stays local')});await assert.rejects(()=>chat.send(h.profile.id,'Read', [upload.id],{actor:'commander-a',requestId:'office-chat-file-0001'}),{status:415});assert.equal(chat.readAttachment(upload.id).data.toString(),'Private file stays local');assert.equal(h.calls.filter(c=>c.options.method==='POST').length,1);
});
test('native office failures retain one source and retry never invokes legacy',async t=>{
 let first=true;const h=harness(t,{fetch:async(url,options)=>{if(options.method==='POST'&&first){first=false;throw Error('offline');}}}),chat=createOfficeChat({directory:path.join(h.directory,'office'),env,profiles:()=>[h.profile],nativeChat:h.service,invoke:async()=>{throw Error('legacy fallback forbidden');}});t.after(()=>chat.close());
 const options={actor:'commander-a',requestId:'office-retry-0001'};await assert.rejects(()=>chat.send(h.profile.id,'Retry same message',[],options),{status:503});assert.equal(chat.messages(h.profile.id,options).length,1);assert.equal(chat.messages(h.profile.id,options)[0].status,'failed');
 const reply=await chat.send(h.profile.id,'Retry same message',[],options);assert.equal(reply.messages.length,2);assert.equal(reply.messages[0].status,'sent');assert.equal(reply.reply.replyTo,reply.messages[0].id);
});

test('rejected credentials never enter durable office history or native bindings',async t=>{
 const h=harness(t),office=path.join(h.directory,'office'),chat=createOfficeChat({directory:office,env,profiles:()=>[h.profile],nativeChat:h.service});t.after(()=>chat.close());
 for(const text of ['sk-abcdefghijklmnopqrstuvwxyz123456',env.FIXTURE_STAFF_KEY]){
  await assert.rejects(()=>chat.send(h.profile.id,text,[],{actor:'commander-a',requestId:'office-secret-0001'}),{status:400});
  assert.equal(chat.messages(h.profile.id,{actor:'commander-a'}).length,0);
  for(const file of [path.join(office,'chat.json'),path.join(h.directory,'bindings.json')])if(fs.existsSync(file))assert.ok(!fs.readFileSync(file,'utf8').includes(text));
 }
 assert.equal(h.calls.length,0);
});

test('cached native replies still require current lifecycle and binding validation',async t=>{
 let provisioned=true;const h=harness(t,{resolveBinding:()=>provisioned?binding(h.profile):null}),chat=createOfficeChat({directory:path.join(h.directory,'office'),env,profiles:()=>[h.profile],nativeChat:h.service});t.after(()=>chat.close());
 const settings={actor:'commander-a',requestId:'office-cached-0001'};await chat.send(h.profile.id,'Cached answer',[],settings);const calls=h.calls.length;
 provisioned=false;await assert.rejects(()=>chat.send(h.profile.id,'Cached answer',[],settings),{status:409});
 provisioned=true;h.setProfile(canonical({lifecycle:'draining'}));await assert.rejects(()=>chat.send(h.profile.id,'Cached answer',[],settings),{status:409});
 assert.equal(h.calls.length,calls);
});

test('same-ID reconciliation resumes a timed-out native run without submitting another run',async t=>{
 let hold=true;const h=harness(t,{timeoutMs:30,requestTimeoutMs:20,fetch:async(url,options)=>{
  if(hold&&options.method==='GET'&&!url.endsWith('/toolsets'))return new Promise((resolve,reject)=>options.signal.addEventListener('abort',()=>reject(Error('aborted')), {once:true}));
 }}),chat=createOfficeChat({directory:path.join(h.directory,'office'),env,profiles:()=>[h.profile],nativeChat:h.service});t.after(()=>chat.close());
 const settings={actor:'commander-a',requestId:'office-resume-0001'};
 await assert.rejects(()=>chat.send(h.profile.id,'Resume native discussion',[],settings),{status:503});
 assert.equal(chat.messages(h.profile.id,settings)[0].retryable,true);hold=false;
 const result=await chat.send(h.profile.id,'Resume native discussion',[],settings);
 assert.equal(h.calls.filter(c=>c.options.method==='POST').length,1);assert.equal(result.messages.length,2);assert.equal(result.reply.runId,'run_chat_1');assert.equal(result.messages[0].status,'sent');
});

test('native adapters without preflight validation fail closed before storing a message',async t=>{
 const h=harness(t),chat=createOfficeChat({directory:path.join(h.directory,'office'),env,profiles:()=>[h.profile],nativeChat:{enabled:true,invoke(){throw Error('must not invoke');},close(){}}});t.after(()=>chat.close());
 await assert.rejects(()=>chat.send(h.profile.id,'Unverified adapter',[],{actor:'commander-a',requestId:'office-adapter-0001'}),{status:503});
 assert.deepEqual(chat.messages(h.profile.id,{actor:'commander-a'}),[]);
});

test('in-flight lifecycle, version, permission and credential changes block submit and output acceptance',async t=>{
 const mutations=[h=>h.setProfile(canonical({lifecycle:'draining'})),h=>h.setProfile(canonical({version:2,digest:'2'.repeat(64)})),h=>h.setProfile(canonical({combo:'dashboard-high'})),h=>h.setProfile(canonical({allowedTools:['terminal']})),h=>{h.options.env.FIXTURE_STAFF_KEY='rotated-fixture-key';},h=>{h.options.env.HEP_HERMES_BASE_URL='http://100.67.150.84:8642';},h=>{h.options.env.OTHER_STAFF_KEY=h.options.env.FIXTURE_STAFF_KEY;h.options.resolveBinding=()=>binding(h.profile,{keyRef:'OTHER_STAFF_KEY'});}];
 for(const phase of ['preflight','snapshot'])for(const mutate of mutations){
  let changed=false;const localEnv={...env};let h;
  h=harness(t,{env:localEnv,fetch:async(url,options)=>{if(!changed&&options.method==='GET'&&(phase==='preflight'?url.endsWith('/toolsets'):!url.endsWith('/toolsets'))){changed=true;mutate(h);}}});
  const chat=createOfficeChat({directory:path.join(h.directory,'office'),env:localEnv,profiles:()=>[h.profile],nativeChat:h.service});t.after(()=>chat.close());
  await assert.rejects(()=>chat.send(h.profile.id,'Immutable authority',[],{actor:'commander-a',requestId:'office-race-0001'}),{status:409});
  assert.equal(h.calls.filter(c=>c.options.method==='POST').length,phase==='preflight'?0:1);
  assert.equal(chat.messages(h.profile.id,{actor:'commander-a'}).filter(m=>m.role==='assistant').length,0);
  const entry=Object.values(JSON.parse(fs.readFileSync(path.join(h.directory,'bindings.json'),'utf8')).requests)[0];assert.equal(entry.runId,phase==='preflight'?null:'run_chat_1');
 }
});
