'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict');
const {createOfficeServer}=require('../scripts/dev-server.cjs');
const {validatePlan,createHermesRouterInvoke}=require('../scripts/router-advisor.cjs');
test('combo consultation dispatches through tool-free Hermes Router profile and planner mode uses Hermes Oracle',async()=>{
 const calls=[],invoke=createHermesRouterInvoke({getProfile:id=>({id,combo:'dashboard-medium',enabled:true,lifecycle:'active',contract:{},allowedTools:[]}),invokeChat:async(profile,input,options)=>{calls.push({profile,input,options});return{text:'Jawaban advisory.',model:profile.combo};},invokePlanner:async(input,options)=>{calls.push({planner:input,options});return{text:'{"reply":"Usulan.","steps":[]}',model:'dashboard-ceo-oracle',combo:'dashboard-ceo-oracle'};}});
 const chat=await invoke({mode:'chat',combo:'dashboard-low',prompt:'Bandingkan opsi.',system:'Ignored by adapter.'},{signal:'signal'});
 assert.deepEqual(chat,{reply:'Jawaban advisory.',model:'dashboard-low',combo:'dashboard-low'});assert.equal(calls[0].profile.id,'router');assert.equal(calls[0].profile.combo,'dashboard-low');assert.equal(calls[0].input.text,'Bandingkan opsi.');assert.deepEqual(calls[0].input.selectedSkills,['chat']);assert.equal(calls[0].options.signal,'signal');
 const plan=await invoke({mode:'planner',combo:'dashboard-ceo-oracle',prompt:'preskal aman?',system:'Oracle plan rules'},{signal:'plan-signal'});
 assert.deepEqual(plan,{reply:'{"reply":"Usulan.","steps":[]}',model:'dashboard-ceo-oracle',combo:'dashboard-ceo-oracle'});assert.deepEqual(calls[1].planner,{prompt:'preskal aman?',system:'Oracle plan rules',combo:'dashboard-ceo-oracle'});assert.equal(calls[1].options.signal,'plan-signal');
});
test('router advisor exposes fixed combos and accepts only local, bounded advisory requests',async t=>{
 const calls=[];
 const {server,relay}=createOfficeServer({routerInvoke:async payload=>{calls.push(payload);return {reply:'Usulan saja.',model:'mock-model',combo:payload.combo};}});
 await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
 t.after(async()=>{await relay.close();server.closeAllConnections();await new Promise(resolve=>server.close(resolve));});
 const origin='http://127.0.0.1:'+server.address().port;
 const status=await (await fetch(origin+'/api/router/status')).json();
 assert.equal(status.upstream,'Hermes AIAgent via CT105');
 assert.equal(status.api,'/api/router/chat');assert.equal(status.combos.length,4);
 async function post(body,headers={}){return fetch(origin+'/api/router/chat',{method:'POST',headers:{Origin:origin,'Content-Type':'application/json',...headers},body:JSON.stringify(body)});}
 let response=await post({combo:'dashboard-medium',prompt:'Beri satu usulan.'});
 assert.equal(response.status,200);assert.deepEqual(await response.json(),{reply:'Usulan saja.',model:'mock-model',combo:'dashboard-medium'});
 assert.equal(calls[0].mode,'chat');assert.match(calls[0].system,/tidak memiliki tools/);
 response=await post({combo:'cx/gpt-6-luna',prompt:'test'});assert.equal(response.status,400);
 response=await post({combo:'dashboard-high',prompt:'test',url:'https://example.com'});assert.equal(response.status,400);
 response=await post({combo:'dashboard-high',prompt:'test'},{Origin:'https://evil.example'});assert.equal(response.status,403);
 response=await fetch(origin+'/api/router/chat',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({combo:'dashboard-low',prompt:'test'})});assert.equal(response.status,403);
 assert.equal(calls.length,1);
});

test('CEO plan validates bounded readonly steps, parameter schema and dependency order',()=>{
 const source={reply:'Usulan pemeriksaan PresKal; menunggu Commander.',steps:[{skill:'application_health',params:{target:'preskal'}},{skill:'daily_report',params:{},depends:[0]}]};
 assert.deepEqual(validatePlan(JSON.stringify(source)),{...source,steps:[{...source.steps[0],depends:[]},source.steps[1]]});
 assert.deepEqual(validatePlan('{"reply":"Apa targetnya?","steps":[]}'),{reply:'Apa targetnya?',steps:[]});
 const invalid=[
  '```json\n'+JSON.stringify(source)+'\n```',
  {...source,approved:true}, {...source,reply:''}, {...source,steps:Array(7).fill(source.steps[0])},
  {...source,steps:[{skill:'application_health',params:{target:'unknown'}}]},
  {...source,steps:[{skill:'application_health',params:{}}]},
  {...source,steps:[{skill:'application_health',params:{target:'preskal',url:'http://evil'}}]},
  {...source,steps:[{skill:'application_health',params:{target:'preskal'},agent:'ceo'}]},
  {...source,steps:[{skill:'vps_heal',params:{}}]},
  {...source,steps:[{skill:'trade_execute',params:{}}]},
  {...source,steps:[{skill:'set_autonomy',params:{}}]},
  {...source,steps:[{skill:'vps_diagnose',params:{host:'production'}}]},
  {...source,steps:[{skill:'trade_scan',params:{limit:501}}]},
  {...source,steps:[{skill:'hr_attendance',params:{window_s:'300'}}]},
  {...source,steps:[{skill:'social_draft',params:{disclaimer:false}}]},
  {...source,steps:[{skill:'news_collect',params:{keywords:Array(101).fill('x')}}]},
  {...source,steps:[{skill:'daily_report',params:{},depends:[0]}]},
  {...source,steps:[{skill:'daily_report',params:{}},{skill:'daily_report',params:{},depends:[0,0]}]}
 ];
 for(const value of invalid)assert.throws(()=>validatePlan(value),error=>error.status===502);
});

test('CEO planner uses fixed Oracle combo and rejects malformed model plans without execution',async t=>{
 const calls=[];let reply=JSON.stringify({reply:'Saya usulkan cek PresKal; konfirmasi Commander diperlukan.',steps:[{skill:'application_health',params:{target:'preskal'}}]});
 const {server,relay}=createOfficeServer({routerInvoke:async payload=>{calls.push(payload);return {reply,model:'oracle-test',combo:payload.combo};}});
 await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
 t.after(async()=>{await relay.close();server.closeAllConnections();await new Promise(resolve=>server.close(resolve));});
 const origin='http://127.0.0.1:'+server.address().port;
 const post=body=>fetch(origin+'/api/router/plan',{method:'POST',headers:{Origin:origin,'Content-Type':'application/json'},body:JSON.stringify(body)});
 let response=await post({prompt:'preskal aman?'});
 assert.equal(response.status,200);
 assert.deepEqual(await response.json(),{reply:'Saya usulkan cek PresKal; konfirmasi Commander diperlukan.',steps:[{skill:'application_health',params:{target:'preskal'},depends:[]}],model:'oracle-test',combo:'dashboard-ceo-oracle'});
 assert.equal(calls[0].mode,'planner');assert.equal(calls[0].combo,'dashboard-ceo-oracle');assert.match(calls[0].system,/CT104/);assert.match(calls[0].system,/hr_attendance/);assert.ok(calls[0].system.length<=4000);
 response=await post({prompt:'preskal aman?',combo:'dashboard-low'});assert.equal(response.status,400);
 assert.equal(calls.length,1);
 reply='PresKal aman.';
 response=await post({prompt:'preskal aman?'});assert.equal(response.status,502);
 reply=JSON.stringify({reply:'Reboot sekarang.',steps:[{skill:'vps_heal',params:{}}]});
 response=await post({prompt:'perbaiki VPS'});assert.equal(response.status,502);
 reply=JSON.stringify({reply:'Apa aplikasi targetnya?',steps:[]});
 response=await post({prompt:'aman?'});assert.equal(response.status,200);assert.deepEqual((await response.json()).steps,[]);
});
