'use strict';
// Ephemeral transport projection. Native SSE is consumptive; ended readers never reopen here.
const crypto=require('node:crypto');
const EVENT_TYPES=Object.freeze(['run.completed','run.failed','run.cancelled','run.interrupted','tool.started','tool.completed','subagent.start','subagent.complete','approval.request']);
const TYPES=new Set(EVENT_TYPES),TERMINAL=new Set(EVENT_TYPES.slice(0,4));
const LIMITS=Object.freeze({buffer:64,dedup:256,active:32,entries:64,tombstones:1000,frameBytes:65536,totalBytes:1048576,lifetimeMs:60000,readIdleMs:15000,consumerIdleMs:15000,connectMs:8000,batchWaitMs:250});
const failure=(status,message)=>Object.assign(Error(message),{status});
const unavailable=()=>failure(503,'Event native tidak tersedia; gunakan snapshot diskusi.');
function abortable(promise,signal){
 if(signal?.aborted)return Promise.reject(unavailable());
 return new Promise((resolve,reject)=>{
  const aborted=()=>{cleanup();reject(unavailable());},cleanup=()=>signal?.removeEventListener('abort',aborted);
  signal?.addEventListener('abort',aborted,{once:true});
  Promise.resolve(promise).then(value=>{cleanup();resolve(value);},error=>{cleanup();reject(error);});
 });
}
function parseCursor(value){
 if(value===undefined)return null;
 if(typeof value!=='string'||value.length>45||!/^[a-f0-9]{24}:(?:0|[1-9]\d{0,15})$/.test(value))throw failure(400,'Cursor event tidak valid.');
 const [epoch,raw]=value.split(':'),sequence=Number(raw);if(!Number.isSafeInteger(sequence))throw failure(400,'Cursor event tidak valid.');return {epoch,sequence};
}
function createNativeEvents(options={}){
 const limits=Object.fromEntries(Object.entries(LIMITS).map(([key,max])=>{const value=options.limits?.[key]??max;if(!Number.isInteger(value)||value<1||value>max)throw Error('Invalid native event limit: '+key);return [key,value];}));
 const clock=options.clock||Date.now,entries=new Map(),tombstones=new Map();let closed=false;
 const later=(callback,ms)=>{const timer=setTimeout(callback,ms);timer.unref?.();return timer;};
 const cancel=body=>{try{Promise.resolve(body?.cancel()).catch(()=>{});}catch{}};
 function notify(entry){for(const wake of [...entry.waiters])wake();}
 function finish(entry){
  entry.reconcile=true;entry.active=false;
  for(const key of ['lifeTimer','idleTimer','readTimer','connectTimer'])clearTimeout(entry[key]);
  entry.controller.abort();cancel(entry.reader);entry.resolveReady(false);notify(entry);
 }
 function touch(entry){entry.lastAccess=clock();if(entry.active){clearTimeout(entry.idleTimer);entry.idleTimer=later(()=>finish(entry),limits.consumerIdleMs);}}
 function append(entry,value){
  if(!value||typeof value!=='object'||Array.isArray(value)||typeof value.event!=='string'||value.event.length>80)return;
  if(value.run_id!==undefined&&value.run_id!==entry.runId){entry.reconcile=true;return;}
  if(!TYPES.has(value.event))return;
  const fingerprint=crypto.createHash('sha256').update(JSON.stringify(value)).digest('hex');if(entry.seen.has(fingerprint))return;
  entry.seen.add(fingerprint);if(entry.seen.size>limits.dedup)entry.seen.delete(entry.seen.values().next().value);
  if(!Number.isSafeInteger(entry.sequence+1))throw Error('Event sequence exhausted');
  entry.ring.push({sequence:++entry.sequence,type:value.event});if(entry.ring.length>limits.buffer)entry.ring.shift();
  if(TERMINAL.has(value.event))entry.terminal=true;notify(entry);
 }
 async function consume(entry){
  const signal=entry.controller.signal;entry.lifeTimer=later(()=>finish(entry),limits.lifetimeMs);entry.connectTimer=later(()=>finish(entry),limits.connectMs);touch(entry);
  try{
   const opening=Promise.resolve(options.open(entry.runId,{signal}));opening.then(value=>{if(signal.aborted)cancel(value?.body);},()=>{});
   const response=await abortable(opening,signal);clearTimeout(entry.connectTimer);
   // A completed/expired native transport may be gone after restart; this is reconciliation, not replay.
   if(response.status===404){cancel(response.body);entry.available=true;entry.resolveReady(true);return;}
   if(!response.ok||!/^text\/event-stream(?:;|$)/i.test(response.headers.get('content-type')||'')){cancel(response.body);throw unavailable();}
   entry.reader=response.body.getReader();entry.available=true;entry.resolveReady(true);
   let total=0,frameSize=0,line=[],data=[],skipLF=false,firstLine=true;
   function lineComplete(){
    let text=Buffer.from(line).toString('utf8');line=[];if(firstLine){text=text.replace(/^\uFEFF/,'');firstLine=false;}
    if(!text){if(data.length){append(entry,JSON.parse(data.join('\n')));data=[];}frameSize=0;return;}
    if(text==='data'||text.startsWith('data:'))data.push(text==='data'?'':text.slice(5).replace(/^ /,''));
   }
   while(entry.active&&!entry.terminal){
    clearTimeout(entry.readTimer);entry.readTimer=later(()=>finish(entry),limits.readIdleMs);
    const {done,value}=await abortable(entry.reader.read(),signal);if(done)break;
    total+=value.byteLength;if(total>limits.totalBytes)throw Error('Event stream too large');
    // Count bytes before decoding/parsing/hash dedup. Split UTF8 and CRLF remain intact across chunks.
    for(const byte of value){
     if(++frameSize>limits.frameBytes)throw Error('Event frame too large');
     if(skipLF){skipLF=false;if(byte===10)continue;}
     if(byte===13||byte===10){lineComplete();skipLF=byte===13;if(entry.terminal)break;}
     else line.push(byte);
    }
   }
  }catch{entry.reconcile=true;}
  finally{finish(entry);}
 }
 function openEntry(runId){
  if([...entries.values()].filter(value=>value.active).length>=limits.active)throw failure(429,'Batas stream event native tercapai.');
  if(entries.size+tombstones.size>=limits.tombstones)throw failure(429,'Batas proyeksi event native tercapai.');
  if(entries.size>=limits.entries){
   const oldest=[...entries.values()].filter(value=>!value.active).sort((a,b)=>a.lastAccess-b.lastAccess)[0];if(!oldest)throw failure(429,'Buffer event native penuh.');
   entries.delete(oldest.runId);tombstones.set(oldest.runId,{runId:oldest.runId,epoch:oldest.epoch,sequence:oldest.sequence,ring:[],reconcile:true,active:false,available:oldest.available,ready:Promise.resolve(oldest.available)});
  }
  const entry={runId,epoch:crypto.randomBytes(12).toString('hex'),sequence:0,ring:[],seen:new Set(),controller:new AbortController(),waiters:new Set(),active:true,reconcile:false,available:false};
  entry.ready=new Promise(resolve=>{entry.resolveReady=resolve;});entries.set(runId,entry);entry.task=consume(entry);return entry;
 }
 function waitForBatch(entry,signal){
  return new Promise((resolve,reject)=>{
   const cleanup=()=>{clearTimeout(timer);entry.waiters.delete(wake);signal?.removeEventListener('abort',aborted);};
   const wake=()=>{cleanup();resolve();},aborted=()=>{cleanup();reject(unavailable());};
   const timer=setTimeout(wake,limits.batchWaitMs);entry.waiters.add(wake);signal?.addEventListener('abort',aborted,{once:true});if(signal?.aborted)aborted();
  });
 }
 return {async read(runId,cursor,{signal}={}){
  if(closed||typeof options.open!=='function')throw unavailable();
  if(typeof runId!=='string'||!/^run_[A-Za-z0-9_-]{1,120}$/.test(runId))throw failure(502,'ID run Hermes tidak valid.');
  const parsed=parseCursor(cursor);if(signal?.aborted)throw unavailable();
  const entry=entries.get(runId)||tombstones.get(runId)||openEntry(runId);touch(entry);
  if(!await abortable(entry.ready,signal))throw unavailable();
  const since=parsed?.epoch===entry.epoch&&parsed.sequence<=entry.sequence?parsed.sequence:0;
  if(entry.active&&!entry.ring.some(value=>value.sequence>since))await waitForBatch(entry,signal);
  const oldest=entry.ring[0]?.sequence??entry.sequence+1;
  return {cursor:entry.epoch+':'+entry.sequence,reconcile:entry.reconcile||!parsed||parsed.epoch!==entry.epoch||parsed.sequence>entry.sequence||parsed.sequence<oldest-1,events:entry.ring.filter(value=>value.sequence>since).map(value=>({...value}))};
 },close(){if(closed)return;closed=true;for(const entry of entries.values())finish(entry);entries.clear();tombstones.clear();}};
}
module.exports={createNativeEvents,EVENT_TYPES,LIMITS};
