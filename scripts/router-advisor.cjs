'use strict';
const PYTHON=process.env.HERMES_PYTHON||(process.platform==='win32'?'python':'python3');
const {spawn}=require('node:child_process');
const path=require('node:path');
const BASE='https://ct101-router9.tail5b81a0.ts.net/v1';
const COMBOS=Object.freeze(['dashboard-low','dashboard-medium','dashboard-high','dashboard-ceo-oracle']);
const SYSTEM='Anda penasihat CEO DATS. Jawab singkat dalam bahasa Indonesia. Anda tidak memiliki tools, akses server, hak delegasi, atau hak approval. Beri analisis atau usulan saja. Jangan mengklaim tindakan telah dijalankan. Untuk credential, transaksi, atau perubahan production yang berisiko, minta keputusan Commander. Jangan meminta atau menampilkan secret.';
const CEO_COMBO='dashboard-ceo-oracle';
const PLAN_SCHEMAS=Object.freeze({
 application_health:{target:['enum',['preskal','forex','crypto','store','router','truenas']]},
 review_team:{},pending_approvals:{},daily_report:{},
 vps_diagnose:{host:['enum',['localhost','staging-demo']]},
 trade_scan:{symbols:['list'],timeframe:['enum',['15m','1h','4h','1d']],limit:['int',60,500]},trade_pnl:{},
 hr_attendance:{window_s:['int',30,86400]},hr_review:{agent_id:['text']},
 news_collect:{feeds:['list'],keywords:['list'],limit:['int',1,100],max_age_h:['int',1,168]},news_digest:{limit:['int',1,20],summarize:['bool']},
 social_draft:{limit:['int',1,10],hashtags:['list'],disclaimer:['true']}
});
const PLAN_SYSTEM=`Anda CEO Oracle DATS, perencana tugas. Anda tidak memiliki tools, akses server, atau hak approval. Keluarkan hanya JSON {"reply":"penjelasan singkat Bahasa Indonesia","steps":[{"skill":"...","params":{},"depends":[]}]} tanpa markdown. Maksimum 6 langkah; depends hanya indeks langkah sebelumnya. Semua langkah menunggu konfirmasi Commander; jangan mengklaim sudah dijalankan atau aplikasi aman tanpa bukti. Tidak ada command shell, URL bebas, credential, perubahan production, transaksi, atau mutasi policy. Jika ambigu tanyakan melalui reply dan steps kosong. Percakapan biasa juga steps kosong.
"preskal aman?", termasuk typo/tanda baca, berarti permintaan pemeriksaan kesehatan operasional read-only: gunakan application_health params {"target":"preskal"}. PresKal adalah aplikasi absensi Vue di CT104, agent PresKal sejajar dengan NOC; NOC menjadi broker akses VPS, bukan atasan agent aplikasi. Pemeriksaan hanya URL/HTTP terdaftar, service, error dan dependensi yang tersedia; bukan audit CVE/perbaikan. Jangan ganti health PresKal dengan hr_attendance (itu hanya heartbeat staf dummy) atau vps_diagnose simulasi. application_health tersedia untuk target preskal,forex,crypto,store,router,truenas. Target yang belum terhubung tetap belum terverifikasi.
Untuk analisis simulasi kantor hanya gunakan skill/schema berikut (parameter boleh dihilangkan untuk default core): ${JSON.stringify(PLAN_SCHEMAS)}. Tipe list adalah daftar teks, int berisi min/max, enum berisi pilihan. application_health.target wajib. Resolusi agent dan izin dilakukan core, jangan keluarkan agent/approval/hasil pemeriksaan. Permintaan berisiko/credential/perbaikan production: jelaskan perlu keputusan Commander, steps kosong.`;
function validatePlan(raw){
 let value;try{value=typeof raw==='string'?JSON.parse(raw):raw;}catch{throw failure('invalid_response');}
 const record=x=>x&&typeof x==='object'&&!Array.isArray(x);
 if(!record(value)||Object.keys(value).sort().join(',')!=='reply,steps'||typeof value.reply!=='string'||!value.reply.trim()||value.reply.length>4000||!Array.isArray(value.steps)||value.steps.length>6)throw failure('invalid_response');
 const steps=value.steps.map((step,index)=>{
  if(!record(step)||Object.keys(step).some(k=>!['skill','params','depends'].includes(k))||typeof step.skill!=='string'||!Object.hasOwn(PLAN_SCHEMAS,step.skill)||!record(step.params))throw failure('invalid_response');
  const schema=PLAN_SCHEMAS[step.skill];
  if(Object.keys(step.params).some(k=>!Object.hasOwn(schema,k))||step.skill==='application_health'&&!Object.hasOwn(step.params,'target'))throw failure('invalid_response');
  for(const [key,val] of Object.entries(step.params)){
   const spec=schema[key],type=spec[0];
   if(type==='enum'&&!spec[1].includes(val)||type==='int'&&(!Number.isInteger(val)||val<spec[1]||val>spec[2])||type==='bool'&&typeof val!=='boolean'||type==='true'&&val!==true||type==='text'&&(typeof val!=='string'||val.length>300)||type==='list'&&(!Array.isArray(val)||val.length>100||val.some(x=>typeof x!=='string'||x.length>300)))throw failure('invalid_response');
  }
  const depends=step.depends??[];
  if(!Array.isArray(depends)||depends.some(x=>!Number.isInteger(x)||x<0||x>=index)||new Set(depends).size!==depends.length)throw failure('invalid_response');
  return {skill:step.skill,params:step.params,depends};
 });
 return {reply:value.reply.trim(),steps};
}
const FAILURES={
 timeout:[504,'Model 9router melewati batas waktu. Coba lagi.'],
 rate_limit:[429,'Batas permintaan 9router tercapai. Coba lagi sebentar.'],
 unavailable:[503,'Model 9router belum tersedia. Coba lagi sebentar.'],
 empty_response:[502,'Model 9router tidak memberikan jawaban. Coba lagi.'],
 invalid_response:[502,'Respons model 9router tidak valid.'],
 adapter:[502,'Adapter CT105 tidak tersedia. Periksa koneksi backend.'],
 upstream:[502,'Koneksi 9router gagal. Tidak ada tugas yang dijalankan.']
};
function failure(code){const [status,message]=FAILURES[code]||FAILURES.upstream;return Object.assign(Error(message),{status});}
function createRouterAdvisor(options={}){
 const invoke=options.invoke||((payload,{signal}={})=>new Promise((resolve,reject)=>{
  const child=spawn(PYTHON,['-X','utf8',path.join(__dirname,'router-advisor-ssh.py')],{windowsHide:true,stdio:['pipe','pipe','pipe']});
  const chunks=[];let size=0,done=false;
  const finish=(err,data)=>{if(done)return;done=true;clearTimeout(timer);signal?.removeEventListener('abort',abort);err?reject(err):resolve(data);};
  const abort=()=>{child.kill();finish(failure('upstream'));};
  const timer=setTimeout(()=>{child.kill();finish(failure('timeout'));},95000);
  signal?.addEventListener('abort',abort,{once:true});
  if(signal?.aborted){abort();return;}
  child.stdout.on('data',part=>{size+=part.length;if(size>1048576){child.kill();finish(failure('invalid_response'));}else chunks.push(part);});
  child.stderr.resume();
  child.on('error',()=>finish(failure('adapter')));
  child.on('close',code=>{
   if(done)return;
   let data;try{data=JSON.parse(Buffer.concat(chunks).toString('utf8'));}catch{finish(failure('invalid_response'));return;}
   if(code!==0||!data||data.error){finish(failure(data?.code));return;}
   if(typeof data.reply!=='string'||!data.reply.trim()){finish(failure('empty_response'));return;}
   finish(null,data);
  });
  child.stdin.on('error',()=>{});child.stdin.end(JSON.stringify(payload));
 }));
 const attempts=new Map();let active=0;
 function send(res,status,body){if(res.destroyed||res.writableEnded)return;res.writeHead(status,{'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store','X-Content-Type-Options':'nosniff'});res.end(JSON.stringify(body));}
 async function handle(req,res){
  if(!req.url.startsWith('/api/router/'))return false;
  try{
   const host=req.headers.host||'',peer=req.socket.remoteAddress;
   if(!['127.0.0.1','::1','::ffff:127.0.0.1'].includes(peer)||!/^(localhost|127\.0\.0\.1|\[::1\]):\d{1,5}$/.test(host))throw Object.assign(Error('Host tidak diizinkan.'),{status:403});
   if(req.headers.origin&&req.headers.origin!==`http://${host}`)throw Object.assign(Error('Origin tidak diizinkan.'),{status:403});
   const url=new URL(req.url,'http://localhost');if(url.search)throw Object.assign(Error('Query tidak diizinkan.'),{status:400});
   if(url.pathname==='/api/router/status'&&req.method==='GET'){
    send(res,200,{configured:!!(process.env.HERMES_SSH_DOC&&process.env.HERMES_SSH_HOSTKEY_SHA256),upstream:BASE,api:'/api/router/chat',combos:COMBOS});return true;
   }
   const planner=url.pathname==='/api/router/plan';
   if(!['/api/router/chat','/api/router/plan'].includes(url.pathname)||req.method!=='POST'){send(res,404,{error:'Endpoint tidak tersedia.'});return true;}
   if(req.headers.origin!==`http://${host}`)throw Object.assign(Error('Origin wajib.'),{status:403});
   if(!/^application\/json(?:;|$)/i.test(req.headers['content-type']||''))throw Object.assign(Error('Gunakan JSON.'),{status:415});
   let size=0;const chunks=[];for await(const chunk of req){size+=chunk.length;if(size>8192)throw Object.assign(Error('Pesan terlalu besar.'),{status:413});chunks.push(chunk);}
   let body;try{body=JSON.parse(Buffer.concat(chunks).toString('utf8'));}catch{throw Object.assign(Error('JSON tidak valid.'),{status:400});}
   if(!body||typeof body!=='object'||Array.isArray(body)||Object.keys(body).sort().join(',')!==(planner?'prompt':'combo,prompt')||!planner&&!COMBOS.includes(body.combo)||typeof body.prompt!=='string'||!body.prompt.trim()||body.prompt.length>4000)throw Object.assign(Error('Combo atau pesan tidak valid.'),{status:400});
   const combo=planner?CEO_COMBO:body.combo;
   const now=Date.now(),key=peer;for(const [address,entry] of attempts)if(entry.until<=now)attempts.delete(address);
   const entry=attempts.get(key);if(!entry)attempts.set(key,{count:1,until:now+60000});else if(++entry.count>12)throw Object.assign(Error('Terlalu banyak permintaan. Coba lagi sebentar.'),{status:429});
   if(active>=2)throw Object.assign(Error('Dua konsultasi sedang berlangsung. Tunggu jawaban sebelumnya.'),{status:429});
   const controller=new AbortController(),cancel=()=>controller.abort();res.once('close',cancel);active++;
   let data;try{data=await invoke({base:BASE,combo,prompt:body.prompt,system:planner?PLAN_SYSTEM:SYSTEM},{signal:controller.signal});}finally{active--;res.removeListener('close',cancel);}
   if(!data||typeof data.reply!=='string'||!data.reply.trim()||data.reply.length>12000||data.combo!==combo||typeof data.model!=='string'||data.model.length>160)throw failure('invalid_response');
   send(res,200,planner?{...validatePlan(data.reply),model:data.model,combo}:{reply:data.reply,model:data.model,combo});
  }catch(error){const status=Number.isInteger(error.status)&&error.status>=400&&error.status<=599?error.status:502;send(res,status,{error:error.status?error.message:FAILURES.upstream[1]});}
  return true;
 }
 return {handle};
}
module.exports={createRouterAdvisor,BASE,COMBOS,validatePlan};
