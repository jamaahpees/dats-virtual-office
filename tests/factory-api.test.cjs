'use strict';
const assert=require('node:assert/strict'),http=require('node:http'),fs=require('node:fs'),os=require('node:os'),path=require('node:path');
const {createOfficeServer}=require('../scripts/dev-server.cjs');
(async()=>{const directory=fs.mkdtempSync(path.join(os.tmpdir(),'dats-factory-api-'));
 const app=createOfficeServer({officeOptions:{directory,autoStart:false},chatOptions:{directory:path.join(directory,'chat'),invoke:async input=>({text:'Advisory '+input.agentId,model:input.preset})}});
 try{
  await new Promise(r=>app.server.listen(0,'127.0.0.1',r));const origin='http://127.0.0.1:'+app.server.address().port;
  const request=(route,method='GET',body,extra={})=>new Promise((resolve,reject)=>{const req=http.request(origin+'/api/office'+route,{method,headers:{...(method==='GET'?{}:{origin,'content-type':'application/json'}),...extra}},res=>{const parts=[];res.on('data',x=>parts.push(x));res.on('end',()=>resolve({status:res.statusCode,body:JSON.parse(Buffer.concat(parts).toString())}));});req.on('error',reject);req.end(body===undefined?undefined:JSON.stringify(body));});
  let r=await request('/factory');assert.equal(r.status,200);assert.equal(r.body.catalog.length,100);assert.equal(r.body.employees.length,15);
  r=await request('/factory/employees','POST',{templateId:'technical-writer',id:'writer-2'});assert.equal(r.status,200);let a=r.body;
  assert.equal((await request('/factory/employees/writer-2/activate','POST',{expectedRevision:a.revision,digest:a.candidate.digest,actor:'ceo'})).status,400);
  assert.equal((await request('/factory/employees/writer-2','PATCH',{expectedRevision:a.revision,patch:{allowedTools:['shell']}})).status,400);
  assert.equal((await request('/factory/employees/writer-2/evaluate','POST',{expectedRevision:a.revision},{origin:'https://evil.example'})).status,403);
  r=await request('/factory/employees/writer-2','PATCH',{expectedRevision:a.revision,patch:{soul:'Penulis teknis DATS: laporkan bukti dan batas source.',modelPreset:'dashboard-low'}});assert.equal(r.status,200);a=r.body;
  assert.equal((await request('/factory/employees/writer-2/evaluate','POST',{expectedRevision:a.revision-1})).status,409);
  a=(await request('/factory/employees/writer-2/evaluate','POST',{expectedRevision:a.revision})).body;
  r=await request('/factory/employees/writer-2/activate','POST',{expectedRevision:a.revision,digest:a.candidate.digest});assert.equal(r.status,200);a=r.body;
  r=await request('/state');assert.equal(r.body.agents.find(a=>a.id==='writer-2').preset,'dashboard-low');assert.equal(r.body.activeWorkers,0);
  r=await request('/chat/settings');assert(r.body.agents.some(a=>a.id==='writer-2'&&a.soul.includes('Penulis teknis')));
  r=await request('/chat/writer-2','POST',{text:'Tulis ringkasan teknis'});assert.equal(r.status,200);assert.equal(r.body.reply.text,'Advisory writer-2');
  a=(await request('/factory/employees/writer-2/disable','POST',{expectedRevision:a.revision})).body;
  r=await request('/factory/employees/writer-2/archive','POST',{expectedRevision:a.revision});assert.equal(r.status,200);assert.equal(r.body.lifecycle,'archived');
  r=await request('/factory/employees/writer-2');assert.equal(r.body.versions.length,1);assert.equal(r.body.lifecycle,'archived');
  assert.equal((await request('/factory/employees/writer-2','DELETE')).status,404);
  assert.equal((await request('/factory?reset=all')).status,400);
  console.log('factory API catalog, lifecycle, dynamic chat, version review and Origin/permission guards passed (fixture adapters only)');
 }finally{await app.office?.close();await app.relay.close();await new Promise(r=>{app.server.close(r);app.server.closeAllConnections();});fs.rmSync(directory,{recursive:true,force:true});}
})().catch(e=>{console.error(e);process.exitCode=1;});
