'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),os=require('node:os'),path=require('node:path'),http=require('node:http');
const {createOfficeServer}=require('../scripts/dev-server.cjs');
const resources=[];
async function fixture(extra={}){
 const directory=fs.mkdtempSync(path.join(os.tmpdir(),'dats-office-api-')),seen=[],work=[];
 const officeOptions={directory,autoStart:false,planner:async input=>{seen.push(input);return {reply:'Usulan pemeriksaan aplikasi PresKal.',steps:[{skill:'application_health',params:{target:'preskal'},depends:[]}],model:'test-oracle'};},worker:async input=>{work.push(input);throw Error('Worker must not run without explicit confirmation');},oracle:async()=>{throw Error('Unexpected live Oracle');},...extra};
 const app=createOfficeServer({officeOptions,chatOptions:{directory:path.join(directory,'private-chat'),invoke:async input=>({text:'Jawaban staf '+input.agentId,model:input.preset})}});
 await new Promise(resolve=>app.server.listen(0,'127.0.0.1',resolve));
 const port=app.server.address().port,origin='http://127.0.0.1:'+port;
 resources.push({app,directory});
 function request(route,options={}){
  const method=options.method||'GET',body=options.raw!==undefined?options.raw:options.body!==undefined?JSON.stringify(options.body):undefined;
  const headers={...(method==='GET'?{}:{'content-type':'application/json',origin}),...options.headers};
  for(const key of Object.keys(headers))if(headers[key]===undefined)delete headers[key];
  return new Promise((resolve,reject)=>{
   const req=http.request(origin+route,{method,headers},res=>{const chunks=[];res.on('data',chunk=>chunks.push(chunk));res.on('end',()=>{const text=Buffer.concat(chunks).toString('utf8');let data;try{data=JSON.parse(text);}catch{data=text;}resolve({status:res.statusCode,data,headers:res.headers});});});req.on('error',reject);req.end(body);
  });
 }
 return {app,directory,seen,work,request,origin};
}
(async()=>{try{
 const f=await fixture(),{request}=f;
 let result=await request('/api/office/state');assert.equal(result.status,200);assert.equal(result.data.maxWorkers,3);assert.equal(result.data.activeWorkers,0);assert.equal(result.data.tasks.length,0);assert.equal(result.headers['cache-control'],'no-store');assert.equal(f.seen.length,0);assert.equal(f.work.length,0);
 for(const [route,options,status] of [
  ['/api/office/state',{headers:{host:'attacker.example:12801'}},403],
  ['/api/office/state',{headers:{origin:'https://attacker.example'}},403],
  ['/api/office/plan',{method:'POST',body:{prompt:'cek preskal'},headers:{origin:undefined}},403],
  ['/api/office/plan',{method:'POST',body:{prompt:'cek preskal'},headers:{origin:'https://attacker.example'}},403],
  ['/api/office/discussion',{method:'POST',body:{prompt:'ide'} ,headers:{origin:undefined}},403],
  ['/api/office/discussion',{method:'POST',body:{prompt:'ide'},headers:{origin:'https://attacker.example'}},403],
  ['/api/office/plan',{method:'POST',raw:'{}',headers:{'content-type':'text/plain'}},415],
  ['/api/office/plan',{method:'POST',raw:'{'},400],
  ['/api/office/plan',{method:'POST',raw:'[]'},400],
  ['/api/office/plan',{method:'POST',body:{prompt:'cek',approval:true}},400],
  ['/api/office/plan',{method:'POST',body:{prompt:'x'.repeat(2001)}},400],
  ['/api/office/plan',{method:'POST',body:{prompt:'credential sk-'+ 'x'.repeat(30)}},400],
  ['/api/office/state?secret=x',{},400],
  ['/api/office/not-found',{},404],
  ['/api/office/plan',{method:'PUT',body:{prompt:'cek'}},404],
  ['/api/office/not-found',{method:'POST',body:{}},404],
  ['/api/office/agents/preskal',{method:'PATCH',body:{command:'reboot'}},400],
  ['/api/office/agents/preskal',{method:'PATCH',body:{enabled:'yes'}},400],
  ['/api/office/agents/preskal',{method:'PATCH',body:{preset:'dashboard-ceo-oracle'}},400],
  ['/api/office/agents/ceo',{method:'PATCH',body:{enabled:false}},400]
 ]){const response=await request(route,options);assert.equal(response.status,status,route+' '+JSON.stringify(options));}
 assert.equal(f.seen.length,0,'Rejected inputs never reach Oracle');assert.equal(f.work.length,0);
 result=await request('/api/office/plan',{method:'POST',body:{prompt:'preskal aman?'}});assert.equal(result.status,200);const planId=result.data.planId;assert.match(planId,/^[a-f0-9-]{36}$/);assert.deepEqual(f.seen[0].context,[]);assert.equal(f.work.length,0);
 result=await request('/api/office/plan',{method:'POST',body:{prompt:'cek lagi'}});assert.equal(result.status,200);assert.equal(result.data.planId,planId,'Same scoped proposal is reused');assert.deepEqual(f.seen[1].context[0],{role:'user',text:'preskal aman?'});
 result=await request('/api/office/plans/'+planId+'/confirm',{method:'POST',body:{approval:true}});assert.equal(result.status,400);
 const confirmed=await request('/api/office/plans/'+planId+'/confirm',{method:'POST',body:{}});assert.equal(confirmed.status,200);assert.equal(confirmed.data.taskIds.length,1);const taskId=confirmed.data.taskIds[0];
 result=await request('/api/office/plans/'+planId+'/confirm',{method:'POST',body:{}});assert.equal(result.status,200);assert.equal(result.data.alreadyConfirmed,true);assert.deepEqual(result.data.taskIds,[taskId]);
 result=await request('/api/office/state');assert.equal(result.data.tasks.length,1);assert.equal(result.data.tasks[0].planId,planId);assert.equal(result.data.tasks[0].approval.actor,'commander');assert.equal(result.data.tasks[0].status,'queued');
 result=await request('/api/office/plan',{method:'POST',body:{prompt:'preskal aman?'}});assert.equal(result.data.duplicateTaskId,taskId);assert.equal(f.work.length,0,'Injected autoStart false prevents any test worker network execution');
 result=await request('/api/office/tasks/'+taskId+'/pause',{method:'POST',body:{approval:true}});assert.equal(result.status,400);
 result=await request('/api/office/tasks/'+taskId+'/pause',{method:'POST',body:{},headers:{origin:'https://attacker.example'}});assert.equal(result.status,403);
 result=await request('/api/office/tasks/'+taskId+'/pause',{method:'POST',body:{}});assert.equal(result.status,200);assert.equal(result.data.status,'paused');
 result=await request('/api/office/state');assert.equal(result.data.tasks[0].status,'paused');
 result=await request('/api/office/tasks/'+taskId+'/pause',{method:'POST',body:{}});assert.equal(result.status,200);assert.equal(result.data.status,'paused');
 result=await request('/api/office/tasks/'+taskId+'/resume',{method:'POST',body:{}});assert.equal(result.status,200);assert.equal(result.data.status,'queued');
 result=await request('/api/office/tasks/'+taskId+'/resume',{method:'POST',body:{}});assert.equal(result.status,409);
 result=await request('/api/office/agents/preskal',{method:'PATCH',body:{preset:'dashboard-low',enabled:false}});assert.equal(result.status,200);assert.equal(result.data.enabled,false);assert.equal(result.data.preset,'dashboard-low');
 result=await request('/api/office/tasks/'+taskId+'/cancel',{method:'POST',body:{}});assert.equal(result.status,200);assert.equal(result.data.status,'cancelled');
 result=await request('/api/office/tasks/'+taskId+'/pause',{method:'POST',body:{}});assert.equal(result.status,409);
 result=await request('/api/office/tasks/'+taskId+'/resume',{method:'POST',body:{}});assert.equal(result.status,409);
 result=await request('/api/office/tasks/'+taskId+'/cancel',{method:'POST',body:{}});assert.equal(result.status,200);assert.equal(result.data.status,'cancelled');
 result=await request('/api/office/plans/'+planId+'/confirm',{method:'POST',body:{}});assert.deepEqual(result.data.taskIds,[taskId],'Replayed confirmation cannot restart cancelled task');
 result=await request('/api/office/plan',{method:'POST',body:{prompt:'preskal aman?'}});assert.equal(result.status,409,'Standby agent is never silently activated');
 result=await request('/api/office/agents/preskal',{method:'PATCH',body:{enabled:true}});assert.equal(result.status,200);
 result=await request('/api/office/tasks/00000000-0000-0000-0000-000000000000/cancel',{method:'POST',body:{}});assert.equal(result.status,404);
 const credential=await fixture({planner:async()=>({reply:'Secret sk-'+ 'y'.repeat(30),steps:[],model:'fake'})});result=await credential.request('/api/office/plan',{method:'POST',body:{prompt:'hello'}});assert.equal(result.status,400);assert(!JSON.stringify(result.data).includes('y'.repeat(30)));
 const invalid=await fixture({planner:async()=>({reply:'Run shell',steps:[{skill:'shell_exec',params:{command:'reboot'},depends:[]}]})});result=await invalid.request('/api/office/plan',{method:'POST',body:{prompt:'hello'}});assert.equal(result.status,502);assert.equal((await invalid.request('/api/office/state')).data.tasks.length,0);
 const throttled=await fixture({planner:async()=>({reply:'Halo Commander.',steps:[]})});for(let i=0;i<12;i++)assert.equal((await throttled.request('/api/office/plan',{method:'POST',body:{prompt:'halo'}})).status,200);result=await throttled.request('/api/office/plan',{method:'POST',body:{prompt:'halo'}});assert.equal(result.status,429);
 const pending=[];const parallel=await fixture({planner:async()=>new Promise(resolve=>pending.push(resolve))});const one=parallel.request('/api/office/plan',{method:'POST',body:{prompt:'satu'}}),two=parallel.request('/api/office/plan',{method:'POST',body:{prompt:'dua'}});await new Promise(resolve=>setTimeout(resolve,30));result=await parallel.request('/api/office/plan',{method:'POST',body:{prompt:'tiga'}});assert.equal(result.status,429);for(const resolve of pending)resolve({reply:'Tidak ada task.',steps:[]});assert.equal((await one).status,200);assert.equal((await two).status,200);
 const oversized=await fixture();result=await oversized.request('/api/office/plan',{method:'POST',raw:JSON.stringify({prompt:'x'.repeat(9000)})});assert.equal(result.status,413);assert.equal(oversized.seen.length,0);
 const chatFixture=await fixture(),chat=chatFixture.request;
 result=await chat('/api/office/chat/settings');assert.equal(result.status,200);assert.equal(result.data.retentionDays,30);assert.equal(result.data.agents.length,15);
 result=await chat('/api/office/chat/settings',{method:'PATCH',body:{retentionDays:7,expiryAction:'files-only',maxUploadBytes:10*1024*1024}});assert.equal(result.status,200);assert.equal(result.data.retentionDays,7);
 result=await chat('/api/office/chat/agents/preskal',{method:'PATCH',body:{skills:['chat','application_health']}});assert.equal(result.status,200);assert.deepEqual(result.data.skills,['chat','application_health']);
 result=await chat('/api/office/chat/agents/preskal',{method:'PATCH',body:{skills:['shell_exec']}});assert.equal(result.status,400);
 result=await chat('/api/office/attachments',{method:'POST',raw:'private file bytes',headers:{'content-type':'application/pdf','x-dats-filename':encodeURIComponent('laporan.pdf')}});assert.equal(result.status,201);const attachment=result.data;
 assert(!JSON.stringify(attachment).includes('private-chat'));assert.equal(attachment.contentType,'application/octet-stream');
 result=await chat('/api/office/chat/preskal',{method:'POST',body:{text:'Tinjau laporan',attachmentIds:[attachment.id]}});assert.equal(result.status,200);assert.equal(result.data.reply.text,'Jawaban staf preskal');assert.equal(result.data.messages.length,2);
 result=await chat('/api/office/attachments/'+attachment.id);assert.equal(result.status,200);assert.equal(result.data,'private file bytes');assert.equal(result.headers['x-content-type-options'],'nosniff');assert.equal(result.headers['content-disposition'],'attachment; filename="laporan.pdf"');
 result=await chat('/api/office/chat/ceo',{method:'POST',body:{text:'Halo',attachmentIds:[attachment.id]}});assert.equal(result.status,200);
 const discussion=await fixture({discussion:async input=>({reply:'Advisory Hermes result: rencana tetap di luar production.',model:'dashboard-ceo-oracle'})});
 result=await discussion.request('/api/office/discussion',{method:'POST',body:{prompt:'Pertimbangkan ide aplikasi'}});assert.equal(result.status,200);assert.equal(result.data.reply,'Advisory Hermes result: rencana tetap di luar production.');
 result=await discussion.request('/api/office/discussion',{method:'POST',body:{prompt:'Halo',task:true}});assert.equal(result.status,400);
 result=await discussion.request('/api/office/discussion',{method:'POST',body:{prompt:'x'.repeat(4001)}});assert.equal(result.status,400);
 result=await discussion.request('/api/office/discussion',{method:'POST',body:{prompt:'sk-'+ 'x'.repeat(30)}});assert.equal(result.status,400);
 const badDiscussion=await fixture({discussion:async()=>({reply:'sk-'+ 'z'.repeat(30),model:'dashboard-ceo-oracle'})});result=await badDiscussion.request('/api/office/discussion',{method:'POST',body:{prompt:'ide'}});assert.equal(result.status,502);assert(!JSON.stringify(result.data).includes('z'.repeat(30)));
 const rateDiscussion=await fixture({discussion:async()=>({reply:'Rancangan advisory.'})});for(let i=0;i<12;i++)assert.equal((await rateDiscussion.request('/api/office/discussion',{method:'POST',body:{prompt:'ide '+i}})).status,200);result=await rateDiscussion.request('/api/office/discussion',{method:'POST',body:{prompt:'ide terakhir'}});assert.equal(result.status,429);
 console.log('PASS office API: loopback/Origin guards, strict routes/methods/JSON limits, credentials and unknown skill rejection, Hermes CEO discussion, conversational context, human confirmation/replay deduplication, cancellation, durable pause/resume, idle presets/standby, rate and concurrent planning limits; injected fake adapters only.');
}finally{
 for(const {app,directory}of resources.reverse()){await app.office?.close();await app.relay.close();await new Promise(resolve=>{app.server.close(resolve);app.server.closeAllConnections();});assert(path.basename(directory).startsWith('dats-office-api-'));fs.rmSync(directory,{recursive:true,force:true});}
}})().catch(error=>{console.error(error);process.exitCode=1;});
