/* DATS Office Core v2. Offline simulation only: no networking, shell or external execution. */
(function(root){
'use strict';
const clone=o=>JSON.parse(JSON.stringify(o));
const LEVEL={draft_only:0,approval:1,auto:2};
const SCHEMAS={
 review_team:{},pending_approvals:{},daily_report:{},suspend_agent:{agent_id:['agent',null],reason:['text','Evaluasi Commander']},resume_agent:{agent_id:['agent',null]},set_autonomy:{agent_id:['agent',null],autonomy:['enum','approval',['draft_only','approval','auto']]},
 vps_diagnose:{host:['host','localhost']},vps_heal:{host:['host','localhost'],max_actions:['int',2,1,5]},
 trade_scan:{symbols:['list',[]],timeframe:['enum','1h',['15m','1h','4h','1d']],limit:['int',120,60,500]},trade_execute:{symbol:['text','BTC/USDT'],side:['enum','buy',['buy','sell']],price:['number',60000,0.01,1e9]},trade_pnl:{},trade_kill_switch:{on:['bool',true]},
 hr_onboard:{agent_id:['agent',null],note:['text','']},hr_attendance:{window_s:['int',300,30,86400]},hr_review:{agent_id:['optional_agent','']},hr_warn:{agent_id:['agent',null],reason:['text','Perlu evaluasi']},
 news_collect:{feeds:['list',[]],keywords:['list',['bitcoin','ethereum']],limit:['int',20,1,100],max_age_h:['int',24,1,168]},news_digest:{limit:['int',5,1,20],summarize:['bool',false]},
 social_draft:{limit:['int',2,1,10],hashtags:['list',['DATS']],disclaimer:['bool',true]},social_approve:{post_id:['text',null]},social_publish_due:{}
};
const LABELS={review_team:'Tinjau tim',pending_approvals:'Daftar persetujuan',daily_report:'Laporan harian',suspend_agent:'Tangguhkan agen',resume_agent:'Pulihkan agen',set_autonomy:'Perketat otonomi',vps_diagnose:'Diagnosis VPS',vps_heal:'Simulasi perbaikan VPS',trade_scan:'Pindai sinyal',trade_execute:'Order paper trading',trade_pnl:'Laporan paper PnL',trade_kill_switch:'Kontrol kill switch',hr_onboard:'Onboarding personel',hr_attendance:'Absensi heartbeat',hr_review:'Evaluasi KPI',hr_warn:'Catat peringatan',news_collect:'Kumpulkan berita contoh',news_digest:'Ringkasan berita',social_draft:'Buat draf konten',social_approve:'Review draf konten',social_publish_due:'Simulasi publikasi'};
class OfficeCore{
 constructor(config,saved,legacy,clock=()=>Date.now()){
  this.config=clone(config);this.clock=clock;this.listeners=[];this.skills=Object.fromEntries(config.skills.map(s=>[s.id,s]));
  this.s=saved?.version===2?clone(saved):{version:2,mode:'simulation',createdAt:clock(),offset:0,auto:false,agents:{},tasks:[],runs:[],approvals:[],events:[],artifacts:[],meetings:[],chats:{},jobs:[],posts:[],news:[],portfolios:{},sequence:0};
  this.s.mode='simulation';this.s.auto=false;this.s.requests??=[];this.s.reports??=[];this.s.chats.ceo??=[];this.s.chats.ceoDiscussion??=[];
  config.agents.forEach(a=>{this.s.agents[a.id]??={active:a.active,suspended:false,autonomy:a.safeguard.autonomy,consecutiveErrors:0,done:0,errors:0,warnings:0,heartbeat:this.now(),kill:false,hourRuns:[]};this.s.portfolios[a.id]??={equity:a.safeguard.hard_limits.paper_equity||10000,pnl:0,positions:[],day:this.day()};});
  if(!saved?.version){this.s.jobs=config.jobs.map(j=>({...clone(j),enabled:j.enabled!==false,timezone:config.timezone,nextAt:this.next(j.schedule),lastRun:null}));
   if(legacy?.missions)legacy.missions.forEach(m=>{this.s.tasks.push({id:this.id('task'),title:m.title,agent:m.agent,skill:null,params:{},notes:m.notes||'',status:'draft',origin:{kind:'legacy'},createdAt:this.now(),updatedAt:this.now(),priority:5,legacy:true});});
   this.event('office.initialized','ceo','Soul Core dimuat: 10 slot, 12 jadwal, mode simulasi.',{});
  }
 }
 now(){return this.clock()+this.s.offset;}day(){return new Date(this.now()+8*3600000).toISOString().slice(0,10);}id(prefix){return prefix+'-'+(++this.s.sequence).toString(36).padStart(4,'0');}
 profile(id){const p=this.config.agents.find(a=>a.id===id);if(!p)throw Error('Agen tidak dikenal');return p;}
 subscribe(fn){this.listeners.push(fn);return()=>this.listeners=this.listeners.filter(f=>f!==fn);}emit(){this.listeners.forEach(fn=>fn(this.s));}
 event(type,agent,message,detail={}){const e={id:this.id('event'),type,agent,message,detail:clone(detail),at:this.now(),mode:'simulation'};this.s.events.unshift(e);if(this.s.events.length>500)this.s.events.length=500;return e;}
 defaults(skill,agent){const p={};Object.entries(SCHEMAS[skill]||{}).forEach(([k,v])=>{p[k]=clone(v[1]);if(v[0]==='agent'&&!p[k])p[k]=agent==='ceo'?'vps_ops':agent;});if(skill==='vps_heal'&&agent)p.max_actions=Math.min(2,this.profile(agent).safeguard.hard_limits.max_actions_per_run||2);if(skill==='trade_scan'&&agent){p.symbols=clone(this.profile(agent).safeguard.hard_limits.symbols||['BTC/USDT']);p.timeframe=this.profile(agent).safeguard.hard_limits.timeframe||'1h';}if(skill==='trade_execute'&&agent)p.symbol=this.profile(agent).safeguard.hard_limits.symbols?.[0]||'BTC/USDT';return p;}
 check(agent,skill,input={},policy=true){
  const p=this.profile(agent),a=this.s.agents[agent],sd=this.skills[skill],schema=SCHEMAS[skill];
  if(!a.active)throw Error('Agen standby: aktifkan terlebih dahulu.');if(a.suspended)throw Error('Agen sedang ditangguhkan.');
  if(!sd||!schema||!p.safeguard.allowed_skills.includes(skill))throw Error('Soul Core: skill di luar kewenangan agen.');
  if(Object.keys(input).some(k=>!Object.hasOwn(schema,k)))throw Error('Parameter di luar schema skill.');
  const params={...this.defaults(skill,agent),...clone(input)};
  for(const [k,v]of Object.entries(schema)){let x=params[k];if(x===null||x===undefined)throw Error('Parameter '+k+' wajib diisi.');
   if(v[0]==='int'&&(!Number.isInteger(x)||x<v[2]||x>v[3]))throw Error(`${k} harus bilangan bulat ${v[2]}–${v[3]}.`);
   if(v[0]==='number'&&(typeof x!=='number'||!Number.isFinite(x)||x<v[2]||x>v[3]))throw Error('Nilai '+k+' di luar batas.');
   if(v[0]==='bool'&&typeof x!=='boolean')throw Error(k+' harus boolean.');if(v[0]==='list'&&(!Array.isArray(x)||x.some(y=>typeof y!=='string'||y.length>300)))throw Error(k+' harus daftar teks.');
   if(v[0]==='enum'&&!v[2].includes(x))throw Error('Pilihan '+k+' tidak valid.');
   if(['text','host'].includes(v[0])&&(typeof x!=='string'||x.length>300||(!x.trim()&&v[1]===null)))throw Error('Teks '+k+' tidak valid.');
   if(v[0]==='agent'||v[0]==='optional_agent'&&x)this.profile(x);
  }
  if(params.host&&!['localhost','staging-demo'].includes(params.host))throw Error('Host belum terdaftar di lingkungan dummy.');
  if(skill==='vps_heal'&&params.max_actions>(p.safeguard.hard_limits.max_actions_per_run||2))throw Error('Melebihi batas aksi per run agen.');
  if(skill==='hr_warn'&&params.reason.trim().length<3)throw Error('Alasan peringatan minimal 3 karakter.');
  if(skill==='suspend_agent'&&params.agent_id==='ceo')throw Error('CEO tidak boleh menangguhkan dirinya sendiri.');
  if(skill==='set_autonomy'&&LEVEL[params.autonomy]>LEVEL[this.s.agents[params.agent_id].autonomy])throw Error('CEO hanya dapat memperketat otonomi.');
  if(a.autonomy==='draft_only'&&['social_approve','social_publish_due','trade_execute','vps_heal'].includes(skill))throw Error('Draft-only: aksi tersebut tidak diizinkan.');
  const limits=p.safeguard.hard_limits;
  if(skill.startsWith('trade_')){const symbols=limits.symbols||['BTC/USDT','ETH/USDT'];if(params.symbol&&!symbols.includes(params.symbol)||params.symbols?.some(s=>!symbols.includes(s)))throw Error('Simbol di luar whitelist agen.');if(skill==='trade_execute'){const port=this.s.portfolios[agent];if(a.kill)throw Error('Kill switch aktif.');if(port.pnl/Math.max(1,port.equity-port.pnl)*100<=-(limits.max_daily_loss_pct||2))throw Error('Batas kerugian harian tercapai.');if(params.side==='buy'&&port.positions.length>=(limits.max_open_positions||2))throw Error('Batas posisi terbuka tercapai.');if(params.side==='sell'&&!port.positions.some(x=>x.symbol===params.symbol))throw Error('Tidak ada posisi paper untuk dijual.');}}
  if(params.feeds)for(const f of params.feeds){let url;try{url=new URL(f);}catch{throw Error('URL feed tidak valid.');}const h=url.hostname.toLowerCase();if(url.protocol!=='https:'||url.username||url.password||h==='localhost'||h.endsWith('.local')||h.includes(':')||/^(127\.|10\.|0\.|192\.168\.|169\.254\.|172\.(1[6-9]|2\d|3[01])\.)/.test(h))throw Error('Feed harus HTTPS publik.');}
  if(skill==='social_draft'&&!params.disclaimer)throw Error('Draf finansial wajib menyertakan disclaimer.');
  if(skill==='social_approve'&&!this.s.posts.some(x=>x.id===params.post_id&&x.agent===agent))throw Error('Draf konten agen tidak ditemukan.');
  if(policy&&a.hourRuns.filter(t=>this.now()-t<3600000).length>=p.safeguard.max_tasks_per_hour)throw Error('Batas pekerjaan per jam tercapai.');
  return params;
 }
 createTask({agent,skill,params={},title,notes='',priority=5,origin={kind:'manual'},outcome='success',dependencies=[]},run=false){
  if(!Array.isArray(dependencies)||dependencies.some(id=>!this.s.tasks.some(t=>t.id===id)))throw Error('Prasyarat misi tidak valid.');let normalized;try{normalized=this.check(agent,skill,params);}catch(e){this.event('soul.rejected',agent,e.message,{skill});this.emit();throw e;}
  if(!['success','failure'].includes(outcome))throw Error('Skenario tidak valid.');
  const t={id:this.id('task'),agent,skill,params:normalized,title:title?.trim()||LABELS[skill],notes,priority:Number(priority)||5,status:'draft',origin:clone(origin),outcome,dependencies:clone(dependencies),soulTrace:[{rule:'skill_allowed',result:'pass',detail:skill},{rule:'autonomy',result:'pass',detail:this.s.agents[agent].autonomy},{rule:'parameters_and_limits',result:'pass',detail:'Schema dan hard limits divalidasi'},{rule:'approval_gate',result:['MEDIUM','HIGH'].includes(this.skills[skill].risk)?'required':'not_required',detail:this.skills[skill].risk}],createdAt:this.now(),updatedAt:this.now(),runId:null,approvalId:null};
  this.s.tasks.unshift(t);this.event('task.created',agent,t.title,{taskId:t.id,skill});if(run)this.submit(t.id);else this.emit();return t;
 }
 task(id){const t=this.s.tasks.find(t=>t.id===id);if(!t)throw Error('Misi tidak ditemukan.');return t;}
 fingerprint(t){return JSON.stringify({id:t.id,agent:t.agent,skill:t.skill,params:t.params});}
 requiresApproval(t){return ['MEDIUM','HIGH'].includes(this.skills[t.skill]?.risk)||['trade_execute','social_publish_due'].includes(t.skill);}
 submit(id){const t=this.task(id);if(!['draft','blocked','cancelled'].includes(t.status))throw Error('Misi sudah diajukan.');try{t.params=this.check(t.agent,t.skill,t.params);}catch(e){this.event('soul.rejected',t.agent,e.message,{taskId:id});this.emit();throw e;}
  if(this.requiresApproval(t)){const ap={id:this.id('approval'),taskId:id,agent:t.agent,fingerprint:this.fingerprint(t),status:'pending',expiresAt:this.now()+300000,createdAt:this.now(),risk:this.skills[t.skill].risk};this.s.approvals.unshift(ap);t.approvalId=ap.id;t.status='review';this.event('approval.requested',t.agent,'Persetujuan Commander diperlukan.',{taskId:id,approvalId:ap.id});}
  else{t.status='queued';this.event('task.queued',t.agent,t.title,{taskId:id});}delete t.error;t.attempt=(t.attempt||0)+1;t.updatedAt=this.now();this.emit();
 }
 approve(id,decision,actor='commander'){
  if(actor!=='commander')throw Error('Hanya Commander manusia yang dapat menyetujui.');if(!['approve','reject'].includes(decision))throw Error('Keputusan tidak valid.');
  const ap=this.s.approvals.find(a=>a.id===id);if(!ap||ap.status!=='pending')throw Error('Persetujuan sudah digunakan atau tidak ditemukan.');const t=this.task(ap.taskId);
  if(ap.expiresAt<=this.now()){ap.status='expired';t.status='blocked';t.error='Persetujuan kedaluwarsa.';this.emit();throw Error(t.error);}
  if(ap.fingerprint!==this.fingerprint(t))throw Error('Parameter berubah; persetujuan tidak berlaku.');
  if(decision==='approve'){this.check(t.agent,t.skill,t.params);ap.status='approved';ap.actor=actor;t.status='queued';}else{ap.status='rejected';t.status='blocked';t.error='Ditolak Commander.';}
  this.event('approval.'+ap.status,t.agent,t.title,{approvalId:id,taskId:t.id,actor});this.emit();
 }
 cancel(id){const t=this.task(id);if(['done','cancelled'].includes(t.status))throw Error('Misi sudah selesai.');t.status='cancelled';t.updatedAt=this.now();const r=this.s.runs.find(r=>r.id===t.runId);if(r&&r.status==='running'){r.status='cancelled';r.endedAt=this.now();}const ap=this.s.approvals.find(a=>a.id===t.approvalId);if(ap&&['pending','approved'].includes(ap.status))ap.status='cancelled';this.event('task.cancelled',t.agent,t.title,{taskId:id});this.emit();}
 setAgent(id,op){const a=this.s.agents[id];this.profile(id);if(id==='ceo'&&['deactivate','suspend'].includes(op))throw Error('CEO tetap aktif.');if(op==='activate')a.active=true;else if(op==='deactivate')a.active=false;else if(op==='suspend')a.suspended=true;else if(op==='resume'){a.suspended=false;a.consecutiveErrors=0;}else throw Error('Aksi agen tidak dikenal.');
  if(['suspend','deactivate'].includes(op))this.s.tasks.filter(t=>t.agent===id&&['queued','running','review'].includes(t.status)).forEach(t=>this.cancel(t.id));this.event('agent.'+op,id,'Status agen diperbarui.',{});this.emit();}
 agentStatus(id){const a=this.s.agents[id];if(!a.active)return 'standby';if(a.suspended)return 'suspended';if(this.s.tasks.some(t=>t.agent===id&&t.status==='running'))return 'working';if(this.s.reports.some(r=>r.agent===id&&['travelling','presenting','returning'].includes(r.status)))return 'reporting';if(this.s.meetings.some(m=>m.status==='running'&&m.phase!=='waiting'&&m.participants.includes(id)))return 'meeting';if(a.kill)return 'blocked';if(this.s.tasks.some(t=>t.agent===id&&t.status==='review'))return 'review';if(this.s.tasks.some(t=>t.agent===id&&t.status==='blocked'))return 'blocked';return 'idle';}
 snapshot(){
  const meeting=this.s.meetings.find(m=>m.status==='running');
  return {active:this.config.agents.filter(a=>this.s.agents[a.id].active).length,running:this.s.tasks.filter(t=>t.status==='running').length,review:this.s.approvals.filter(a=>a.status==='pending').length,agents:this.config.agents.filter(a=>this.s.agents[a.id].active).map(a=>a.name),missions:this.s.tasks.filter(t=>['queued','running','review'].includes(t.status)).map(t=>t.title),meeting:meeting?clone(meeting):null,
   roster:this.config.agents.map(p=>{
    const status=this.agentStatus(p.id),task=this.s.tasks.find(t=>t.agent===p.id&&['running','review','queued','blocked'].includes(t.status));
    const turn=meeting?.currentSpeaker===p.id?meeting.turns.filter(t=>t.agent===p.id).slice(-1)[0]:null;
    const report=this.s.reports.find(r=>r.agent===p.id&&['travelling','presenting','returning'].includes(r.status));
    const chat=(this.s.chats[p.id]||[]).filter(m=>m.role==='assistant').slice(-1)[0];
    let speech=p.soul.catchphrases[0]||'Siap menerima pekerjaan, Commander.',speechType=status;
    if(status==='working')speech='Mengerjakan '+(task?.title||'tugas aktif')+'. Hasil akan saya laporkan ke CEO.';
    else if(status==='reporting')speech=report.status==='travelling'?'Menuju desk CEO untuk melaporkan '+report.title:report.status==='presenting'?report.text:'Laporan diterima CEO. Kembali ke desk.';
    else if(status==='review')speech='Menunggu persetujuan Commander: '+(task?.title||'tugas berisiko');
    else if(status==='blocked')speech=task?.error||'Pekerjaan tertahan oleh safeguard. Mohon tinjau.';
    else if(status==='suspended')speech='Tugas ditangguhkan. Perlu peninjauan Commander.';
    else if(status==='standby')speech='Desk standby. Aktifkan melalui direktori staf.';
    else if(status==='meeting')speech='Menuju gathering. Menunggu giliran laporan ke CEO.';
    if(turn){speech=turn.text;speechType='briefing';}
    else if(p.id==='ceo'&&this.s.reports.some(r=>r.status==='presenting')){speech='Saya menerima laporan tim. Hasil dan hambatan tercatat di ruang komando.';speechType='reporting';}
    else if(chat&&this.now()-chat.at<30000&&['idle','review'].includes(status)){speech=chat.text;speechType='chat';}
    return {id:p.id,name:p.name,color:p.color,kind:p.kind,status,deskIndex:p.desk_index,task:task?.title||'',speaking:!!turn||report?.status==='presenting',speech,speechType,report:report?{id:report.id,status:report.status}:null,avatar:'human'};
   })};
 }

 // The CEO routes supported requests to existing skill schemas. This is a deterministic coordinator.
 ceoSay(text,detail={}){(this.s.chats.ceo??=[]).push({role:'assistant',text,at:this.now(),...clone(detail)});}
 ceoOracleRequest(text){
  text=String(text||'').trim().slice(0,2000);if(!text)throw Error('Tulis permintaan untuk CEO.');
  if(text.startsWith('/')){this.chat('ceo',text);return null;}
  const message={id:this.id('chat'),role:'user',text,at:this.now()};(this.s.chats.ceo??=[]).push(message);this.emit();return message;
 }
  ceoDiscussionRequest(text){
   text=String(text||'').trim().slice(0,4000);if(!text)throw Error('Tulis topik diskusi untuk CEO.');
   const message={id:this.id('discussion'),role:'user',room:'discussion',text,at:this.now()};this.s.chats.ceoDiscussion.push(message);this.event('ceo.discussion_started','ceo','Topik diskusi CEO diterima.',{messageId:message.id});this.emit();return message;
  }
  ceoDiscussionReply(text,model,replyTo){
   text=String(text||'').trim().slice(0,12000);if(!text)throw Error('CEO diskusi mengembalikan jawaban kosong.');
   const chats=this.s.chats.ceoDiscussion,source=chats.find(m=>m.id===replyTo&&m.role==='user');if(!source)throw Error('Pesan sumber diskusi CEO tidak ditemukan.');
   const existing=chats.find(m=>m.replyTo===replyTo&&m.source==='discussion-oracle');if(existing)return existing;
   const message={id:this.id('discussion'),role:'assistant',room:'discussion',text,model:String(model||'').trim().slice(0,160),source:'discussion-oracle',replyTo,at:this.now()};chats.push(message);this.event('ceo.discussion_reply','ceo',text,{messageId:message.id,replyTo,model:message.model});this.emit();return message;
  }
  ceoDiscussionFailure(message,replyTo){
   const text='Jawaban ruang diskusi CEO gagal: '+String(message||'Koneksi model tidak tersedia.').slice(0,500)+' Tidak ada tugas produksi yang dibuat.';this.s.chats.ceoDiscussion.push({id:this.id('discussion'),role:'assistant',room:'discussion',text,source:'discussion-error',replyTo,at:this.now()});this.event('ceo.discussion_failed','ceo',text,{replyTo});this.emit();
  }
 syncLiveOffice(snapshot){
  if(!snapshot||!Array.isArray(snapshot.tasks)||!Array.isArray(snapshot.agents))throw Error('Snapshot worker tidak valid.');
  this.liveOffice=clone(snapshot);
  for(const task of snapshot.tasks){
   if(!['completed','awaiting_commander','cancelled'].includes(task.status))continue;
   const reportKey='live:'+task.id+':'+task.status;
   if((this.s.chats.ceo||[]).some(m=>m.reportKey===reportKey))continue;
   this.ceoSay('Agent '+task.target+' · '+task.status+': '+String(task.summary||'Tinjau bukti tugas di Pekerjaan Hermes.').slice(0,8000),{source:'hermes-report',reportKey,liveTaskId:task.id});
  }
  this.emit();
 }
 ceoOraclePlan(plan,model,replyTo){
  const record=x=>x&&typeof x==='object'&&!Array.isArray(x),chats=this.s.chats.ceo||[],source=chats.find(m=>m.id===replyTo&&m.role==='user');
  if(!source)throw Error('Pesan sumber CEO tidak ditemukan.');
  const existing=chats.find(m=>m.replyTo===replyTo&&m.source==='router');if(existing)return existing.requestId?this.request(existing.requestId):null;
  if(!record(plan)||typeof plan.reply!=='string'||!plan.reply.trim()||plan.reply.length>4000||!Array.isArray(plan.steps)||plan.steps.length>6)throw Error('Rencana Oracle tidak valid.');
  const allowed=['review_team','pending_approvals','daily_report','vps_diagnose','trade_scan','trade_pnl','hr_attendance','hr_review','news_collect','news_digest','social_draft'];
  const targets={preskal:'PresKal',forex:'Forex',crypto:'Crypto',store:'Store',router:'Router',truenas:'TrueNAS'};
  const steps=plan.steps.map((s,i)=>{
   if(!record(s)||Object.keys(s).some(k=>!['skill','params','depends'].includes(k))||!record(s.params))throw Error('Schema skill Oracle tidak valid.');
   const depends=s.depends??[];if(!Array.isArray(depends)||depends.some(d=>!Number.isInteger(d)||d<0||d>=i)||new Set(depends).size!==depends.length)throw Error('Urutan delegasi tidak valid.');
   if(s.skill==='application_health'){
    if(Object.keys(s.params).join(',')!=='target'||!Object.hasOwn(targets,s.params.target))throw Error('Target atau parameter skill aplikasi tidak valid.');
    this.check('ceo','review_team',{});return {kind:'external',agent:'ceo',target:s.params.target,skill:s.skill,title:'Periksa kondisi aplikasi '+targets[s.params.target],params:clone(s.params),depends:clone(depends)};
   }
   if(!allowed.includes(s.skill))throw Error('skill di luar kewenangan Oracle.');
   const eligible=this.config.agents.filter(p=>p.safeguard.allowed_skills.includes(s.skill)&&this.s.agents[p.id].active&&!this.s.agents[p.id].suspended);
   eligible.sort((a,b)=>this.s.tasks.filter(t=>t.agent===a.id&&['queued','running','review'].includes(t.status)).length-this.s.tasks.filter(t=>t.agent===b.id&&['queued','running','review'].includes(t.status)).length);
   if(!eligible.length)throw Error('Belum ada staf aktif dengan skill '+s.skill+'.');
   const agent=eligible[0].id;return {kind:'task',agent,skill:s.skill,title:LABELS[s.skill],params:this.check(agent,s.skill,s.params),depends:clone(depends)};
  });
  let request=null;if(steps.length){request={id:this.id('request'),text:source.text,status:'planned',steps,taskIds:[],meetingId:null,createdAt:this.now(),updatedAt:this.now(),source:'router',replyTo,model:String(model||'').slice(0,160)};this.s.requests.unshift(request);}
  this.ceoSay(plan.reply.trim(),{source:'router',model:String(model||'').slice(0,160),replyTo,...(request?{requestId:request.id,plan:true}:{})});
  this.event(request?'ceo.plan':'ceo.advisory','ceo',plan.reply,{replyTo,requestId:request?.id||null});this.emit();return request;
 }
 ceoModelReply(text,model,replyTo=''){
  text=String(text||'').trim().slice(0,12000);model=String(model||'').trim().slice(0,160);if(!text)throw Error('CEO model mengembalikan jawaban kosong.');
  const chats=this.s.chats.ceo??=[];
  if(replyTo&&!chats.some(m=>m.id===replyTo&&m.role==='user'))throw Error('Pesan sumber CEO tidak ditemukan.');
  const existing=replyTo&&chats.find(m=>m.replyTo===replyTo&&m.source==='router');if(existing)return existing;
  const message={role:'assistant',text,model,source:'router',replyTo,at:this.now()};chats.push(message);this.event('ceo.advisory','ceo',text,{model,replyTo});this.emit();return message;
 }
 ceoModelFailure(message,replyTo=''){
  const text='Jawaban CEO Oracle gagal: '+String(message||'Koneksi model tidak tersedia.').slice(0,500)+' Tidak ada tugas baru yang dijalankan. Kirim ulang pesan untuk mencoba lagi.';
  this.ceoSay(text,{source:'router-error',replyTo});this.event('ceo.advisory_failed','ceo',text,{replyTo});this.emit();
 }
 ceoRequest(text){
  text=String(text||'').trim().slice(0,2000);if(!text)throw Error('Tulis permintaan untuk CEO.');
  if(text.startsWith('/')){this.chat('ceo',text);return null;}
  (this.s.chats.ceo??=[]).push({id:this.id('chat'),role:'user',text,at:this.now()});
  const lower=text.toLowerCase(),steps=[];
  const pick=skill=>{const eligible=this.config.agents.filter(p=>p.safeguard.allowed_skills.includes(skill)&&this.s.agents[p.id].active&&!this.s.agents[p.id].suspended);eligible.sort((a,b)=>this.s.tasks.filter(t=>t.agent===a.id&&['queued','running','review'].includes(t.status)).length-this.s.tasks.filter(t=>t.agent===b.id&&['queued','running','review'].includes(t.status)).length);if(!eligible.length)throw Error('Belum ada staf aktif dengan skill '+LABELS[skill]+'.');return eligible[0].id;};
  const add=(skill,depends=[])=>{if(steps.some(s=>s.skill===skill))return steps.findIndex(s=>s.skill===skill);const agent=pick(skill);steps.push({kind:'task',agent,skill,title:LABELS[skill],params:this.check(agent,skill,{}),depends});return steps.length-1;};
  const demo=/demo|alur kantor|operasional kantor/.test(lower),meetingOnly=/rapat|briefing|meeting|berkumpul|gathering/.test(lower)&&!demo;
  try{
   if(/production|produksi|hapus data|reboot|shell|uang asli|order live/.test(lower))throw Error('Permintaan itu belum tersedia di lingkungan simulasi. Pilih diagnosis VPS dummy, analisis paper, berita, konten, absensi, atau briefing.');
   if(/beli|jual|buy|sell|eksekusi order/.test(lower))throw Error('Order paper memerlukan simbol, harga, dan sisi transaksi yang eksplisit. Buka Tim → Trading → Order paper; saya tidak akan menebak parameter transaksi.');
   if(meetingOnly){const participants=this.config.agents.filter(p=>this.s.agents[p.id].active&&!this.s.agents[p.id].suspended).map(p=>p.id);if(participants.length<2)throw Error('Briefing membutuhkan minimal dua staf aktif.');steps.push({kind:'meeting',title:text,participants});}
   else{
    const content=/konten|sosial|social|post|draf/.test(lower);
    if(demo||content||/berita|news|riset/.test(lower)){const n=add('news_collect');const d=add('news_digest',[n]);if(content||demo)add('social_draft',[d]);}
    if(demo||/vps|server|infrastruktur|noc/.test(lower)){const d=add('vps_diagnose');if(/perbaik|heal|pulihkan/.test(lower))add('vps_heal',[d]);}
    if(/trading|trade|pasar|sinyal|pnl/.test(lower)){add('trade_scan');if(/pnl|laporan/.test(lower))add('trade_pnl');}
    if(demo||/absen|kehadiran|attendance/.test(lower))add('hr_attendance');
    if(/kpi|evaluasi tim/.test(lower))add('hr_review');
    if(demo||/laporan|status tim|review tim/.test(lower)){add('review_team');add('daily_report');}
   }
   if(!steps.length)throw Error('Saya perlu tujuan yang lebih spesifik. Contoh: “Cek VPS dan absensi tim”, “Siapkan berita menjadi draf konten”, atau “Adakan briefing tim”.');
   const r={id:this.id('request'),text,status:'planned',steps,taskIds:[],meetingId:null,createdAt:this.now(),updatedAt:this.now()};this.s.requests.unshift(r);
   this.ceoSay(meetingOnly?'Saya siapkan briefing. Tim akan menyelesaikan pekerjaan aktif, berkumpul, lalu bergiliran melapor.':'Saya siapkan '+steps.length+' langkah sesuai kewenangan tim. Tinjau penanggung jawab dan parameter, lalu delegasikan. Hasil staf akan kembali ke saya.',{requestId:r.id,plan:true});
   this.event('ceo.plan','ceo',text,{requestId:r.id});this.emit();return r;
  }catch(e){this.ceoSay(e.message);this.event('ceo.clarification','ceo',e.message,{});this.emit();return null;}
 }
 request(id){const r=this.s.requests.find(r=>r.id===id);if(!r)throw Error('Permintaan CEO tidak ditemukan.');return r;}
 delegate(id){
  const r=this.request(id);if(r.status!=='planned')throw Error('Rencana ini sudah diproses.');
  this.check('ceo','review_team',{});if(this.s.requests.filter(x=>x.delegatedAt&&this.now()-x.delegatedAt<3600000).length>=this.profile('ceo').safeguard.max_tasks_per_hour)throw Error('Batas delegasi CEO per jam tercapai.');
  r.steps.forEach((s,i)=>{if(s.kind==='task'){this.check(s.agent,s.skill,s.params);if(s.depends.some(d=>!Number.isInteger(d)||d<0||d>=i))throw Error('Urutan delegasi tidak valid.');}else if(s.kind==='external'){if(s.skill!=='application_health'||!['preskal','forex','crypto','store','router','truenas'].includes(s.target)||s.agent!=='ceo'||Object.keys(s.params).join(',')!=='target'||s.params.target!==s.target||!Array.isArray(s.depends)||s.depends.some(d=>!Number.isInteger(d)||d<0||d>=i))throw Error('Delegasi aplikasi tidak valid.');}else if(s.kind!=='meeting')throw Error('Jenis delegasi tidak valid.');});
  const before=clone(this.s),listeners=this.listeners;this.listeners=[];
  try{
   for(const s of r.steps){if(s.kind==='meeting'){r.meetingId=this.meeting(s.title,s.participants).id;continue;}
    if(s.kind==='external'){
     const error='Worker agent '+s.target+' belum terhubung. Pemeriksaan belum dijalankan; kondisi aplikasi belum terverifikasi.';
     const t={id:this.id('task'),agent:'ceo',target:s.target,external:true,skill:s.skill,params:clone(s.params),title:s.title,notes:'Delegasi Oracle: '+r.text,priority:5,status:'blocked',error,origin:{kind:'ceo',ref:r.id},dependencies:s.depends.map(i=>r.taskIds[i]),createdAt:this.now(),updatedAt:this.now(),runId:null,approvalId:null,outputId:null};
     this.s.tasks.unshift(t);r.taskIds.push(t.id);this.ceoSay(error,{taskId:t.id,requestId:r.id});this.event('task.worker_unavailable','ceo',error,{taskId:t.id,target:s.target});continue;
    }
    const t=this.createTask({agent:s.agent,skill:s.skill,params:s.params,title:s.title,notes:'Delegasi CEO: '+r.text,origin:{kind:'ceo',ref:r.id},dependencies:s.depends.map(i=>r.taskIds[i])},true);r.taskIds.push(t.id);
    (this.s.chats[s.agent]??=[]).push({role:'assistant',text:'Delegasi CEO diterima: '+s.title+'. '+(t.status==='review'?'Menunggu persetujuan Commander.':'Saya kerjakan sesuai Soul Core, lalu laporkan hasilnya.'),at:this.now(),taskId:t.id});
   }
   r.status=r.taskIds.some(id=>this.task(id).status==='blocked')?'attention':'active';r.delegatedAt=this.now();r.updatedAt=this.now();this.ceoSay(r.meetingId?'Briefing dijadwalkan. Saya akan memimpin di gathering center.':r.status==='attention'?'Delegasi tercatat, tetapi ada worker yang belum tersedia. Tinjau hambatan tugas.':'Delegasi dikirim ke tim. Saya pantau hasil, hambatan, dan laporan mereka di sini.',{requestId:r.id});this.event('ceo.delegated','ceo',r.text,{requestId:r.id,taskIds:r.taskIds,meetingId:r.meetingId});
  }catch(e){this.s=before;throw e;}finally{this.listeners=listeners;}
  this.emit();return this.request(id);
 }
 cancelRequest(id){const r=this.request(id);if(r.status!=='planned')throw Error('Kelola tugas aktif melalui Pekerjaan.');r.status='cancelled';r.updatedAt=this.now();this.event('ceo.plan_cancelled','ceo',r.text,{requestId:id});this.emit();}
 reportArrival(id,phase){const r=this.s.reports.find(r=>r.id===id);if(!r)return false;
  if(phase==='ceo'&&r.status==='travelling'){r.status='presenting';r.nextAt=this.now()+5000;this.event('report.presenting',r.agent,r.title,{reportId:r.id,taskId:r.taskId});}
  else if(phase==='desk'&&r.status==='returning'){r.status='reported';r.returnedAt=this.now();}
  else return false;this.emit();return true;
 }
 reportText(t){const o=this.s.artifacts.find(o=>o.id===t.outputId);if(t.status==='blocked')return t.title+' tertahan: '+(t.error||'Perlu tinjauan Commander')+'.';if(t.status==='cancelled')return t.title+' dibatalkan. Tidak ada hasil baru.';
  const d=o?.data||{},summary=t.skill==='vps_diagnose'?'Disk '+d.disk_pct+'%, memori '+d.memory_pct+'%. Worker dummy perlu ditinjau.':t.skill==='vps_heal'?'Verifikasi dry-run selesai; tidak ada perubahan server nyata.':t.skill==='news_collect'?(d.items?.length||0)+' berita contoh dikumpulkan.':t.skill==='news_digest'?d.summary:t.skill==='social_draft'?(d.drafts?.length||0)+' draf konten disiapkan.':t.skill==='hr_attendance'?(d.rows?.filter(x=>x.present).length||0)+' staf hadir berdasarkan heartbeat.':t.skill==='trade_scan'?(d.signals?.length||0)+' simbol dianalisis dalam mode paper.':'Hasil tersimpan pada '+(t.outputId||'arsip');return t.title+' selesai. '+summary;
 }
 coordinate(now){let changed=false;
  for(const t of this.s.tasks.filter(t=>t.agent!=='ceo'&&t.skill&&['done','blocked','cancelled'].includes(t.status))){const key=t.id+'|'+t.status+'|'+(t.attempt||0);if(this.s.reports.some(r=>r.key===key))continue;
   const r={id:this.id('report'),key,taskId:t.id,agent:t.agent,requestId:t.origin.kind==='ceo'?t.origin.ref:null,title:t.title,text:this.reportText(t),result:t.status,outputId:t.outputId||null,status:'queued',createdAt:now,deliveredAt:null};this.s.reports.push(r);this.event('report.queued',t.agent,r.title,{reportId:r.id,taskId:t.id});changed=true;
  }
  for(const r of this.s.reports.filter(r=>['travelling','presenting','returning'].includes(r.status))){
   const a=this.s.agents[r.agent];
   if(r.status==='travelling'&&(!a.active||a.suspended||now>=r.nextAt)){r.status='presenting';r.via='link';r.nextAt=now+5000;changed=true;}
   else if(r.status==='presenting'&&now>=r.nextAt){r.deliveredAt=now;this.ceoSay(this.profile(r.agent).name+' melapor: '+r.text,{reportId:r.id,taskId:r.taskId,outputId:r.outputId});this.event('report.received','ceo',r.text,{reportId:r.id,taskId:r.taskId,outputId:r.outputId});r.status=r.via==='link'?'reported':'returning';r.nextAt=now+30000;changed=true;}
   else if(r.status==='returning'&&now>=r.nextAt){r.status='reported';r.returnedAt=now;changed=true;}
  }
  if(!this.s.reports.some(r=>['travelling','presenting','returning'].includes(r.status))&&!this.s.meetings.some(m=>m.status==='running'&&m.phase!=='waiting')){
   const r=this.s.reports.find(r=>r.status==='queued'&&!this.s.tasks.some(t=>t.agent===r.agent&&t.status==='running'));
   if(r){const a=this.s.agents[r.agent];r.via=a.active&&!a.suspended?'desk':'link';r.status=r.via==='desk'?'travelling':'presenting';r.nextAt=now+(r.via==='desk'?30000:3000);this.event('report.started',r.agent,'Melapor ke CEO: '+r.title,{reportId:r.id,taskId:r.taskId});changed=true;}
  }
  for(const r of this.s.requests.filter(r=>!['planned','done','cancelled'].includes(r.status))){const tasks=r.taskIds.map(id=>this.task(id)),reports=this.s.reports.filter(x=>r.taskIds.includes(x.taskId));let status=r.status;
   if(r.meetingId)status=this.s.meetings.find(m=>m.id===r.meetingId)?.status==='done'?'done':'active';
   else if(tasks.some(t=>['blocked','review'].includes(t.status)))status='attention';
   else if(tasks.every(t=>['done','cancelled'].includes(t.status)))status=reports.some(x=>!x.deliveredAt)?'reporting':'done';else status='active';
   if(status!==r.status){r.status=status;r.updatedAt=now;if(status==='done'){this.ceoSay('Permintaan selesai: '+r.text+'. '+tasks.filter(t=>t.status==='done').length+' hasil kerja tersedia. Laporan tim dan notulen dapat ditinjau di tab Laporan.',{requestId:r.id});this.event('ceo.completed','ceo',r.text,{requestId:r.id});}changed=true;}
  }
  return changed;
 }

 artifact(t,kind,data){const o={id:this.id('output'),taskId:t.id,agent:t.agent,kind,title:t.title,data:clone(data),at:this.now(),mode:'simulation'};this.s.artifacts.unshift(o);return o;}
 execute(t){const p=t.params,a=this.s.agents[t.agent],spec=this.profile(t.agent),limits=spec.safeguard.hard_limits;let data={};
  switch(t.skill){
   case 'review_team':case 'daily_report':data={team:this.config.agents.map(x=>({id:x.id,status:this.agentStatus(x.id),done:this.s.agents[x.id].done,errors:this.s.agents[x.id].errors})),pendingApprovals:this.s.approvals.filter(x=>x.status==='pending').length};break;
   case 'pending_approvals':data={approvals:this.s.approvals.filter(x=>x.status==='pending').map(x=>({id:x.id,taskId:x.taskId,risk:x.risk}))};break;
   case 'suspend_agent':this.setAgent(p.agent_id,'suspend');data={suspended:p.agent_id,reason:p.reason};break;
   case 'resume_agent':this.setAgent(p.agent_id,'resume');data={resumed:p.agent_id};break;
   case 'set_autonomy':this.s.agents[p.agent_id].autonomy=p.autonomy;data={agent:p.agent_id,autonomy:p.autonomy};break;
   case 'vps_diagnose':data={host:p.host,fixture:true,disk_pct:62,memory_pct:47,services:[{name:'nginx-demo',state:'healthy'},{name:'worker-demo',state:'needs_review'}],recommendation:'Tinjau worker-demo dengan max_actions sesuai batas agen.'};break;
   case 'vps_heal':data={host:p.host,mode:'dry-run',actions:[{name:'restart_service',target:'worker-demo',executed:false,result:'Simulasi verifikasi berhasil'}].slice(0,p.max_actions),realChanges:0};break;
   case 'trade_scan':data={mode:'paper',fixture:true,timeframe:p.timeframe,signals:(p.symbols.length?p.symbols:limits.symbols||['BTC/USDT']).map(symbol=>({symbol,signal:'watch',source:'fixture dummy',note:'Tidak menggunakan harga pasar aktual.'}))};break;
   case 'trade_execute':{const port=this.s.portfolios[t.agent];if(p.side==='buy'){const risk=port.equity*(limits.risk_per_trade_pct||.5)/100;const qty=Math.min(port.equity/p.price,risk/(p.price*(limits.stop_loss_pct||2)/100));port.positions.push({id:this.id('position'),symbol:p.symbol,qty,entry:p.price});data={mode:'paper',side:p.side,symbol:p.symbol,qty,price:p.price};}else{const i=port.positions.findIndex(x=>x.symbol===p.symbol),pos=port.positions.splice(i,1)[0],pnl=(p.price-pos.entry)*pos.qty;port.equity+=pnl;port.pnl+=pnl;data={mode:'paper',side:p.side,symbol:p.symbol,pnl};if(port.pnl/Math.max(1,port.equity-port.pnl)*100<=-(limits.max_daily_loss_pct||2))a.kill=true;}break;}
   case 'trade_pnl':data={mode:'paper',...clone(this.s.portfolios[t.agent])};break;
   case 'trade_kill_switch':a.kill=p.on;data={kill:p.on};break;
   case 'hr_onboard':this.s.agents[p.agent_id].onboarded=true;data={agent:p.agent_id,note:p.note};break;
   case 'hr_attendance':data={window_s:p.window_s,rows:this.config.agents.map(x=>({id:x.id,present:this.s.agents[x.id].active&&this.now()-this.s.agents[x.id].heartbeat<=p.window_s*1000,status:this.agentStatus(x.id)}))};break;
   case 'hr_review':data={reviews:this.config.agents.filter(x=>!p.agent_id||x.id===p.agent_id).map(x=>{const v=this.s.agents[x.id],n=v.done+v.errors;return {agent:x.id,samples:n,score:n?Math.max(0,Math.round(v.done/n*100)-v.warnings*5):null,note:n?'Berdasarkan run dummy':'Belum cukup data'};})};break;
   case 'hr_warn':{const target=this.s.agents[p.agent_id];target.warnings++;data={agent:p.agent_id,warnings:target.warnings,recommend_suspend:target.warnings>=3,reason:p.reason};break;}
   case 'news_collect':{const title=['DATS: pembaruan sistem pemantauan','Riset pasar: evaluasi data simulasi','Tim DATS menyiapkan laporan mingguan'];const added=[];title.slice(0,p.limit).forEach((x,i)=>{const url='https://example.com/dats-demo/'+i;if(!this.s.news.some(n=>n.url===url)){const item={id:this.id('news'),title:x,url,agent:t.agent,fixture:true,at:this.now()};this.s.news.push(item);added.push(item);}});data={items:added,fetched:false,note:'Fixture contoh; URL referensi, tidak diambil dari internet.'};break;}
   case 'news_digest':data={items:this.s.news.slice(0,p.limit),summary:this.s.news.length?'Ringkasan dari '+Math.min(p.limit,this.s.news.length)+' berita contoh.':'Belum ada berita. Jalankan news_collect.',llm_used:false};break;
   case 'social_draft':{const added=[];this.s.news.slice(0,p.limit).forEach(n=>{if(this.s.posts.some(x=>x.agent===t.agent&&x.source===n.id))return;const post={id:this.id('post'),agent:t.agent,source:n.id,text:n.title+' '+n.url+' '+p.hashtags.map(x=>'#'+x).join(' ')+' | Simulasi, bukan saran finansial.',status:'draft',at:this.now()};this.s.posts.push(post);added.push(post);});data={drafts:added,note:added.length?'Draf siap untuk ditinjau.':'Jalankan news_collect dahulu atau semua berita sudah menjadi draf.'};break;}
   case 'social_approve':{const post=this.s.posts.find(x=>x.id===p.post_id&&x.agent===t.agent);post.status='approved';post.approvedBy='commander';data={approved:post.id};break;}
   case 'social_publish_due':{const used=this.s.posts.filter(x=>x.agent===t.agent&&x.publishedDay===this.day()).length;const posts=this.s.posts.filter(x=>x.agent===t.agent&&x.status==='approved').slice(0,Math.max(0,(limits.max_posts_per_day||3)-used));posts.forEach(x=>{x.status='simulated_published';x.publishedDay=this.day();});data={simulated:posts.map(x=>x.id),realPublications:0,remainingQuota:Math.max(0,(limits.max_posts_per_day||3)-used-posts.length)};break;}
   default:throw Error('Handler skill belum tersedia.');
  }
  return data;
 }
 tick(advance=0){if(advance<0||advance>86400000)throw Error('Lompatan waktu tidak valid.');this.s.offset+=advance;const now=this.now();let changed=advance>0;
  for(const a of Object.values(this.s.agents))if(a.active&&now-a.heartbeat>=15000){a.heartbeat=now;changed=true;}
  for(const [id,port]of Object.entries(this.s.portfolios))if(port.day!==this.day()){port.day=this.day();port.pnl=0;changed=true;}
  for(const ap of this.s.approvals)if(['pending','approved'].includes(ap.status)&&ap.expiresAt<=now){ap.status='expired';const t=this.task(ap.taskId);if(['review','queued'].includes(t.status)){t.status='blocked';t.error='Persetujuan kedaluwarsa.';}this.event('approval.expired',ap.agent,'Persetujuan kedaluwarsa.',{taskId:ap.taskId});changed=true;}
  for(const t of this.s.tasks.filter(t=>t.status==='running')){const run=this.s.runs.find(r=>r.id===t.runId);if(!run||now<run.completeAt)continue;try{if(t.outcome==='failure')throw Error('Kegagalan fixture yang dipilih Commander.');this.check(t.agent,t.skill,t.params,false);const result=this.execute(t);run.status='done';t.status='done';t.outputId=this.artifact(t,t.skill,result).id;const a=this.s.agents[t.agent];a.done++;a.consecutiveErrors=0;this.event('task.done',t.agent,t.title,{taskId:t.id,outputId:t.outputId});}catch(e){run.status='failed';t.status='blocked';t.error=e.message;const a=this.s.agents[t.agent];a.errors++;a.consecutiveErrors++;if(a.consecutiveErrors>=this.profile(t.agent).safeguard.max_consecutive_errors){a.suspended=true;this.event('agent.auto_suspended',t.agent,this.profile(t.agent).soul.escalation,{taskId:t.id});}this.event('task.failed',t.agent,e.message,{taskId:t.id});}run.endedAt=now;t.updatedAt=now;changed=true;}
  if(this.s.auto)for(const j of this.s.jobs)if(j.enabled&&j.nextAt!==null&&j.nextAt<=now){j.nextAt=this.next(j.schedule);if(!this.s.tasks.some(t=>t.origin.kind==='cron'&&t.origin.ref===j.id&&['running','queued','review'].includes(t.status))){try{this.createTask({agent:j.agent,skill:j.skill,params:j.params||{},title:j.description||LABELS[j.skill],origin:{kind:'cron',ref:j.id}},true);j.lastRun=now;}catch(e){this.event('job.blocked',j.agent,e.message,{jobId:j.id});}}changed=true;}
  for(const t of [...this.s.tasks].filter(t=>t.status==='queued').sort((a,b)=>a.priority-b.priority||a.createdAt-b.createdAt)){if((t.dependencies||[]).some(id=>['blocked','cancelled'].includes(this.task(id).status))){t.status='blocked';t.error='Prasyarat misi gagal atau dibatalkan.';this.event('task.dependency_blocked',t.agent,t.error,{taskId:t.id});changed=true;continue;}if((t.dependencies||[]).some(id=>this.task(id).status!=='done'))continue;if(this.s.tasks.some(x=>x.agent===t.agent&&x.status==='running')||this.s.reports.some(r=>r.agent===t.agent&&['travelling','presenting','returning'].includes(r.status))||this.s.meetings.some(m=>m.status==='running'&&m.phase!=='waiting'&&m.participants.includes(t.agent)))continue;try{this.check(t.agent,t.skill,t.params);if(this.requiresApproval(t)){const ap=this.s.approvals.find(a=>a.id===t.approvalId);if(!ap||ap.status!=='approved'||ap.expiresAt<=now||ap.fingerprint!==this.fingerprint(t))throw Error('Persetujuan valid diperlukan.');ap.status='consumed';}t.status='running';t.runId=this.id('run');this.s.agents[t.agent].hourRuns=this.s.agents[t.agent].hourRuns.filter(at=>now-at<3600000);this.s.agents[t.agent].hourRuns.push(now);this.s.runs.unshift({id:t.runId,taskId:t.id,agent:t.agent,status:'running',startedAt:now,completeAt:now+(t.origin.kind==='ceo'?8000:2500),mode:'simulation'});this.event('task.started',t.agent,t.title,{taskId:t.id,runId:t.runId});}catch(e){t.status='blocked';t.error=e.message;this.event('soul.rejected',t.agent,e.message,{taskId:t.id});}changed=true;}
  for(const m of this.s.meetings.filter(m=>m.status==='running')){
   if(m.phase==='waiting'){
    if(this.s.tasks.some(t=>m.participants.includes(t.agent)&&t.status==='running')||this.s.reports.some(r=>['travelling','presenting','returning'].includes(r.status)))continue;
    m.phase='gathering';m.nextAt=now+10000;this.event('meeting.gathering',m.moderator,m.topic,{meetingId:m.id});changed=true;
   }
   if(now<m.nextAt)continue;
   const i=m.turns.length;
   if(i<m.participants.length){const id=m.participants[i],a=this.s.agents[id],p=this.profile(id),recent=this.s.tasks.filter(t=>t.agent===id&&['done','blocked'].includes(t.status)).slice(0,2);m.phase='discussion';m.turns.push({agent:id,text:p.name+': '+(recent.length?recent.map(t=>this.reportText(t)).join(' '):p.soul.mission)+' '+a.done+' tugas selesai, '+a.errors+' gagal.',taskIds:recent.map(t=>t.id),at:now});m.currentSpeaker=id;m.nextAt=now+8000;this.event('meeting.turn',id,m.topic,{meetingId:m.id});}
   else{m.status='done';m.phase='finished';m.currentSpeaker=null;m.minutes={summary:'Briefing dipimpin '+this.profile(m.moderator).name+' berdasarkan hasil dan status kantor simulasi.',decisions:['Prioritaskan misi terblokir dan persetujuan tertunda.'],actions:this.s.tasks.filter(t=>t.status==='blocked'&&m.participants.includes(t.agent)).slice(0,5).map(t=>({taskId:t.id,agent:t.agent,text:'Tinjau '+t.title})),risks:this.s.approvals.filter(a=>a.status==='pending').map(a=>'Persetujuan '+a.id+' menunggu Commander.')};this.ceoSay('Briefing selesai: '+m.topic+'. '+m.turns.length+' laporan peserta dan notulen tersimpan.',{meetingId:m.id});this.event('meeting.done',m.moderator,m.topic,{meetingId:m.id});}changed=true;
  }
  changed=this.coordinate(now)||changed;
  if(changed)this.emit();return changed;
 }
 next(schedule){if(schedule==='manual')return null;const e=/^every (\d+)(s|m|h)$/.exec(schedule);if(e){const n=Number(e[1])*{s:1000,m:60000,h:3600000}[e[2]];if(n<30000)throw Error('Interval minimal 30 detik.');return this.now()+n;}const d=/^daily ([01]\d|2[0-3]):([0-5]\d)$/.exec(schedule);if(d){const day=this.day();let t=Date.parse(day+'T'+d[1]+':'+d[2]+':00+08:00');if(t<=this.now())t+=86400000;return t;}throw Error('Jadwal: every 5m, daily 08:00, atau manual.');}
 jobAction(id,action){const j=this.s.jobs.find(j=>j.id===id);if(!j)throw Error('Jadwal tidak ditemukan.');if(action==='run'){const t=this.createTask({agent:j.agent,skill:j.skill,params:j.params||{},title:j.description||LABELS[j.skill],origin:{kind:'cron',ref:j.id}},true);j.lastRun=this.now();this.emit();return t;}if(action==='toggle'){j.enabled=!j.enabled;j.nextAt=this.next(j.schedule);}else throw Error('Aksi jadwal tidak valid.');this.event('job.updated',j.agent,j.id,{});this.emit();}
 addJob(input){const params=this.check(input.agent,input.skill,input.params||{});const nextAt=this.next(input.schedule);const j={id:this.id('job'),agent:input.agent,skill:input.skill,params,schedule:input.schedule,description:input.description||LABELS[input.skill],enabled:true,nextAt,timezone:'Asia/Makassar',lastRun:null};this.s.jobs.push(j);this.event('job.created',j.agent,j.description,{jobId:j.id});this.emit();return j;}
 toggleAuto(){this.s.auto=!this.s.auto;this.event('scheduler.'+(this.s.auto?'started':'paused'),'ceo','Penjadwal simulasi '+(this.s.auto?'aktif':'berhenti')+'.',{});this.emit();}
 meeting(topic,participants){const ids=[...new Set(participants)];if(ids.length<2||ids.some(id=>!this.s.agents[id]?.active||this.s.agents[id]?.suspended))throw Error('Pilih minimal dua agen aktif yang tidak ditangguhkan.');if(this.s.meetings.some(m=>m.status==='running'))throw Error('Selesaikan rapat aktif dahulu.');const busy=this.s.tasks.some(t=>ids.includes(t.agent)&&t.status==='running')||this.s.reports.some(r=>['travelling','presenting','returning'].includes(r.status));const m={id:this.id('meeting'),topic:String(topic).trim().slice(0,150)||'Briefing DATS',participants:ids,moderator:ids.includes('ceo')?'ceo':ids[0],status:'running',phase:busy?'waiting':'gathering',turns:[],currentSpeaker:null,minutes:null,createdAt:this.now(),nextAt:this.now()+10000};this.s.meetings.unshift(m);this.event('meeting.started',m.moderator,m.topic,{meetingId:m.id});this.emit();return m;}
 chat(agent,text){const p=this.profile(agent),a=this.s.agents[agent];if(!text.trim())throw Error('Pesan kosong.');const thread=this.s.chats[agent]??=[];thread.push({role:'user',text:text.slice(0,2000),at:this.now()});let reply;
  if(text==='/status')reply=`${p.name}: ${this.agentStatus(agent)}, ${a.done} pekerjaan selesai, ${a.errors} gagal. Otonomi ${a.autonomy}.`;
  else if(text==='/skills')reply='Skill yang diizinkan: '+p.safeguard.allowed_skills.join(', ');
  else if(text==='/soul')reply=`Misi: ${p.soul.mission}\nKepribadian: ${p.soul.personality}\nNilai: ${p.soul.values.join('; ')}\nEskalasi: ${p.soul.escalation}`;
  else if(/^\/(approve|run|pause|resume)/.test(text))reply='Aksi operasional dilakukan melalui panel misi atau persetujuan Commander agar tercatat. Chat dummy tidak mengeksekusi perintah.';
  else reply=`${p.soul.catchphrases[0]||'Siap, Commander.'} ${p.soul.mission} Pilih skill di desk saya untuk membuat tugas. [Respons persona berbasis aturan; belum menggunakan LLM.]`;
  thread.push({role:'assistant',text:reply,at:this.now()});this.event('chat.message',agent,'Percakapan Commander tersimpan.',{});this.emit();return reply;
 }
}
OfficeCore.SCHEMAS=SCHEMAS;OfficeCore.LABELS=LABELS;if(typeof module!=='undefined'&&module.exports)module.exports=OfficeCore;else root.OfficeCore=OfficeCore;
})(typeof window!=='undefined'?window:globalThis);
