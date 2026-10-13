'use strict';
// Templates are inert data. Only reviewed active employee versions enter runtime.
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
const registry=require('../config/agent-profiles.json');
const catalog=require('../config/agent-factory/catalog.json');
const policy=require('../config/agent-factory/policy.json');
const receipt=require('../config/agent-factory/package-receipt.json');
const legacyContracts=require('../config/agent-factory/legacy-contracts-v1.json');
const progression=require('./factory-progression.cjs');
const clone=x=>JSON.parse(JSON.stringify(x)),record=x=>x&&typeof x==='object'&&!Array.isArray(x);
const hash=x=>crypto.createHash('sha256').update(JSON.stringify(x)).digest('hex');
const fail=(message,status=400)=>{throw Object.assign(Error(message),{status});};
const safe=x=>!/(?:-----BEGIN .*PRIVATE KEY-----|\bsk-[\w-]{16,}|\bgh[pousr]_[\w]{20,}|(?:https?|postgres(?:ql)?):\/\/[^\s/:]+:[^\s/@]+@)/.test(JSON.stringify(x));
const EDITABLE=['displayName','mission','instructions','soul','modelPreset','deliverables'];
const COMBOS=['dashboard-low','dashboard-medium','dashboard-high','dashboard-ceo-oracle'];
const ID=/^[a-z][a-z0-9-]{1,39}$/;
function templates(){return catalog.agents.map(t=>{
 const contract=JSON.parse(fs.readFileSync(path.join(__dirname,'../config/agent-factory/profiles',t.id+'.json'),'utf8'));
 const soul=fs.readFileSync(path.join(__dirname,'../config/agent-factory/personas',t.id+'.md'),'utf8');
 return {...clone(t),soul,contract,allowedTools:[],runtimeStatus:'unverified',inputContract:clone(contract.scope.inputsRequired),outputContract:clone(contract.scope.outputsRequired),escalation:clone(contract.escalation)};
});}
class AgentFactory {
 constructor({directory,clock=Date.now}={}){
  this.clock=clock;this.catalog=templates();this.directory=path.resolve(directory||path.join(__dirname,'../logs/office-runtime/factory'));fs.mkdirSync(this.directory,{recursive:true,mode:0o700});
  if(fs.lstatSync(this.directory).isSymbolicLink())fail('factory-directory-symlink');
  this.file=path.join(this.directory,'employees.json');
  this.s=fs.existsSync(this.file)?JSON.parse(fs.readFileSync(this.file,'utf8')):{schemaVersion:1,employees:[],events:[]};
  if(this.s.schemaVersion!==1||!Array.isArray(this.s.employees)||!Array.isArray(this.s.events))fail('invalid-factory-state');
  if(fs.existsSync(this.file)&&fs.lstatSync(this.file).isSymbolicLink())fail('factory-state-symlink');
  for(const a of this.s.employees){if(!ID.test(a.id)||!this.template(a.templateId)||!Array.isArray(a.versions)||!Array.isArray(a.tasks)||!Number.isInteger(a.revision)||!['draft','active','disabled','draining','archived'].includes(a.lifecycle))fail('invalid-factory-employee');for(const v of [...a.versions,...(a.candidate?[a.candidate]:[])]){this.validateSpec(a,v.spec);if(v.digest!==hash(v.spec))fail('factory-digest-mismatch');if(!v.contract){v.contract=clone(legacyContracts[a.templateId]);v.contractDigest=hash(v.contract);}if(!record(v.contract)||v.contract.id!==a.templateId||v.contractDigest!==hash(v.contract))fail('factory-contract-mismatch');}}
  if(new Set(this.s.employees.map(a=>a.id)).size!==this.s.employees.length)fail('duplicate-factory-state');
  for(const existing of registry.profiles){if(this.s.packageReset||this.s.employees.some(a=>a.id===existing.id))continue;const t=this.template(existing.id),spec=this.spec(t);spec.modelPreset=existing.combo;spec.instructions=existing.role+'\n'+spec.instructions;
   this.s.employees.push({id:existing.id,templateId:existing.id,revision:1,lifecycle:'active',activeVersion:1,nextVersion:2,candidate:null,versions:[this.makeVersion(1,spec,t.contract,{passed:true,evidenceType:'imported-existing-config',liveVerified:false})],tasks:[],runtimeStatus:'unverified',imported:true});
  }
  for(const a of this.s.employees)a.progression??=progression.empty();
  this.persist();
 }
 template(id){const t=this.catalog.find(t=>t.id===id);if(!t)fail('unknown-template',404);return t;}
 spec(t){return {displayName:t.displayName,mission:t.mission,instructions:t.instructions,soul:t.soul,modelPreset:t.modelPreset,deliverables:clone(t.deliverables)};}
 makeVersion(version,spec,contract,evaluation=null){return {version,spec:clone(spec),digest:hash(spec),contract:clone(contract),contractDigest:hash(contract),evaluation};}
 resetToPackage(options={}){
  if(!record(options)||Object.keys(options).length)fail('invalid-reset');
  if(this.s.employees.some(a=>a.tasks.length))fail('factory-busy',409);
  if(this.s.packageReset?.sourceArchiveSha256===receipt.sourceArchiveSha256)return {changed:false,package:clone(this.s.packageReset)};
  const previous=this.s,next=clone(previous),backup=path.join(this.directory,'employees.before-reset.'+crypto.randomUUID()+'.json');
  // Backup before any mutation; historical versions/candidates remain recoverable here.
  fs.writeFileSync(backup,fs.readFileSync(this.file),{flag:'wx',mode:0o600});
  const generation=(previous.packageReset?.generation||0)+1;
  for(const a of next.employees)if(a.id!=='ceo'){a.lifecycle='archived';a.runtimeStatus='unverified';a.revision++;}
  for(const t of this.catalog){
   const spec=this.spec(t);
   if(t.id!=='ceo'){
    if(!registry.profiles.some(p=>p.id===t.id))continue; // Other specialists stay templates, created only when needed.
    const id='emp-'+t.id+'-'+generation;if(!ID.test(id)||next.employees.some(a=>a.id===id))fail('reset-id-conflict');
    const prior=previous.employees.find(a=>a.templateId===t.id&&a.lifecycle!=='archived'),standby=prior&&['disabled','draining','draft'].includes(prior.lifecycle);
    next.employees.push({id,templateId:t.id,revision:1,lifecycle:standby?'disabled':'active',activeVersion:1,nextVersion:2,candidate:null,versions:[this.makeVersion(1,spec,t.contract,{passed:true,evidenceType:'commander-package-reset',liveVerified:false})],tasks:[],runtimeStatus:'unverified',progression:progression.empty()});continue;
   }
   const a=next.employees.find(a=>a.id==='ceo');
   const v=this.makeVersion(a.nextVersion++,spec,t.contract,{passed:true,evidenceType:'commander-package-reset',liveVerified:false});
   if(a.activeVersion){a.versions.push(v);a.activeVersion=v.version;a.candidate=null;}else{a.candidate={...v,evaluation:null};}
   a.runtimeStatus='unverified';delete a.lastInvocation;a.revision++;
  }
  next.packageReset={version:receipt.version,contractVersion:receipt.contractVersion,sourceArchiveSha256:receipt.sourceArchiveSha256,generation,at:this.clock()};
  this.s=next;try{this.event('factory.package-reset',{id:'ceo',revision:this.get('ceo').revision});this.persist();}catch(e){this.s=previous;throw e;}
  return {changed:true,backup,package:clone(next.packageReset),profiles:this.catalog.length,active:next.employees.filter(a=>a.lifecycle==='active').length,archived:next.employees.filter(a=>a.lifecycle==='archived').length};
 }
 validateSpec(a,spec){
  if(!record(spec)||Object.keys(spec).sort().join(',')!==EDITABLE.slice().sort().join(','))fail('protected-field');
  for(const [k,max]of [['displayName',160],['mission',2000],['instructions',12000],['soul',12000]])if(typeof spec[k]!=='string'||!spec[k].trim()||spec[k].length>max)fail('invalid-'+k);
  if(!policy.policies[a.templateId].allowedPresets.includes(spec.modelPreset)||!COMBOS.includes(spec.modelPreset))fail('preset-denied');
  if(!Array.isArray(spec.deliverables)||!spec.deliverables.length||spec.deliverables.length>20||spec.deliverables.some(x=>typeof x!=='string'||!x.trim()||x.length>2000))fail('invalid-deliverables');
  if(!safe(spec))fail('credential-forbidden');return spec;
 }
 persist(){const tmp=this.file+'.'+crypto.randomUUID()+'.tmp';let fd;try{fd=fs.openSync(tmp,'wx',0o600);fs.writeFileSync(fd,JSON.stringify(this.s,null,2));fs.fsyncSync(fd);fs.closeSync(fd);fd=null;fs.renameSync(tmp,this.file);}finally{if(fd!==null&&fd!==undefined)fs.closeSync(fd);if(fs.existsSync(tmp))fs.unlinkSync(tmp);}}
 event(type,a,actor='commander'){this.s.events.push({id:crypto.randomUUID(),type,agentId:a.id,revision:a.revision,actor,at:this.clock()});if(this.s.events.length>500)this.s.events.shift();}
 get(id){const a=this.s.employees.find(a=>a.id===id);if(!a)fail('unknown-employee',404);return clone(a);}
 commit(a,type,actor='commander'){a.revision++;const i=this.s.employees.findIndex(x=>x.id===a.id);if(i<0)this.s.employees.push(a);else this.s.employees[i]=a;this.event(type,a,actor);this.persist();return clone(a);}
 check(a,body){if(!record(body)||body.expectedRevision!==a.revision)fail('revision-conflict',409);if(a.lifecycle==='archived')fail('archived',409);}
 create({templateId,id,displayName,...extra},actor='commander'){
  if(Object.keys(extra).length||!ID.test(id))fail('invalid-id');if(this.s.employees.some(a=>a.id===id))fail('duplicate-id',409);if(this.s.employees.length>=300)fail('employee-limit',429);
  const t=this.template(templateId);if(t.id==='ceo')fail('ceo-protected');const spec=this.spec(t);if(displayName!==undefined)spec.displayName=displayName;this.validateSpec({templateId},spec);
  return this.commit({id,templateId,revision:0,lifecycle:'draft',activeVersion:null,nextVersion:2,candidate:this.makeVersion(1,spec,t.contract),versions:[],tasks:[],runtimeStatus:'unverified',progression:progression.empty()},'factory.created',actor);
 }
 propose(id,body,actor='commander'){
  const a=this.get(id);this.check(a,body);if(Object.keys(body).some(k=>!['expectedRevision','patch'].includes(k))||!record(body.patch)||!Object.keys(body.patch).length||Object.keys(body.patch).some(k=>!EDITABLE.includes(k)))fail('protected-field');
  const spec={...clone(a.candidate?.spec||this.version(a).spec),...clone(body.patch)};this.validateSpec(a,spec);
  a.candidate=this.makeVersion(a.nextVersion++,spec,(a.candidate||this.version(a)).contract);return this.commit(a,'factory.proposed',actor);
 }
 evaluate(id,body){const a=this.get(id);this.check(a,body);if(!a.candidate)fail('candidate-required');this.validateSpec(a,a.candidate.spec);a.candidate.evaluation={passed:true,evidenceType:'fixture',suiteId:'factory-contract-scope-v1',digest:a.candidate.digest,liveVerified:false,at:this.clock(),checks:['schema','fixed-combo','immutable-capability-ceiling','secret-patterns']};return this.commit(a,'factory.evaluated','backend');}
 activate(id,body){const a=this.get(id);this.check(a,body);if(body.actor&&body.actor!=='commander')fail('commander-required',403);if(a.tasks.length)fail('agent-busy',409);if(!a.candidate||a.candidate.digest!==body.digest)fail('candidate-mismatch',409);if(!a.candidate.evaluation?.passed||a.candidate.evaluation.digest!==a.candidate.digest)fail('evaluation-required',409);a.versions.push(a.candidate);a.activeVersion=a.candidate.version;a.candidate=null;a.lifecycle='active';a.runtimeStatus='unverified';return this.commit(a,'factory.activated');}
 version(a){return a.versions.find(v=>v.version===a.activeVersion);}
 disable(id,body){const a=this.get(id);this.check(a,body);if(a.id==='ceo')fail('ceo-protected');a.lifecycle=a.tasks.length?'draining':'disabled';return this.commit(a,'factory.disabled');}
 enable(id,body){const a=this.get(id);this.check(a,body);if(a.tasks.length||!a.activeVersion)fail('active-version-required',409);a.lifecycle='active';return this.commit(a,'factory.enabled');}
 archive(id,body){const a=this.get(id);this.check(a,body);if(a.id==='ceo')fail('ceo-protected');if(a.tasks.length)fail('agent-busy',409);if(!['disabled','draft'].includes(a.lifecycle))fail('disable-first',409);a.lifecycle='archived';return this.commit(a,'factory.archived');}
 restore(id,body,actor='commander'){const a=this.get(id);this.check(a,body);const old=a.versions.find(v=>v.version===body.version);if(!old)fail('unknown-version');a.candidate=this.makeVersion(a.nextVersion++,old.spec,old.contract);return this.commit(a,'factory.restore-proposed',actor);}
 startTask(id,taskId){const a=this.get(id);if(a.lifecycle!=='active')fail('agent-not-active',409);if(a.tasks.some(t=>t.id===taskId))return a;if(a.tasks.length)fail('profile-busy',409);if(this.s.employees.reduce((n,a)=>n+a.tasks.length,0)>=3)fail('worker-limit',429);a.tasks.push({id:taskId,version:a.activeVersion});return this.commit(a,'factory.runtime.started','backend');}
 finishTask(id,taskId){const a=this.get(id);if(!a.tasks.some(t=>t.id===taskId))return a;a.tasks=a.tasks.filter(t=>t.id!==taskId);if(a.lifecycle==='draining'&&!a.tasks.length)a.lifecycle='disabled';return this.commit(a,'factory.runtime.finished','backend');}
 reconcileTasks(active=[]){let changed=false;for(const a of this.s.employees){const tasks=a.tasks.filter(t=>active.includes(t.id));if(tasks.length!==a.tasks.length){a.tasks=tasks;if(a.lifecycle==='draining'&&!a.tasks.length)a.lifecycle='disabled';changed=true;}}if(changed)this.persist();}
 profile(id){const a=this.get(id),v=this.version(a);if(!v)return null;const t=this.template(a.templateId);return {id:a.id,templateId:a.templateId,division:t.division,combo:v.spec.modelPreset,role:v.spec.soul,label:v.spec.displayName,mission:v.spec.mission,instructions:v.spec.instructions,deliverables:v.spec.deliverables,version:v.version,digest:v.digest,contract:clone(v.contract),contractDigest:v.contractDigest,progression:clone(a.progression||progression.empty()),access:progression.advice({contract:v.contract},a.progression||progression.empty()),allowedTools:[],enabled:a.lifecycle==='active',lifecycle:a.lifecycle,runtimeStatus:a.runtimeStatus};}
 profiles(includeArchived=false){return this.s.employees.filter(a=>a.activeVersion&&(includeArchived||a.lifecycle!=='archived')).map(a=>this.profile(a.id));}
 awardTask(task){const a=this.get(task.agentId);if(a.lifecycle==='archived')fail('archived',409);if(a.progression?.rewards.some(r=>r.taskId===task.id))return clone(a.progression);a.progression=progression.applyReward(a.progression,progression.rewardFor(task),this.clock());this.commit(a,'factory.xp-earned','backend');return clone(a.progression);}
 markVerified(id,model){const a=this.get(id);a.runtimeStatus='tool-free-verified';a.lastInvocation={at:this.clock(),model:String(model||this.profile(id).combo).slice(0,160),toolsEnabled:false};return this.commit(a,'factory.runtime.verified','backend');}
 snapshot(){return clone({catalog:this.catalog,employees:this.s.employees,events:this.s.events.slice(-80),package:{version:receipt.version,contractVersion:receipt.contractVersion,sourceArchiveSha256:receipt.sourceArchiveSha256},packageReset:this.s.packageReset||null,limits:{maxWorkers:3,maxWorkersPerProfile:1,maxEmployees:300},combos:COMBOS});}
}
module.exports={AgentFactory,COMBOS,ID};
