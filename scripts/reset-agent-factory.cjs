'use strict';
// Local Commander maintenance only. Never exposed as a model tool or HTTP endpoint.
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
const {OfficeOrchestrator}=require('./office-orchestrator.cjs');
const {AgentFactory}=require('./agent-factory.cjs');
const receipt=require('../config/agent-factory/package-receipt.json');
function resetRuntime({directory=path.join(__dirname,'../logs/office-runtime'),apply=false}={}){
 const dir=path.resolve(directory);fs.mkdirSync(dir,{recursive:true,mode:0o700});
 if(fs.lstatSync(dir).isSymbolicLink())throw Error('Runtime directory must not be a symlink');
 const owner={dir,lock:path.join(dir,'runtime.lock'),lockToken:crypto.randomUUID(),acquire:OfficeOrchestrator.prototype.acquire};
 owner.acquire();try{
  const file=path.join(dir,'state.json'),employeeFile=path.join(dir,'factory/employees.json');
  for(const p of [file,path.join(dir,'factory'),employeeFile])if(fs.existsSync(p)&&fs.lstatSync(p).isSymbolicLink())throw Error('Reset path must not be a symlink');
  const raw=fs.existsSync(file)?fs.readFileSync(file):null,state=raw?JSON.parse(raw):null;
  if(state&&(state.version!==1||!Array.isArray(state.tasks)||!Array.isArray(state.plans)||!Array.isArray(state.agents)||!Array.isArray(state.events)))throw Error('Invalid runtime state');
  const employees=fs.existsSync(employeeFile)?JSON.parse(fs.readFileSync(employeeFile)):null;
  if(state?.tasks.some(t=>!['completed','cancelled','awaiting_commander'].includes(t.status))||employees?.employees.some(a=>a.tasks.length))throw Error('Runtime busy; finish or cancel tasks before reset');
  const preview={apply,version:receipt.version,profiles:100,existingEmployees:employees?.employees.length||15,pendingPlans:state?.plans.filter(p=>p.status==='planned').length||0};
  if(!apply)return preview;
  if(employees?.packageReset?.sourceArchiveSha256===receipt.sourceArchiveSha256)return {...preview,changed:false,package:employees.packageReset};
  if(fs.existsSync(path.join(dir,'backups'))&&fs.lstatSync(path.join(dir,'backups')).isSymbolicLink())throw Error('Backup directory must not be a symlink');
  const backupDirectory=path.join(dir,'backups','factory-reset-'+crypto.randomUUID());fs.mkdirSync(backupDirectory,{recursive:true,mode:0o700});
  if(raw)fs.writeFileSync(path.join(backupDirectory,'state.json'),raw,{flag:'wx',mode:0o600});
  const employeeRaw=employees?fs.readFileSync(employeeFile):null;
  if(employeeRaw)fs.writeFileSync(path.join(backupDirectory,'employees.json'),employeeRaw,{flag:'wx',mode:0o600});
  try{
  const factory=new AgentFactory({directory:path.join(dir,'factory')});
  // Standby remains standby, including preferences held by the legacy orchestrator.
  for(const a of state?.agents||[])if(a.id!=='ceo'&&a.enabled===false&&factory.s.employees.some(e=>e.id===a.id))factory.s.employees.find(e=>e.id===a.id).lifecycle='disabled';
  const result=factory.resetToPackage();
  if(state){
   for(const p of state.plans)if(p.status==='planned'){p.status='cancelled';p.expiresAt=Date.now();p.cancellationReason='agent-factory-package-reset';}
   const runtime={s:state,factory,file,dir};OfficeOrchestrator.prototype.syncFactory.call(runtime);OfficeOrchestrator.prototype.persist.call(runtime);
  }
  return {...preview,...result,backupDirectory};
  }catch(e){
   // A failed maintenance transaction never leaves half of the roster reset.
   const restore=(target,bytes)=>{if(bytes){const tmp=target+'.restore.'+crypto.randomUUID();fs.writeFileSync(tmp,bytes,{flag:'wx',mode:0o600});fs.renameSync(tmp,target);}else if(fs.existsSync(target))fs.unlinkSync(target);};
   restore(employeeFile,employeeRaw);restore(file,raw);throw e;
  }
 }finally{OfficeOrchestrator.prototype.release.call(owner);}
}
if(require.main===module){try{if(process.argv.slice(2).some(x=>x!=='--apply'))throw Error('Usage: node scripts/reset-agent-factory.cjs [--apply]');console.log(JSON.stringify(resetRuntime({apply:process.argv.includes('--apply')}),null,2));}catch(e){console.error(e.message);process.exitCode=1;}}
module.exports={resetRuntime};
