'use strict';
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {JSDOM}=require('jsdom'),root=path.resolve(__dirname,'../dist');
const config=JSON.parse(fs.readFileSync(path.join(root,'assets/office-config.json')));
const wait=()=>new Promise(resolve=>setTimeout(resolve,15));
async function fixture(t,upstream,saved,pointer,prepare){
 const dom=new JSDOM(fs.readFileSync(path.join(root,'index.html'),'utf8'),{url:'http://127.0.0.1:12801',runScripts:'outside-only'}),w=dom.window,d=w.document,calls=[];
 t.after(()=>{w.dispatchEvent(new w.Event('pagehide'));w.close();});
 w.scrollTo=()=>{};w.HTMLDialogElement.prototype.showModal=function(){this.open=true;};w.HTMLDialogElement.prototype.close=function(){this.open=false;};
 if(saved)w.localStorage.setItem('dats-office-v2',JSON.stringify(saved));if(pointer)w.localStorage.setItem('dats-native-discussion-v1',JSON.stringify(pointer));
 w.fetch=async(url,options={})=>{if(url==='assets/office-config.json')return {ok:true,json:async()=>config};if(url==='/api/auth/session')return {ok:false,status:401,json:async()=>({})};calls.push({url,options});return upstream(url,options);};
 if(prepare)prepare(w);
 w.eval(fs.readFileSync(path.join(root,'office-core.js'),'utf8'));w.eval(fs.readFileSync(path.join(root,'app.js'),'utf8')+';window.getCore=()=>core;viewer={updateDesk(){},resume(){},pause(){},camera(){},focusAgent(){},quality(){},activity(){return true}};');await wait();
 return {w,d,calls,core:w.getCore()};
}
const reply=(data,status=200)=>({ok:status<400,status,json:async()=>data});
function submit(h,text='Ide aman'){
 const form=h.d.querySelector('#ceo-discussion-form');h.d.querySelector('#ceo-discussion-message').value=text;return form.onsubmit({preventDefault(){},currentTarget:form});
}
test('native 202 polls real completion, links source once, escapes output and creates no task',async t=>{
 let requestId;const h=await fixture(t,async(url,options)=>{
  if(url==='/api/office/discussion'){requestId=options.headers['X-DATS-Request-ID'];return reply({requestId,status:'submitted'},202);}
  assert.equal(url,'/api/office/hermes/discussions/'+requestId);return reply({requestId,status:'completed',reply:'Native <img src=x>',model:'dashboard-ceo-oracle'});
 });
 const form=h.d.querySelector('#ceo-discussion-form');h.d.querySelector('#ceo-discussion-message').value='Ide aman';await form.onsubmit({preventDefault(){},currentTarget:form});
 assert.equal(h.core.s.chats.ceoDiscussion.filter(m=>m.source==='discussion-oracle').length,1);assert.equal(h.core.s.tasks.length,0);assert.equal(h.core.s.requests.length,0);assert.equal(h.d.querySelector('#ceo-discussion-thread img'),null);assert.equal(h.w.localStorage.getItem('dats-native-discussion-v1'),null);
});
test('stop remains pending until native cancellation; uncertain connections expose continue',async t=>{
 let requestId,resolvePoll;const h=await fixture(t,async(url,options)=>{
  if(url==='/api/office/discussion'){requestId=options.headers['X-DATS-Request-ID'];return reply({requestId,status:'submitted'},202);}
  if(url.endsWith('/stop'))return reply({requestId,status:'stopping'});
  return new Promise(resolve=>{resolvePoll=resolve;});
 });
 const form=h.d.querySelector('#ceo-discussion-form');h.d.querySelector('#ceo-discussion-message').value='Diskusi panjang';const pending=form.onsubmit({preventDefault(){},currentTarget:form});await wait();
 const stop=h.d.querySelector('#ceo-discussion-stop');assert.equal(stop.hidden,false);await stop.onclick();assert.ok(h.d.querySelector('#ceo-discussion-status').textContent.includes('Menghentikan'));assert.equal(h.core.s.chats.ceoDiscussion.length,1);
 resolvePoll(reply({requestId,status:'cancelled'}));await pending;assert.equal(h.core.s.chats.ceoDiscussion.filter(m=>m.source==='discussion-oracle').length,0);assert.equal(h.w.localStorage.getItem('dats-native-discussion-v1'),null);
});
test('reload reconciles a native request without submitting again or duplicating a sourced answer',async t=>{
 const seed=await fixture(t,async()=>{throw Error('unexpected');});const source=seed.core.ceoDiscussionRequest('Rencana diskusi');
 const pointer={requestId:'native-reconnect-0001',sourceId:source.id};
 const h=await fixture(t,async(url,options)=>{assert.equal(options.method,'GET');assert.equal(url,'/api/office/hermes/discussions/'+pointer.requestId);return reply({requestId:pointer.requestId,status:'completed',reply:'Hasil reconnect',model:'dashboard-ceo-oracle'});},seed.core.s,pointer);
 await wait();assert.equal(h.calls.length,1);assert.equal(h.core.s.chats.ceoDiscussion.filter(m=>m.source==='discussion-oracle').length,1);assert.equal(h.core.s.tasks.length,0);
});
test('network interruption preserves receipt and reconnects without a second submission',async t=>{
 let requestId,polls=0;const h=await fixture(t,async(url,options)=>{
  if(url==='/api/office/discussion'){requestId=options.headers['X-DATS-Request-ID'];return reply({requestId,status:'submitted'},202);}
  if(++polls===1)throw Error('offline');return reply({requestId,status:'completed',reply:'Hasil setelah koneksi pulih'});
 });
 await submit(h);const source=h.core.s.chats.ceoDiscussion[0];
 assert.equal(h.d.querySelector('#ceo-discussion-resume').hidden,false);assert.equal(h.core.s.chats.ceoDiscussion.length,1);
 assert.deepEqual(JSON.parse(h.w.localStorage.getItem('dats-native-discussion-v1')),{requestId,sourceId:source.id});
 await h.d.querySelector('#ceo-discussion-resume').onclick();
 assert.equal(h.calls.filter(c=>c.url==='/api/office/discussion').length,1);assert.equal(h.core.s.chats.ceoDiscussion[1].replyTo,source.id);
});
test('unknown submission recovery reuses the original prompt and request ID',async t=>{
 let requestId,submits=0;const h=await fixture(t,async(url,options)=>{
  if(url==='/api/office/discussion'){
   assert.equal(JSON.parse(options.body).prompt,'Topik immutable');
   if(++submits===1){requestId=options.headers['X-DATS-Request-ID'];throw Error('receipt lost');}
   assert.equal(options.headers['X-DATS-Request-ID'],requestId);return reply({requestId,status:'submitted'},202);
  }
  return reply({requestId,status:submits===1?'submission_unknown':'completed',reply:'Pulih'});
 });
 await submit(h,'Topik immutable');await h.d.querySelector('#ceo-discussion-resume').onclick();
 assert.equal(submits,2);assert.equal(h.core.s.chats.ceoDiscussion.length,2);assert.equal(h.core.s.tasks.length,0);
});
test('malformed native states retain receipt and never accept a reply as completed',async t=>{
 let requestId;const h=await fixture(t,async(url,options)=>{
  if(url==='/api/office/discussion'){requestId=options.headers['X-DATS-Request-ID'];return reply({requestId,status:'submitted'},202);}
  return reply({requestId,status:'invented',reply:'Must not be accepted'});
 });
 await submit(h);assert.equal(h.core.s.chats.ceoDiscussion.length,1);assert.ok(h.w.localStorage.getItem('dats-native-discussion-v1'));assert.equal(h.d.querySelector('#ceo-discussion-resume').hidden,false);
});
test('terminal failed and interrupted responses retain source history without a success reply',async t=>{
 for(const state of ['failed','interrupted']){
  let requestId;const h=await fixture(t,async(url,options)=>{
   if(url==='/api/office/discussion'){requestId=options.headers['X-DATS-Request-ID'];return reply({requestId,status:'submitted'},202);}
   return reply({requestId,status:state,reply:'Not a completed answer'});
  });
  await submit(h);assert.equal(h.core.s.chats.ceoDiscussion.filter(m=>m.source==='discussion-oracle').length,0);
  assert.equal(h.core.s.chats.ceoDiscussion[1].replyTo,h.core.s.chats.ceoDiscussion[0].id);assert.equal(h.w.localStorage.getItem('dats-native-discussion-v1'),null);
 }
});
test('an already saved source answer clears the stale pointer without polling or duplication',async t=>{
 const seed=await fixture(t,async()=>{throw Error('unexpected');}),source=seed.core.ceoDiscussionRequest('Sudah selesai');seed.core.ceoDiscussionReply('Jawaban','oracle',source.id);
 const h=await fixture(t,async()=>{throw Error('must not poll');},seed.core.s,{requestId:'saved-answer-0001',sourceId:source.id});
 assert.equal(h.calls.length,0);assert.equal(h.core.s.chats.ceoDiscussion.length,2);assert.equal(h.w.localStorage.getItem('dats-native-discussion-v1'),null);
});
test('pagehide aborts monitoring and ignores a late completion',async t=>{
 let requestId,resolvePoll,signal;const h=await fixture(t,async(url,options)=>{
  if(url==='/api/office/discussion'){requestId=options.headers['X-DATS-Request-ID'];return reply({requestId,status:'submitted'},202);}
  signal=options.signal;return new Promise(resolve=>{resolvePoll=resolve;});
 });
 const pending=submit(h);await wait();h.w.dispatchEvent(new h.w.Event('pagehide'));assert.equal(signal.aborted,true);
 resolvePoll(reply({requestId,status:'completed',reply:'Too late'}));await pending;
 assert.equal(h.core.s.chats.ceoDiscussion.length,1);assert.ok(h.w.localStorage.getItem('dats-native-discussion-v1'));
});
test('background reconnect completion preserves focus outside the closed CEO panel',async t=>{
 const seed=await fixture(t,async()=>{throw Error('unexpected');}),source=seed.core.ceoDiscussionRequest('Reconnect');let resolvePoll;
 const h=await fixture(t,()=>new Promise(resolve=>{resolvePoll=resolve;}),seed.core.s,{requestId:'focus-reconnect-01',sourceId:source.id});
 const other=h.d.querySelector('.ceo-launcher');other.focus();resolvePoll(reply({requestId:'focus-reconnect-01',status:'completed',reply:'Selesai'}));await wait();
 assert.equal(h.d.activeElement,other);
});
test('stop validates the bound request and aborts its fetch on pagehide',async t=>{
 let requestId,resolveStop,stopSignal;const h=await fixture(t,async(url,options)=>{
  if(url==='/api/office/discussion'){requestId=options.headers['X-DATS-Request-ID'];return reply({requestId,status:'submitted'},202);}
  if(url.endsWith('/stop')){stopSignal=options.signal;return new Promise(resolve=>{resolveStop=resolve;});}
  throw Error('offline');
 });
 await submit(h);const stopping=h.d.querySelector('#ceo-discussion-stop').onclick();await wait();
 assert.ok(stopSignal,'stop fetch must have a cancellation signal');h.w.dispatchEvent(new h.w.Event('pagehide'));assert.equal(stopSignal.aborted,true);
 resolveStop(reply({requestId,status:'stopping'}));await stopping;assert.equal(h.calls.length,3);assert.ok(h.w.localStorage.getItem('dats-native-discussion-v1'));
});
test('malformed stop acknowledgement is never displayed as native success',async t=>{
 let requestId;const h=await fixture(t,async(url,options)=>{
  if(url==='/api/office/discussion'){requestId=options.headers['X-DATS-Request-ID'];return reply({requestId,status:'submitted'},202);}
  if(url.endsWith('/stop'))return reply({requestId:'different-request',status:'stopping'});
  throw Error('offline');
 });
 await submit(h);await h.d.querySelector('#ceo-discussion-stop').onclick();
 assert.match(h.d.querySelector('#ceo-discussion-status').textContent,/Binding diskusi tidak cocok/);assert.equal(h.calls.length,3);assert.ok(h.w.localStorage.getItem('dats-native-discussion-v1'));
});
test('malformed snapshots and empty completed output keep recovery available',async t=>{
 for(const snapshot of [null,[],{requestId:'wrong-binding',status:'completed',reply:'Invalid'},{status:'completed',reply:'   '}]){
  let requestId;const h=await fixture(t,async(url,options)=>{
   if(url==='/api/office/discussion'){requestId=options.headers['X-DATS-Request-ID'];return reply({requestId,status:'submitted'},202);}
   return reply(snapshot&&!Array.isArray(snapshot)?{requestId,...snapshot}:snapshot);
  });
  await submit(h);assert.equal(h.core.s.chats.ceoDiscussion.length,1);assert.ok(h.w.localStorage.getItem('dats-native-discussion-v1'));assert.equal(h.d.querySelector('#ceo-discussion-resume').hidden,false);
 }
});
test('pagehide clears polling delay and deadline without another network request',async t=>{
 let requestId;const timers=new Map(),h=await fixture(t,async(url,options)=>{
  if(url==='/api/office/discussion'){requestId=options.headers['X-DATS-Request-ID'];return reply({requestId,status:'submitted'},202);}
  return reply({requestId,status:'running'});
 },undefined,undefined,w=>{
  const schedule=w.setTimeout.bind(w),cancel=w.clearTimeout.bind(w);
  w.setTimeout=(callback,delay,...args)=>{const id=schedule(()=>{timers.delete(id);callback(...args);},delay);if([1000,100000].includes(delay))timers.set(id,delay);return id;};
  w.clearTimeout=id=>{timers.delete(id);cancel(id);};
 });
 const pending=submit(h);await wait();assert.deepEqual([...timers.values()].sort((a,b)=>a-b),[1000,100000]);
 h.w.dispatchEvent(new h.w.Event('pagehide'));await pending;assert.equal(timers.size,0);assert.equal(h.calls.length,2);assert.equal(h.core.s.chats.ceoDiscussion.length,1);
});
test('repeated stop clicks send one request while acknowledgement is pending',async t=>{
 let requestId,resolveStop;const h=await fixture(t,async(url,options)=>{
  if(url==='/api/office/discussion'){requestId=options.headers['X-DATS-Request-ID'];return reply({requestId,status:'submitted'},202);}
  if(url.endsWith('/stop'))return new Promise(resolve=>{resolveStop=resolve;});
  throw Error('offline');
 });
 await submit(h);const stop=h.d.querySelector('#ceo-discussion-stop'),pending=stop.onclick();await stop.onclick();
 assert.equal(stop.disabled,true);assert.equal(h.calls.filter(c=>c.url.endsWith('/stop')).length,1);
 resolveStop(reply({requestId,status:'stopping'}));await pending;assert.equal(stop.disabled,false);assert.ok(h.w.localStorage.getItem('dats-native-discussion-v1'));
});
const epoch='a'.repeat(24),nextEpoch='b'.repeat(24),nativeRun='run_event_fixture';
function fastPoll(w){const schedule=w.setTimeout.bind(w);w.setTimeout=(callback,delay,...args)=>schedule(callback,delay===1000?0:delay,...args);}
test('advertised event progress is projected without accepting terminal or tool output',async t=>{
 let requestId,resolveSnapshot;const h=await fixture(t,async(url,options)=>{
  if(url==='/api/office/discussion'){requestId=options.headers['X-DATS-Request-ID'];return reply({requestId,runId:nativeRun,status:'submitted',eventsAvailable:true},202);}
  if(url.endsWith('/events'))return reply({requestId,runId:nativeRun,cursor:epoch+':3',reconcile:false,events:[{sequence:1,type:'tool.started'},{sequence:2,type:'tool.completed'},{sequence:3,type:'run.completed',reply:'Never accept event output'}]});
  return new Promise(resolve=>{resolveSnapshot=resolve;});
 });
 const pending=submit(h);await wait();assert.equal(h.calls.filter(c=>c.url.endsWith('/events')).length,1);
 assert.equal(h.core.s.chats.ceoDiscussion.length,1);assert.equal(h.core.s.tasks.length,0);assert.equal(h.core.s.requests.length,0);
 assert.match(h.d.querySelector('#ceo-discussion-status').textContent,/konfirmasi.*snapshot/i);assert.ok(!h.d.querySelector('#ceo-discussion-thread').textContent.includes('Never accept event output'));
 assert.equal(JSON.parse(h.w.localStorage.getItem('dats-native-discussion-v1')).cursor,epoch+':3');
 resolveSnapshot(reply({requestId,runId:nativeRun,status:'completed',reply:'Authoritative answer'}));await pending;
 assert.equal(h.core.s.chats.ceoDiscussion[1].text,'Authoritative answer');assert.equal(h.core.s.chats.ceoDiscussion[1].replyTo,h.core.s.chats.ceoDiscussion[0].id);
});
test('saved event cursor resumes the same request and duplicate sequences do not create messages',async t=>{
 let requestId,events=0,snapshots=0,resolveSnapshot;const h=await fixture(t,async(url,options)=>{
  if(url==='/api/office/discussion'){requestId=options.headers['X-DATS-Request-ID'];return reply({requestId,runId:nativeRun,status:'submitted',eventsAvailable:true},202);}
  if(url.endsWith('/events')){
   if(++events===1){assert.equal(options.headers['X-DATS-Event-Cursor'],undefined);return reply({requestId,runId:nativeRun,cursor:epoch+':1',reconcile:false,events:[{sequence:1,type:'tool.started'}]});}
   assert.equal(options.headers['X-DATS-Event-Cursor'],epoch+':1');return reply({requestId,runId:nativeRun,cursor:epoch+':2',reconcile:false,events:[{sequence:1,type:'tool.started'},{sequence:2,type:'subagent.start'}]});
  }
  if(++snapshots===1)throw Error('snapshot interrupted');
  if(snapshots===2)return reply({requestId,runId:nativeRun,status:'running',eventsAvailable:true});
  return new Promise(resolve=>{resolveSnapshot=resolve;});
 },undefined,undefined,fastPoll);
 await submit(h);assert.equal(JSON.parse(h.w.localStorage.getItem('dats-native-discussion-v1')).cursor,epoch+':1');
 const reconnect=h.d.querySelector('#ceo-discussion-resume').onclick();await wait();
 assert.equal(events,2);assert.equal(h.core.s.chats.ceoDiscussion.length,1);assert.equal(JSON.parse(h.w.localStorage.getItem('dats-native-discussion-v1')).cursor,epoch+':2');
 assert.match(h.d.querySelector('#ceo-discussion-status').textContent,/progres diskusi/i);
 resolveSnapshot(reply({requestId,runId:nativeRun,status:'completed',reply:'Reconciled'}));await reconnect;
 assert.equal(h.calls.filter(c=>c.url==='/api/office/discussion').length,1);assert.equal(h.core.s.chats.ceoDiscussion.length,2);
});
test('gateway epoch reset reconciles with a snapshot before any outcome',async t=>{
 const seed=await fixture(t,async()=>{throw Error('unexpected');}),source=seed.core.ceoDiscussionRequest('Restart gateway'),requestId='events-restart-0001';let snapshots=0,resolveSnapshot;
 const h=await fixture(t,async(url,options)=>{
  if(url.endsWith('/events')){assert.equal(options.headers['X-DATS-Event-Cursor'],epoch+':8');return reply({requestId,runId:nativeRun,cursor:nextEpoch+':2',reconcile:true,events:[{sequence:1,type:'tool.started'},{sequence:2,type:'run.completed'}]});}
  if(++snapshots===1)return reply({requestId,runId:nativeRun,status:'running',eventsAvailable:true});
  return new Promise(resolve=>{resolveSnapshot=resolve;});
 },seed.core.s,{requestId,sourceId:source.id,cursor:epoch+':8'},fastPoll);
 await wait();assert.equal(h.calls.filter(c=>c.url.endsWith('/events')).length,1);assert.equal(h.core.s.chats.ceoDiscussion.length,1);
 assert.equal(JSON.parse(h.w.localStorage.getItem('dats-native-discussion-v1')).cursor,nextEpoch+':2');assert.match(h.d.querySelector('#ceo-discussion-status').textContent,/menyelaraskan/i);
 resolveSnapshot(reply({requestId,runId:nativeRun,status:'cancelled'}));await wait();assert.equal(h.core.s.chats.ceoDiscussion.filter(m=>m.source==='discussion-oracle').length,0);assert.equal(h.w.localStorage.getItem('dats-native-discussion-v1'),null);
});
test('unavailable or malformed event transport falls back to snapshots without dispatching again',async t=>{
 for(const failure of [reply({error:'events unavailable'},404),reply({error:'events unavailable'},503),reply({cursor:'invalid',events:[]})]){
  let requestId;const h=await fixture(t,async(url,options)=>{
   if(url==='/api/office/discussion'){requestId=options.headers['X-DATS-Request-ID'];return reply({requestId,runId:nativeRun,status:'submitted',eventsAvailable:true},202);}
   if(url.endsWith('/events'))return failure;
   return reply({requestId,runId:nativeRun,status:'completed',reply:'Snapshot fallback'});
  });
  await submit(h);assert.equal(h.calls.filter(c=>c.url.endsWith('/events')).length,1);assert.equal(h.calls.filter(c=>c.url==='/api/office/discussion').length,1);assert.equal(h.core.s.chats.ceoDiscussion[1].text,'Snapshot fallback');
 }
});
test('stale and wrongly bound event batches leave the saved cursor untouched',async t=>{
 for(const invalid of [{requestId:'another-request'},{runId:'run_another'},{cursor:epoch+':4',events:[{sequence:4,type:'run.failed'}]}]){
  const seed=await fixture(t,async()=>{throw Error('unexpected');}),source=seed.core.ceoDiscussionRequest('Bound cursor'),requestId='events-binding-0001';let snapshots=0,resolveSnapshot;
  const h=await fixture(t,async url=>{
   if(url.endsWith('/events'))return reply({requestId,runId:nativeRun,cursor:epoch+':6',reconcile:false,events:[{sequence:6,type:'subagent.start'}],...invalid});
   if(++snapshots===1)return reply({requestId,runId:nativeRun,status:'running',eventsAvailable:true});
   return new Promise(resolve=>{resolveSnapshot=resolve;});
  },seed.core.s,{requestId,sourceId:source.id,cursor:epoch+':5'},fastPoll);
  await wait();assert.equal(h.calls.filter(c=>c.url.endsWith('/events')).length,1);assert.equal(JSON.parse(h.w.localStorage.getItem('dats-native-discussion-v1')).cursor,epoch+':5');assert.equal(h.core.s.chats.ceoDiscussion.length,1);
  resolveSnapshot(reply({requestId,runId:nativeRun,status:'completed',reply:'Bound snapshot'}));await wait();
 }
});
test('sequence gaps request snapshot reconciliation without projecting terminal progress',async t=>{
 const seed=await fixture(t,async()=>{throw Error('unexpected');}),source=seed.core.ceoDiscussionRequest('Event gap'),requestId='events-gap-000001';let snapshots=0,resolveSnapshot;
 const h=await fixture(t,async url=>{
  if(url.endsWith('/events'))return reply({requestId,runId:nativeRun,cursor:epoch+':7',reconcile:false,events:[{sequence:7,type:'run.completed'}]});
  if(++snapshots===1)return reply({requestId,runId:nativeRun,status:'running',eventsAvailable:true});
  return new Promise(resolve=>{resolveSnapshot=resolve;});
 },seed.core.s,{requestId,sourceId:source.id,cursor:epoch+':5'},fastPoll);
 await wait();assert.equal(h.calls.filter(c=>c.url.endsWith('/events')).length,1);assert.equal(JSON.parse(h.w.localStorage.getItem('dats-native-discussion-v1')).cursor,undefined);assert.match(h.d.querySelector('#ceo-discussion-status').textContent,/menyelaraskan/i);assert.equal(h.core.s.chats.ceoDiscussion.length,1);
 resolveSnapshot(reply({requestId,runId:nativeRun,status:'completed',reply:'Gap reconciled'}));await wait();
});
test('oversized or unrecognized event batches use bounded snapshot fallback',async t=>{
 for(const events of [Array.from({length:65},(_,i)=>({sequence:i+1,type:'subagent.start'})),[{sequence:1,type:'tool.argument.delta',text:'Private text'}]]){
  let requestId;const h=await fixture(t,async(url,options)=>{
   if(url==='/api/office/discussion'){requestId=options.headers['X-DATS-Request-ID'];return reply({requestId,runId:nativeRun,status:'submitted',eventsAvailable:true},202);}
   if(url.endsWith('/events'))return reply({requestId,runId:nativeRun,cursor:epoch+':'+events.length,reconcile:false,events});
   return reply({requestId,runId:nativeRun,status:'completed',reply:'Bounded fallback'});
  });
  await submit(h);assert.equal(h.calls.filter(c=>c.url.endsWith('/events')).length,1);assert.equal(h.core.s.chats.ceoDiscussion.length,2);assert.ok(!h.d.querySelector('#ceo-discussion-status').textContent.includes('Private text'));
 }
});
test('pagehide aborts event fetch and ignores its delayed cursor without another snapshot',async t=>{
 let requestId,resolveEvents,eventSignal;const timers=new Map(),h=await fixture(t,async(url,options)=>{
  if(url==='/api/office/discussion'){requestId=options.headers['X-DATS-Request-ID'];return reply({requestId,runId:nativeRun,status:'submitted',eventsAvailable:true},202);}
  if(url.endsWith('/events')){eventSignal=options.signal;return new Promise(resolve=>{resolveEvents=resolve;});}
  return reply({requestId,runId:nativeRun,status:'completed',reply:'Must not poll after hide'});
 },undefined,undefined,w=>{
  const schedule=w.setTimeout.bind(w),cancel=w.clearTimeout.bind(w);
  w.setTimeout=(callback,delay,...args)=>{const id=schedule(()=>{timers.delete(id);callback(...args);},delay);if([4000,100000].includes(delay))timers.set(id,delay);return id;};w.clearTimeout=id=>{timers.delete(id);cancel(id);};
 });
 const pending=submit(h);await wait();assert.ok(eventSignal);assert.equal(timers.size,2);h.w.dispatchEvent(new h.w.Event('pagehide'));assert.equal(eventSignal.aborted,true);
 resolveEvents(reply({requestId,runId:nativeRun,cursor:epoch+':1',reconcile:false,events:[{sequence:1,type:'run.completed'}]}));await pending;
 assert.equal(timers.size,0);assert.equal(h.calls.length,2);assert.equal(JSON.parse(h.w.localStorage.getItem('dats-native-discussion-v1')).cursor,undefined);assert.equal(h.core.s.chats.ceoDiscussion.length,1);
});
test('event deadline falls back to snapshots for the remaining monitoring session',async t=>{
 let requestId,events=0,snapshots=0,eventSignal;const h=await fixture(t,async(url,options)=>{
  if(url==='/api/office/discussion'){requestId=options.headers['X-DATS-Request-ID'];return reply({requestId,runId:nativeRun,status:'submitted',eventsAvailable:true},202);}
  if(url.endsWith('/events')){events++;eventSignal=options.signal;return new Promise((resolve,reject)=>options.signal.addEventListener('abort',()=>reject(Error('event deadline')),{once:true}));}
  return reply({requestId,runId:nativeRun,status:++snapshots===1?'running':'completed',eventsAvailable:true,reply:'Deadline fallback'});
 },undefined,undefined,w=>{const schedule=w.setTimeout.bind(w);w.setTimeout=(callback,delay,...args)=>schedule(callback,delay===4000?1:delay===1000?0:delay,...args);});
 await submit(h);assert.equal(events,1);assert.equal(snapshots,2);assert.equal(eventSignal.aborted,true);assert.equal(h.calls.filter(c=>c.url==='/api/office/discussion').length,1);assert.equal(h.core.s.chats.ceoDiscussion[1].text,'Deadline fallback');
});
test('duplicate event sequences cannot replace existing progress with a terminal label',async t=>{
 let requestId,events=0,snapshots=0,resolveSnapshot;const h=await fixture(t,async(url,options)=>{
  if(url==='/api/office/discussion'){requestId=options.headers['X-DATS-Request-ID'];return reply({requestId,runId:nativeRun,status:'submitted',eventsAvailable:true},202);}
  if(url.endsWith('/events'))return reply({requestId,runId:nativeRun,cursor:epoch+':1',reconcile:false,events:[{sequence:1,type:++events===1?'tool.started':'run.completed'}]});
  if(++snapshots===1)return reply({requestId,runId:nativeRun,status:'running',eventsAvailable:true});
  return new Promise(resolve=>{resolveSnapshot=resolve;});
 },undefined,undefined,fastPoll);
 const pending=submit(h);await wait();assert.equal(events,2);assert.match(h.d.querySelector('#ceo-discussion-status').textContent,/alat dimulai/);assert.equal(h.core.s.chats.ceoDiscussion.length,1);
 resolveSnapshot(reply({requestId,runId:nativeRun,status:'completed',reply:'Deduplicated'}));await pending;assert.equal(h.core.s.chats.ceoDiscussion.length,2);
});
