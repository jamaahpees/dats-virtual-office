'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict'),http=require('node:http');
const fs=require('node:fs/promises'),os=require('node:os'),path=require('node:path');
const {WebSocket,WebSocketServer}=require('ws');
const {createOfficeServer}=require('../scripts/dev-server.cjs');
const {describe,ACK}=require('../scripts/noc-relay.cjs');
const listen=server=>new Promise(r=>server.listen(0,'127.0.0.1',r));
function inbox(ws){const messages=[],waiting=[];ws.on('message',data=>{let value;try{value=JSON.parse(data.toString());}catch{value=data.toString();}const waiter=waiting.shift();if(waiter)waiter(value);else messages.push(value);});return()=>messages.length?Promise.resolve(messages.shift()):new Promise((resolve,reject)=>{const timer=setTimeout(()=>reject(Error('WebSocket message timeout')),3000);waiting.push(v=>{clearTimeout(timer);resolve(v);});});}
test('NOC relay: authenticated CEO plans, real approval gates, scoped streams and audit',async t=>{
 const temp=await fs.mkdtemp(path.join(os.tmpdir(),'dats-noc-')),auditFile=path.join(temp,'audit.jsonl');let now=Date.now(),expired=false,delayNext=false,holdNextStatus=false,statusHeld,releaseStatus;const writes=[],terminalInputs=[];
 const upstream=http.createServer(async(req,res)=>{
  const route=req.url;let body='';for await(const chunk of req)body+=chunk;const b=body?JSON.parse(body):{};
  const send=(status,data,headers={})=>{res.writeHead(status,{'Content-Type':'application/json',...headers});res.end(JSON.stringify(data));};
  if(route==='/api/auth/public-config')return send(200,{totp_enabled:true,captcha_enabled:true});
  if(route==='/api/auth/turnstile-sitekey')return send(200,{sitekey:'public-sitekey'});
  if(route==='/api/auth/login'){if(b.password!=='mock-password')return send(401,{message:'bad'});return send(200,{user:'admin',trusted_device_token:'must-not-leak'},{'Set-Cookie':'noc_session=mock-upstream-secret; HttpOnly; Path=/'});}
  if(expired||req.headers.authorization!=='Bearer mock-upstream-secret')return send(401,{message:'expired'});
  if(route==='/api/auth/status'){if(holdNextStatus){holdNextStatus=false;releaseStatus=()=>send(200,{authenticated:true});statusHeld();return;}return send(200,{authenticated:true});}
  if(route==='/api/nodes')return send(200,[{id:1,hostname:'vps-test',display_name:'Test VPS',role:'testing',status:'online',password:'private-password',ssh_key_path:'/secret/key'}]);
  if(req.method==='POST'){writes.push({route,body:b});if(delayNext){delayNext=false;return setTimeout(()=>send(200,{ok:true}),400);}return send(200,{ok:true,outcome:'SUCCESS',body:b,private_key:'private-test-key'});}
  return send(200,{node_id:1,status:'online',cpu_pct:15,mem_pct:25});
 });
 const upstreamWS=new WebSocketServer({noServer:true});
 upstream.on('upgrade',(req,socket,head)=>{if(req.headers.authorization!=='Bearer mock-upstream-secret')return socket.destroy();upstreamWS.handleUpgrade(req,socket,head,ws=>{
  if(req.url==='/ws/monitor')ws.send(JSON.stringify([{node_id:1,status:'online',latency_ms:1}]));
  ws.on('message',data=>{const m=JSON.parse(data.toString());terminalInputs.push(m);if(m.type==='init')ws.send(JSON.stringify({type:'connected',session_id:m.session_id,node_id:m.node_id}));if(m.type==='stdin')ws.send(JSON.stringify({type:'stdout',session_id:m.session_id,data:'test output'}));});
 });});
 await listen(upstream);const upstreamUrl='http://127.0.0.1:'+upstream.address().port;
 let oracleInput,reviewInput,reviewDecision='propose';const hermes={async ask(input){oracleInput=input;return {reply:'Usulan CEO',model:'test-model',action:input.goal==='forbidden'?{type:'key_apply',node_id:1}:input.division==='production'?{type:'metrics',node_id:1}:null};},async review(input){reviewInput=input;return {reply:'Commander wajib meninjau operasi asli.',model:'test-model',decision:reviewDecision};}};
 const {server,relay}=createOfficeServer({baseUrl:upstreamUrl,auditFile,now:()=>now,timeoutMs:150,hermes});await listen(server);const origin='http://127.0.0.1:'+server.address().port;
 t.after(async()=>{await relay.close();server.closeAllConnections();await new Promise(r=>server.close(r));for(const ws of upstreamWS.clients)ws.terminate();upstreamWS.close();upstream.closeAllConnections();await new Promise(r=>upstream.close(r));assert(temp.startsWith(path.join(os.tmpdir(),'dats-noc-')));await fs.rm(temp,{recursive:true,force:true});});
 let cookie='',csrf='';
 async function request(route,method='GET',body,extra={}){const response=await fetch(origin+'/api/noc'+route,{method,headers:{Origin:origin,Cookie:cookie,...(method!=='GET'?{'Content-Type':'application/json','X-NOC-CSRF':csrf}:{}),...extra},body:body===undefined?undefined:JSON.stringify(body)});const data=await response.json();return {status:response.status,data,cookie:response.headers.get('set-cookie')};}
 const cfg=await request('/config');assert.equal(cfg.data.sitekey,'public-sitekey');assert.equal(cfg.data.configured,true);
 assert.equal((await request('/proxy/api/nodes')).status,401);
 assert.equal((await request('/login','POST',{password:'mock-password',totp_code:'123456',turnstile_token:'captcha-proof'},{Origin:'http://evil.test'})).status,403);
 const login=await request('/login','POST',{password:'mock-password',totp_code:'123456',turnstile_token:'captcha-proof'});assert.equal(login.status,200);cookie=login.cookie.split(';')[0];csrf=login.data.csrf;
 assert(login.cookie.includes('HttpOnly'));assert(login.cookie.includes('SameSite=Strict'));assert(!JSON.stringify(login.data).includes('mock-upstream-secret'));assert(!JSON.stringify(login.data).includes('must-not-leak'));
 const inventory=await request('/proxy/api/nodes');assert.equal(inventory.status,200);assert.equal(inventory.data[0].password,undefined);assert.equal(inventory.data[0].ssh_key_path,undefined);
 assert.equal((await request('/proxy/api/auth/settings')).status,403);
 assert.equal((await request('/proxy/api/nodes','DELETE',{})).status,403);
 assert.equal((await request('/ceo/plans','POST',{}, {'X-NOC-CSRF':'wrong'})).status,403);
 assert.equal((await request('/proxy/api/nodes/1/cve','POST',{})).status,403);assert.equal(writes.length,0);
 const operation={method:'POST',path:'/api/nodes/1/pending/decision-1/execute',body:{confirm_1:true,confirm_2:true,ack_text:ACK}};
 async function plan(op=operation){const r=await request('/ceo/plans','POST',{...op,title:'Test CEO operation'});assert.equal(r.status,201);return r.data;}
 async function begin(op,p){const r=await request('/approvals','POST',{...op,plan_id:p.id});assert.equal(r.status,201);return r.data;}
 async function confirm(a){assert.equal((await request('/approvals/'+a.id+'/confirm','POST',{stage:1})).status,200);const r=await request('/approvals/'+a.id+'/confirm','POST',{stage:2,ack_text:ACK});assert.equal(r.data.approved,true);}
 const initialPlanCount=(await request('/ceo/plans')).data.plans.length;
 for(const decision of ['clarify','reject']){reviewDecision=decision;const denied=await request('/ceo/plans','POST',{...operation,title:'Review incomplete operation'});assert.notEqual(denied.status,201);assert.equal(denied.data.id,undefined);assert.equal((await request('/ceo/plans')).data.plans.length,initialPlanCount);}
 reviewDecision='propose';
 const wrongDivision=await request('/ceo/plans','POST',{...operation,title:'Development cannot execute NOC',division:'development'});assert.equal(wrongDivision.status,403);assert.equal((await request('/ceo/plans')).data.plans.length,initialPlanCount);
 const p=await plan(),a=await begin(operation,p);
 assert.equal(p.coordinator,'hermes');assert(reviewInput);
 assert.equal((await request('/approvals/'+a.id+'/confirm','POST',{stage:2,ack_text:ACK})).status,403);
 assert.equal((await request('/proxy'+operation.path,'POST',operation.body,{'X-NOC-Plan':p.id,'X-NOC-Approval':a.id})).status,403);
 await confirm(a);
 const tampered={...operation.body,ack_text:'changed'};assert.equal((await request('/proxy'+operation.path,'POST',tampered,{'X-NOC-Plan':p.id,'X-NOC-Approval':a.id})).status,403);
 const headers={'X-NOC-Plan':p.id,'X-NOC-Approval':a.id};const raced=await Promise.all([request('/proxy'+operation.path,'POST',operation.body,headers),request('/proxy'+operation.path,'POST',operation.body,headers)]);
 assert.equal(raced.filter(r=>r.status===200).length,1);assert.equal(writes.length,1);assert.equal(raced.find(r=>r.status===200).data.private_key,undefined);
 const expiredPlan=await plan(),expiredApproval=await begin(operation,expiredPlan);await confirm(expiredApproval);now+=121000;
 assert.equal((await request('/proxy'+operation.path,'POST',operation.body,{'X-NOC-Plan':expiredPlan.id,'X-NOC-Approval':expiredApproval.id})).status,403);assert.equal(writes.length,1);
 const cancelled=await plan();assert.equal((await request('/ceo/plans/'+cancelled.id+'/cancel','POST',{})).status,200);assert.equal((await request('/approvals','POST',{...operation,plan_id:cancelled.id})).status,403);
 const unknownPlan=await plan(),unknownApproval=await begin(operation,unknownPlan);await confirm(unknownApproval);delayNext=true;
 assert.equal((await request('/proxy'+operation.path,'POST',operation.body,{'X-NOC-Plan':unknownPlan.id,'X-NOC-Approval':unknownApproval.id})).status,502);
 const plans=await request('/ceo/plans');assert.equal(plans.data.plans.find(p=>p.id===unknownPlan.id).status,'unknown');
 const development=await request('/ceo/request','POST',{goal:'plan source fix',division:'development'});assert.equal(development.status,200);assert.equal(development.data.plan,null);assert.equal(oracleInput.nodes[0].password,undefined);
 const denied=await request('/ceo/request','POST',{goal:'forbidden',division:'development'});assert.equal(denied.status,403);
 const oracle=await request('/ceo/request','POST',{goal:'check metrics',division:'production'});assert.equal(oracle.status,200);assert.equal(oracle.data.plan.operation.method,'GET');
 const readPlan=oracle.data.plan;assert.equal((await request('/proxy'+readPlan.operation.path,'GET',undefined,{'X-NOC-Plan':readPlan.id})).status,200);
 assert.equal((await request('/proxy'+readPlan.operation.path,'GET',undefined,{'X-NOC-Plan':readPlan.id})).status,403);
 const wsOrigin=origin.replace('http:','ws:');
 async function openWS(route,protocols=['noc']){const ws=new WebSocket(wsOrigin+'/api/noc'+route,protocols,{headers:{Origin:origin,Cookie:cookie}}),next=inbox(ws);await new Promise((resolve,reject)=>{ws.once('open',resolve);ws.once('error',reject);});return {ws,next};}
 const health=await openWS('/ws/monitor');assert.equal((await health.next())[0].status,'online');const healthClosed=new Promise(resolve=>health.ws.once('close',resolve));health.ws.close();await healthClosed;
 const concurrentStreams=await Promise.allSettled(Array.from({length:6},()=>openWS('/ws/monitor'))),openedStreams=concurrentStreams.filter(r=>r.status==='fulfilled').map(r=>r.value.ws);
 assert.equal(openedStreams.length,4,'Concurrent upgrades must reserve the four-stream cap before awaiting audit');
 await Promise.all(openedStreams.map(ws=>new Promise(resolve=>{ws.once('close',resolve);ws.close();})));
 const terminalOp={method:'WS',path:'/ws/terminal',body:{node_id:1}},tp=await plan(terminalOp),ta=await begin(terminalOp,tp);await confirm(ta);
 const terminal=await openWS('/ws/terminal',['noc','approval.'+ta.id,'plan.'+tp.id]);
 terminal.ws.send(JSON.stringify({type:'init',session_id:'test-session',node_id:2,cols:100,rows:30}));assert.equal((await terminal.next()).type,'error');assert.equal(terminalInputs.length,0);
 terminal.ws.send(JSON.stringify({type:'init',session_id:'test-session',node_id:1,cols:100,rows:30}));assert.equal((await terminal.next()).type,'connected');
 terminal.ws.send(JSON.stringify({type:'stdin',session_id:'test-session',data:'echo unapproved\r'}));assert.equal((await terminal.next()).type,'error');assert.equal(terminalInputs.length,1);
 terminal.ws.send(JSON.stringify({type:'broadcast',session_ids:['test-session'],data:'bad'}));assert.equal((await terminal.next()).type,'error');
 const cmd={method:'TERMINAL',path:'/ws/terminal',body:{node_id:1,command:'echo sensitive-command-argument'}},cp=await plan(cmd),ca=await begin(cmd,cp);await confirm(ca);
 const input={type:'stdin',session_id:'test-session',data:cmd.body.command+'\r',approval_id:ca.id,plan_id:cp.id};terminal.ws.send(JSON.stringify(input));assert.equal((await terminal.next()).type,'stdout');assert.equal(terminalInputs.length,2);
 terminal.ws.send(JSON.stringify(input));assert.equal((await terminal.next()).type,'error');assert.equal(terminalInputs.length,2);
 const secondTerminalPlan=await plan(terminalOp),secondTerminalApproval=await begin(terminalOp,secondTerminalPlan);await confirm(secondTerminalApproval);
 const secondTerminal=await openWS('/ws/terminal',['noc','approval.'+secondTerminalApproval.id,'plan.'+secondTerminalPlan.id]);
 secondTerminal.ws.send(JSON.stringify({type:'init',session_id:'second-session',node_id:1,cols:100,rows:30}));assert.equal((await secondTerminal.next()).type,'connected');
 const racePlan=await plan(cmd),raceApprovals=[await begin(cmd,racePlan),await begin(cmd,racePlan)];await Promise.all(raceApprovals.map(confirm));
 const beforeRace=terminalInputs.filter(m=>m.type==='stdin').length;
 for(const[connection,index,sessionId]of [[terminal,0,'test-session'],[secondTerminal,1,'second-session']])connection.ws.send(JSON.stringify({type:'stdin',session_id:sessionId,data:cmd.body.command+'\r',approval_id:raceApprovals[index].id,plan_id:racePlan.id}));
 const raceReplies=await Promise.all([terminal.next(),secondTerminal.next()]);assert.equal(raceReplies.filter(m=>m.type==='stdout').length,1);assert.equal(raceReplies.filter(m=>m.type==='error').length,1);assert.equal(terminalInputs.filter(m=>m.type==='stdin').length,beforeRace+1,'A command plan cannot execute twice across terminal connections');
 const secondClosed=new Promise(resolve=>secondTerminal.ws.once('close',resolve));secondTerminal.ws.close();await secondClosed;
 const pendingPlan=await plan(),pendingApproval=await begin(operation,pendingPlan);await confirm(pendingApproval);
 const held=new Promise(resolve=>{statusHeld=resolve;});holdNextStatus=true;
 const pendingWrite=request('/proxy'+operation.path,'POST',operation.body,{'X-NOC-Plan':pendingPlan.id,'X-NOC-Approval':pendingApproval.id});await held;
 const writesBeforeLogout=writes.length,closed=new Promise(r=>terminal.ws.once('close',r));await request('/logout','POST',{});releaseStatus();assert([401,502].includes((await pendingWrite).status));assert.equal(writes.length,writesBeforeLogout);await closed;assert.equal((await request('/session')).status,401);
 await relay.close();const audit=await fs.readFile(auditFile,'utf8');for(const secret of ['mock-password','123456','captcha-proof','mock-upstream-secret',cookie.split('=')[1],'private-password','sensitive-command-argument'])assert(!audit.includes(secret),'Audit leaked '+secret);
 assert(audit.includes('terminal_command'));assert(audit.includes('hermes_plan'));assert(audit.includes('request_failed'));
 const reLogin=await request('/login','POST',{password:'mock-password',totp_code:'123456',turnstile_token:''});cookie=reLogin.cookie.split(';')[0];csrf=reLogin.data.csrf;expired=true;assert.equal((await request('/session')).status,401);
});
test('NOC schema rejects unknown methods, unsafe endpoints and oversized commands',()=>{
 for(const [method,route,body]of [['POST','/api/auth/settings',{}],['POST','/api/nodes/1/noc-key',{apply:true}],['GET','/api/nodes?url=http://evil',{}],['TERMINAL','/ws/terminal',{node_id:1,command:'one\ntwo'}],['POST','/api/nodes/1/cve/ai-plan',{cve_ids:['x'],url:'http://evil'}]])assert.throws(()=>describe(method,route,body));
});
