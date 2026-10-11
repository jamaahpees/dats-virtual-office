'use strict';
const {randomBytes, createHash}=require('node:crypto');
const fs=require('node:fs/promises');
const path=require('node:path');
const {WebSocket, WebSocketServer}=require('ws');
const hermesDefault=require('./hermes-ceo.cjs');

const ACK='SAYA TAHU RISIKO', COOKIE='dats_noc', PREFIX='/api/noc';
const token=()=>randomBytes(32).toString('hex');
const canonical=v=>Array.isArray(v)?v.map(canonical):v&&typeof v==='object'?Object.fromEntries(Object.keys(v).sort().map(k=>[k,canonical(v[k])])):v;
const fingerprint=v=>createHash('sha256').update(JSON.stringify(canonical(v))).digest('hex');
const fail=(status,message)=>Object.assign(new Error(message),{status});
function reply(res,status,body,headers={}){res.writeHead(status,{'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store','X-Content-Type-Options':'nosniff',...headers});res.end(JSON.stringify(body));}
async function readJSON(req){
 if(!/^application\/json(?:;|$)/i.test(req.headers['content-type']||''))throw fail(415,'Gunakan application/json.');
 let size=0;const chunks=[];
 for await(const chunk of req){size+=chunk.length;if(size>524288)throw fail(413,'Payload terlalu besar.');chunks.push(chunk);}
 try{const value=JSON.parse(Buffer.concat(chunks).toString());if(!value||typeof value!=='object'||Array.isArray(value))throw Error();return value;}catch{throw fail(400,'JSON harus berupa object.');}
}
function fields(body,allowed){if(Object.keys(body).some(k=>!allowed.includes(k)))throw fail(400,'Parameter di luar schema NOC.');}
function confirmations(body){if(body.confirm_1!==true||body.confirm_2!==true||body.ack_text!==ACK)throw fail(403,'Safeguard NOC memerlukan dua konfirmasi dan frasa persetujuan.');}
function describe(method,route,body={}){
 if(typeof route!=='string'||route.length>250||route.includes('%')||route.includes('?'))throw fail(400,'Rute NOC tidak valid.');
 const node=route.match(/^\/(?:api|ws)\/nodes\/([1-9]\d{0,8})(?:\/|$)/),nodeId=node?Number(node[1]):null;
 const isNode=suffix=>new RegExp('^/api/nodes/[1-9]\\d{0,8}/'+suffix+'$').test(route);
 if(method==='GET'){
  fields(body,[]);
  if(['/api/nodes','/api/telemetry/local','/api/pending','/api/ai/status','/api/noc-key/status'].includes(route)||isNode('(metrics|cve|pending)'))return {method,path:route,body,nodeId,risky:false};
 }
 if(method==='WS'){
  if(['/ws/monitor','/ws/telemetry'].includes(route)||/^\/ws\/nodes\/[1-9]\d{0,8}\/metrics$/.test(route)){fields(body,[]);return {method,path:route,body,nodeId,risky:false};}
  if(route==='/ws/terminal'){fields(body,['node_id']);if(!Number.isSafeInteger(body.node_id)||body.node_id<1||body.node_id>999999999)throw fail(400,'Node terminal tidak valid.');return {method,path:route,body,nodeId:body.node_id,risky:true};}
 }
 if(method==='TERMINAL'&&route==='/ws/terminal'){
  fields(body,['node_id','command']);if(!Number.isSafeInteger(body.node_id)||body.node_id<1||body.node_id>999999999||typeof body.command!=='string'||!body.command.trim()||body.command.length>4096||/[\x00-\x1f\x7f]/.test(body.command))throw fail(400,'Terminal menerima satu baris perintah, maksimum 4096 karakter.');
  return {method,path:route,body,nodeId:body.node_id,risky:true};
 }
 if(method==='POST'){
  let risky=true;
  if(isNode('cve')){fields(body,[]);risky=false;}
  else if(isNode('cve/ai-plan')){fields(body,['cve_ids']);if(!Array.isArray(body.cve_ids)||body.cve_ids.length>100||body.cve_ids.some(v=>typeof v!=='string'||v.length>160))throw fail(400,'cve_ids tidak valid.');risky=false;}
  else if(isNode('cve/ai-apply')){fields(body,['confirm_1','confirm_2','ack_text','steps','backup_path']);confirmations(body);if(!Array.isArray(body.steps)||body.steps.length<1||body.steps.length>100||typeof body.backup_path!=='string'||body.backup_path.length>1024)throw fail(400,'Rencana AI tidak valid.');
   for(const step of body.steps){if(!step||typeof step!=='object'||Array.isArray(step))throw fail(400,'Step AI tidak valid.');fields(step,['cve_id','intent','commands','verify_command','rollback_commands','service_impact','risk']);if(typeof step.cve_id!=='string'||step.cve_id.length>160||typeof step.intent!=='string'||step.intent.length>1000||typeof step.verify_command!=='string'||step.verify_command.length>4096||!['none','reload','restart'].includes(step.service_impact)||!['low','medium','high'].includes(step.risk))throw fail(400,'Parameter step AI tidak valid.');for(const key of ['commands','rollback_commands'])if(!Array.isArray(step[key])||step[key].length>40||step[key].some(c=>typeof c!=='string'||!c.trim()||c.length>4096||c.includes('\0')))throw fail(400,'Perintah step AI di luar batas.');}
  }
  else if(isNode('noc-key')){fields(body,['apply','confirm_1','confirm_2','ack_text']);if(typeof body.apply!=='boolean')throw fail(400,'apply wajib boolean.');if(body.apply)confirmations(body);else risky=false;}
  else if(isNode('pending/[A-Za-z0-9_-]{1,160}(/execute)?')||isNode('pending/execute-all')){
   if(route.endsWith('/execute')||route.endsWith('/execute-all')){fields(body,['confirm_1','confirm_2','ack_text']);confirmations(body);}
   else{fields(body,['action','confirm_1','confirm_2','ack_text','note','decided_by']);if(!['confirm','reject','reopen'].includes(body.action)||typeof body.note!=='string'||!body.note.trim()||body.note.length>2000)throw fail(400,'Keputusan dan catatan wajib valid.');if(body.action==='confirm')confirmations(body);body={...body,decided_by:'Commander dashboard'};}
  }else throw fail(403,'Rute atau metode tidak diizinkan relay.');
  return {method,path:route,body,nodeId,risky};
 }
 throw fail(403,'Rute atau metode tidak diizinkan relay.');
}
function sanitize(value){
 if(Array.isArray(value))return value.map(sanitize);
 if(value&&typeof value==='object')return Object.fromEntries(Object.entries(value).filter(([k])=>!/(password|secret|token|ssh_key_path|private_key|qr_svg)/i.test(k)).map(([k,v])=>[k,sanitize(v)]));
 return value;
}
function createNocRelay(options={}){
 const hermes=options.hermes||hermesDefault;
 const base=options.baseUrl||process.env.NOC_BASE_URL||'',clock=options.now||Date.now;
 let upstream=null;
 if(base){upstream=new URL(base);const ts=/^100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.\d{1,3}\.\d{1,3}$/.test(upstream.hostname),local=['127.0.0.1','localhost','[::1]'].includes(upstream.hostname);
  if(!['http:','https:'].includes(upstream.protocol)||upstream.username||upstream.password||upstream.search||upstream.hash||upstream.pathname!=='/'||(!ts&&!local&&!options.allowTestHost))throw Error('NOC_BASE_URL harus origin Tailscale atau loopback tanpa credential/path.');}
 const sessions=new Map(),attempts=new Map();
 const wss=new WebSocketServer({noServer:true,maxPayload:65536,handleProtocols:p=>p.has('noc')?'noc':false});
 const auditFile=options.auditFile||path.resolve(__dirname,'../logs/noc-audit.jsonl');let auditQueue=Promise.resolve();
 const audit=event=>{const record={at:new Date(clock()).toISOString(),actor:'Commander dashboard',...event};const next=auditQueue.catch(()=>{}).then(async()=>{await fs.mkdir(path.dirname(auditFile),{recursive:true});await fs.appendFile(auditFile,JSON.stringify(record)+'\n',{mode:0o600});});auditQueue=next;return next;};
 function destroy(id){const s=sessions.get(id);if(s){sessions.delete(id);s.plans.clear();s.approvals.clear();for(const controller of s.controllers)controller.abort();for(const ws of s.sockets)ws.terminate();}}
 function alive(s){if(sessions.get(s.id)!==s||clock()-s.created>=43200000||clock()-s.touched>=3600000){destroy(s.id);throw fail(401,'Sesi relay berakhir.');}}
 function session(req){const id=(req.headers.cookie||'').split(';').map(v=>v.trim()).find(v=>v.startsWith(COOKIE+'='))?.slice(COOKIE.length+1),s=sessions.get(id);
  if(!s||clock()-s.created>=43200000||clock()-s.touched>=3600000){destroy(id);throw fail(401,'Sesi relay kedaluwarsa. Login NOC kembali.');}s.touched=clock();return s;}
 function guard(req,originRequired=false){const host=req.headers.host||'';if(!/^(localhost|127\.0\.0\.1|\[::1\]):\d{1,5}$/.test(host))throw fail(403,'Relay hanya menerima host loopback.');
  if(req.headers.origin&&req.headers.origin!==`http://${host}`)throw fail(403,'Origin tidak diizinkan.');if(originRequired&&!req.headers.origin)throw fail(403,'Origin wajib.');}
 function csrf(req,s){if(req.headers['x-noc-csrf']!==s.csrf)throw fail(403,'CSRF tidak valid.');}
 function limited(key,max,ms){const t=clock();let r=attempts.get(key);if(!r||r.until<=t){r={count:0,until:t+ms};attempts.set(key,r);}if(++r.count>max)throw fail(429,'Batas laju relay tercapai. Coba kembali nanti.');}
 async function call(route,method='GET',body,s){
  if(!upstream)throw fail(503,'NOC_BASE_URL belum dikonfigurasi di backend lokal.');
  const url=new URL(route,upstream),controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),options.timeoutMs||180000);
  if(s){alive(s);s.controllers.add(controller);}
  try{
   const response=await fetch(url,{method,redirect:'error',signal:controller.signal,headers:{Accept:'application/json',...(s?{Authorization:'Bearer '+s.upstreamToken}:{}),...(body?{'Content-Type':'application/json'}:{})},body:body?JSON.stringify(body):undefined});
   let size=0;const chunks=[];for await(const chunk of response.body){size+=chunk.length;if(size>10485760){controller.abort();throw fail(502,'Respons NOC terlalu besar.');}chunks.push(chunk);}
   const raw=Buffer.concat(chunks).toString('utf8');let data;try{data=JSON.parse(raw);}catch{data={message:response.ok?raw:'NOC menolak permintaan (HTTP '+response.status+').'};}
   return {status:response.status,ok:response.ok,data,cookie:response.headers.get('set-cookie')};
  }catch(e){if(e.status)throw e;throw fail(502,'Koneksi NOC gagal atau timeout. Untuk aksi perubahan, hasil dapat belum diketahui; periksa NOC sebelum mencoba ulang.');}finally{clearTimeout(timeout);s?.controllers.delete(controller);}
 }
 async function valid(req){const s=session(req);const r=await call('/api/auth/status','GET',null,s);alive(s);if(r.status===401){destroy(s.id);throw fail(401,'Sesi NOC kedaluwarsa. Login kembali.');}if(!r.ok)throw fail(502,'Autentikasi NOC tidak dapat diverifikasi.');return s;}
 function approve(s,id,operation){const a=s.approvals.get(id);if(!a||a.expires<=clock()||a.stage!==2||a.fingerprint!==fingerprint(operation))throw fail(403,'Approval hilang, kedaluwarsa, dipakai, atau berbeda dari operasi.');s.approvals.delete(id);return a;}
 function planned(s,id,operation){const p=s.plans.get(id);if(!p||p.expires<=clock()||p.status!=='planned'||fingerprint(p.operation)!==fingerprint(operation))throw fail(403,'Rencana CEO tidak valid, kedaluwarsa, atau sudah dijalankan.');return p;}
 const sweep=setInterval(()=>{for(const [id,s]of sessions){if(clock()-s.created>=43200000||clock()-s.touched>=3600000)destroy(id);else for(const [a,v]of s.approvals)if(v.expires<=clock())s.approvals.delete(a);}for(const[k,v]of attempts)if(v.until<=clock())attempts.delete(k);},30000);sweep.unref();
 async function handle(req,res){
  if(!req.url.startsWith(PREFIX+'/'))return false;
  try{
   guard(req,req.method!=='GET');const url=new URL(req.url,'http://localhost');if(url.search)throw fail(400,'Query tidak diizinkan.');const route=url.pathname.slice(PREFIX.length);
   if(route==='/config'&&req.method==='GET'){
    limited('config',30,60000);if(!upstream){reply(res,200,{configured:false});return true;}
    const [cfg,key]=await Promise.all([call('/api/auth/public-config'),call('/api/auth/turnstile-sitekey')]);if(!cfg.ok||!key.ok)throw fail(502,'Konfigurasi login NOC tidak tersedia.');
    reply(res,200,{configured:true,manual_url:upstream.origin,totp_enabled:cfg.data.totp_enabled!==false,captcha_enabled:cfg.data.captcha_enabled!==false,sitekey:key.data.sitekey||''});return true;
   }
   if(route==='/login'&&req.method==='POST'){
    limited('login',10,300000);const b=await readJSON(req);fields(b,['password','totp_code','turnstile_token']);if(typeof b.password!=='string'||!b.password||b.password.length>1024||typeof b.totp_code!=='string'||b.totp_code.length>32||typeof b.turnstile_token!=='string'||b.turnstile_token.length>8192)throw fail(400,'Payload login tidak valid.');
    const r=await call('/api/auth/login','POST',b);if(!r.ok){await audit({operation:'login',status:r.status});reply(res,r.status,{message:'Login NOC ditolak (HTTP '+r.status+'). Periksa password, TOTP, atau Turnstile.'});return true;}
    const upstreamToken=r.cookie?.match(/(?:^|[,;]\s*)noc_session=([^;\s,]+)/)?.[1];if(!upstreamToken)throw fail(502,'NOC tidak menerbitkan sesi yang valid.');
    if(sessions.size>=16)throw fail(429,'Terlalu banyak sesi relay.');
    try{destroy(session(req).id);}catch{}
    const id=token(),s={id,csrf:token(),upstreamToken,created:clock(),touched:clock(),approvals:new Map(),plans:new Map(),sockets:new Set(),controllers:new Set(),streams:0,inflight:0,writing:false};
    await audit({operation:'login',status:200});sessions.set(id,s);
    reply(res,200,{authenticated:true,user:'Commander',csrf:s.csrf},{'Set-Cookie':`${COOKIE}=${id}; HttpOnly; SameSite=Strict; Path=${PREFIX}; Max-Age=43200`});return true;
   }
   const s=await valid(req);limited(s.id,180,60000);if(req.method!=='GET')csrf(req,s);
   if(route==='/session'&&req.method==='GET'){reply(res,200,{authenticated:true,user:'Commander',csrf:s.csrf});return true;}
   if(route==='/ceo/status'&&req.method==='GET'){reply(res,200,{configured:!!process.env.HERMES_SSH_DOC,transport:'ssh-tailscale',execution_tools:false,divisions:['production','development','release']});return true;}
   if(route==='/ceo/request'&&req.method==='POST'){
    limited(s.id+':hermes',12,3600000);const b=await readJSON(req);fields(b,['goal','division']);if(typeof b.goal!=='string'||!b.goal.trim()||b.goal.length>4000||!['production','development','release'].includes(b.division))throw fail(400,'Tujuan/divisi CEO tidak valid.');if(s.thinking)throw fail(429,'CEO masih menyusun keputusan.');s.thinking=true;
    try{
     const inventory=await call('/api/nodes','GET',null,s);if(!inventory.ok||!Array.isArray(inventory.data))throw fail(502,'Inventaris untuk keputusan CEO tidak tersedia.');
     let decision;try{decision=await hermes.ask({goal:b.goal,division:b.division,nodes:inventory.data.map(n=>({id:n.id,hostname:n.hostname,display_name:n.display_name,role:n.role}))});}catch{throw fail(502,'CEO Hermes tidak tersedia atau jawaban tidak valid. Tidak ada operasi NOC dijalankan.');}
     alive(s);let p=null;
     if(decision.action){if(b.division!=='production')throw fail(403,'Development/Release tidak mempunyai akses operasi NOC.');const a=decision.action;fields(a,['type','node_id','decision_id','note','command']);
      if(a.type!=='inventory'&&!inventory.data.some(n=>n.id===a.node_id))throw fail(400,'CEO harus memilih node dari inventaris aktual.');
      const prefix='/api/nodes/'+a.node_id;let method='GET',route,body={};
      if(a.type==='inventory')route='/api/nodes';
      else if(['metrics','cve','pending'].includes(a.type))route=prefix+'/'+a.type;
      else if(a.type==='scan'){method='POST';route=prefix+'/cve';}
      else if(a.type==='ai_plan'){method='POST';route=prefix+'/cve/ai-plan';body={cve_ids:[]};}
      else if(['key_preview','key_apply'].includes(a.type)){method='POST';route=prefix+'/noc-key';body={apply:a.type==='key_apply',...(a.type==='key_apply'?{confirm_1:true,confirm_2:true,ack_text:ACK}:{})};}
      else if(['confirm','reject','reopen','execute'].includes(a.type)){if(typeof a.decision_id!=='string'||!/^[A-Za-z0-9_-]{1,160}$/.test(a.decision_id))throw fail(400,'CEO harus menyebut ID keputusan yang valid.');method='POST';route=prefix+'/pending/'+a.decision_id+(a.type==='execute'?'/execute':'');body=a.type==='execute'?{confirm_1:true,confirm_2:true,ack_text:ACK}:{action:a.type,note:a.note,...(a.type==='confirm'?{confirm_1:true,confirm_2:true,ack_text:ACK}:{})};}
      else if(a.type==='execute_all'){method='POST';route=prefix+'/pending/execute-all';body={confirm_1:true,confirm_2:true,ack_text:ACK};}
      else if(a.type==='terminal_command'){method='TERMINAL';route='/ws/terminal';body={node_id:a.node_id,command:a.command};}
      else throw fail(400,'CEO mengusulkan aksi di luar whitelist.');
      const operation=describe(method,route,body);if(s.plans.size>=100)throw fail(429,'Riwayat CEO penuh; mulai sesi baru.');const id=token();p={id,title:b.goal.slice(0,180),operation,status:'planned',created:clock(),expires:clock()+300000,division:b.division,coordinator:'hermes'};s.plans.set(id,p);
      await audit({operation:'hermes_plan',plan:id,node:operation.nodeId,method:operation.method,path:operation.path,division:b.division,fingerprint:fingerprint(operation)});
     }
     reply(res,200,{reply:decision.reply,model:decision.model,division:b.division,plan:p?{id:p.id,title:p.title,requires_commander:p.operation.risky,expires:p.expires,operation:p.operation}:null});return true;
    }finally{s.thinking=false;}
   }
   if(route==='/ceo/plans'&&req.method==='GET'){reply(res,200,{coordinator:'hermes',plans:[...s.plans.values()].map(p=>({id:p.id,title:p.title,status:p.status,division:p.division,coordinator:p.coordinator,method:p.operation.method,path:p.operation.path,node_id:p.operation.nodeId,risky:p.operation.risky,created:p.created,expires:p.expires,result:p.result,ended:p.ended}))});return true;}
   if(route==='/ceo/plans'&&req.method==='POST'){
    const b=await readJSON(req);fields(b,['method','path','body','title','division']);if(typeof b.title!=='string'||!b.title.trim()||b.title.length>180)throw fail(400,'Tujuan CEO wajib diisi.');if(b.division&&b.division!=='production')throw fail(403,'Development/Release tidak mempunyai akses operasi NOC.');
    const operation=describe(b.method,b.path,b.body||{});if(s.plans.size>=100){const old=[...s.plans.values()].find(p=>p.status!=='running');if(old)s.plans.delete(old.id);else throw fail(429,'Antrean CEO penuh.');}
    limited(s.id+':review',60,3600000);if(s.thinking)throw fail(429,'CEO masih menyusun keputusan.');s.thinking=true;let decision;
    try{try{decision=await hermes.review({operation,title:b.title});}catch{throw fail(502,'Review CEO Hermes tidak tersedia. Tidak ada operasi dijalankan.');}alive(s);if(!decision||!['propose','clarify','reject'].includes(decision.decision)||typeof decision.reply!=='string')throw fail(502,'Review CEO tidak valid.');if(decision.decision!=='propose'){reply(res,409,{message:decision.reply,decision:decision.decision});return true;}}finally{s.thinking=false;}
    const id=token(),p={id,title:b.title,operation,status:'planned',created:clock(),expires:clock()+300000,division:'production',coordinator:'hermes'};s.plans.set(id,p);
    await audit({operation:'ceo_plan',plan:id,method:operation.method,path:operation.path,node:operation.nodeId,fingerprint:fingerprint(operation)});
    reply(res,201,{id,title:p.title,requires_commander:operation.risky,expires:p.expires,coordinator:'hermes',reply:decision.reply,model:decision.model});return true;
   }
   const cancellation=route.match(/^\/ceo\/plans\/([a-f0-9]{64})\/cancel$/);
   if(cancellation&&req.method==='POST'){const p=s.plans.get(cancellation[1]);if(!p||p.status!=='planned')throw fail(409,'Rencana tidak dapat dibatalkan.');p.status='cancelled';for(const[id,a]of s.approvals)if(a.planId===p.id)s.approvals.delete(id);await audit({operation:'ceo_cancelled',plan:p.id});reply(res,200,{cancelled:true});return true;}
   if(route==='/logout'&&req.method==='POST'){destroy(s.id);reply(res,200,{authenticated:false},{'Set-Cookie':`${COOKIE}=; HttpOnly; SameSite=Strict; Path=${PREFIX}; Max-Age=0`});return true;}
   if(route==='/approvals'&&req.method==='POST'){
    const b=await readJSON(req);fields(b,['method','path','body','plan_id']);const operation=describe(b.method,b.path,b.body||{});const plan=planned(s,b.plan_id,operation);if(!operation.risky)throw fail(400,'Operasi ini tidak memerlukan approval.');if(s.approvals.size>=32)throw fail(429,'Terlalu banyak approval.');
    const id=token(),expires=Math.min(clock()+120000,plan.expires);s.approvals.set(id,{operation,planId:plan.id,fingerprint:fingerprint(operation),expires,stage:0});await audit({operation:'approval_requested',plan:plan.id,method:operation.method,path:operation.path,node:operation.nodeId,fingerprint:fingerprint(operation)});
    reply(res,201,{id,expires,operation:operation.method+' '+operation.path,node_id:operation.nodeId,ack_phrase:ACK});return true;
   }
   const confirmation=route.match(/^\/approvals\/([a-f0-9]{64})\/confirm$/);
   if(confirmation&&req.method==='POST'){
    const b=await readJSON(req);fields(b,['stage','ack_text']);const a=s.approvals.get(confirmation[1]);if(!a||a.expires<=clock())throw fail(403,'Approval kedaluwarsa.');
    if(b.stage!==a.stage+1||![1,2].includes(b.stage)||(b.stage===2&&b.ack_text!==ACK))throw fail(403,'Urutan konfirmasi atau frasa tidak sesuai.');
    a.stage=b.stage;await audit({operation:'approval_confirmed',stage:a.stage,fingerprint:a.fingerprint,node:a.operation.nodeId});reply(res,200,{approved:a.stage===2,expires:a.expires});return true;
   }
   if(route.startsWith('/proxy/')){
    const operation=describe(req.method,route.slice('/proxy'.length),req.method==='POST'?await readJSON(req):{});
    if(s.inflight>=8||(operation.risky&&s.writing))throw fail(429,'Operasi NOC masih berjalan.');
    const plan=operation.method==='POST'||req.headers['x-noc-plan']?planned(s,req.headers['x-noc-plan'],operation):null;
    if(operation.risky){const a=approve(s,req.headers['x-noc-approval'],operation);if(a.planId!==plan?.id)throw fail(403,'Approval berbeda dari rencana CEO.');}
    if(plan)plan.status='running';
    s.inflight++;if(operation.risky)s.writing=true;
    try{
     await audit({operation:'request_started',plan:plan?.id,method:operation.method,path:operation.path,node:operation.nodeId,fingerprint:fingerprint(operation)});
     const r=await call(operation.path,operation.method,operation.method==='POST'?operation.body:null,s);
     if(r.status===401)destroy(s.id);
     if(plan){plan.status=r.ok&&r.data?.ok!==false?'responded':'failed';plan.result={http_status:r.status,data:sanitize(r.data)};plan.ended=clock();}
     await audit({operation:'request_finished',plan:plan?.id,method:operation.method,path:operation.path,node:operation.nodeId,status:r.status});reply(res,r.status,sanitize(r.data));
    }catch(e){if(plan){plan.status='unknown';plan.ended=clock();plan.result={message:'Hasil belum dapat dipastikan. Verifikasi NOC sebelum mencoba lagi.'};}await audit({operation:'request_failed',plan:plan?.id,method:operation.method,path:operation.path,node:operation.nodeId,status:e.status||500});throw e;}
    finally{s.inflight--;if(operation.risky)s.writing=false;}return true;
   }
   throw fail(404,'Endpoint relay tidak ditemukan.');
  }catch(e){if(!res.headersSent)reply(res,e.status||500,{message:e.status?e.message:'Relay gagal memproses permintaan.'});else res.end();return true;}
 }
 async function upgrade(req,socket,head){
  let client,remote,watchdog,terminalPlan,streamSession,reserved=false;
  const release=()=>{if(reserved){reserved=false;streamSession.streams--;}};
  try{
   guard(req,true);const url=new URL(req.url,'http://localhost');if(url.search)throw fail(403,'Query WebSocket tidak diizinkan.');const route=url.pathname.slice(PREFIX.length);if(!route.startsWith('/ws/'))throw fail(403,'WebSocket tidak diizinkan.');
   const s=await valid(req);if(s.streams>=4)throw fail(429,'Batas stream tercapai.');s.streams++;streamSession=s;reserved=true;
   let operation,nodeId,terminal=route==='/ws/terminal';
   if(terminal){const protocols=(req.headers['sec-websocket-protocol']||'').split(',').map(v=>v.trim()),id=protocols.find(v=>v.startsWith('approval.'))?.slice(9),planId=protocols.find(v=>v.startsWith('plan.'))?.slice(5),a=s.approvals.get(id);if(!a||a.operation.method!=='WS'||a.operation.path!==route)throw fail(403,'Approval terminal diperlukan.');operation=a.operation;terminalPlan=planned(s,planId,operation);const approved=approve(s,id,operation);if(approved.planId!==terminalPlan.id)throw fail(403,'Approval berbeda dari rencana CEO.');terminalPlan.status='running';nodeId=operation.nodeId;}
   else operation=describe('WS',route,{});
   await audit({operation:'stream_open',path:route,node:nodeId||operation.nodeId});
   alive(s);if(socket.destroyed)throw fail(401,'Koneksi berakhir.');
   const target=new URL(route,upstream);target.protocol=target.protocol==='https:'?'wss:':'ws:';
   remote=new WebSocket(target,{headers:{Authorization:'Bearer '+s.upstreamToken},handshakeTimeout:10000,maxPayload:1048576,followRedirects:false});
   s.sockets.add(remote);const queued=[];
   remote.on('message',(data,binary)=>{if(terminalPlan){try{const m=JSON.parse(data.toString());if(m.type==='connected'||m.type==='error'){terminalPlan.status=m.type==='connected'?'connected':'failed';terminalPlan.ended=clock();terminalPlan.result={type:m.type,node_id:nodeId};}}catch{}}
    if(client?.readyState===WebSocket.OPEN){if(client.bufferedAmount>1048576){client.terminate();remote.terminate();return;}client.send(data,{binary});}else if(queued.length<8)queued.push([data,binary]);else remote.terminate();});
   remote.on('error',()=>{client?.close(1011,'NOC stream tidak tersedia');});remote.on('close',()=>{release();s.sockets.delete(remote);client?.close(1000,'NOC stream ditutup');clearInterval(watchdog);});
   await new Promise((resolve,reject)=>{remote.once('open',resolve);remote.once('error',()=>reject(fail(502,'Stream NOC gagal.')));});
   if(!sessions.has(s.id)||socket.destroyed)throw fail(401,'Sesi berakhir.');
   let terminalId=null;const usedIds=new Set();
   wss.handleUpgrade(req,socket,head,ws=>{
    client=ws;s.sockets.add(client);for(const[data,binary]of queued)client.send(data,{binary});
    client.on('close',()=>{s.sockets.delete(client);remote.terminate();clearInterval(watchdog);});client.on('error',()=>remote.terminate());
    let pipeline=Promise.resolve();
    client.on('message',(data,binary)=>{
     pipeline=pipeline.then(async()=>{
      session(req);if(binary||!terminal)throw fail(403,'Input stream ditolak.');limited(s.id+':terminal',30,60000);
      let m;try{m=JSON.parse(data.toString());}catch{throw fail(400,'Pesan terminal tidak valid.');}
      let out;
      if(m.type==='init'){
       fields(m,['type','session_id','node_id','cols','rows']);if(terminalId||m.node_id!==nodeId||typeof m.session_id!=='string'||!/^[a-zA-Z0-9_-]{1,80}$/.test(m.session_id)||usedIds.has(m.session_id))throw fail(403,'Terminal terikat ke node yang disetujui.');
       if(!Number.isInteger(m.cols)||!Number.isInteger(m.rows)||m.cols<20||m.cols>300||m.rows<5||m.rows>100)throw fail(400,'Ukuran terminal tidak valid.');terminalId=m.session_id;usedIds.add(terminalId);out=m;
      }else if(m.type==='stdin'){
       fields(m,['type','session_id','data','approval_id','plan_id']);if(!terminalId||m.session_id!==terminalId||typeof m.data!=='string'||!m.data.endsWith('\r'))throw fail(403,'Input terminal tidak valid.');
       const op=describe('TERMINAL','/ws/terminal',{node_id:nodeId,command:m.data.slice(0,-1)}),p=planned(s,m.plan_id,op),a=approve(s,m.approval_id,op);if(a.planId!==p.id)throw fail(403,'Approval berbeda dari rencana CEO.');
       p.status='running';try{await audit({operation:'terminal_command',plan:p.id,node:nodeId,fingerprint:fingerprint(op)});alive(s);if(remote.readyState!==WebSocket.OPEN)throw fail(502,'Stream NOC terputus.');remote.send(JSON.stringify({type:'stdin',session_id:terminalId,data:m.data}));p.status='sent';p.ended=clock();p.result={message:'Input dikirim ke terminal; exit status tidak tersedia pada protokol NOC.'};return;}catch(e){p.status='unknown';p.ended=clock();throw e;}
      }else if(m.type==='close'){
       fields(m,['type','session_id']);if(m.session_id!==terminalId)throw fail(403,'Sesi terminal berbeda.');out=m;terminalId=null;
      }else throw fail(403,'Broadcast, input bebas, dan pesan lain tidak diizinkan.');
      if(remote.readyState!==WebSocket.OPEN)throw fail(502,'Stream NOC terputus.');remote.send(JSON.stringify(out));
     }).catch(e=>{if(client.readyState===WebSocket.OPEN)client.send(JSON.stringify({type:'error',session_id:terminalId||'',message:e.status?e.message:'Relay terminal gagal.'}));});
    });
   });
   watchdog=setInterval(async()=>{try{session(req);const r=await call('/api/auth/status','GET',null,s);if(!r.ok){if(r.status===401)destroy(s.id);throw Error();}}catch{remote.terminate();client?.close(1008,'Sesi NOC tidak berlaku');}},30000);watchdog.unref();
  }catch(e){release();if(terminalPlan?.status==='running'){terminalPlan.status='unknown';terminalPlan.ended=clock();}clearInterval(watchdog);remote?.terminate();if(!socket.destroyed){socket.end(`HTTP/1.1 ${e.status||500} Rejected\r\nConnection: close\r\nContent-Length: 0\r\n\r\n`);}}
 }
 return {handle,upgrade,async close(){clearInterval(sweep);for(const id of sessions.keys())destroy(id);wss.close();await auditQueue.catch(()=>{});}};
}
module.exports={createNocRelay,describe,fingerprint,sanitize,ACK};
