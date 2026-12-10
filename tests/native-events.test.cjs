'use strict';
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),os=require('node:os'),path=require('node:path');
const {EventEmitter}=require('node:events');
let createNativeEvents;try{({createNativeEvents}=require('../scripts/hermes-native-events.cjs'));}catch(error){if(error.code!=='MODULE_NOT_FOUND')throw error;}
const {createNativeAdvisory,createNativeRunClient}=require('../scripts/hermes-native-advisory.cjs');
const env={HEP_NATIVE_ADVISORY:'true',HEP_HERMES_BASE_URL:'http://127.0.0.1:8642',HEP_HERMES_CEO_KEY_REF:'CEO_EVENT_KEY',CEO_EVENT_KEY:'fixture-ceo-event-key'};
const event=(type,payload={})=>'data: '+JSON.stringify({event:type,...payload})+'\n\n';
function stream(){let controller,cancelled=false;const body=new ReadableStream({start(value){controller=value;},cancel(){cancelled=true;}});return {body,push(value){controller.enqueue(typeof value==='string'?Buffer.from(value):value);},end(){controller.close();},get cancelled(){return cancelled;}};}
const response=body=>new Response(body,{headers:{'Content-Type':'text/event-stream; charset=utf-8'}});
function harness(t,extra={}){const source=stream(),calls=[];const projection=createNativeEvents({open:async(id,options)=>{calls.push({id,options});return response(source.body);},...extra});t.after(()=>projection.close());return {projection,source,calls};}
const turn=()=>new Promise(resolve=>setImmediate(resolve));

test('event projection is available as an explicit transport module',()=>{assert.equal(typeof createNativeEvents,'function');});

test('split UTF8/CRLF/multiline SSE is projected to deduplicated allowlisted types only',async t=>{
 const h=harness(t),pending=h.projection.read('run_split');await turn();
 const bytes=Buffer.from(': keepalive\r\n\r\nevent: ignored\r\ndata: {"event":"tool.started",\r\ndata: "private":"café-secret"}\r\n\r\n'+event('message.delta',{delta:'private text'})+event('reasoning.available',{reasoning:'private reasoning'})+event('tool.started',{private:'café-secret'})+event('run.completed',{output:'private output',api_key:'private-key'}));
 for(let i=0;i<bytes.length;i++)h.source.push(bytes.subarray(i,i+1));
 await pending;await turn();const batch=await h.projection.read('run_split');
 assert.deepEqual(batch.events,[{sequence:1,type:'tool.started'},{sequence:2,type:'run.completed'}]);
 assert.match(batch.cursor,/^[a-f0-9]{24}:2$/);assert.equal(batch.reconcile,true);
 assert.ok(!JSON.stringify(batch).includes('private'));assert.ok(!JSON.stringify(batch).includes('café'));
 assert.equal(h.calls.length,1);
});

test('one reader serves concurrent consumers; cursor deltas and gaps are request-bound',async t=>{
 const h=harness(t,{limits:{buffer:2,batchWaitMs:5}});
 const [first,second]=await Promise.all([h.projection.read('run_cursor'),h.projection.read('run_cursor')]);assert.equal(h.calls.length,1);assert.equal(first.cursor,second.cursor);
 h.source.push(event('tool.started',{n:1})+event('tool.completed',{n:2}));await turn();
 const next=await h.projection.read('run_cursor',first.cursor);assert.equal(next.reconcile,false);assert.equal(next.events.length,2);
 h.source.push(event('subagent.start',{n:3})+event('subagent.complete',{n:4}));await turn();
 const gap=await h.projection.read('run_cursor',first.cursor);assert.equal(gap.reconcile,true);assert.deepEqual(gap.events.map(x=>x.sequence),[3,4]);
 const other=stream(),separate=createNativeEvents({open:async()=>response(other.body),limits:{batchWaitMs:1}});t.after(()=>separate.close());
 assert.equal((await separate.read('run_other',next.cursor)).reconcile,true);
 assert.equal((await h.projection.read('run_cursor',next.cursor.replace(/:\d+$/,':999'))).reconcile,true);
});

test('malformed cursors and invalid run IDs are rejected before opening upstream',async t=>{
 const h=harness(t);
 for(const cursor of ['', 'wrong', 'a'.repeat(24)+':-1','a'.repeat(24)+':9007199254740992','a'.repeat(24)+':01', ['a'.repeat(24)+':0']])await assert.rejects(()=>h.projection.read('run_valid',cursor),{status:400});
 await assert.rejects(()=>h.projection.read('../run_bad'),{status:502});assert.equal(h.calls.length,0);
});

test('bounded frames, cumulative bytes, malformed JSON and transport errors reconcile without leaking errors',async t=>{
 for(const [text,limits] of [['data: '+ 'x'.repeat(100)+'\n\n',{frameBytes:64}],[': heartbeat\n\n'.repeat(20),{totalBytes:64}],['data: {bad json}\n\n',{}]]){
  const h=harness(t,{limits:{batchWaitMs:5,...limits}});const pending=h.projection.read('run_bound');await turn();h.source.push(text);const batch=await pending;
  assert.equal(batch.reconcile,true);assert.deepEqual(batch.events,[]);assert.equal(h.source.cancelled,true);
  assert.equal((await h.projection.read('run_bound',batch.cursor)).reconcile,true);assert.equal(h.calls.length,1);
 }
 const h=harness(t,{open:async()=>{throw Error('private upstream detail');}});
 await assert.rejects(()=>h.projection.read('run_failed'),error=>error.status===503&&!error.message.includes('private'));
});

test('pending opens count toward capacity and close aborts stalled opens/readers',async t=>{
 const signals=[];const h=harness(t,{limits:{active:2},open:async(id,{signal})=>{signals.push(signal);return new Promise(()=>{});}});
 const pending=[h.projection.read('run_pending1'),h.projection.read('run_pending2')];
 await assert.rejects(()=>h.projection.read('run_pending3'),{status:429});assert.equal(signals.length,2);
 h.projection.close();for(const result of await Promise.allSettled(pending))assert.equal(result.status,'rejected');assert.ok(signals.every(signal=>signal.aborted));
 const reader=harness(t,{limits:{batchWaitMs:1}});await reader.projection.read('run_reader');reader.projection.close();await turn();assert.equal(reader.source.cancelled,true);
});

test('consumer cancellation does not poison a shared reader; idle and lifetime timers do abort it',async t=>{
 const h=harness(t,{limits:{batchWaitMs:30}}),abort=new AbortController();
 const cancelled=h.projection.read('run_shared',undefined,{signal:abort.signal}),other=h.projection.read('run_shared');abort.abort();
 await assert.rejects(()=>cancelled);h.source.push(event('approval.request',{secret:'private'}));const batch=await other;
 assert.equal(batch.events[0].type,'approval.request');assert.equal(h.calls.length,1);assert.equal(h.source.cancelled,false);
 for(const limits of [{consumerIdleMs:10},{readIdleMs:10},{lifetimeMs:10}]){
  const idle=harness(t,{limits:{batchWaitMs:1,...limits}});const initial=await idle.projection.read('run_idle');await new Promise(resolve=>setTimeout(resolve,25));
  assert.equal(idle.source.cancelled,true);assert.equal((await idle.projection.read('run_idle',initial.cursor)).reconcile,true);assert.equal(idle.calls.length,1);
 }
});

test('native SSE transport fixes CEO profile/key/origin and only performs GET',async()=>{
 const calls=[],client=createNativeRunClient({env,fetch:async(url,options)=>{calls.push({url,options});return response('');}});
 const controller=new AbortController();await client.events('run_transport',{signal:controller.signal});
 assert.equal(calls[0].url,'http://127.0.0.1:8642/p/dats-ceo/v1/runs/run_transport/events');assert.equal(calls[0].options.method,'GET');
 assert.equal(calls[0].options.headers.Authorization,'Bearer '+env.CEO_EVENT_KEY);assert.equal(calls[0].options.headers.Accept,'text/event-stream');assert.equal(calls[0].options.redirect,'error');
 await assert.rejects(()=>client.events('run_transport/../../other',{signal:controller.signal}),{status:502});assert.equal(calls.length,1);
});

test('advisory events enforce auth/owner/method and remain separate from canonical completion',async t=>{
 const directory=fs.mkdtempSync(path.join(os.tmpdir(),'dats-native-events-'));let actor=null,opens=0;
 const source=stream(),client={configured:true,submit:async()=>({run_id:'run_owner',status:'started'}),status:async()=>({object:'hermes.run',run_id:'run_owner',model:'dashboard-ceo-oracle',status:'running'}),events:async()=>{opens++;return response(source.body);}};
 const service=createNativeAdvisory({directory,env,client,profile:()=>({enabled:true,version:1}),authorize:()=>{if(!actor)throw Object.assign(Error('Login'),{status:401});return {user:actor};},eventOptions:{limits:{batchWaitMs:1}}});
 t.after(()=>{service.close();fs.rmSync(directory,{recursive:true,force:true});});
 const submitted=await service.submit('commander','event-request-01','Advisory');assert.equal(submitted.eventsAvailable,true);
 async function invoke(method,headers={},url='/api/office/hermes/discussions/event-request-01/events'){
  const req=new EventEmitter();Object.assign(req,{method,url,headers:{host:'127.0.0.1:12801',...headers}});const res=new EventEmitter();Object.assign(res,{writeHead(status){this.status=status;},end(value){this.body=JSON.parse(value);this.writableEnded=true;}});assert.equal(await service.handle(req,res),true);return res;
 }
 assert.equal((await invoke('GET')).status,401);actor='other';assert.equal((await invoke('GET')).status,404);assert.equal(opens,0);
 actor='commander';assert.equal((await invoke('POST')).status,405);assert.equal((await invoke('GET',{},'/api/office/hermes/discussions/event-request-01/events?run=other')).status,400);
 const batch=await invoke('GET');assert.equal(batch.status,200);assert.deepEqual(Object.keys(batch.body).sort(),['cursor','events','reconcile','requestId','runId']);
 source.push(event('run.completed',{output:'Never accepted from events'}));await turn();
 assert.equal((await invoke('GET',{'x-dats-event-cursor':batch.body.cursor})).body.events[0].type,'run.completed');
 const snapshot=await service.get('commander','event-request-01');assert.equal(snapshot.status,'running');assert.equal(snapshot.reply,undefined);assert.equal(snapshot.eventsAvailable,true);
});

test('optional run IDs reject foreign events and dedup fingerprints roll within their bound',async t=>{
 const h=harness(t,{limits:{dedup:2,batchWaitMs:1}});await h.projection.read('run_dedup');
 h.source.push(event('tool.started',{run_id:'run_other',n:0})+event('tool.started',{run_id:'run_dedup',n:1})+event('tool.completed',{n:2})+event('tool.started',{run_id:'run_dedup',n:1}));await turn();
 const first=await h.projection.read('run_dedup');assert.equal(first.reconcile,true);assert.deepEqual(first.events.map(x=>x.sequence),[1,2]);
 h.source.push(event('subagent.start',{n:3})+event('tool.started',{run_id:'run_dedup',n:1}));await turn();
 const next=await h.projection.read('run_dedup',first.cursor);assert.deepEqual(next.events,[{sequence:3,type:'subagent.start'},{sequence:4,type:'tool.started'}]);
 assert.equal(JSON.stringify(next).includes('run_other'),false);
});

test('normal EOF, expired native404 and evicted entries never reconnect consumptive queues',async t=>{
 const sources=new Map(),calls=[];const h=harness(t,{limits:{entries:1,tombstones:3,batchWaitMs:1},open:async id=>{calls.push(id);const source=stream();sources.set(id,source);return response(source.body);}});
 const first=await h.projection.read('run_first');sources.get('run_first').end();await turn();
 assert.equal((await h.projection.read('run_first',first.cursor)).reconcile,true);
 await h.projection.read('run_second');sources.get('run_second').end();await turn();
 const old=await h.projection.read('run_first',first.cursor);assert.deepEqual(old.events,[]);assert.equal(old.reconcile,true);assert.deepEqual(calls,['run_first','run_second']);
 await h.projection.read('run_third');sources.get('run_third').end();await turn();await assert.rejects(()=>h.projection.read('run_fourth'),{status:429});
 const expired=stream(),gone=harness(t,{open:async()=>new Response(expired.body,{status:404,headers:{'Content-Type':'application/json'}})});
 const batch=await gone.projection.read('run_expired');assert.equal(batch.reconcile,true);assert.deepEqual(batch.events,[]);assert.equal(expired.cancelled,true);
 assert.equal((await gone.projection.read('run_expired',batch.cursor)).reconcile,true);
});

test('wrong content types/auth errors cancel upstream bodies; late opens after close are cancelled',async t=>{
 for(const [status,contentType] of [[200,'application/json'],[401,'text/event-stream'],[500,'text/event-stream']]){
  const source=stream(),h=harness(t,{open:async()=>new Response(source.body,{status,headers:{'Content-Type':contentType}})});
  await assert.rejects(()=>h.projection.read('run_rejected'),{status:503});assert.equal(source.cancelled,true);
 }
 let release;const deferred=new Promise(resolve=>{release=resolve;});const source=stream(),h=harness(t,{open:()=>deferred});
 const pending=h.projection.read('run_late');h.projection.close();await assert.rejects(()=>pending,{status:503});
 release(response(source.body));await turn();assert.equal(source.cancelled,true);
});

test('connection timeout settles even when upstream ignores abort and production hard limits cannot increase',async t=>{
 const h=harness(t,{limits:{connectMs:5},open:()=>new Promise(()=>{})});
 const pending=h.projection.read('run_connection');const keepAlive=setTimeout(()=>{},30);
 try{await assert.rejects(()=>pending,{status:503});}finally{clearTimeout(keepAlive);}
 for(const limits of [{buffer:65},{dedup:257},{active:33},{frameBytes:65537},{totalBytes:1048577},{lifetimeMs:60001}])assert.throws(()=>createNativeEvents({open:()=>{},limits}));
});

test('a disconnected HTTP batch sends no late response and leaves the shared reader usable',async t=>{
 const directory=fs.mkdtempSync(path.join(os.tmpdir(),'dats-native-event-disconnect-')),source=stream();let writes=0,opens=0;
 const client={configured:true,submit:async()=>({run_id:'run_disconnect',status:'started'}),events:async()=>{opens++;return response(source.body);}};
 const service=createNativeAdvisory({directory,env,client,profile:()=>({enabled:true,version:1}),authorize:()=>({user:'commander'}),eventOptions:{limits:{batchWaitMs:30}}});
 t.after(()=>{service.close();fs.rmSync(directory,{recursive:true,force:true});});await service.submit('commander','disconnect-request-01','Advisory');
 const req=new EventEmitter(),res=new EventEmitter();Object.assign(req,{method:'GET',url:'/api/office/hermes/discussions/disconnect-request-01/events',headers:{host:'127.0.0.1:12801'}});
 Object.assign(res,{writeHead(){writes++;},end(){writes++;}});
 const pending=service.handle(req,res);await turn();res.destroyed=true;res.emit('close');await pending;
 assert.equal(writes,0);assert.equal(source.cancelled,false);assert.equal(req.listenerCount('aborted'),0);assert.equal(res.listenerCount('close'),0);
 source.push(event('tool.started'));await turn();
 const next=new EventEmitter();Object.assign(next,{writeHead(status){this.status=status;},end(value){this.body=JSON.parse(value);}});await service.handle(req,next);
 assert.equal(next.status,200);assert.equal(next.body.events[0].type,'tool.started');assert.equal(opens,1);
});
