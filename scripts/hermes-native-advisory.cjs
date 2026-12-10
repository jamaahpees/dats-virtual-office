'use strict';
// Transport binding only: Hermes owns sessions/runs. No task scheduler or approval engine.
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto'),os=require('node:os');
const {configured,boundedJson}=require('./hermes-native-api.cjs');
const {buildDiscussionSystem}=require('./office-planner.cjs');
const {createNativeEvents}=require('./hermes-native-events.cjs');
const COMBO='dashboard-ceo-oracle',PROFILE='dats-ceo';
const TERMINAL=new Set(['completed','failed','cancelled','interrupted']);
const STATUSES=new Set([...TERMINAL,'started','queued','pending','running','stopping','waiting_for_approval']);
const validId=x=>typeof x==='string'&&/^[A-Za-z0-9_-]{8,100}$/.test(x);
const sensitive=x=>/-----BEGIN .*PRIVATE KEY-----|\bsk-[a-zA-Z0-9_-]{16,}|\bgh[pousr]_[a-zA-Z0-9]{20,}|(?:https?|postgres(?:ql)?):\/\/[^\s/:]+:[^\s/@]+@/.test(x);
const failure=(status,message)=>Object.assign(Error(message),{status});
const digest=x=>crypto.createHash('sha256').update(JSON.stringify(x)).digest('hex');
function createNativeRunClient(options={}){
 const env=options.env||process.env,fetch=options.fetch||globalThis.fetch;
 const target=configured({...env,HEP_HERMES_KEY_REF:env.HEP_HERMES_CEO_KEY_REF});
 async function request(suffix,method,body,key,resource='runs'){
  if(!target)throw failure(503,'Native CEO belum dikonfigurasi.');
  const url=new URL('/p/'+PROFILE+'/v1/'+resource+suffix,target.url);
  try{
   const response=await fetch(url.href,{method,headers:{Authorization:'Bearer '+target.key,Accept:'application/json',...(body?{'Content-Type':'application/json'}:{}),...(key?{'Idempotency-Key':key}:{})},...(body?{body:JSON.stringify(body)}:{}),redirect:'error',signal:AbortSignal.timeout(8000)});
   if(!response.ok){await response.body?.cancel().catch(()=>{});throw failure(response.status===409?409:503,response.status===409?'Request native berubah; perlu rekonsiliasi.':'Native CEO tidak tersedia; tidak beralih ke engine lain.');}
   return await boundedJson(response);
  }catch(error){if(error.status)throw error;throw failure(503,'Koneksi native CEO belum pasti; coba kembali dengan request yang sama.');}
 }
 const suffix=id=>{if(typeof id!=='string'||!/^run_[A-Za-z0-9_-]{1,120}$/.test(id))throw failure(502,'ID run Hermes tidak valid.');return '/'+id;};
 return {configured:!!target,async submit(body,key){
  const tools=await request('','GET',undefined,undefined,'toolsets');
  if(tools.object!=='list'||tools.platform!=='api_server'||!Array.isArray(tools.data)||!tools.data.length||tools.data.some(t=>!t||typeof t.enabled!=='boolean'||t.enabled))throw failure(503,'Tool scope native belum aman untuk diskusi advisory.');
  const result=await request('','POST',{...body,model:COMBO,provider:'custom'},key);
  suffix(result.run_id);if(!STATUSES.has(result.status))throw failure(502,'Status submit Hermes tidak valid.');return result;
 },status:id=>request(suffix(id),'GET'),stop:id=>request(suffix(id)+'/stop','POST',{}),async events(id,{signal}={}){
  const run=suffix(id);if(!target)throw failure(503,'Native CEO belum dikonfigurasi.');
  try{return await fetch(new URL('/p/'+PROFILE+'/v1/runs'+run+'/events',target.url).href,{method:'GET',headers:{Authorization:'Bearer '+target.key,Accept:'text/event-stream'},redirect:'error',signal});}
  catch{throw failure(503,'Event native tidak tersedia; gunakan snapshot diskusi.');}
 }};
}
function createNativeAdvisory(options={}){
 const env=options.env||process.env,enabled=env.HEP_NATIVE_ADVISORY==='true',clock=options.clock||Date.now;
 const client=options.client||createNativeRunClient(options),profile=options.profile||(()=>null);
 const events=createNativeEvents({...options.eventOptions,open:typeof client.events==='function'?(id,settings)=>client.events(id,settings):undefined});
 const directory=path.resolve(options.directory||path.join(__dirname,'../logs/hermes-native-advisory'));
 let state=null,lock=null,closed=false;const pending=new Map(),lockToken=crypto.randomUUID();
 const lockFile=path.join(directory,'bindings.lock');
 function ownsLock(){
  if(lock===null||closed)return false;
  try{const stat=fs.lstatSync(lockFile);if(stat.isSymbolicLink()||stat.size>4096)return false;const value=JSON.parse(fs.readFileSync(lockFile,'utf8'));return value.token===lockToken&&value.pid===process.pid;}catch{return false;}
 }
 function acquireLock(){
  const guardFile=path.join(directory,'bindings-acquire.lock');let guard=null;
  try{
   // Every creator takes this guard, preventing concurrent stale-lock recovery races.
   guard=fs.openSync(guardFile,'wx',0o600);
   if(fs.existsSync(lockFile)){
    const stat=fs.lstatSync(lockFile);if(!stat.isFile()||stat.isSymbolicLink()||stat.size>4096)throw Error('Unsafe process lock');
    const prior=JSON.parse(fs.readFileSync(lockFile,'utf8'));
    if(prior.version!==1||prior.host!==os.hostname()||!Number.isInteger(prior.pid)||prior.pid<1||typeof prior.token!=='string')throw Error('Unverified process lock');
    let dead=false;try{process.kill(prior.pid,0);}catch(error){if(error.code==='ESRCH')dead=true;else throw error;}
    if(!dead)throw Error('Process lock owner is alive or unknown');
    fs.unlinkSync(lockFile);
   }
   lock=fs.openSync(lockFile,'wx',0o600);fs.writeFileSync(lock,JSON.stringify({version:1,pid:process.pid,host:os.hostname(),token:lockToken}));fs.fsyncSync(lock);
  }finally{if(guard!==null){fs.closeSync(guard);fs.unlinkSync(guardFile);}}
 }
 function store(){
  if(closed)throw failure(503,'Native advisory ditutup.');if(state)return state;
  fs.mkdirSync(directory,{recursive:true,mode:0o700});if(fs.lstatSync(directory).isSymbolicLink())throw failure(503,'Lokasi native tidak aman.');
  try{
   acquireLock();
   const file=path.join(directory,'bindings.json');
   if(fs.existsSync(file)){const stat=fs.lstatSync(file);if(stat.isSymbolicLink()||!stat.isFile()||stat.size>32*1024*1024)throw Error('Invalid binding file');state=JSON.parse(fs.readFileSync(file,'utf8'));if(state.version!==1||typeof state.namespace!=='string'||!state.requests||Array.isArray(state.requests)||Object.keys(state.requests).length>1000)throw Error('Invalid bindings');}
   else {state={version:1,namespace:crypto.randomUUID(),requests:{}};persist();}
   return state;
  }catch{state=null;if(lock!==null){fs.closeSync(lock);lock=null;fs.unlinkSync(path.join(directory,'bindings.lock'));}throw failure(503,'Binding native tidak tersedia; tidak direset otomatis.');}
 }
 function persist(){
  if(!ownsLock())throw failure(503,'Instance native ditutup; receipt lama tidak boleh menimpa binding baru.');
  const file=path.join(directory,'bindings.json'),temp=file+'.'+crypto.randomUUID()+'.tmp';let fd;
  try{fd=fs.openSync(temp,'wx',0o600);fs.writeFileSync(fd,JSON.stringify(state));fs.fsyncSync(fd);fs.closeSync(fd);fd=null;fs.renameSync(temp,file);}finally{if(fd!==null&&fd!==undefined)fs.closeSync(fd);if(fs.existsSync(temp))fs.unlinkSync(temp);}
 }
 function ownerKey(owner){if(typeof owner!=='string'||!owner||owner.length>80)throw failure(401,'Actor Commander diperlukan.');return digest(['commander',owner]);}
 function binding(owner,id){if(!validId(id))throw failure(400,'Request ID tidak valid.');const s=store(),ownerId=ownerKey(owner),key=digest([ownerId,id]);const entry=s.requests[key];if(!entry||entry.owner!==ownerId)throw failure(404,'Diskusi tidak ditemukan.');return entry;}
 function publicBinding(entry){return {requestId:entry.requestId,runId:entry.runId,status:entry.runId?'submitted':'submission_unknown',profile:PROFILE,combo:COMBO,taskAuthority:'legacy-dats',eventsAvailable:typeof client.events==='function'};}
 async function get(owner,id){
  const entry=binding(owner,id);if(!entry.runId)return publicBinding(entry);
  const result=await client.status(entry.runId);
  if(result.object!=='hermes.run'||result.run_id!==entry.runId||!STATUSES.has(result.status)||result.model!==COMBO)throw failure(502,'Snapshot native tidak valid.');
  const answer={...publicBinding(entry),status:result.status};
  if(result.status==='completed'){
   if(typeof result.output!=='string'||!result.output.trim()||result.output.length>8000||sensitive(result.output)||result.runtime?.model!==COMBO)throw failure(502,'Hasil native tidak terverifikasi.');
   answer.reply=result.output.trim();answer.model=COMBO;
  }
  if(TERMINAL.has(result.status)&&!entry.terminalObserved){entry.terminalObserved=true;persist();}
  return answer;
 }
 async function dispatch(owner,id,prompt){
  if(!enabled||!client.configured)throw failure(503,'Native CEO belum dikonfigurasi.');
  if(!validId(id)||typeof prompt!=='string'||!prompt.trim()||prompt.length>4000||sensitive(prompt))throw failure(400,'Topik/request diskusi tidak valid.');
  const p=profile();if(!p?.enabled||!Number.isInteger(p.version))throw failure(409,'CEO standby atau profil belum tersedia.');
  const s=store(),ownerId=ownerKey(owner),key=digest([ownerId,id]);
  const body={input:prompt.trim(),session_id:'dats-discussion-'+digest([s.namespace,ownerId,p.version]).slice(0,32),instructions:buildDiscussionSystem(p)};
  if(body.instructions.length>16000)throw failure(400,'SOUL CEO terlalu panjang.');
  const fingerprint=digest([ownerId,id,p.version,body]);let entry=s.requests[key];
  if(entry){
   if(entry.digest!==fingerprint)throw failure(409,'Request berubah; gunakan topik baru.');
   if(entry.runId)return publicBinding(entry);
   if(clock()-entry.createdAt>=23*3600000)throw failure(409,'Reservation lama perlu rekonsiliasi manual; tidak dikirim ulang.');
  }else{
   const entries=Object.values(s.requests),owned=entries.filter(e=>e.owner===ownerId);
   if(entries.length>=1000||owned.filter(e=>clock()-e.createdAt<60000).length>=12)throw failure(429,'Batas diskusi native tercapai.');
   for(const other of owned){if(other.terminalObserved)continue;if(!other.runId)throw failure(429,'Submit sebelumnya belum pasti; lanjutkan request tersebut.');const snapshot=await get(owner,other.requestId);if(!TERMINAL.has(snapshot.status))throw failure(429,'Tunggu atau hentikan diskusi aktif.');}
   entry={owner:ownerId,requestId:id,profile:PROFILE,profileVersion:p.version,body,digest:fingerprint,createdAt:clock(),runId:null};
   s.requests[key]=entry;try{persist();}catch{delete s.requests[key];throw failure(503,'Reservation tidak dapat disimpan; tidak dikirim.');}
  }
  const result=await client.submit(entry.body,entry.digest);if(closed||lock===null)throw failure(503,'Instance ditutup; receipt native perlu direkonsiliasi.');entry.runId=result.run_id;try{persist();}catch{entry.runId=null;throw failure(503,'Receipt belum tersimpan; retry request yang sama untuk rekonsiliasi.');}return publicBinding(entry);
 }
 function submit(owner,id,prompt){
  const k=JSON.stringify([owner,id]);if(pending.has(k)){const p=pending.get(k);if(p.prompt!==prompt)return Promise.reject(failure(409,'Request berubah.'));return p.promise;}
  // Serialize owner mutations; concurrent new IDs cannot bypass the single-run limit.
  const ownerPending=[...pending.entries()].find(([key])=>JSON.parse(key)[0]===owner);if(ownerPending)return Promise.reject(failure(429,'Submit Commander sedang berjalan.'));
  const promise=dispatch(owner,id,prompt).finally(()=>pending.delete(k));pending.set(k,{prompt,promise});return promise;
 }
 async function stop(owner,id){const entry=binding(owner,id);if(!entry.runId)throw failure(409,'Submit belum pasti; rekonsiliasi request dahulu.');const current=await get(owner,id);if(TERMINAL.has(current.status))return current;const result=await client.stop(entry.runId);if(result.status!=='stopping')throw failure(502,'Stop native belum terverifikasi.');return {...publicBinding(entry),status:'stopping'};}
 async function handle(req,res){
  const url=new URL(req.url,'http://localhost'),create=url.pathname==='/api/office/discussion',match=url.pathname.match(/^\/api\/office\/hermes\/discussions\/([A-Za-z0-9_-]{8,100})(\/(?:stop|events))?$/);
  if(!match&&(!create||!enabled))return false;
  const send=(status,body)=>{if(res.destroyed||res.writableEnded)return;res.writeHead(status,{'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store','X-Content-Type-Options':'nosniff'});res.end(JSON.stringify(body));};
  try{
   if(!enabled)throw failure(503,'Native advisory belum diaktifkan.');
   if(!options.authorize)throw failure(503,'Login Commander wajib untuk native advisory.');
   const actor=options.authorize(req,{mutating:req.method!=='GET'});if(!actor?.user)throw failure(401,'Actor Commander diperlukan.');
   const host=req.headers.host||'';if(req.headers.origin&&req.headers.origin!=='http://'+host)throw failure(403,'Origin ditolak.');
   if(url.search)throw failure(400,'Query tidak diizinkan.');
   if(match?.[2]==='/events'){
    if(req.method!=='GET')throw failure(405,'Metode tidak diizinkan.');
    const entry=binding(actor.user,match[1]);if(!entry.runId)throw failure(409,'Submit belum pasti; rekonsiliasi request dahulu.');
    const controller=new AbortController(),disconnected=()=>controller.abort();req.once?.('aborted',disconnected);res.once?.('close',disconnected);
    try{const batch=await events.read(entry.runId,req.headers['x-dats-event-cursor'],{signal:controller.signal});if(!res.destroyed&&!res.writableEnded)send(200,{requestId:entry.requestId,runId:entry.runId,...batch});}
    finally{req.removeListener?.('aborted',disconnected);res.removeListener?.('close',disconnected);}return true;
   }
   if(req.method==='GET'&&match&&!match[2]){send(200,await get(actor.user,match[1]));return true;}
   if(req.method!=='POST'||match&&!match[2])throw failure(405,'Metode tidak diizinkan.');
   if(!/^application\/json(?:;|$)/i.test(req.headers['content-type']||''))throw failure(415,'Gunakan JSON.');
   let raw='';for await(const chunk of req){raw+=chunk;if(Buffer.byteLength(raw)>20000)throw failure(413,'Body terlalu besar.');}
   let body;try{body=JSON.parse(raw);}catch{throw failure(400,'JSON tidak valid.');}
   if(!body||typeof body!=='object'||Array.isArray(body)||Object.keys(body).sort().join(',')!==(create?'prompt':''))throw failure(400,'Parameter diskusi tidak valid.');
   const result=create?await submit(actor.user,req.headers['x-dats-request-id'],body.prompt):await stop(actor.user,match[1]);send(create?202:200,result);
  }catch(error){send(error.status||503,{error:error.status?error.message:'Native advisory tidak tersedia; receipt dipertahankan.'});}
  return true;
 }
 return {enabled,submit,get,stop,handle,close(){events.close();const owned=ownsLock();closed=true;if(lock!==null){fs.closeSync(lock);lock=null;if(owned)try{fs.unlinkSync(lockFile);}catch(error){if(error.code!=='ENOENT')throw error;}}}};
}
module.exports={createNativeRunClient,createNativeAdvisory};
