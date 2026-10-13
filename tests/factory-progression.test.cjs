'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),os=require('node:os'),path=require('node:path'),crypto=require('node:crypto');
const {AgentFactory}=require('../scripts/agent-factory.cjs');
const {OfficeOrchestrator}=require('../scripts/office-orchestrator.cjs');
const {resetRuntime}=require('../scripts/reset-agent-factory.cjs');
const {validatePlan,buildPlannerSystem}=require('../scripts/office-planner.cjs');
const {applyReward,empty}=require('../scripts/factory-progression.cjs');
const {invokeFactory}=require('../scripts/factory-worker.cjs');
const setup=t=>{const directory=fs.mkdtempSync(path.join(os.tmpdir(),'dats-levels-'));t.after(()=>fs.rmSync(directory,{recursive:true,force:true}));return directory;};
const task=(id='task-1')=>({id,agentId:'preskal',status:'completed',skill:'factory_task',params:{project:'analysis',complexity:'high'},evidence:[{type:'specialist-analysis',verified:true,taskId:id},{type:'ceo-review',verified:true,taskId:id,model:'dashboard-ceo-oracle',criteria:[{criterion:'Deliver evidence',passed:true}]}]});
test('XP requires completed reviewed evidence, persists and is idempotent per task',t=>{
 const directory=setup(t),f=new AgentFactory({directory});const before=f.profile('preskal');
 assert.throws(()=>f.awardTask({...task(),status:'running'}),/Completed/);assert.throws(()=>f.awardTask({...task(),evidence:[]}),/evidence/);
 assert.throws(()=>f.awardTask({...task(),evidence:task().evidence.map(e=>({...e,taskId:'another-task'}))}),/evidence/);
 assert.equal(f.awardTask(task()).level,2);assert.equal(f.awardTask(task()).xp,100);assert.equal(f.get('preskal').progression.completedTasks,1);
 const after=new AgentFactory({directory}).profile('preskal');assert.equal(after.progression.level,2);assert.deepEqual(after.contract,before.contract);assert.deepEqual(after.allowedTools,[]);assert.equal(after.access.automaticPermissionExpansion,false);
});
test('levels cap at 999 without opening tools or granting production access',()=>{
 const p=applyReward({...empty(),xp:99799,level:998},{taskId:'cap',xp:200,skill:'factory_task'},Date.now());assert.equal(p.level,999);assert.equal(p.xp,99800);
});
test('Oracle development assessment is recorded with XP without changing policy',t=>{
 const f=new AgentFactory({directory:setup(t)}),done=task();done.evidence[1].staffDevelopment={recommendedComplexity:'medium',notes:'Perkuat dokumentasi reproduksi.',focus:['Kontrak API']};
 const p=f.awardTask(done);assert.equal(p.oracleAssessment.recommendedComplexity,'medium');assert.equal(p.oracleAssessment.taskId,done.id);assert.deepEqual(f.profile('preskal').allowedTools,[]);
});
test('Oracle selects task complexity, missing staff workflow remains explicit and CEO apex locked',t=>{
 const f=new AgentFactory({directory:setup(t)}),profiles=f.profiles();const step={skill:'factory_task',params:{target:'preskal',project:'analysis',instruction:'Analisis kontrak',acceptanceCriteria:['Temuan berdasarkan bukti'],complexity:'low'},depends:[]};
 assert.equal(validatePlan({reply:'Rencana',steps:[step]},{profiles}).steps[0].params.complexity,'low');
 assert.throws(()=>validatePlan({reply:'Rencana',steps:[{...step,params:{...step.params,complexity:'ceo-oracle'}}]},{profiles}),/policy/);
 const system=buildPlannerSystem('Tugas baru',profiles);assert.match(system,/laporkan kebutuhan karyawan/);assert.match(system,/Commander memilih nama/);assert.match(system,/CEO identity/);assert.match(system,/Level\/XP tidak memberi tools/);
 assert(system.length<24000);
});
test('local reset locks runtime, preserves task history, invalidates pending plans and refuses active tasks',async t=>{
 const directory=setup(t);let office=new OfficeOrchestrator({directory,autoStart:false});
 office.s.plans.push({id:'plan-old',status:'planned',expiresAt:Date.now()+999999});office.persist();
 assert.throws(()=>resetRuntime({directory,apply:true}),/berjalan/);await office.close();
 const before=fs.readFileSync(path.join(directory,'state.json'));const preview=resetRuntime({directory});assert.equal(preview.apply,false);assert.deepEqual(fs.readFileSync(path.join(directory,'state.json')),before);
 const reset=resetRuntime({directory,apply:true});assert.equal(reset.active,15);assert(fs.existsSync(path.join(reset.backupDirectory,'state.json')));
 office=new OfficeOrchestrator({directory,autoStart:false});assert.equal(office.s.plans[0].status,'cancelled');assert.equal(office.actorFor({skill:'application_health',params:{target:'preskal'}}),'emp-preskal-1');
 await office.close();
});
test('package receipt verifies installed profiles, personas, configs and schema without trusting stale manifest',()=>{
 const root=path.join(__dirname,'../config/agent-factory'),receipt=require('../config/agent-factory/package-receipt.json');
 const files=receipt.sha256;
 assert(files&&Object.keys(files).length>=200);for(const [file,digest]of Object.entries(files))assert.equal(crypto.createHash('sha256').update(fs.readFileSync(path.join(root,file))).digest('hex'),digest,file);
 assert.equal(receipt.version,'0.4.0');assert(receipt.upstreamManifestMismatches.length>0);
});

test('new staff dispatches exact task combo, CEO reviews and XP is earned while old history remains',async t=>{
 const directory=setup(t);const bootstrap=new OfficeOrchestrator({directory,autoStart:false});await bootstrap.close();resetRuntime({directory,apply:true});
 const calls=[];const office=new OfficeOrchestrator({directory,autoStart:false,planner:async()=>({reply:'Delegasi staf baru.',steps:[{skill:'factory_task',params:{target:'emp-preskal-1',instruction:'Analisis bukti aplikasi.',acceptanceCriteria:['Temuan analitis dan batas bukti'],project:'analysis',complexity:'low'},depends:[]}]}),factoryWorker:(profile,input,options)=>invokeFactory(profile,input,{...options,transport:async payload=>{
  calls.push([payload.agentId,payload.combo,payload.mode]);return {tools_enabled:false,model:payload.combo,text:JSON.stringify(payload.mode==='review'?{accepted:true,summary:'Bukti analitis sesuai.',criteria:input.acceptanceCriteria.map(criterion=>({criterion,passed:true})),blockers:[],staffDevelopment:{recommendedComplexity:'medium',notes:'Lanjutkan analisis terbatas.',focus:['Bukti aplikasi']}}:{status:'completed',summary:'Analisis tersedia; tidak ada operasi eksternal.',deliverables:['Periksa source/error aplikasi.'],evidenceRefs:[],assumptions:['Input terbatas'],blockers:[],nextStep:'Sediakan bukti aplikasi.'})};
 }})});
 try{
  const plan=await office.plan('Analisis PresKal'),id=office.confirm(plan.planId).taskIds[0];office.pump();for(let i=0;i<200&&office.active.size;i++)await new Promise(r=>setImmediate(r));
  assert.equal(office.task(id).status,'completed');assert.deepEqual(calls,[['emp-preskal-1','dashboard-low','analysis'],['ceo','dashboard-ceo-oracle','review']]);
  assert.equal(office.factory.get('emp-preskal-1').progression.xp,25);assert.equal(office.factory.get('emp-preskal-1').progression.oracleAssessment.recommendedComplexity,'medium');assert.equal(office.factory.get('preskal').lifecycle,'archived');assert.equal(office.snapshot().agents.length,15);
 }finally{await office.close();}
});

test('active tasks prevent maintenance reset without changing state or losing the lease',async t=>{
 const directory=setup(t),office=new OfficeOrchestrator({directory,autoStart:false,planner:async()=>({reply:'Periksa aplikasi.',steps:[{skill:'application_health',params:{target:'preskal'},depends:[]}]})});
 const plan=await office.plan('cek preskal');office.confirm(plan.planId);await office.close();const file=path.join(directory,'state.json'),before=fs.readFileSync(file);
 assert.throws(()=>resetRuntime({directory,apply:true}),/busy/);assert.deepEqual(fs.readFileSync(file),before);assert(!fs.existsSync(path.join(directory,'runtime.lock')));
});

test('restart reconciles XP after a completion checkpoint without duplicate rewards',async t=>{
 const directory=setup(t);let office=new OfficeOrchestrator({directory,autoStart:false,planner:async()=>({reply:'Periksa aplikasi.',steps:[{skill:'application_health',params:{target:'preskal'},depends:[]}]})});
 const plan=await office.plan('cek preskal'),id=office.confirm(plan.planId).taskIds[0],done=office.task(id);done.status='completed';done.evidence=['http','service','errors','dependencies'].map(type=>({type,verified:true}));office.persist();await office.close();
 office=new OfficeOrchestrator({directory,autoStart:false});assert.equal(office.factory.get('preskal').progression.xp,50);await office.close();office=new OfficeOrchestrator({directory,autoStart:false});assert.equal(office.factory.get('preskal').progression.xp,50);assert.equal(office.factory.get('preskal').progression.completedTasks,1);await office.close();
});
