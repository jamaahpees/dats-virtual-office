'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs');
const Core=require('../dist/office-core.js');
const config=JSON.parse(fs.readFileSync(__dirname+'/../dist/assets/office-config.json','utf8'));
const fresh=()=>new Core(config,null,null,()=>Date.parse('2026-10-10T01:00:00Z'));
const health=()=>({reply:'Saya siapkan pemeriksaan kesehatan aplikasi PresKal.',steps:[{skill:'application_health',params:{target:'preskal'},depends:[]}]});
const diagnosis=()=>({reply:'Saya siapkan diagnosis VPS dummy untuk ditinjau.',steps:[{skill:'vps_diagnose',params:{host:'localhost'},depends:[]}]});
const source=(c,text='Preskal aman?')=>c.ceoOracleRequest(text).id;
let count=0;
function test(name,fn){try{fn();console.log('PASS',name);count++;}catch(e){console.error('FAIL',name,e);process.exitCode=1;}}

test('Oracle request records the Commander message without the old deterministic planner',()=>{
 const c=fresh(),message=c.ceoOracleRequest('Preskal aman?');
 assert.equal(message.role,'user');assert.equal(message.text,'Preskal aman?');assert(message.id);
 assert.equal(c.s.chats.ceo.length,1);assert.equal(c.s.requests.length,0);assert.equal(c.s.tasks.length,0);
 assert.equal(c.s.runs.length,0);assert.equal(c.s.artifacts.length,0);
});

test('Oracle PresKal plan is reviewable and cannot claim a health result before execution',()=>{
 const c=fresh(),id=source(c),r=c.ceoOraclePlan(health(),'test-oracle',id);
 assert.equal(r.status,'planned');assert.equal(r.steps.length,1);
 assert.equal(r.steps[0].kind,'external');assert.equal(r.steps[0].target,'preskal');
 assert.equal(r.steps[0].skill,'application_health');assert.deepEqual(r.steps[0].params,{target:'preskal'});
 assert.equal(c.s.tasks.length,0);assert.equal(c.s.runs.length,0);assert.equal(c.s.artifacts.length,0);
 assert(c.s.chats.ceo.some(m=>m.replyTo===id&&m.requestId===r.id));
});

test('Confirmed PresKal delegation produces a linked blocked task until a real worker exists',()=>{
 const c=fresh(),r=c.ceoOraclePlan(health(),'test-oracle',source(c));c.delegate(r.id);
 assert.equal(r.taskIds.length,1);const t=c.task(r.taskIds[0]);
 assert.equal(t.skill,'application_health');assert.equal(t.target,'preskal');assert.equal(t.external,true);
 assert.equal(t.status,'blocked');assert(t.error);assert.equal(t.origin.ref,r.id);
 assert.equal(c.s.runs.length,0);assert.equal(c.s.artifacts.length,0);
 assert(c.s.chats.ceo.some(m=>m.taskId===t.id));
 for(let i=0;i<20;i++)c.tick(10000);
 assert.equal(t.status,'blocked');assert.equal(c.s.runs.length,0);assert.equal(c.s.artifacts.length,0);
 assert.throws(()=>c.submit(t.id));assert.throws(()=>c.delegate(r.id));
});

test('Cancelled Oracle plan and duplicate model response cannot restore or execute a request',()=>{
 const c=fresh(),id=source(c),r=c.ceoOraclePlan(health(),'test-oracle',id);
 c.cancelRequest(r.id);const messages=c.s.chats.ceo.length;
 assert.equal(c.ceoOraclePlan(health(),'test-oracle',id).id,r.id);
 assert.equal(c.s.requests.length,1);assert.equal(c.s.chats.ceo.length,messages);
 assert.equal(r.status,'cancelled');assert.throws(()=>c.delegate(r.id));assert.equal(c.s.tasks.length,0);
});

test('Conversation-only Oracle response is persisted once and creates no delegation',()=>{
 const c=fresh(),id=source(c,'Halo CEO'),plan={reply:'Siap, Commander.',steps:[]};
 assert.equal(c.ceoOraclePlan(plan,'test-oracle',id),null);
 const n=c.s.chats.ceo.length;assert.equal(c.ceoOraclePlan(plan,'test-oracle',id),null);
 assert.equal(c.s.chats.ceo.length,n);assert.equal(c.s.requests.length,0);assert.equal(c.s.tasks.length,0);
});

test('Oracle cannot invent a source, external target, dangerous skill, or extra parameter',()=>{
 const invalid=[
  {reply:'Jalankan',steps:[{skill:'application_health',params:{target:'unknown-app'},depends:[]}]},
  {reply:'Jalankan',steps:[{skill:'application_health',params:{target:'preskal',shell:'reboot'},depends:[]}]},
  {reply:'Jalankan',steps:[{skill:'vps_heal',params:{host:'localhost'},depends:[]}]},
  {reply:'Jalankan',steps:[{skill:'trade_execute',params:{},depends:[]}]},
  {reply:'Jalankan',steps:[{skill:'invented_skill',params:{},depends:[]}]},
  {reply:'Jalankan',steps:[{skill:'vps_diagnose',params:{host:'production'},depends:[]}]},
  {reply:'Jalankan',steps:[{skill:'vps_diagnose',params:{host:'localhost'},depends:[0]}]}
 ];
 const missing=fresh();assert.throws(()=>missing.ceoOraclePlan(health(),'test-oracle','missing-chat'));
 for(const plan of invalid){const c=fresh();assert.throws(()=>c.ceoOraclePlan(plan,'test-oracle',source(c)));
  assert.equal(c.s.requests.length,0);assert.equal(c.s.tasks.length,0);assert.equal(c.s.runs.length,0);}
});

test('Regular Oracle plan uses existing staff guards and stays atomic when staff is suspended',()=>{
 const c=fresh(),r=c.ceoOraclePlan(diagnosis(),'test-oracle',source(c,'Cek VPS'));
 assert.equal(r.steps[0].kind,'task');const agent=r.steps[0].agent;c.setAgent(agent,'suspend');
 assert.throws(()=>c.delegate(r.id));assert.equal(c.request(r.id).status,'planned');assert.equal(c.s.tasks.length,0);
 c.setAgent(agent,'resume');c.delegate(r.id);assert.equal(c.s.tasks.length,1);
 assert.equal(c.s.tasks[0].agent,agent);assert.equal(c.s.tasks[0].origin.ref,r.id);
});

test('Oracle dependencies become canonical task IDs only after Commander delegation',()=>{
 const c=fresh(),r=c.ceoOraclePlan({reply:'Kumpulkan berita contoh, lalu ringkas hasilnya.',steps:[
  {skill:'news_collect',params:{},depends:[]},{skill:'news_digest',params:{},depends:[0]}
 ]},'test-oracle',source(c,'Ringkas berita'));
 assert.equal(c.s.tasks.length,0);assert.deepEqual(r.steps[1].depends,[0]);c.delegate(r.id);
 assert.deepEqual(c.task(r.taskIds[1]).dependencies,[r.taskIds[0]]);
});

test('Invalid later step rejects the entire model plan instead of keeping a valid prefix',()=>{
 const c=fresh(),id=source(c,'Cek VPS dan perbaiki');
 assert.throws(()=>c.ceoOraclePlan({reply:'Rencana campuran',steps:[
  {skill:'vps_diagnose',params:{},depends:[]},{skill:'vps_heal',params:{},depends:[0]}
 ]},'test-oracle',id));
 assert.equal(c.s.requests.length,0);assert.equal(c.s.tasks.length,0);assert.equal(c.s.approvals.length,0);
});

test('Standby employees are never silently activated by Oracle planning',()=>{
 const c=fresh();for(const p of config.agents.filter(p=>p.safeguard.allowed_skills.includes('vps_diagnose')))c.setAgent(p.id,'deactivate');
 const before=JSON.stringify(c.s.agents);
 assert.throws(()=>c.ceoOraclePlan(diagnosis(),'test-oracle',source(c,'Cek VPS')));
 assert.equal(JSON.stringify(c.s.agents),before);assert.equal(c.s.requests.length,0);
});

test('Restoring external work never turns a blocked task into simulated success',()=>{
 const c=fresh(),r=c.ceoOraclePlan(health(),'test-oracle',source(c));c.delegate(r.id);
 const restored=new Core(config,c.s,null,()=>Date.parse('2026-10-10T02:00:00Z'));
 for(let i=0;i<10;i++)restored.tick(10000);
 assert.equal(restored.task(r.taskIds[0]).status,'blocked');assert.equal(restored.s.runs.length,0);
 assert.equal(restored.s.artifacts.length,0);assert.throws(()=>restored.delegate(r.id));
});

console.log(count,'Oracle delegation tests passed');
