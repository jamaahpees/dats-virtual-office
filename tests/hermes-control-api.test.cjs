'use strict';
const test=require('node:test'),assert=require('node:assert/strict'),http=require('node:http'),fs=require('node:fs'),os=require('node:os'),path=require('node:path');
const {createHepControlApi}=require('../scripts/hermes-control-api.cjs');
async function fixture(t,directory,options={}){
 directory=directory||fs.mkdtempSync(path.join(os.tmpdir(),'hep-control-'));let user='commander',valid=true;
 const api=createHepControlApi({directory,...options,authorize(req,{mutating}){if(!valid||req.headers.authorization!=='fixture')throw Object.assign(Error('Login required'),{status:401});if(mutating&&req.headers['x-dats-csrf']!=='fixture')throw Object.assign(Error('CSRF'),{status:403});return {user};}});
 const server=http.createServer((req,res)=>api.handle(req,res));await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));const origin='http://127.0.0.1:'+server.address().port;
 const close=async()=>{api.close();server.closeAllConnections();await new Promise(resolve=>server.close(resolve));};
 t.after(async()=>{await close();fs.rmSync(directory,{recursive:true,force:true});});
 async function request(route,{method='GET',body,headers={}}={}){const r=await fetch(origin+'/api/office/hep/'+route,{method,headers:{authorization:'fixture',origin,'content-type':'application/json','x-dats-csrf':'fixture',...headers},...(body===undefined?{}:{body:JSON.stringify(body)})});return {status:r.status,data:await r.json()};}
 return {api,request,directory,close,setUser:value=>user=value,setValid:value=>valid=value};
}

test('migration diagnostics only peek runtime and never initialize legacy dispatch',async t=>{
 let calls=0;const f=await fixture(t,undefined,{operationalRuntime:()=>{calls++;throw Error('Must not initialize');},peekOperationalRuntime:()=>null});
 const response=await f.request('migration');assert.equal(response.status,200);assert.equal(calls,0);assert.equal(response.data.taskCount,null);assert.equal(response.data.historyDigest,null);assert.equal(response.data.dispatchAllowed,false);assert(response.data.blockers.includes('legacy-runtime-not-initialized'));
});

test('migration diagnostics preserve existing snapshot and fail closed without a passive accessor',async t=>{
 let calls=0;const runtime={snapshot:()=>({tasks:[{id:'queued-fixture',status:'queued'}]}),migrationStatus:()=>({owner:'legacy-dats',frozen:true,activeWorkers:1,oracleBusy:false,planning:0,nativeCutoverComplete:false})};
 const f=await fixture(t,undefined,{operationalRuntime:()=>{calls++;return runtime;},peekOperationalRuntime:()=>runtime});
 const response=await f.request('migration');assert.equal(response.status,200);assert.equal(response.data.taskCount,1);assert.match(response.data.historyDigest,/^[a-f0-9]{64}$/);assert(response.data.blockers.includes('legacy-work-still-in-flight'));assert(!response.data.blockers.includes('legacy-scheduler-not-frozen'));assert.equal(calls,0);
 const unavailable=await fixture(t,undefined,{operationalRuntime:()=>{calls++;return runtime;}});assert.equal((await unavailable.request('migration')).status,503);assert.equal(calls,0);
});
test('HEP extension denies absent auth/CSRF, forged actor and unconfigured project before effects',async t=>{
 const f=await fixture(t);
 assert.equal((await f.request('status',{headers:{authorization:''}})).status,401);
 assert.equal(fs.existsSync(path.join(f.directory,'policy.sqlite')),false);
 assert.equal((await f.request('decisions',{method:'POST',body:{projectId:'development',text:'Plan'},headers:{'x-dats-csrf':'wrong'}})).status,403);
 assert.equal((await f.request('decisions',{method:'POST',body:{projectId:'development',text:'Plan',actor:'oracle'}})).status,400);
 assert.equal((await f.request('decisions',{method:'POST',body:{projectId:'production',text:'Plan'}})).status,403);
 assert.equal((await f.request('status')).data.nativeLifecycleActive,false);
});
test('decision HTTP flow captures trusted Commander messages, revisions and no-effect spec across reload',async t=>{
 const f=await fixture(t),created=await f.request('decisions',{method:'POST',body:{projectId:'development',text:'Inspect only; no deploy.'}});
 assert.equal(created.status,201);assert.equal(created.data.owner,'commander');assert.equal(created.data.executable,false);const id=created.data.planId;
 const questions=await f.request('decisions/'+id+'/questions',{method:'POST',body:{expectedRevision:1,rows:[{id:'target',question:'Target?',depends_on:[],category:'target',critical:true,consequence:'Wrong target'}]}});assert.equal(questions.status,200);
 assert.equal((await f.request('decisions/'+id+'/answer',{method:'POST',body:{expectedRevision:1,questionId:'target',answer:'Development'}})).status,409);
 const answer=await f.request('decisions/'+id+'/answer',{method:'POST',body:{expectedRevision:2,questionId:'target',answer:'Development'}});assert.equal(answer.status,200);assert.equal(answer.data.questions[0].status,'settled');
 const spec=await f.request('decisions/'+id+'/synthesize',{method:'POST',body:{expectedRevision:3,goal:'Inspect only',tickets:[{id:'inspect',depends_on:[],instruction:'Read manifest and report gaps',acceptance:['Hash source manifest'],worker:'analyst',reviewer:'ceo',maxRetries:1,decisionRefs:['target']}]}});assert.equal(spec.status,200);assert.equal(spec.data.executable,false);
 f.setUser('another');assert.equal((await f.request('decisions/'+id)).status,403);f.setUser('commander');
 const persisted=JSON.parse(fs.readFileSync(path.join(f.directory,'plan-'+id+'.json'),'utf8'));assert.equal(persisted.state.owner,'commander');
 await f.close();const second=createHepControlApi({directory:f.directory,authorize:()=>({user:'commander'})});
 try{let status,result;await second.handle({url:'/api/office/hep/decisions/'+id,method:'GET',headers:{}},{writeHead(code){status=code;},end(text){result=JSON.parse(text);}});assert.equal(status,200);assert.equal(result.questions[0].status,'settled');}finally{second.close();}
});
test('artifact HTTP writes consume trusted policy receipt and scoped stop prevents further effects',async t=>{
 const f=await fixture(t),payload={projectId:'development',text:'Verified local evidence',mime:'text/plain',classification:'internal',refs:{requestId:'request-1'}};
 const created=await f.request('artifacts',{method:'POST',body:payload});assert.equal(created.status,201);assert.equal(created.data.policyReceipt.authorized,true);assert.equal(created.data.policyReceipt.risk,'low');
 assert.equal((await f.request('artifacts/'+created.data.artifact.id)).status,200);
 assert.equal((await f.request('artifacts?project=development')).data.artifacts.length,1);
 assert.equal((await f.request('policy/stop',{method:'POST',body:{scope:'project',id:'development'}})).data.nativeProcessesStopped,false);
 assert.equal((await f.request('artifacts',{method:'POST',body:payload})).status,423);
 assert.equal((await f.request('policy/resume',{method:'POST',body:{scope:'project',id:'development'}})).status,200);
 assert.equal((await f.request('artifacts',{method:'POST',body:{...payload,text:'api_key = should-never-be-persisted'}})).status,422);
 const status=(await f.request('status')).data;assert.equal(status.policy.activeLeases.length,0);assert(status.policy.audit.some(e=>e.event==='effect'));
 assert.equal((await f.request('artifacts?project=production')).status,403);
});

// Deterministic transport harness: pause the async request body after its first chunk,
// so assertions cover the actual auth/body-await boundary without timing sleeps.
function delayedBody(api,route,input){
 let enter,release,status,data;const entered=new Promise(resolve=>enter=resolve),gate=new Promise(resolve=>release=resolve),bytes=Buffer.from(JSON.stringify(input)),split=Math.max(1,Math.floor(bytes.length/2));
 const req={url:'/api/office/hep/'+route,method:'POST',headers:{host:'fixture',origin:'http://fixture',authorization:'fixture','content-type':'application/json','x-dats-csrf':'fixture'},async *[Symbol.asyncIterator](){yield bytes.subarray(0,split);enter();await gate;yield bytes.subarray(split);}};
 const done=api.handle(req,{writeHead(code){status=code;},end(text){data=JSON.parse(text);}}).then(()=>({status,data}));
 return {entered,release,done};
}
async function directGet(api,route='status'){let status,data;await api.handle({url:'/api/office/hep/'+route,method:'GET',headers:{}},{writeHead(code){status=code;},end(text){data=JSON.parse(text);}});return {status,data};}

test('delayed concurrent decision bodies bind CAS after read: one success and one conflict',async t=>{
 const f=await fixture(t),created=await f.request('decisions',{method:'POST',body:{projectId:'development',text:'Local plan only'}}),id=created.data.planId;
 const row=n=>({id:n,question:'Target?',depends_on:[],category:'target',critical:true,consequence:'Wrong target'});
 const a=delayedBody(f.api,'decisions/'+id+'/questions',{expectedRevision:1,rows:[row('first')]}),b=delayedBody(f.api,'decisions/'+id+'/questions',{expectedRevision:1,rows:[row('second')]});
 await Promise.all([a.entered,b.entered]);a.release();b.release();const responses=await Promise.all([a.done,b.done]);assert.deepEqual(responses.map(r=>r.status).sort(),[200,409]);
 const after=await f.request('decisions/'+id);assert.equal(after.data.revision,2);assert.equal(after.data.questions.length,1);
 const persisted=JSON.parse(fs.readFileSync(path.join(f.directory,'plan-'+id+'.json'),'utf8'));assert.equal(persisted.state.revision,2);assert.equal(persisted.state.questions.length,1);
});

test('revoking auth while a body is being read rejects the mutation without a planning record',async t=>{
 const f=await fixture(t),pending=delayedBody(f.api,'decisions',{projectId:'development',text:'Must not be persisted'});
 await pending.entered;f.setValid(false);pending.release();const result=await pending.done;assert.equal(result.status,401);assert.equal(fs.readdirSync(f.directory).filter(n=>/^plan-.*\.json$/.test(n)).length,0);
 f.setValid(true);const after=await f.request('status');assert.equal(after.data.planningRecords,0);assert.equal(after.data.policy.audit.length,0);
});

test('changing authenticated actor during body read rejects cross-session planning',async t=>{
 const f=await fixture(t),pending=delayedBody(f.api,'decisions',{projectId:'development',text:'Owner must stay bound'});
 await pending.entered;f.setUser('another');pending.release();assert.equal((await pending.done).status,403);assert.equal(fs.readdirSync(f.directory).filter(n=>/^plan-.*\.json$/.test(n)).length,0);
});

test('single writer lock rejects another API owner and its close preserves the active lock',async t=>{
 const f=await fixture(t);assert.equal((await f.request('status')).status,200);const lockFile=path.join(f.directory,'extension.lock'),original=fs.readFileSync(lockFile,'utf8');
 const other=createHepControlApi({directory:f.directory,authorize:()=>({user:'commander'})});assert.equal((await directGet(other)).status,503);other.close();assert.equal(fs.readFileSync(lockFile,'utf8'),original);assert.equal((await f.request('status')).status,200);
 await f.close();assert.equal(fs.existsSync(lockFile),false);const next=createHepControlApi({directory:f.directory,authorize:()=>({user:'commander'})});try{assert.equal((await directGet(next)).status,200);assert.notEqual(fs.readFileSync(lockFile,'utf8'),original);}finally{next.close();}
});

test('JSON role, human and snapshot fields cannot create or replace trusted decisions',async t=>{
 const f=await fixture(t),forgeries=[{role:'commander'},{human:true},{snapshot:{owner:'commander',revision:99,executable:true}},{actor:{id:'commander',role:'commander'}},{messageResolver:{trusted:true}}];
 for(const forged of forgeries)assert.equal((await f.request('decisions',{method:'POST',body:{projectId:'development',text:'Planning only',...forged}})).status,400);
 assert.equal((await f.request('status')).data.planningRecords,0);
 const created=await f.request('decisions',{method:'POST',body:{projectId:'development',text:'Planning only'}}),id=created.data.planId,row={id:'target',question:'Target?',depends_on:[],category:'target',critical:true,consequence:'Wrong target'};
 for(const forged of forgeries)assert.equal((await f.request('decisions/'+id+'/questions',{method:'POST',body:{rows:[row],expectedRevision:1,...forged}})).status,400);
 assert.equal((await f.request('decisions/'+id+'/questions',{method:'POST',body:{rows:[row],expectedRevision:1}})).status,200);
 for(const forged of [...forgeries,{messageId:'invented-message'},{answer_kind:'commander_explicit'}])assert.equal((await f.request('decisions/'+id+'/answer',{method:'POST',body:{questionId:'target',answer:'Deploy everything',expectedRevision:2,...forged}})).status,400);
 const after=await f.request('decisions/'+id);assert.equal(after.data.revision,2);assert.equal(after.data.questions[0].answer,null);assert.equal(after.data.executable,false);const persisted=JSON.parse(fs.readFileSync(path.join(f.directory,'plan-'+id+'.json'),'utf8'));assert.equal(Object.keys(persisted.messages).length,1);
});
