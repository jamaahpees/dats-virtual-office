'use strict';
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
const registry=require('../config/agent-profiles.json');
const {validatePlan,invokePlanner}=require('./office-planner.cjs');
const {invokeWorker,invokeOracle,invokeFixerModel}=require('./hermes-workers.cjs');
const {runDevelopmentTask}=require('./development-fixer.cjs');
const {observeVps,configuredObserveTargets}=require('./vps-observer.cjs');
const clone=x=>JSON.parse(JSON.stringify(x)),record=x=>x&&typeof x==='object'&&!Array.isArray(x);
const FINAL=new Set(['completed','cancelled','awaiting_commander']);
const COMBOS=['dashboard-low','dashboard-medium','dashboard-high','dashboard-ceo-oracle'];
const sensitive=x=>/-----BEGIN .*PRIVATE KEY-----|\bsk-[a-zA-Z0-9_-]{16,}|\bgh[pousr]_[a-zA-Z0-9]{20,}|(?:https?|postgres(?:ql)?):\/\/[^\s/:]+:[^\s/@]+@/.test(x);
const key=x=>crypto.createHash('sha256').update(JSON.stringify(x)).digest('hex');
const error=(message,status=400)=>Object.assign(Error(message),{status});
function scope(step){return {skill:step.skill,params:Object.fromEntries(Object.entries(step.params).sort(([a],[b])=>a.localeCompare(b))),depends:step.depends};}
function actorFor(step){return step.skill==='development_fix'?'fixer-'+step.params.target:step.skill==='release_plan'?'release':step.params.target;}
function boundedOutcome(out){
 if(!record(out)||!['completed','incapable'].includes(out.status))throw Error('Hasil worker tidak valid.');
 const summary=String(out.summary||out.reason||'Tidak ada penjelasan worker.').slice(0,8000);
 const evidence=Array.isArray(out.evidence)?out.evidence:out.evidence?[out.evidence]:[];
 const clean=clone({status:out.status,summary,evidence,artifacts:out.artifacts||[],...(out.nextAgent?{nextAgent:out.nextAgent}:{}),...(out.retryable?{retryable:true}:{}),...(out.needsVerification?{needsVerification:true}:{})});
 if(JSON.stringify(clean).length>32000||sensitive(JSON.stringify(clean)))throw Error('Hasil worker melewati batas atau memuat credential.');
 return clean;
}
class OfficeOrchestrator{
 constructor(options={}){
  this.options=options;this.clock=options.clock||Date.now;this.worker=options.worker||invokeWorker;this.oracle=options.oracle||invokeOracle;this.planner=options.planner||invokePlanner;
  this.observer=Object.hasOwn(options,'observer')?options.observer:(configuredObserveTargets().length?observeVps:null);
  this.development=options.development||((task,opts)=>runDevelopmentTask(task,{...opts,invokeModel:data=>invokeFixerModel({...data,combo:task.preset}),...(process.env.DATS_TEST_SANDBOX_IMAGE?{sandbox:{image:process.env.DATS_TEST_SANDBOX_IMAGE}}:{})}));
  this.dir=path.resolve(options.directory||path.join(__dirname,'../logs/office-runtime'));fs.mkdirSync(this.dir,{recursive:true});
  if(fs.lstatSync(this.dir).isSymbolicLink())throw Error('Runtime directory must not be a symlink.');
  this.file=path.join(this.dir,'state.json');this.lock=path.join(this.dir,'runtime.lock');this.lockToken=crypto.randomUUID();this.acquire();
  this.active=new Map();this.oracleJob=null;this.closed=false;this.timer=null;this.planning=0;
  try{
   this.s=fs.existsSync(this.file)?JSON.parse(fs.readFileSync(this.file,'utf8')):{version:1,agents:registry.profiles.map(p=>({id:p.id,label:p.id==='ceo'?'CEO Oracle':p.id,division:p.division,preset:p.combo,enabled:true})),tasks:[],plans:[],context:[],events:[]};
   if(this.s.version!==1||!Array.isArray(this.s.tasks)||!Array.isArray(this.s.plans)||!Array.isArray(this.s.agents)||!Array.isArray(this.s.context))throw Error('State orkestrasi tidak valid; tidak direset otomatis.');
   for(const t of this.s.tasks){validatePlan({reply:'Stored scope',steps:[{skill:t.skill,params:t.params,depends:[]}]});if(!registry.profiles.some(p=>p.id===t.agentId)||t.approval?.fingerprint!==this.fingerprint(t))throw Error('Scope tugas tersimpan tidak cocok dengan persetujuan.');
    if(!FINAL.has(t.status)&&!['queued','running','reconciling','escalating','peer_queued','peer_running'].includes(t.status))throw Error('Status tugas tersimpan tidak valid.');
    if(['running','peer_running','reconciling'].includes(t.status)){t.status='reconciling';t.recovering=true;t.summary='Memulihkan checkpoint dan memeriksa progres terakhir sebelum melanjutkan.';}
   }
   this.persist();if(options.autoStart!==false)this.schedule();
  }catch(e){this.release();throw e;}
 }
 acquire(){
  try{const fd=fs.openSync(this.lock,'wx');fs.writeFileSync(fd,JSON.stringify({pid:process.pid,token:this.lockToken}));fs.closeSync(fd);}
  catch(e){if(e.code!=='EEXIST')throw e;let saved;try{saved=JSON.parse(fs.readFileSync(this.lock,'utf8'));}catch{throw Error('Runtime lock tidak valid.');}
   if(!Number.isInteger(saved.pid)||saved.pid<1)throw Error('Runtime lock tidak valid.');let alive=true;try{process.kill(saved.pid,0);}catch(err){if(err.code==='ESRCH')alive=false;}
   if(alive)throw Error('Orkestrasi sudah berjalan pada proses lain.');fs.unlinkSync(this.lock);this.acquire();
  }
 }
 release(){try{const lock=JSON.parse(fs.readFileSync(this.lock,'utf8'));if(lock.pid===process.pid&&lock.token===this.lockToken)fs.unlinkSync(this.lock);}catch{}}
 persist(){const temp=this.file+'.'+process.pid+'.tmp';fs.writeFileSync(temp,JSON.stringify(this.s,null,2),{mode:0o600});fs.renameSync(temp,this.file);}
 event(type,taskId,detail={}){this.s.events.push({id:crypto.randomUUID(),type,taskId,at:this.clock(),...detail});if(this.s.events.length>500)this.s.events.shift();}
 fingerprint(t){return key({id:t.id,skill:t.skill,params:t.params,agentId:t.agentId,dependencies:t.dependencies});}
 task(id){const t=this.s.tasks.find(t=>t.id===id);if(!t)throw error('Tugas tidak ditemukan.',404);return t;}
 snapshot(){return clone({maxWorkers:3,activeWorkers:this.active.size,oracleBusy:!!this.oracleJob,agents:this.s.agents.map(a=>({...a,busy:a.id==='ceo'?!!this.oracleJob||this.planning>0:[...this.active.values()].some(j=>j.agentId===a.id)})),tasks:this.s.tasks,plans:this.s.plans.filter(p=>p.status==='planned'),events:this.s.events.slice(-80)});}
 async plan(prompt,{signal}={}){
  if(typeof prompt!=='string'||!prompt.trim()||prompt.length>2000||sensitive(prompt))throw error('Pesan kosong, terlalu panjang, atau memuat credential.');
  if(this.planning>=2)throw error('Oracle sedang menangani dua permintaan; coba sebentar lagi.',429);
  if(this.s.tasks.filter(t=>!FINAL.has(t.status)).length>=100)throw error('Antrean mencapai batas 100 tugas.',429);
  this.planning++;
  let answer;try{answer=await this.planner({prompt:prompt.trim(),context:clone(this.s.context.slice(-6))},{signal});}finally{this.planning--;}
  const validated=validatePlan({reply:answer.reply,steps:answer.steps});if(sensitive(JSON.stringify(validated)))throw error('Rencana memuat credential; ditolak.');
  if(signal?.aborted||this.closed)throw error('Permintaan rencana dibatalkan.',409);
  const context=()=>{this.s.context.push({role:'user',text:prompt.trim()},{role:'assistant',text:validated.reply});this.s.context=this.s.context.slice(-12);};
  const output={...validated,model:String(answer.model||'dashboard-ceo-oracle').slice(0,160),combo:'dashboard-ceo-oracle'};
  if(!validated.steps.length){context();this.persist();return output;}
  for(const s of validated.steps){const agent=this.s.agents.find(a=>a.id===actorFor(s));if(!agent?.enabled)throw error('Agent '+actorFor(s)+' standby; aktivasi eksplisit diperlukan.',409);}
  const stepKeys=validated.steps.map(s=>key(scope(s))),existing=stepKeys.map(k=>this.s.tasks.find(t=>t.scopeKey===k&&!['completed','cancelled'].includes(t.status)));
  if(existing.every(Boolean)){context();this.persist();return {...output,reply:'Tugas dengan tujuan dan target ini masih aktif. '+existing.map(t=>t.id+': '+t.status).join('; '),duplicateTaskId:existing[0].id,taskIds:existing.map(t=>t.id)};}
  const fingerprint=key(validated.steps.map(scope)),old=this.s.plans.find(p=>p.fingerprint===fingerprint&&p.status==='planned'&&p.expiresAt>this.clock());
  if(old){context();this.persist();return {...output,planId:old.id};}
  const p={id:crypto.randomUUID(),prompt:prompt.trim(),reply:validated.reply,steps:validated.steps,fingerprint,stepKeys,status:'planned',createdAt:this.clock(),expiresAt:this.clock()+15*60000,model:output.model,taskIds:[]};this.s.plans.push(p);context();this.event('plan.created',null,{planId:p.id});this.persist();return {...output,planId:p.id};
 }
 confirm(id){
  const p=this.s.plans.find(p=>p.id===id);if(!p)throw error('Rencana tidak ditemukan.',404);
  if(p.status==='confirmed')return {planId:p.id,taskIds:[...p.taskIds],alreadyConfirmed:true};
  if(p.status!=='planned'||p.expiresAt<=this.clock())throw error('Rencana kedaluwarsa atau sudah dibatalkan.',409);
  validatePlan({reply:p.reply,steps:p.steps});if(key(p.steps.map(scope))!==p.fingerprint)throw error('Scope rencana berubah.',409);
  for(const step of p.steps)if(!this.s.agents.find(a=>a.id===actorFor(step))?.enabled)throw error('Agent standby; rencana belum dijalankan.',409);
  if(this.s.tasks.filter(t=>!FINAL.has(t.status)).length+p.steps.filter((s,i)=>!this.s.tasks.some(t=>t.scopeKey===p.stepKeys[i]&&!['completed','cancelled'].includes(t.status))).length>100)throw error('Antrean mencapai batas 100 tugas.',429);
  const before=clone(this.s);
  try{
   for(let i=0;i<p.steps.length;i++){
    const step=p.steps[i],existing=this.s.tasks.find(t=>t.scopeKey===p.stepKeys[i]&&!['completed','cancelled'].includes(t.status));if(existing){p.taskIds.push(existing.id);continue;}
    const t={id:crypto.randomUUID(),planId:p.id,skill:step.skill,params:clone(step.params),target:step.params.target,agentId:actorFor(step),title:({application_health:'Periksa kondisi ',development_fix:'Perbaiki source ',agent_analysis:'Analisis ',release_plan:'Rencana release '}[step.skill])+step.params.target,objective:step.params.instruction||step.params.question||p.prompt,priority:step.skill==='application_health'&&/down|gangguan|mati|error|darurat|urgent/i.test(p.prompt)?0:1,status:'queued',phase:'worker',scopeKey:p.stepKeys[i],dependencies:step.depends.map(n=>p.taskIds[n]),createdAt:this.clock(),updatedAt:this.clock(),summary:'Delegasi dikonfirmasi Commander; menunggu slot worker.',evidence:[],history:[],escalationRound:0,checkpoint:{phase:'queued'},approval:{actor:'commander',at:this.clock()}};
    t.approval.fingerprint=this.fingerprint(t);this.s.tasks.push(t);p.taskIds.push(t.id);this.event('task.confirmed',t.id,{planId:p.id});
   }
   p.status='confirmed';p.confirmedAt=this.clock();this.persist();
  }catch(e){this.s=before;throw e;}
  this.schedule();return {planId:p.id,taskIds:[...p.taskIds]};
 }
 updateAgent(id,body){
  const a=this.s.agents.find(a=>a.id===id);if(!a)throw error('Agent tidak ditemukan.',404);
  if(!record(body)||!Object.keys(body).length||Object.keys(body).some(k=>!['preset','enabled'].includes(k)))throw error('Preferensi agent tidak valid.');
  if(this.snapshot().agents.find(x=>x.id===id).busy)throw error('Agent sedang bekerja; ubah preset saat idle.',409);
  if('preset'in body&&(!COMBOS.includes(body.preset)||(id==='ceo'?body.preset!=='dashboard-ceo-oracle':body.preset==='dashboard-ceo-oracle')))throw error('Preset tidak sesuai role.');
  if('enabled'in body&&(typeof body.enabled!=='boolean'||id==='ceo'&&!body.enabled))throw error('CEO harus tetap tersedia.');
  Object.assign(a,body);this.persist();this.schedule();return clone(a);
 }
 cancel(id){const t=this.task(id);if(['completed','cancelled'].includes(t.status))return {id,status:t.status};t.status='cancelled';t.updatedAt=this.clock();t.summary='Dibatalkan Commander; hasil terlambat tidak akan menyelesaikan tugas.';this.persist();this.active.get(id)?.controller.abort();if(this.oracleJob?.id===id)this.oracleJob.controller.abort();this.event('task.cancelled',id);this.persist();return {id,status:t.status};}
 schedule(){if(this.closed||this.options.autoStart===false||this.timer)return;this.timer=setTimeout(()=>{this.timer=null;try{this.pump();}catch(e){this.storageError=true;}},10);this.timer.unref?.();}
 pump(){
  if(this.closed||this.storageError)return;
  const list=this.s.tasks.filter(t=>!FINAL.has(t.status)).sort((a,b)=>a.priority-b.priority||a.createdAt-b.createdAt);
  for(const t of list){
   if(t.approval.fingerprint!==this.fingerprint(t)){t.status='awaiting_commander';t.summary='Scope berubah; persetujuan sebelumnya tidak berlaku.';this.persist();continue;}
   if(t.dependencies.some(id=>['cancelled','awaiting_commander'].includes(this.task(id).status))){t.status='awaiting_commander';t.summary='Prasyarat belum berhasil; perlu tinjauan CEO/Commander.';this.persist();continue;}
   if(t.dependencies.some(id=>this.task(id).status!=='completed'))continue;
   if(t.status==='escalating'){if(!this.oracleJob)this.startOracle(t);continue;}
   if(!['queued','peer_queued','reconciling'].includes(t.status)||this.active.has(t.id)||t.retryAt>this.clock()||this.active.size>=3)continue;
   const agentId=t.phase==='peer'?t.peerAgent:t.agentId,a=this.s.agents.find(a=>a.id===agentId);
   if(!a?.enabled||[...this.active.values()].some(j=>j.agentId===agentId))continue;
   this.startWorker(t,agentId);
  }
  if(list.some(t=>t.retryAt>this.clock())){if(!this.timer&&!this.closed){this.timer=setTimeout(()=>{this.timer=null;this.pump();},1000);this.timer.unref?.();}}
 }
 startWorker(t,agentId){
  const controller=new AbortController(),job={controller,agentId};this.active.set(t.id,job);
  const recovering=t.status==='reconciling';t.status=recovering?'reconciling':t.phase==='peer'?'peer_running':'running';t.updatedAt=this.clock();t.checkpoint={...t.checkpoint,phase:t.phase,agentId,operationId:t.checkpoint.operationId||crypto.randomUUID(),startedAt:t.checkpoint.startedAt||this.clock()};this.persist();
  (async()=>{
   try{
    // All permitted production observations and analysis are read-only. Fixer reconciles exact persisted edits before invoking a model again.
    let vpsObs=null;
    if(t.phase==='worker'&&t.skill==='application_health'&&this.observer){
     try{vpsObs=await this.observer(t.target,{signal:controller.signal});}catch{}
    }
    if(vpsObs&&vpsObs.length){t.evidence=[...t.evidence,...vpsObs].slice(-30);}
    let out;if(t.phase!=='peer'&&t.skill==='development_fix')out=await this.development({...clone(t),preset:this.s.agents.find(a=>a.id===agentId).preset},{signal:controller.signal});
    else out=await this.worker({id:t.id,agentId,target:t.target,kind:t.phase==='peer'||t.skill!=='application_health'?'analysis':'application_health',objective:t.objective,evidence:clone(t.evidence),combo:this.s.agents.find(a=>a.id===agentId).preset},{signal:controller.signal});
    if(this.closed||controller.signal.aborted||t.status==='cancelled')return;
    out=boundedOutcome(out);if(out.retryable){t.status=t.phase==='peer'?'peer_queued':'queued';t.retryAt=this.clock()+2000;t.summary='Worker Hermes sedang penuh; tugas tetap mengantre tanpa eskalasi palsu.';this.persist();return;}
    t.history.push({phase:t.phase,agentId,at:this.clock(),outcome:out});t.history=t.history.slice(-10);t.evidence=[...t.evidence,...out.evidence].slice(-30);t.summary=out.summary;t.updatedAt=this.clock();if(out.artifacts.length)t.artifacts=out.artifacts;t.checkpoint={...t.checkpoint,phase:'outcome_received',receivedAt:this.clock()};
    const complete=out.status==='completed'&&(t.skill!=='application_health'||['http','service','errors','dependencies'].every(type=>t.evidence.some(e=>e&&e.type===type&&e.verified===true)))&&(t.skill!=='development_fix'||t.phase==='worker'&&out.evidence.some(e=>e?.verification?.testsExecuted===true&&e?.verification?.sandbox?.passed===true));
    if(complete){t.status='completed';this.event('task.completed',t.id);}
    else{t.status='escalating';t.summary=out.summary+' CEO Oracle meninjau hambatan.';this.event('task.escalated',t.id,{round:t.escalationRound});}
    this.persist();
   }catch(e){if(!this.closed&&!controller.signal.aborted&&t.status!=='cancelled'){t.status=e.retryable?(t.phase==='peer'?'peer_queued':'queued'):'escalating';t.retryAt=e.retryable?this.clock()+2000:0;t.summary=e.retryable?'Worker sedang penuh; menunggu slot.':'Worker tidak dapat menyelesaikan tugas. CEO meninjau hambatan.';t.history.push({phase:t.phase,agentId,at:this.clock(),outcome:{status:'incapable',summary:t.summary,evidence:[]}});this.persist();}}
   finally{this.active.delete(t.id);this.schedule();}
  })();
 }
 startOracle(t){
  const controller=new AbortController();this.oracleJob={id:t.id,controller};t.updatedAt=this.clock();this.event('oracle.review',t.id,{round:t.escalationRound});this.persist();
  (async()=>{
   try{
    const out=boundedOutcome(await this.oracle({id:t.id,target:t.target,objective:'Tujuan: '+t.objective+'. Analisis hambatan dan usulkan agent sesuai bidang untuk pendapat tambahan. Ini tidak memberikan izin mutasi atau approval baru. Ringkas bukti dan pilihan untuk Commander bila belum terselesaikan.',evidence:clone(t.evidence.length?t.evidence:[{type:'worker-obstacle',summary:t.summary}])},{signal:controller.signal}));
    if(this.closed||controller.signal.aborted||t.status==='cancelled')return;
    t.history.push({phase:'oracle',agentId:'ceo',at:this.clock(),outcome:out});t.summary=out.summary;t.updatedAt=this.clock();
    if(t.escalationRound>=3){t.status='awaiting_commander';t.summary+=' Batas tiga putaran analisis tambahan tercapai. Menunggu Commander.';}
    else{
     const candidates=t.skill==='development_fix'?['fixer-'+t.target,t.target,'noc']:t.skill==='release_plan'?['release','fixer-'+t.target,t.target]:[t.target,'noc','fixer-'+t.target];
     const tried=t.history.filter(h=>h.phase==='peer').map(h=>h.agentId);
     const eligible=id=>candidates.includes(id)&&this.s.agents.some(a=>a.id===id&&a.enabled)&&id!=='ceo';
     const next=eligible(out.nextAgent)&&!tried.includes(out.nextAgent)?out.nextAgent:candidates.find(id=>eligible(id)&&!tried.includes(id))||candidates.find(eligible);
     if(!next){t.status='awaiting_commander';t.summary+=' Tidak ada agent sesuai bidang yang aktif.';}
     else{t.escalationRound++;t.peerAgent=next;t.phase='peer';t.status='peer_queued';t.checkpoint={phase:'peer_queued',agentId:next,round:t.escalationRound};}
    }
    this.event(t.status==='awaiting_commander'?'task.commander_required':'task.peer_analysis',t.id,{round:t.escalationRound,agentId:t.peerAgent});this.persist();
   }catch(e){if(!this.closed&&!controller.signal.aborted&&t.status!=='cancelled'){t.status='awaiting_commander';t.summary='CEO Oracle tidak tersedia. Progres dan bukti tersimpan; Commander dapat meninjau hambatan.';this.persist();}}
   finally{this.oracleJob=null;this.schedule();}
  })();
 }
 async close(){if(this.closed)return;this.closed=true;clearTimeout(this.timer);for(const job of this.active.values())job.controller.abort();this.oracleJob?.controller.abort();this.persist();this.release();}
}
function createOfficeApi(options={}){
 let runtime=null;const initialize=()=>runtime??=(options.runtime||new OfficeOrchestrator(options));
 const attempts=new Map();
 const send=(res,status,body)=>{if(res.destroyed||res.writableEnded)return;res.writeHead(status,{'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store','X-Content-Type-Options':'nosniff'});res.end(JSON.stringify(body));};
 async function handle(req,res){
  if(!req.url.startsWith('/api/office/'))return false;
  try{
   const host=req.headers.host||'',peer=req.socket.remoteAddress;
   if(!['127.0.0.1','::1','::ffff:127.0.0.1'].includes(peer)||!/^(localhost|127\.0\.0\.1|\[::1\]):\d{1,5}$/.test(host))throw error('Host tidak diizinkan.',403);
   if(req.headers.origin&&req.headers.origin!==`http://${host}`)throw error('Origin tidak diizinkan.',403);
   const url=new URL(req.url,'http://localhost');if(url.search)throw error('Query tidak diizinkan.');
   if(req.method==='GET'&&url.pathname==='/api/office/state'){send(res,200,initialize().snapshot());return true;}
   if(!['POST','PATCH'].includes(req.method))throw error('Endpoint tidak tersedia.',404);
   if(req.headers.origin!==`http://${host}`)throw error('Origin wajib.',403);
   if(!/^application\/json(?:;|$)/i.test(req.headers['content-type']||''))throw error('Gunakan JSON.',415);
   let size=0;const chunks=[];for await(const part of req){size+=part.length;if(size>8192)throw error('Pesan terlalu besar.',413);chunks.push(part);}
   let body;try{body=JSON.parse(Buffer.concat(chunks).toString('utf8'));}catch{throw error('JSON tidak valid.');}
   if(!record(body))throw error('Body harus objek.');
   const office=initialize();let result;
   if(req.method==='POST'&&url.pathname==='/api/office/plan'){
    if(Object.keys(body).join(',')!=='prompt')throw error('Parameter rencana tidak valid.');
    const entry=attempts.get(peer),now=Date.now();if(entry&&entry.until>now&&entry.count>=12)throw error('Batas 12 permintaan per menit.',429);attempts.set(peer,entry&&entry.until>now?{...entry,count:entry.count+1}:{until:now+60000,count:1});
    const controller=new AbortController(),cancel=()=>controller.abort();res.once('close',cancel);try{result=await office.plan(body.prompt,{signal:controller.signal});}finally{res.removeListener('close',cancel);}
   }else{
    const confirm=url.pathname.match(/^\/api\/office\/plans\/([a-f0-9-]{36})\/confirm$/),cancel=url.pathname.match(/^\/api\/office\/tasks\/([a-f0-9-]{36})\/cancel$/),agent=url.pathname.match(/^\/api\/office\/agents\/([a-z-]{1,40})$/);
    if(req.method==='POST'&&(confirm||cancel)){if(Object.keys(body).length)throw error('Parameter tindakan tidak valid.');result=confirm?office.confirm(confirm[1]):office.cancel(cancel[1]);}
    else if(req.method==='PATCH'&&agent)result=office.updateAgent(agent[1],body);
    else throw error('Endpoint tidak tersedia.',404);
   }
   send(res,200,result);
  }catch(e){send(res,e.status||502,{error:e.status?e.message:'Orkestrasi tidak tersedia. Progres terakhir tetap tersimpan.'});}
  return true;
 }
 return {handle,initialize,close:async()=>{if(runtime)await runtime.close();},get runtime(){return runtime;}};
}
module.exports={OfficeOrchestrator,createOfficeApi,boundedOutcome};
