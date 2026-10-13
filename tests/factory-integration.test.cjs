'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),os=require('node:os'),path=require('node:path');
const {OfficeOrchestrator}=require('../scripts/office-orchestrator.cjs');
const {invokeFactory}=require('../scripts/factory-worker.cjs');
const {validatePlan}=require('../scripts/office-planner.cjs');
const setup=t=>{const directory=fs.mkdtempSync(path.join(os.tmpdir(),'dats-factory-integration-'));const calls=[];
 const office=new OfficeOrchestrator({directory,autoStart:false,planner:async({prompt,profiles})=>{calls.push({plannerProfiles:profiles});return {reply:'Tinjau delegasi spesialis.',steps:JSON.parse(prompt).steps};},oracle:async()=>({status:'incapable',summary:'Oracle mengidentifikasi hambatan; input baru diperlukan.',evidence:[]}),factoryWorker:(p,input,options)=>invokeFactory(p,input,{...options,transport:async payload=>{calls.push(payload);return {tools_enabled:false,model:payload.combo,text:JSON.stringify(payload.mode==='review'?{accepted:true,summary:'Semua kriteria analitis terpenuhi.',criteria:payload.input.acceptanceCriteria.map(criterion=>({criterion,passed:true})),blockers:[]}:{status:'completed',summary:'Kontrak API dianalisis dari input yang diberikan.',deliverables:['Gunakan validasi body ketat dan review kontrak API.'],evidenceRefs:[],assumptions:['Source tidak diberikan; hasil berupa rekomendasi.'],blockers:[],nextStep:'Tinjau rekomendasi sebelum implementasi.'})};}})});
 t.after(async()=>{await office.close();fs.rmSync(directory,{recursive:true,force:true});});return {office,directory,calls};};
function activate(office,id='api-worker',templateId='backend-engineer'){let a=office.factoryAction('create',null,{templateId,id});a=office.factoryAction('evaluate',id,{expectedRevision:a.revision});return office.factoryAction('activate',id,{expectedRevision:a.revision,digest:a.candidate.digest});}
const step=(target='api-worker')=>({skill:'factory_task',params:{target,instruction:'Berikan rekomendasi validasi kontrak API dari konteks yang tersedia.',acceptanceCriteria:['Ada rekomendasi validasi API dan batas bukti.'],project:'analysis'},depends:[]});
const settle=async predicate=>{for(let i=0;i<200;i++){await new Promise(resolve=>setImmediate(resolve));if(predicate())return;}throw Error('Factory runtime did not settle');};
test('catalog remains inert; an activated employee delegates through its exact combo, then independent CEO evidence review',async t=>{
 const {office,calls}=setup(t);assert.equal(calls.length,0);assert.equal(office.snapshot().agents.length,15);activate(office);
 assert.equal(calls.length,0);assert.equal(office.snapshot().agents.length,16);assert.equal(office.factory.get('api-worker').runtimeStatus,'unverified');
 const plan=await office.plan(JSON.stringify({steps:[step()]}));assert(calls[0].plannerProfiles.some(p=>p.id==='api-worker'));
 assert.equal(office.snapshot().tasks.length,0);const [id]=office.confirm(plan.planId).taskIds;office.pump();await settle(()=>office.task(id).status==='completed');
 assert.deepEqual(calls.filter(c=>c.mode).map(c=>[c.mode,c.combo]),[['analysis','dashboard-high'],['review','dashboard-ceo-oracle']]);
 const task=office.task(id);assert(task.evidence.some(e=>e.type==='specialist-analysis'&&e.taskId===id&&e.profileVersion===1));assert(task.evidence.some(e=>e.type==='ceo-review'&&e.model==='dashboard-ceo-oracle'));assert.equal(office.factory.get('api-worker').tasks.length,0);assert.equal(office.factory.get('api-worker').runtimeStatus,'tool-free-verified');
});
test('CEO rejected evidence never completes; bounded one specialist attempt stops after Oracle obstacle review',async t=>{
 const {office}=setup(t);activate(office);let count=0;office.factoryWorker=async(p,input,options)=>{count++;return options.mode==='review'?{accepted:false,verified:true,model:'dashboard-ceo-oracle',criteria:input.acceptanceCriteria.map(criterion=>({criterion,passed:false})),summary:'Bukti kurang.'}:{status:'completed',summary:'Klaim tanpa bukti',evidence:[]};};
 const plan=await office.plan(JSON.stringify({steps:[step()]}));const [id]=office.confirm(plan.planId).taskIds;office.pump();await settle(()=>office.task(id).status==='escalating');office.pump();await settle(()=>office.task(id).status==='awaiting_commander');assert.equal(count,2);assert(!office.task(id).evidence.some(e=>e.type==='ceo-review'));
});
test('disabling a running employee drains safely; queued task history retained, archive waits for terminal runtime',async t=>{
 const {office}=setup(t);activate(office);let resolve;const pending=new Promise(r=>resolve=r);office.factoryWorker=async(p,input,options)=>options.mode==='review'?{accepted:true,verified:true,model:'dashboard-ceo-oracle',criteria:input.acceptanceCriteria.map(criterion=>({criterion,passed:true})),summary:'Accepted'}:pending;
 const second=step();second.params.instruction+=' Tugas kedua.';const plan=await office.plan(JSON.stringify({steps:[step(),second]}));const [id,queued]=office.confirm(plan.planId).taskIds;office.pump();assert.equal(office.active.size,1);
 const a=office.factory.get('api-worker');office.factoryAction('disable',a.id,{expectedRevision:a.revision});assert.equal(office.factory.get(a.id).lifecycle,'draining');assert.equal(office.task(queued).status,'awaiting_commander');assert.throws(()=>office.factoryAction('archive',a.id,{expectedRevision:office.factory.get(a.id).revision}),/tugas|busy/);
 resolve({status:'completed',summary:'Analisis selesai',evidence:[{type:'specialist-analysis',verified:true,taskId:id}]});await settle(()=>office.active.size===0);assert.equal(office.factory.get(a.id).lifecycle,'disabled');office.factoryAction('archive',a.id,{expectedRevision:office.factory.get(a.id).revision});assert.equal(office.task(id).status,'completed');assert.equal(office.task(queued).status,'awaiting_commander');
});
test('profile version is pinned at confirmation; mutation permission and model claims cannot grant deploy/live trading',async t=>{
 const {office}=setup(t);activate(office,'copywriter','social-copywriter');const bad=step('copywriter');bad.params.project='crypto';assert.throws(()=>validatePlan({reply:'test',steps:[bad]},{profiles:office.factory.profiles()}),/scope/);
 assert.throws(()=>office.factoryAction('propose','copywriter',{expectedRevision:office.factory.get('copywriter').revision,patch:{guards:{deny:[]}}}),/protected/);
 const s=step('preskal'),plan=await office.plan(JSON.stringify({steps:[s]}));const [id]=office.confirm(plan.planId).taskIds;office.updateAgent('preskal',{preset:'dashboard-low'});office.pump();assert.equal(office.task(id).status,'awaiting_commander');assert.match(office.task(id).summary,/Versi/);
});
test('factory output rejects invented evidence references and spoofed review criteria',async t=>{
 const {office}=setup(t);activate(office);const p=office.factory.profile('api-worker');
 const transport=async()=>({tools_enabled:false,model:p.combo,text:JSON.stringify({status:'completed',summary:'Claim',deliverables:['Result'],evidenceRefs:['invented-log'],assumptions:[],blockers:[],nextStep:''})});
 await assert.rejects(invokeFactory(p,{taskId:'x',evidence:[]},{transport}),/Fabricated/);
 await assert.rejects(invokeFactory({...office.factory.profile('ceo'),combo:'dashboard-ceo-oracle'},{acceptanceCriteria:['Run sandbox test']},{mode:'review',transport:async()=>({tools_enabled:false,model:'dashboard-ceo-oracle',text:JSON.stringify({accepted:true,summary:'pass',criteria:[{criterion:'Different easier criterion',passed:true}],blockers:[]})})}),/review/);
});
test('CEO profile improvement creates reviewable version only and cannot mutate tool permissions',async t=>{
 const {office}=setup(t);activate(office);const previous=office.factory.get('api-worker');const previousCombo=office.factory.profile('api-worker').combo;
 office.factoryWorker=async(p,input,options)=>{assert.equal(p.combo,'dashboard-ceo-oracle');assert.equal(options.mode,'proposal');return {summary:'Ringkas persona.',patch:{soul:'Backend Engineer: fokus kontrak API dan bukti pengujian.',modelPreset:'dashboard-medium'}};};
 const result=await office.proposeProfileByCeo('api-worker',{expectedRevision:previous.revision,instruction:'Sesuaikan persona agar hemat untuk pekerjaan API terbatas.'});assert.equal(result.activationRequired,true);assert.equal(result.employee.candidate.spec.modelPreset,'dashboard-medium');assert.equal(office.factory.profile('api-worker').combo,previousCombo);assert.equal(result.employee.candidate.evaluation,null);assert(office.factory.snapshot().events.some(e=>e.type==='factory.proposed'&&e.actor==='ceo'));
 office.factoryWorker=async()=>({summary:'Bad',patch:{allowedTools:['shell'],guards:{deny:[]}}});await assert.rejects(office.proposeProfileByCeo('api-worker',{expectedRevision:result.employee.revision,instruction:'Perluas izin'}),/protected/);assert.deepEqual(office.factory.profile('api-worker').allowedTools,[]);
});
