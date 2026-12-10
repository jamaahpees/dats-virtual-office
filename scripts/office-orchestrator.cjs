'use strict';
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
const registry=require('../config/agent-profiles.json');
const {validatePlan,invokePlanner,invokeDiscussion}=require('./office-planner.cjs');
const {invokeWorker,invokeOracle,invokeFixerModel}=require('./hermes-workers.cjs');
const {createOfficeChat}=require('./office-chat.cjs');
const {runDevelopmentTask}=require('./development-fixer.cjs');
const {sandboxConfigForTarget}=require('./hermes-development-readiness.cjs');
const {runTunnelRepair,CONNECTORS,healthyTunnel}=require('./truenas-repair.cjs');
const {observeVps,configuredObserveTargets}=require('./vps-observer.cjs');
const {AgentFactory}=require('./agent-factory.cjs');
const {createHermesProfileRegistry}=require('./hermes-profile-registry.cjs');
const {invokeFactory}=require('./factory-worker.cjs');
const clone=x=>JSON.parse(JSON.stringify(x)),record=x=>x&&typeof x==='object'&&!Array.isArray(x);
const FINAL=new Set(['completed','cancelled','awaiting_commander']);
const COMBOS=['dashboard-low','dashboard-medium','dashboard-high','dashboard-ceo-oracle'];
const sensitive=x=>/-----BEGIN .*PRIVATE KEY-----|\bsk-[a-zA-Z0-9_-]{16,}|\bgh[pousr]_[a-zA-Z0-9]{20,}|(?:https?|postgres(?:ql)?):\/\/[^\s/:]+:[^\s/@]+@/.test(x);
const key=x=>crypto.createHash('sha256').update(JSON.stringify(x)).digest('hex');
const error=(message,status=400)=>Object.assign(Error(message),{status});
function healthVerified(evidence,observations=[]){
 const required=['http','service','errors','dependencies'];
 const latest=new Map();
 for(const e of evidence)if(e&&required.includes(e.type))latest.set(JSON.stringify([e.type,e.target||'',e.name||'',e.url||'',e.port??'']),e);
 // Fresh executor observations remain authoritative even when a model repeats a passing claim.
 return required.every(type=>[...latest.values()].some(e=>e.type===type))&&[...latest.values(),...observations].every(e=>e.verified===true);
}
function storageAuditVerified(evidence){
 const records=Array.isArray(evidence)?evidence:[];
 return ['storage-host','docker-storage'].every(type=>records.some(item=>item?.type===type&&item.target==='router'&&item.verified===true))&&['9router','10router'].every(container=>records.some(item=>item?.type==='container-storage'&&item.target==='router'&&item.container===container&&item.verified===true));
}
function repairVerified(task,evidence){
 const aliases=task.params.connector==='all'?Object.keys(CONNECTORS):[task.params.connector];
 return aliases.every(alias=>healthyTunnel(evidence.findLast(e=>e?.type==='tunnel-observation'&&e.name===CONNECTORS[alias])));
}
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
  this.development=options.development||((task,opts)=>runDevelopmentTask(task,{...opts,invokeModel:data=>invokeFixerModel({...data,combo:task.preset}),sandbox:sandboxConfigForTarget(task.params.target)}));
  this.repair=options.repair||runTunnelRepair;
  this.dir=path.resolve(options.directory||path.join(__dirname,'../logs/office-runtime'));fs.mkdirSync(this.dir,{recursive:true});
  if(fs.lstatSync(this.dir).isSymbolicLink())throw Error('Runtime directory must not be a symlink.');
  this.file=path.join(this.dir,'state.json');this.lock=path.join(this.dir,'runtime.lock');this.lockToken=crypto.randomUUID();this.acquire();
  this.active=new Map();this.oracleJob=null;this.closed=false;this.timer=null;this.planning=0;
  try{
   this.factory=options.factory||new AgentFactory({directory:path.join(this.dir,'factory'),clock:this.clock});this.factoryWorker=options.factoryWorker||invokeFactory;
   this.s=fs.existsSync(this.file)?JSON.parse(fs.readFileSync(this.file,'utf8')):{version:1,agents:registry.profiles.map(p=>({id:p.id,label:p.id==='ceo'?'CEO Oracle':p.id,division:p.division,preset:p.combo,enabled:true})),tasks:[],plans:[],context:[],events:[]};
   if(this.s.version!==1||!Array.isArray(this.s.tasks)||!Array.isArray(this.s.plans)||!Array.isArray(this.s.agents)||!Array.isArray(this.s.context))throw Error('State orkestrasi tidak valid; tidak direset otomatis.');
   if(Object.hasOwn(this.s,'migrationFreeze')&&typeof this.s.migrationFreeze!=='boolean')throw Error('Invalid persisted migration freeze.');
   for(const t of this.s.tasks){validatePlan({reply:'Stored scope',steps:[{skill:t.skill,params:t.params,depends:[]}]},{profiles:this.factory.profiles(true)});if(!this.factory.s.employees.some(p=>p.id===t.agentId)||t.approval?.fingerprint!==this.fingerprint(t))throw Error('Scope tugas tersimpan tidak cocok dengan persetujuan.');
    if(!FINAL.has(t.status)&&!['queued','running','reconciling','escalating','peer_queued','peer_running','paused'].includes(t.status))throw Error('Status tugas tersimpan tidak valid.');
    if(['running','peer_running','reconciling'].includes(t.status)){t.status='reconciling';t.recovering=true;t.summary='Memulihkan checkpoint dan memeriksa progres terakhir sebelum melanjutkan.';}
   }
   this.factory.reconcileTasks([]);
   // Reconcile a crash between durable completion and the separate XP write.
   for(const task of this.s.tasks)if(task.status==='completed'&&this.factory.s.employees.some(a=>a.id===task.agentId&&a.lifecycle!=='archived')){try{this.factory.awardTask(task);}catch{}}
   this.syncFactory();
   this.s.repairCooldowns??={};
   if(!record(this.s.repairCooldowns)||Object.entries(this.s.repairCooldowns).some(([alias,at])=>!Object.hasOwn(CONNECTORS,alias)||!Number.isFinite(at)))throw Error('Checkpoint cooldown tidak valid.');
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
 persist(){
  const temp=this.file+'.'+process.pid+'.'+crypto.randomUUID()+'.tmp';let fd;
  try{
   fd=fs.openSync(temp,'wx',0o600);fs.writeFileSync(fd,JSON.stringify(this.s,null,2));fs.fsyncSync(fd);fs.closeSync(fd);fd=undefined;fs.renameSync(temp,this.file);
   if(process.platform!=='win32'){fd=fs.openSync(this.dir,'r');fs.fsyncSync(fd);fs.closeSync(fd);fd=undefined;}
  }catch(e){this.storageError=true;throw e;}
  finally{if(fd!==undefined)fs.closeSync(fd);if(fs.existsSync(temp))fs.unlinkSync(temp);}
 }
 event(type,taskId,detail={}){this.s.events.push({id:crypto.randomUUID(),type,taskId,at:this.clock(),...detail});if(this.s.events.length>500)this.s.events.shift();}
 syncFactory(){
  for(const p of this.factory.profiles()){
   const a=this.s.agents.find(a=>a.id===p.id);if(!a)this.s.agents.push({id:p.id,label:p.label,division:p.division,preset:p.combo,enabled:p.enabled,factory:true,profileVersion:p.version,runtimeStatus:p.runtimeStatus});
   else if(p.version>1||!registry.profiles.some(x=>x.id===p.id)){Object.assign(a,{label:p.label,division:p.division,preset:p.combo,enabled:p.enabled,factory:true,profileVersion:p.version,runtimeStatus:p.runtimeStatus});}
   else if(p.lifecycle!=='active'){a.enabled=false;}
   const current=this.s.agents.find(a=>a.id===p.id);Object.assign(current,{templateId:p.templateId,factoryManaged:p.id!==p.templateId||p.version>1,progression:clone(p.progression)});
  }
  for(const a of this.s.agents)if(this.factory.get(a.id).lifecycle==='archived'){a.enabled=false;a.lifecycle='archived';}
 }
 actorFor(step){
  const requested=actorFor(step);
  if(['factory_task','agent_analysis'].includes(step.skill)&&this.factory.s.employees.some(a=>a.id===requested&&a.lifecycle==='active'))return requested;
  return this.factory.profiles().find(p=>p.templateId===requested&&p.enabled)?.id||requested;
 }
 factoryAction(action,id,body){
  if(!record(body))throw error('Body harus objek.');
  const allowed={create:['templateId','id','displayName'],propose:['expectedRevision','patch'],evaluate:['expectedRevision'],activate:['expectedRevision','digest'],disable:['expectedRevision'],enable:['expectedRevision'],archive:['expectedRevision'],restore:['expectedRevision','version']}[action];
  if(!allowed||Object.keys(body).some(k=>!allowed.includes(k))||allowed.filter(k=>action!=='create'||k!=='displayName').some(k=>!Object.hasOwn(body,k)))throw error('Parameter factory tidak valid.');
  if(['activate','enable','archive'].includes(action)&&this.s.tasks.some(t=>t.agentId===id&&!['completed','cancelled','awaiting_commander'].includes(t.status)))throw error('Agent memiliki tugas belum selesai; pause/cancel atau drain dahulu.',409);
  const result=action==='create'?this.factory.create(body):this.factory[action](id,body);
  if(action==='enable'){const a=this.s.agents.find(a=>a.id===id);if(a)a.enabled=true;}
  if(action==='disable')for(const t of this.s.tasks.filter(t=>t.agentId===id&&['queued','peer_queued','reconciling'].includes(t.status))){t.status='awaiting_commander';t.summary='Agent dinonaktifkan; histori dipertahankan. Commander perlu mengalihkan tugas.';this.event('task.commander_required',t.id);}
  this.syncFactory();this.persist();this.schedule();return result;
 }
 async proposeProfileByCeo(id,body,{signal}={}){
  if(!record(body)||Object.keys(body).sort().join(',')!=='expectedRevision,instruction'||typeof body.instruction!=='string'||!body.instruction.trim()||body.instruction.length>2000||sensitive(body.instruction))throw error('Instruksi revisi profil tidak valid.');
  const employee=this.factory.get(id);this.factory.check(employee,body);if(this.planning>=2)throw error('Oracle sedang menangani dua permintaan.',429);
  this.planning++;let proposal;try{proposal=await this.factoryWorker({...this.factory.profile('ceo'),combo:'dashboard-ceo-oracle'},{target:id,instruction:body.instruction,currentProfile:employee.candidate?.spec||this.factory.version(employee).spec,immutablePolicy:this.factory.template(employee.templateId).contract.guards},{mode:'proposal',signal});}finally{this.planning--;}
  if(signal?.aborted||this.closed)throw error('Usulan dibatalkan.',409);
  const candidate=this.factory.propose(id,{expectedRevision:body.expectedRevision,patch:proposal.patch},'ceo');this.event('factory.ceo_proposal',null,{agentId:id,digest:candidate.candidate.digest});this.persist();return {employee:candidate,summary:proposal.summary,activationRequired:true};
 }
 fingerprint(t){return key({id:t.id,skill:t.skill,params:t.params,agentId:t.agentId,dependencies:t.dependencies,...(t.skill==='factory_task'?{profileVersion:t.profileVersion,profileDigest:t.profileDigest}:{})});}
 task(id){const t=this.s.tasks.find(t=>t.id===id);if(!t)throw error('Tugas tidak ditemukan.',404);return t;}
 snapshot(){
  const oracleBusy=!!this.oracleJob||[...this.active.keys()].some(id=>{const t=this.task(id);return t.skill==='infra_repair'&&t.checkpoint?.stage==='oracle_decision';});
  return clone({maxWorkers:3,activeWorkers:this.active.size,oracleBusy,migration:this.migrationStatus(),agents:this.s.agents.filter(a=>a.lifecycle!=='archived').map(a=>({...a,busy:a.id==='ceo'?oracleBusy||this.planning>0:[...this.active.values()].some(j=>j.agentId===a.id)})),tasks:this.s.tasks,plans:this.s.plans.filter(p=>p.status==='planned'),events:this.s.events.slice(-80)});
 }
 migrationStatus(){return {owner:'legacy-dats',frozen:this.s.migrationFreeze===true,activeWorkers:this.active.size,oracleBusy:!!this.oracleJob,planning:this.planning,nativeCutoverComplete:false};}
 setMigrationFreeze(frozen){
  if(typeof frozen!=='boolean')throw error('Migration freeze must be explicit.',400);
  if(this.closed||this.storageError)throw error('Runtime unavailable.',503);
  if(!frozen&&this.s.nativeCutoverComplete===true)throw error('Native ownership requires reconciliation before resume.',423);
  this.s.migrationFreeze=frozen;clearTimeout(this.timer);this.timer=null;
  this.event(frozen?'migration.frozen':'migration.resumed',null,{owner:'legacy-dats'});this.persist();if(!frozen)this.schedule();
  return {...this.migrationStatus(),inFlightPolicy:'drain-existing-only',historyPreserved:true,approvalImported:false};
 }
 assertDispatchAvailable(){
  if(this.closed||this.storageError)throw error('Runtime unavailable.',503);
  if(this.s.migrationFreeze===true)throw error('Legacy scheduler frozen for migration.',423);
 }
 async plan(prompt,{signal}={}){
  this.assertDispatchAvailable();
  if(typeof prompt!=='string'||!prompt.trim()||prompt.length>2000||sensitive(prompt))throw error('Pesan kosong, terlalu panjang, atau memuat credential.');
  if(this.planning>=2)throw error('Oracle sedang menangani dua permintaan; coba sebentar lagi.',429);
  if(this.s.tasks.filter(t=>!FINAL.has(t.status)).length>=100)throw error('Antrean mencapai batas 100 tugas.',429);
  this.syncFactory();this.planning++;
  let answer;try{answer=await this.planner({prompt:prompt.trim(),context:clone(this.s.context.slice(-6)),profiles:this.factory.profiles().filter(p=>this.s.agents.find(a=>a.id===p.id)?.enabled)},{signal});}finally{this.planning--;}
  const validated=validatePlan({reply:answer.reply,steps:answer.steps},{profiles:this.factory.profiles()});if(sensitive(JSON.stringify(validated)))throw error('Rencana memuat credential; ditolak.');
  if(signal?.aborted)throw error('Permintaan rencana dibatalkan.',409);
  this.assertDispatchAvailable();
  const context=()=>{this.s.context.push({role:'user',text:prompt.trim()},{role:'assistant',text:validated.reply});this.s.context=this.s.context.slice(-12);};
  const output={...validated,model:String(answer.model||'dashboard-ceo-oracle').slice(0,160),combo:'dashboard-ceo-oracle'};
  if(!validated.steps.length){context();this.persist();return output;}
  for(const s of validated.steps){const agent=this.s.agents.find(a=>a.id===this.actorFor(s));if(!agent?.enabled)throw error('Agent '+this.actorFor(s)+' standby; aktivasi eksplisit diperlukan.',409);}
  const stepKeys=validated.steps.map(s=>key(scope(s))),existing=stepKeys.map(k=>this.s.tasks.find(t=>t.scopeKey===k&&!['completed','cancelled'].includes(t.status)));
  if(existing.every(Boolean)){context();this.persist();return {...output,reply:'Tugas dengan tujuan dan target ini masih aktif. '+existing.map(t=>t.id+': '+t.status).join('; '),duplicateTaskId:existing[0].id,taskIds:existing.map(t=>t.id)};}
  const fingerprint=key(validated.steps.map(scope)),old=this.s.plans.find(p=>p.fingerprint===fingerprint&&p.status==='planned'&&p.expiresAt>this.clock());
  if(old){context();this.persist();return {...output,planId:old.id};}
  const p={id:crypto.randomUUID(),prompt:prompt.trim(),reply:validated.reply,steps:validated.steps,fingerprint,stepKeys,status:'planned',createdAt:this.clock(),expiresAt:this.clock()+15*60000,model:output.model,taskIds:[]};this.s.plans.push(p);context();this.event('plan.created',null,{planId:p.id});this.persist();return {...output,planId:p.id};
 }
 confirm(id){
  this.assertDispatchAvailable();
  const p=this.s.plans.find(p=>p.id===id);if(!p)throw error('Rencana tidak ditemukan.',404);
  if(p.status==='confirmed')return {planId:p.id,taskIds:[...p.taskIds],alreadyConfirmed:true};
  if(p.status!=='planned'||p.expiresAt<=this.clock())throw error('Rencana kedaluwarsa atau sudah dibatalkan.',409);
  validatePlan({reply:p.reply,steps:p.steps},{profiles:this.factory.profiles()});if(key(p.steps.map(scope))!==p.fingerprint)throw error('Scope rencana berubah.',409);
  for(const step of p.steps)if(!this.s.agents.find(a=>a.id===this.actorFor(step))?.enabled)throw error('Agent standby; rencana belum dijalankan.',409);
  if(this.s.tasks.filter(t=>!FINAL.has(t.status)).length+p.steps.filter((s,i)=>!this.s.tasks.some(t=>t.scopeKey===p.stepKeys[i]&&!['completed','cancelled'].includes(t.status))).length>100)throw error('Antrean mencapai batas 100 tugas.',429);
  const before=clone(this.s);
  try{
   for(let i=0;i<p.steps.length;i++){
    const step=p.steps[i],existing=this.s.tasks.find(t=>t.scopeKey===p.stepKeys[i]&&!['completed','cancelled'].includes(t.status));if(existing){p.taskIds.push(existing.id);continue;}
    const t={id:crypto.randomUUID(),planId:p.id,skill:step.skill,params:clone(step.params),target:step.params.target,agentId:this.actorFor(step),title:({application_health:'Periksa kondisi ',infra_repair:'Pulihkan tunnel ',development_fix:'Perbaiki source ',agent_analysis:'Analisis ',release_plan:'Rencana release '}[step.skill])+step.params.target,objective:step.params.instruction||step.params.question||p.prompt,priority:['application_health','infra_repair'].includes(step.skill)&&/down|gangguan|mati|error|darurat|urgent/i.test(p.prompt)?0:1,status:'queued',phase:'worker',scopeKey:p.stepKeys[i],dependencies:step.depends.map(n=>p.taskIds[n]),createdAt:this.clock(),updatedAt:this.clock(),summary:'Delegasi dikonfirmasi Commander; menunggu slot worker.',evidence:[],history:[],escalationRound:0,checkpoint:{phase:'queued'},approval:{actor:'commander',at:this.clock()}};
    if(step.skill==='factory_task'){const profile=this.factory.profile(t.agentId);t.title='Spesialis '+step.params.target;t.profileVersion=profile.version;t.profileDigest=profile.digest;t.modelCombo=step.params.complexity?'dashboard-'+step.params.complexity:profile.combo;}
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
  if(a.factory&&!registry.profiles.some(p=>p.id===id))throw error('Profil factory diubah melalui kandidat versi dan review.',409);
  if('preset'in body){let employee=this.factory.get(id);employee=this.factory.propose(id,{expectedRevision:employee.revision,patch:{modelPreset:body.preset}});employee=this.factory.evaluate(id,{expectedRevision:employee.revision});this.factory.activate(id,{expectedRevision:employee.revision,digest:employee.candidate.digest});}
  if('enabled'in body){const employee=this.factory.get(id);if(body.enabled&&employee.lifecycle==='disabled')this.factory.enable(id,{expectedRevision:employee.revision});else if(!body.enabled&&employee.lifecycle==='active')this.factory.disable(id,{expectedRevision:employee.revision});}
  Object.assign(a,body);this.persist();this.schedule();return clone(a);
 }
 cancel(id){const t=this.task(id);if(['completed','cancelled'].includes(t.status))return {id,status:t.status};t.status='cancelled';t.updatedAt=this.clock();t.summary='Dibatalkan Commander; hasil terlambat tidak akan menyelesaikan tugas.';this.persist();this.active.get(id)?.controller.abort();if(this.oracleJob?.id===id)this.oracleJob.controller.abort();this.event('task.cancelled',id);this.persist();return {id,status:t.status};}
 pause(id){
  const t=this.task(id);if(t.status==='paused')return {id,status:t.status};
  if(FINAL.has(t.status))throw error('Tugas sudah selesai atau memerlukan tinjauan Commander.',409);
  t.pausedFrom=t.status;t.status='paused';t.updatedAt=this.clock();t.summary='Dijeda Commander. Operasi yang sudah terkirim akan diperiksa saat dilanjutkan.';this.event('task.paused',id);this.persist();
  this.active.get(id)?.controller.abort();if(this.oracleJob?.id===id)this.oracleJob.controller.abort();return {id,status:t.status};
 }
 resume(id){
  this.assertDispatchAvailable();
  const t=this.task(id);if(t.status!=='paused')throw error('Hanya tugas yang dijeda dapat dilanjutkan.',409);
  if(this.active.has(id)||this.oracleJob?.id===id)throw error('Operasi sebelumnya belum berhenti; tunggu sebelum melanjutkan.',409);
  if(t.approval?.fingerprint!==this.fingerprint(t))throw error('Scope berubah; persetujuan sebelumnya tidak berlaku.',409);
  t.status=t.pausedFrom==='escalating'?'escalating':['queued','peer_queued'].includes(t.pausedFrom)?t.pausedFrom:'reconciling';delete t.pausedFrom;t.updatedAt=this.clock();t.summary='Dilanjutkan dengan scope persetujuan semula; checkpoint diperiksa tanpa mengulang operasi.';this.event('task.resumed',id);this.persist();this.schedule();return {id,status:t.status};
 }
 schedule(){if(this.closed||this.storageError||this.s.migrationFreeze===true||this.options.autoStart===false||this.timer)return;this.timer=setTimeout(()=>{this.timer=null;try{this.pump();}catch(e){this.storageError=true;}},10);this.timer.unref?.();}
 pump(){
  if(this.closed||this.storageError||this.s.migrationFreeze===true)return;
  const list=this.s.tasks.filter(t=>!FINAL.has(t.status)).sort((a,b)=>a.priority-b.priority||a.createdAt-b.createdAt);
  for(const t of list){
   if(t.status==='paused')continue;
   if(t.approval.fingerprint!==this.fingerprint(t)){t.status='awaiting_commander';t.summary='Scope berubah; persetujuan sebelumnya tidak berlaku.';this.persist();continue;}
   if(t.skill==='factory_task'){const profile=this.factory.profile(t.agentId);if(!profile||profile.version!==t.profileVersion||profile.digest!==t.profileDigest){t.status='awaiting_commander';t.summary='Versi profil berubah setelah delegasi; tinjau rencana baru sebelum menjalankan.';this.persist();continue;}}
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
  this.assertDispatchAvailable();
  const controller=new AbortController(),job={controller,agentId};this.active.set(t.id,job);this.factory.startTask(agentId,t.id);
  const recovering=t.status==='reconciling';t.status=recovering?'reconciling':t.phase==='peer'?'peer_running':'running';t.updatedAt=this.clock();t.checkpoint={...t.checkpoint,phase:t.phase,agentId,operationId:t.checkpoint.operationId||crypto.randomUUID(),startedAt:t.checkpoint.startedAt||this.clock()};this.persist();
  (async()=>{
   try{
    // Production repair is a fixed allowlist; other observations remain read-only.
    let vpsObs=null;
    if(t.phase==='worker'&&['application_health','storage_audit'].includes(t.skill)&&this.observer){
     try{vpsObs=await this.observer(t.target,{signal:controller.signal,scope:t.skill});}catch{}
     if(this.closed||controller.signal.aborted)return;
     t.healthObservations=Array.isArray(vpsObs)?clone(vpsObs):[];t.observationUnavailable=!t.healthObservations.length;
    }
    if(t.skill==='application_health'){
     const checks=new Set(['http','service','errors','dependencies']);
     // Old check results are history, not evidence for this execution. Peer analysis also cannot complete health checks.
     t.evidence=[...t.evidence.filter(e=>!checks.has(e?.type)),...(Array.isArray(vpsObs)?vpsObs:[])].slice(-30);
    }else if(t.skill==='storage_audit'){
     const storageTypes=new Set(['storage-host','docker-storage','container-storage']);
     t.evidence=[...t.evidence.filter(e=>!storageTypes.has(e?.type)),...(Array.isArray(vpsObs)?vpsObs:[])].slice(-30);
    }else if(vpsObs&&vpsObs.length){t.evidence=[...t.evidence,...vpsObs].slice(-30);}
    let out;if(t.skill==='infra_repair')out=await this.repair(clone(t),{
     signal:controller.signal,clock:this.clock,
     ...(this.options.repairAdapter?{adapter:this.options.repairAdapter}:{}),
     ...(this.options.repairDecision?{decide:this.options.repairDecision}:{}),
     ...(this.options.repairWait?{wait:this.options.repairWait}:{}),
     lastMutationAt:alias=>this.s.repairCooldowns[alias],
     save:checkpoint=>{
      if(this.closed||this.storageError||controller.signal.aborted||t.status==='paused'||t.status==='cancelled')throw Error('Operasi dihentikan.');
      t.checkpoint=clone(checkpoint);t.updatedAt=this.clock();
      for(const [alias,entry] of Object.entries(checkpoint.repair||{}))if(Object.hasOwn(CONNECTORS,alias))for(const attempt of entry.attempts||[])if(Number.isFinite(attempt.at))this.s.repairCooldowns[alias]=Math.max(this.s.repairCooldowns[alias]??-Infinity,attempt.at);
      this.persist();
     }
    });
    else if(t.phase!=='peer'&&t.skill==='factory_task'){
     const baseProfile=this.factory.profile(agentId),profile={...baseProfile,combo:t.params.complexity?'dashboard-'+t.params.complexity:baseProfile.combo};
     if(t.params.project!=='analysis'){
      const developmentTask={...clone(t),target:t.params.project,params:{target:t.params.project,instruction:t.params.instruction},preset:profile.combo};
      out=await runDevelopmentTask(developmentTask,{signal:controller.signal,invokeModel:data=>this.factoryWorker(profile,{taskId:t.id,...data},{mode:'fixer',signal:controller.signal}),sandbox:sandboxConfigForTarget(t.params.project)});
     }else out=await this.factoryWorker(profile,{taskId:t.id,instruction:t.params.instruction,acceptanceCriteria:t.params.acceptanceCriteria,evidence:clone(t.evidence)},{signal:controller.signal,mode:'analysis'});
     if(!controller.signal.aborted&&out.status==='completed'){
      const review=await this.factoryWorker({...this.factory.profile('ceo'),combo:'dashboard-ceo-oracle'},{taskId:t.id,instruction:t.params.instruction,acceptanceCriteria:t.params.acceptanceCriteria,workerOutput:out},{signal:controller.signal,mode:'review'});
      if(!review?.verified||review.model!=='dashboard-ceo-oracle'||!Array.isArray(review.criteria)||review.criteria.length!==t.params.acceptanceCriteria.length||review.criteria.some((c,i)=>c.criterion!==t.params.acceptanceCriteria[i]||c.passed!==true)||review.accepted!==true){out={status:'incapable',summary:review?.summary||'CEO belum menerima hasil spesialis.',evidence:out.evidence||[],artifacts:out.artifacts||[]};}
      else{out={...out,evidence:[...(Array.isArray(out.evidence)?out.evidence:[out.evidence]),{type:'ceo-review',verified:true,model:review.model,taskId:t.id,criteria:review.criteria,summary:review.summary,...(review.staffDevelopment?{staffDevelopment:review.staffDevelopment}:{})}]};this.factory.markVerified(agentId,profile.combo);}
     }
    }
    else if(t.phase!=='peer'&&t.skill==='development_fix')out=await this.development({...clone(t),preset:this.s.agents.find(a=>a.id===agentId).preset},{signal:controller.signal});
    else if(!registry.profiles.some(p=>p.id===this.factory.get(agentId).templateId)||t.skill==='agent_analysis'&&(agentId!==this.factory.get(agentId).templateId||this.factory.profile(agentId)?.version>1))out=await this.factoryWorker(this.factory.profile(agentId),{taskId:t.id,instruction:t.objective,acceptanceCriteria:['Berikan analisis sesuai scope dan bukti; ungkapkan asumsi serta hambatan.'],evidence:clone(t.evidence)},{signal:controller.signal,mode:'analysis'});
    else out=await this.worker({id:t.id,agentId:this.factory.get(agentId).templateId,target:t.target,kind:t.skill==='storage_audit'?'storage_audit':t.phase==='peer'||t.skill!=='application_health'?'analysis':'application_health',objective:t.objective,evidence:clone(t.evidence),combo:this.s.agents.find(a=>a.id===agentId).preset},{signal:controller.signal});
    if(this.closed||controller.signal.aborted||['cancelled','paused'].includes(t.status))return;
    out=boundedOutcome(out);if(out.retryable&&t.skill!=='infra_repair'){t.status=t.phase==='peer'?'peer_queued':'queued';t.retryAt=this.clock()+2000;t.summary='Worker Hermes sedang penuh; tugas tetap mengantre tanpa eskalasi palsu.';this.persist();return;}
    t.history.push({phase:t.phase,agentId,at:this.clock(),outcome:out});t.history=t.history.slice(-10);t.evidence=[...t.evidence,...out.evidence].slice(-30);t.summary=out.summary;t.updatedAt=this.clock();if(out.artifacts.length)t.artifacts=out.artifacts;t.checkpoint={...t.checkpoint,phase:'outcome_received',receivedAt:this.clock()};
    const complete=out.status==='completed'&&(t.skill!=='application_health'||t.phase==='worker'&&!t.observationUnavailable&&healthVerified([...t.healthObservations||[],...out.evidence],t.healthObservations||[]))&&(t.skill!=='storage_audit'||t.phase==='worker'&&storageAuditVerified(t.evidence))&&(t.skill!=='infra_repair'||repairVerified(t,out.evidence))&&(t.skill!=='development_fix'||t.phase==='worker'&&out.evidence.some(e=>e?.verification?.testsExecuted===true&&e?.verification?.sandbox?.passed===true))&&(t.skill!=='factory_task'||t.phase==='worker'&&out.evidence.some(e=>e?.type==='ceo-review'&&e.verified===true)&&(t.params.project==='analysis'||out.evidence.some(e=>e?.verification?.testsExecuted===true&&e?.verification?.sandbox?.passed===true)));
    if(complete){t.status='completed';this.persist();this.event('task.completed',t.id);try{this.factory.awardTask(t);}catch(e){this.event('factory.xp-skipped',t.id,{reason:'verified-achievement-required'});}}
    else if(t.skill==='infra_repair'){t.status='awaiting_commander';t.summary=out.summary+' Perbaikan dibatasi; Commander perlu meninjau bukti.';this.event('task.commander_required',t.id);}
    else{t.status='escalating';t.summary=out.summary+' CEO Oracle meninjau hambatan.';this.event('task.escalated',t.id,{round:t.escalationRound});}
    this.persist();
   }catch(e){if(!this.closed&&!controller.signal.aborted&&!['cancelled','paused'].includes(t.status)){t.status=t.skill==='infra_repair'?'awaiting_commander':e.retryable?(t.phase==='peer'?'peer_queued':'queued'):'escalating';t.retryAt=e.retryable&&t.skill!=='infra_repair'?this.clock()+2000:0;t.summary=t.skill==='infra_repair'?'Perbaikan berhenti; checkpoint tersimpan untuk tinjauan Commander.':e.retryable?'Worker sedang penuh; menunggu slot.':'Worker tidak dapat menyelesaikan tugas. CEO meninjau hambatan.';t.history.push({phase:t.phase,agentId,at:this.clock(),outcome:{status:'incapable',summary:t.summary,evidence:[]}});this.persist();}}
   finally{if(!this.closed)this.factory.finishTask(agentId,t.id);this.active.delete(t.id);this.syncFactory();this.schedule();}
  })().catch(()=>{this.storageError=true;});
 }
 startOracle(t){
  this.assertDispatchAvailable();
  const controller=new AbortController();this.oracleJob={id:t.id,controller};t.updatedAt=this.clock();this.event('oracle.review',t.id,{round:t.escalationRound});this.persist();
  (async()=>{
   try{
    const out=boundedOutcome(await this.oracle({id:t.id,target:t.target,objective:'Tujuan: '+t.objective+'. Analisis hambatan dan usulkan agent sesuai bidang untuk pendapat tambahan. Ini tidak memberikan izin mutasi atau approval baru. Ringkas bukti dan pilihan untuk Commander bila belum terselesaikan.',evidence:clone(t.evidence.length?t.evidence:[{type:'worker-obstacle',summary:t.summary}])},{signal:controller.signal}));
    if(this.closed||controller.signal.aborted||['cancelled','paused'].includes(t.status))return;
    t.history.push({phase:'oracle',agentId:'ceo',at:this.clock(),outcome:out});t.summary=out.summary;t.updatedAt=this.clock();
    if(t.escalationRound>=3){t.status='awaiting_commander';t.summary+=' Batas tiga putaran analisis tambahan tercapai. Menunggu Commander.';}
    else if(t.skill==='factory_task'){t.status='awaiting_commander';t.summary+=' Satu unit kerja spesialis telah ditinjau Oracle; scope, input, atau pengujian perlu diperbaiki sebelum tugas baru. Tidak ada retry mutasi otomatis.';}
    else{
     const candidates=t.skill==='factory_task'?[t.target,this.factory.template(this.factory.get(t.target).templateId).escalation.reviewer].filter(id=>this.s.agents.some(a=>a.id===id)):t.skill==='development_fix'?['fixer-'+t.target,t.target,'noc']:t.skill==='release_plan'?['release','fixer-'+t.target,t.target]:[t.target,'noc','fixer-'+t.target];
     const mappedCandidates=candidates.map(id=>this.actorFor({skill:'application_health',params:{target:id}}));
     candidates.splice(0,candidates.length,...mappedCandidates);
     const tried=t.history.filter(h=>h.phase==='peer').map(h=>h.agentId);
     const eligible=id=>candidates.includes(id)&&this.s.agents.some(a=>a.id===id&&a.enabled)&&id!=='ceo';
     const next=eligible(out.nextAgent)&&!tried.includes(out.nextAgent)?out.nextAgent:candidates.find(id=>eligible(id)&&!tried.includes(id))||candidates.find(eligible);
     if(!next){t.status='awaiting_commander';t.summary+=' Tidak ada agent sesuai bidang yang aktif.';}
     else{t.escalationRound++;t.peerAgent=next;t.phase='peer';t.status='peer_queued';t.checkpoint={phase:'peer_queued',agentId:next,round:t.escalationRound};}
    }
    this.event(t.status==='awaiting_commander'?'task.commander_required':'task.peer_analysis',t.id,{round:t.escalationRound,agentId:t.peerAgent});this.persist();
   }catch(e){if(!this.closed&&!controller.signal.aborted&&!['cancelled','paused'].includes(t.status)){t.status='awaiting_commander';t.summary='CEO Oracle tidak tersedia. Progres dan bukti tersimpan; Commander dapat meninjau hambatan.';this.persist();}}
   finally{this.oracleJob=null;this.schedule();}
  })().catch(()=>{this.storageError=true;});
 }
 async close(){if(this.closed)return;this.closed=true;clearTimeout(this.timer);for(const job of this.active.values())job.controller.abort();this.oracleJob?.controller.abort();this.persist();this.release();}
}
function createOfficeApi(options={}){
 let runtime=null;const initialize=()=>runtime??=(options.runtime||new OfficeOrchestrator(options));
 const discussion=options.discussion||invokeDiscussion;
 let nativeProfiles=null;const profileRegistry=()=>nativeProfiles??=createHermesProfileRegistry({factory:initialize().factory});
 const attempts=new Map(),chatOptions=options.chatOptions||{},nativeChatEnabled=(chatOptions.env||process.env).HEP_NATIVE_CHAT==='true',chat=options.chat||createOfficeChat({...chatOptions,resolveProfile:id=>initialize().factory.profile(id),resolveBinding:(id,expected)=>profileRegistry().resolve(id,expected),profiles:()=>initialize().factory.profiles().map(p=>{const old=registry.profiles.find(a=>a.id===p.templateId);return !nativeChatEnabled&&old&&p.id===old.id&&p.version===1&&p.role===initialize().factory.template(p.templateId).soul?{...old,combo:p.combo}:{...p,factory:true,legacySkills:!!old};}),invoke:chatOptions.invoke||(async(payload)=>{
  const office=initialize(),p=office.factory.profile(payload.agentId);if(!p?.enabled)throw error('Agent standby; aktivasi eksplisit diperlukan.',409);
  if(office.snapshot().agents.find(a=>a.id===p.id)?.busy)throw error('Agent sedang bekerja; tunggu sebelum chat langsung.',409);
  if(registry.profiles.some(a=>a.id===p.id)&&p.version===1&&p.role===office.factory.template(p.templateId).soul)return require('./hermes-workers.cjs').invokeHermesChat(payload);
  const response=await office.factoryWorker({...p,combo:p.combo},{text:payload.text,selectedSkills:payload.skills,attachments:payload.attachments.map(a=>({filename:a.filename,size:a.size})),attachmentContentAvailable:false},{mode:'chat'});office.factory.markVerified(p.id,p.combo);office.syncFactory();office.persist();return response;
 })});
 const send=(res,status,body)=>{if(res.destroyed||res.writableEnded)return;res.writeHead(status,{'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store','X-Content-Type-Options':'nosniff'});res.end(JSON.stringify(body));};
 const authorize=(req,mutating=false)=>options.authorize?.(req,{mutating});
 const input=fn=>{try{return fn();}catch(e){if(!e.status)e.status=400;throw e;}};
 const readBody=async(req,limit)=>{let size=0;const chunks=[];for await(const part of req){size+=part.length;if(size>limit)throw error('Body terlalu besar.',413);chunks.push(part);}return Buffer.concat(chunks);};
 const attachmentName=value=>{let decoded;try{decoded=decodeURIComponent(value||'');}catch{throw error('Nama lampiran tidak valid.');}return decoded;};
 const attachmentHeaders=(name,size)=>({'Content-Type':'application/octet-stream','Content-Length':size,'Content-Disposition':`attachment; filename="${name.replace(/["\\]/g,'_')}"`,'X-Content-Type-Options':'nosniff','Cache-Control':'no-store','Referrer-Policy':'no-referrer'});
 async function handle(req,res){
  if(!req.url.startsWith('/api/office/'))return false;
  try{
   const host=req.headers.host||'',peer=req.socket.remoteAddress;
   if(!['127.0.0.1','::1','::ffff:127.0.0.1'].includes(peer)||!/^(localhost|127\.0\.0\.1|\[::1\]):\d{1,5}$/.test(host))throw error('Host tidak diizinkan.',403);
   if(req.headers.origin&&req.headers.origin!==`http://${host}`)throw error('Origin tidak diizinkan.',403);
   const url=new URL(req.url,'http://localhost');if(url.search)throw error('Query tidak diizinkan.');
   if(req.method==='GET'&&url.pathname==='/api/office/state'){authorize(req);send(res,200,initialize().snapshot());return true;}
   if(req.method==='GET'&&url.pathname==='/api/office/factory'){authorize(req);send(res,200,initialize().factory.snapshot());return true;}
   const factoryEmployee=url.pathname.match(/^\/api\/office\/factory\/employees\/([a-z][a-z0-9-]{1,39})$/);
   if(req.method==='GET'&&factoryEmployee){authorize(req);send(res,200,initialize().factory.get(factoryEmployee[1]));return true;}
   if(req.method==='GET'&&url.pathname==='/api/office/chat/settings'){authorize(req);send(res,200,chat.settings());return true;}
   const chatGet=url.pathname.match(/^\/api\/office\/chat\/([a-z][a-z0-9-]{1,39})$/);
   if(req.method==='GET'&&chatGet){const session=authorize(req);send(res,200,{agentId:chatGet[1],messages:chat.messages(chatGet[1],{actor:session?.user})});return true;}
   const attachmentDownload=url.pathname.match(/^\/api\/office\/attachments\/([a-f0-9-]{36})$/);
   if(req.method==='GET'&&attachmentDownload){authorize(req);const result=chat.readAttachment(attachmentDownload[1]);res.writeHead(200,attachmentHeaders(result.metadata.filename,result.data.length));res.end(result.data);return true;}
   if(req.method==='POST'&&url.pathname==='/api/office/attachments'){
    if(req.headers.origin!==`http://${host}`)throw error('Origin wajib.',403);authorize(req,true);
    const filename=input(()=>attachmentName(req.headers['x-dats-filename']));if(!filename)throw error('Nama lampiran wajib.');const limit=chat.settings().maxUploadBytes,data=await readBody(req,limit);
    const item=input(()=>chat.addAttachment({filename,data}));send(res,201,item);return true;
   }
   if(req.method==='DELETE'&&attachmentDownload){if(req.headers.origin!==`http://${host}`)throw error('Origin wajib.',403);authorize(req,true);chat.deleteAttachment(attachmentDownload[1]);send(res,200,{deleted:true});return true;}
   if(!['POST','PATCH','DELETE'].includes(req.method))throw error('Endpoint tidak tersedia.',404);
   if(req.headers.origin!==`http://${host}`)throw error('Origin wajib.',403);const session=authorize(req,true);
   if(req.method==='DELETE'&&attachmentDownload){chat.deleteAttachment(attachmentDownload[1]);send(res,200,{deleted:true});return true;}
   if(req.method==='DELETE')throw error('Endpoint tidak tersedia.',404);
   if(!/^application\/json(?:;|$)/i.test(req.headers['content-type']||''))throw error('Gunakan JSON.',415);
   const raw=await readBody(req,url.pathname.startsWith('/api/office/factory/')?40000:url.pathname==='/api/office/discussion'?20000:8192);let body;try{body=JSON.parse(raw.toString('utf8'));}catch{throw error('JSON tidak valid.');}
   if(!record(body))throw error('Body harus objek.');
   const office=initialize();let result;
   if(url.pathname.startsWith('/api/office/factory/')){const entry=attempts.get(peer),now=Date.now();if(entry&&entry.until>now&&entry.factoryCount>=60)throw error('Batas perubahan factory tercapai; coba sebentar lagi.',429);attempts.set(peer,entry&&entry.until>now?{...entry,factoryCount:(entry.factoryCount||0)+1}:{until:now+60000,count:0,factoryCount:1});}
   const factoryAction=url.pathname.match(/^\/api\/office\/factory\/employees\/([a-z][a-z0-9-]{1,39})\/(evaluate|activate|disable|enable|archive|restore)$/),ceoProposal=url.pathname.match(/^\/api\/office\/factory\/employees\/([a-z][a-z0-9-]{1,39})\/ceo-proposal$/);
   if(req.method==='POST'&&url.pathname==='/api/office/factory/employees')result=input(()=>office.factoryAction('create',null,body));
   else if(req.method==='PATCH'&&factoryEmployee)result=input(()=>office.factoryAction('propose',factoryEmployee[1],body));
   else if(req.method==='POST'&&ceoProposal){const controller=new AbortController(),cancel=()=>controller.abort();res.once('close',cancel);try{result=await office.proposeProfileByCeo(ceoProposal[1],body,{signal:controller.signal});}finally{res.removeListener('close',cancel);}}
   else if(req.method==='POST'&&factoryAction)result=input(()=>office.factoryAction(factoryAction[2],factoryAction[1],body));
   else if(req.method==='PATCH'&&url.pathname==='/api/office/chat/settings')result=input(()=>chat.updateSettings(body));
   else if(req.method==='PATCH'&&url.pathname.match(/^\/api\/office\/chat\/agents\/([a-z][a-z0-9-]{1,39})$/)){
    const id=url.pathname.split('/').at(-1);input(()=>chat.validateAgentPatch(id,body));const agent=office.snapshot().agents.find(a=>a.id===id);if(agent?.busy)throw error('Agent sedang bekerja; ubah preset saat idle.',409);
    if('preset'in body)office.updateAgent(id,{preset:body.preset});const remaining={...body};delete remaining.preset;result=Object.keys(remaining).length?chat.updateAgent(id,remaining):chat.settings().agents.find(a=>a.id===id);
   }else if(req.method==='POST'&&url.pathname.match(/^\/api\/office\/chat\/([a-z][a-z0-9-]{1,39})$/)){
    if(Object.keys(body).some(k=>!['text','attachmentIds'].includes(k))||typeof body.text!=='string'||body.attachmentIds!==undefined&&!Array.isArray(body.attachmentIds))throw error('Pesan chat tidak valid.');
    const entry=attempts.get(peer),now=Date.now();if(entry&&entry.until>now&&entry.chatCount>=30)throw error('Batas chat tercapai; coba sebentar lagi.',429);attempts.set(peer,entry&&entry.until>now?{...entry,chatCount:(entry.chatCount||0)+1}:{until:now+60000,count:0,chatCount:1});
    const chatId=url.pathname.split('/').at(-1);if(!office.snapshot().agents.find(a=>a.id===chatId)?.enabled)throw error('Agent standby; aktivasi eksplisit diperlukan.',409);
    const controller=new AbortController(),cancel=()=>controller.abort();res.once('close',cancel);try{result=await chat.send(chatId,body.text,body.attachmentIds||[],{actor:session?.user,requestId:req.headers['x-dats-request-id'],signal:controller.signal});}finally{res.removeListener('close',cancel);}
   }else if(req.method==='POST'&&url.pathname==='/api/office/plan'){
    if(Object.keys(body).join(',')!=='prompt')throw error('Parameter rencana tidak valid.');
    const entry=attempts.get(peer),now=Date.now();if(entry&&entry.until>now&&entry.count>=12)throw error('Batas 12 permintaan per menit.',429);attempts.set(peer,entry&&entry.until>now?{...entry,count:entry.count+1}:{until:now+60000,count:1});
    const controller=new AbortController(),cancel=()=>controller.abort();res.once('close',cancel);try{result=await office.plan(body.prompt,{signal:controller.signal});}finally{res.removeListener('close',cancel);}
   }else if(req.method==='POST'&&url.pathname==='/api/office/discussion'){
    if(Object.keys(body).length!==1||Object.keys(body)[0]!=='prompt'||typeof body.prompt!=='string'||!body.prompt.trim()||body.prompt.length>4000||sensitive(body.prompt))throw error('Topik diskusi tidak valid.');
    const entry=attempts.get(peer),now=Date.now();if(entry&&entry.until>now&&(entry.discussionCount||0)>=12)throw error('Batas 12 diskusi per menit.',429);if(entry&&entry.until>now&&(entry.discussionActive||0)>=2)throw error('Batas diskusi aktif tercapai; tunggu sebentar.',429);
    attempts.set(peer,entry&&entry.until>now?{...entry,discussionCount:(entry.discussionCount||0)+1,discussionActive:(entry.discussionActive||0)+1}:{until:now+60000,count:0,discussionCount:1,discussionActive:1});
    const controller=new AbortController(),cancel=()=>controller.abort();res.once('close',cancel);
    try{
     const answer=await discussion({prompt:body.prompt.trim()},{signal:controller.signal});
     if(!record(answer)||Object.keys(answer).some(k=>!['reply','model','combo'].includes(k))||typeof answer.reply!=='string'||!answer.reply.trim()||answer.reply.length>8000||answer.model!==undefined&&(typeof answer.model!=='string'||answer.model.length>120)||answer.combo!==undefined&&answer.combo!=='dashboard-ceo-oracle'||sensitive(JSON.stringify(answer)))throw error('Respons diskusi Hermes tidak valid.',502);
     result={reply:answer.reply.trim(),model:answer.model||'dashboard-ceo-oracle',combo:'dashboard-ceo-oracle'};
    }finally{res.removeListener('close',cancel);const current=attempts.get(peer);if(current)attempts.set(peer,{...current,discussionActive:Math.max(0,(current.discussionActive||1)-1)});}
   }else{
    const confirm=url.pathname.match(/^\/api\/office\/plans\/([a-f0-9-]{36})\/confirm$/),action=url.pathname.match(/^\/api\/office\/tasks\/([a-f0-9-]{36})\/(cancel|pause|resume)$/),agent=url.pathname.match(/^\/api\/office\/agents\/([a-z][a-z0-9-]{1,39})$/);
    if(req.method==='POST'&&(confirm||action)){if(Object.keys(body).length)throw error('Parameter tindakan tidak valid.');result=confirm?office.confirm(confirm[1]):office[action[2]](action[1]);}
    else if(req.method==='PATCH'&&agent){result=office.updateAgent(agent[1],body);if('preset'in body)chat.settings();}
    else throw error('Endpoint tidak tersedia.',404);
   }
   send(res,200,result);
  }catch(e){send(res,e.status||502,{error:e.status?e.message:'Orkestrasi tidak tersedia. Progres terakhir tetap tersimpan.'});}
  return true;
 }
 return {handle,initialize,chat,close:async()=>{if(runtime)await runtime.close();chat.close?.();},get runtime(){return runtime;}};
}
module.exports={OfficeOrchestrator,createOfficeApi,boundedOutcome,healthVerified,storageAuditVerified};
