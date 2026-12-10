'use strict';
const fs=require('node:fs'),path=require('node:path'),os=require('node:os'),crypto=require('node:crypto');
const {invokeHermesChat,profiles}=require('./hermes-workers.cjs');
const {createNativeChat,actorHash}=require('./hermes-native-chat.cjs');
const MIB=1024*1024,RETENTION=[0,7,30],UPLOAD_PRESETS=[10,25,100].map(n=>n*MIB);
const SKILLS={
 chat:{label:'Percakapan',roles:['*']},
 application_health:{label:'Kesehatan aplikasi',roles:['preskal','store','truenas']},
 infrastructure_observation:{label:'Observasi infrastruktur',roles:['noc','cve','router','truenas']},
 news_research:{label:'Riset berita',roles:['crypto','forex','store']},
 trading_analysis:{label:'Analisis trading',roles:['crypto','forex']},
 code_fix:{label:'Perbaikan kode',roles:['fixer-*']},
 code_review:{label:'Review kode',roles:['fixer-*','release']},
 release_review:{label:'Review release',roles:['release']},
 image_generation:{label:'Pembuatan gambar',roles:['news','social','store']},
 vision:{label:'Analisis gambar',roles:['*']},
 video_analysis:{label:'Analisis video',roles:['*']},
 web_search:{label:'Pencarian web',roles:['*']},
 web_fetch:{label:'Buka halaman web',roles:['*']}
};
const clone=x=>JSON.parse(JSON.stringify(x));
function defaultDirectory(){const base=process.env.DATS_DATA_DIR||(process.platform==='win32'?process.env.LOCALAPPDATA:path.join(process.env.XDG_DATA_HOME||path.join(os.homedir(),'.local','share')));if(!base)throw Error('DATS_DATA_DIR harus dikonfigurasi di backend.');return path.join(base,'dats-office','chat');}
function roleHas(agentId,rule){return rule==='*'||(rule.endsWith('*')&&agentId.startsWith(rule.slice(0,-1)))||agentId===rule;}
function safeFilename(value){if(typeof value!=='string'||!value.trim()||value.length>255||/[\0-\x1f\x7f]/.test(value))throw Error('Nama berkas tidak valid.');const name=path.basename(value.replace(/\\/g,'/')).replace(/[<>:"|?*]/g,'_').trim();if(!name||name==='.'||name==='..')throw Error('Nama berkas tidak valid.');return name;}
function createOfficeChat(options={}){
 const directory=path.resolve(options.directory||defaultDirectory()),files=path.join(directory,'attachments'),index=path.join(directory,'chat.json'),clock=options.clock||Date.now,invoke=options.invoke||invokeHermesChat;
 const roster=()=>typeof options.profiles==='function'?options.profiles():options.profiles||profiles,available=options.availableCapabilities||{};let state={version:1,settings:{retentionDays:30,expiryAction:'files-only',maxUploadBytes:25*MIB,capabilities:{vision:false,video:false,search:false,fetch:false,imageGeneration:false}},agents:{},messages:{},attachments:{}};
 const native=(options.env||process.env).HEP_NATIVE_CHAT==='true'?(options.nativeChat||createNativeChat({...options.nativeOptions,env:options.env||process.env,directory:options.nativeDirectory||path.join(directory,'native'),resolveProfile:options.resolveProfile||options.nativeOptions?.resolveProfile||profile,resolveBinding:options.resolveBinding||options.nativeOptions?.resolveBinding,resolveSkills:allowedSkills})):null;
 fs.mkdirSync(directory,{recursive:true,mode:0o700});fs.mkdirSync(files,{recursive:true,mode:0o700});if(fs.lstatSync(directory).isSymbolicLink()||fs.lstatSync(files).isSymbolicLink())throw Error('Lokasi data chat tidak boleh berupa symbolic link.');try{fs.chmodSync(directory,0o700);fs.chmodSync(files,0o700);}catch{}
 if(fs.existsSync(index)){const saved=JSON.parse(fs.readFileSync(index,'utf8'));if(saved.version!==1||!saved.settings||!saved.agents||!saved.messages||!saved.attachments)throw Error('Data chat tidak valid; tidak direset otomatis.');state=saved;}
 function persist(){const tmp=index+'.'+crypto.randomUUID()+'.tmp';let fd;try{fd=fs.openSync(tmp,'wx',0o600);fs.writeFileSync(fd,JSON.stringify(state));fs.fsyncSync(fd);fs.closeSync(fd);fd=null;fs.renameSync(tmp,index);}finally{if(fd!==null&&fd!==undefined)fs.closeSync(fd);if(fs.existsSync(tmp))fs.unlinkSync(tmp);}}
 function profile(id){const p=roster().find(x=>x.id===id);if(!p)throw Object.assign(Error('Agent tidak ditemukan.'),{status:404});return p;}
 function allowedSkills(id){const p=profile(id);if(p.factory&&!p.legacySkills)return ['chat'];return Object.keys(SKILLS).filter(skill=>SKILLS[skill].roles.some(rule=>roleHas(p.templateId||id,rule)));}
 function agentSettings(id){const p=profile(id),defaults={preset:p.combo,skills:allowedSkills(id).filter(skill=>['chat','application_health','infrastructure_observation','news_research','trading_analysis','code_fix','code_review','release_review'].includes(skill)),soul:p.role};if(p.factory&&state.agents[id]?.profileVersion!==p.version)state.agents[id]={...defaults,profileVersion:p.version};return state.agents[id]||(state.agents[id]=defaults);}
 function settings(){return clone({...state.settings,uploadPresets:UPLOAD_PRESETS,retentionChoices:[0,7,30],capabilityAvailability:{vision:available.vision===true,video:available.video===true,search:available.search===true,fetch:available.fetch===true,imageGeneration:available.imageGeneration===true},skillCatalog:SKILLS,agents:roster().map(p=>({id:p.id,...clone(agentSettings(p.id)),allowedSkills:allowedSkills(p.id)}))});}
 function validateAgentPatch(id,patch){profile(id);if(!patch||typeof patch!=='object'||Array.isArray(patch)||!Object.keys(patch).length||Object.keys(patch).some(k=>!['preset','skills'].includes(k)))throw Error('Preferensi agent tidak valid.');const current=clone(agentSettings(id));if('preset'in patch){const choices=['dashboard-low','dashboard-medium','dashboard-high'];if(id==='ceo'||profile(id).factory||!choices.includes(patch.preset))throw Error('Preset CEO/factory dikelola melalui versi profil.');current.preset=patch.preset;}if('skills'in patch){const allowedSet=new Set(allowedSkills(id));if(!Array.isArray(patch.skills)||patch.skills.length>16||new Set(patch.skills).size!==patch.skills.length||patch.skills.some(s=>!allowedSet.has(s)))throw Error('Skill tidak sesuai scope agent.');current.skills=[...patch.skills];}current.soul=profile(id).role;return current;}
 function updateAgent(id,patch){const current=validateAgentPatch(id,patch);state.agents[id]=current;persist();return clone(current);}
 function updateSettings(patch){if(!patch||typeof patch!=='object'||Array.isArray(patch))throw Error('Pengaturan tidak valid.');const allowed=['retentionDays','expiryAction','maxUploadBytes','capabilities'];if(Object.keys(patch).some(k=>!allowed.includes(k)))throw Error('Pengaturan tidak dikenal.');
  const next=clone(state.settings);if('retentionDays'in patch){if(!RETENTION.includes(patch.retentionDays))throw Error('Pengaturan retensi tidak valid.');next.retentionDays=patch.retentionDays;}
  if('expiryAction'in patch){if(!['files-only','delete-messages'].includes(patch.expiryAction))throw Error('Pengaturan expiry tidak valid.');next.expiryAction=patch.expiryAction;}
  if('maxUploadBytes'in patch){if(!Number.isInteger(patch.maxUploadBytes)||patch.maxUploadBytes<1*MIB||patch.maxUploadBytes>250*MIB)throw Error('Batas unggahan harus 1–250 MiB.');next.maxUploadBytes=patch.maxUploadBytes;}
  if('capabilities'in patch){if(!patch.capabilities||typeof patch.capabilities!=='object'||Array.isArray(patch.capabilities)||Object.keys(patch.capabilities).some(k=>!Object.hasOwn(next.capabilities,k))||Object.values(patch.capabilities).some(v=>typeof v!=='boolean'))throw Error('Kapabilitas tidak valid.');for(const [key,value]of Object.entries(patch.capabilities))if(value&&available[key]!==true)throw Error('Kapabilitas '+key+' belum diverifikasi di Hermes/9Router.');next.capabilities={...next.capabilities,...patch.capabilities};}
  state.settings=next;
  persist();return settings();
 }
 function addAttachment({filename,data}){const name=safeFilename(filename);if(!Buffer.isBuffer(data)||!data.length)throw Error('Isi lampiran kosong atau tidak valid.');if(data.length>state.settings.maxUploadBytes)throw Object.assign(Error('Berkas melewati batas unggahan Commander.'),{status:413});const id=crypto.randomUUID(),storedName=id+'.bin',filepath=path.join(files,storedName);const fd=fs.openSync(filepath,'wx',0o600);try{fs.writeFileSync(fd,data);fs.fsyncSync(fd);}finally{fs.closeSync(fd);}const createdAt=clock(),entry={id,filename:name,size:data.length,contentType:'application/octet-stream',sha256:crypto.createHash('sha256').update(data).digest('hex'),createdAt,expiresAt:state.settings.retentionDays?createdAt+state.settings.retentionDays*86400000:null,storedName};state.attachments[id]=entry;persist();const {storedName:_,...publicEntry}=entry;return clone(publicEntry);}
 function attachmentPath(id){const entry=state.attachments[id];if(!entry||entry.expiresAt&&entry.expiresAt<=clock())throw Object.assign(Error('Lampiran tidak ditemukan atau sudah kedaluwarsa.'),{status:404});const resolved=path.resolve(files,entry.storedName);if(path.dirname(resolved)!==files)throw Error('Lokasi lampiran tidak valid.');return resolved;}
 function readAttachment(id){const entry=state.attachments[id],filepath=attachmentPath(id),data=fs.readFileSync(filepath);if(data.length!==entry.size||crypto.createHash('sha256').update(data).digest('hex')!==entry.sha256)throw Error('Integritas lampiran gagal; berkas ditolak.');const {storedName:_,...metadata}=entry;return {metadata,data};}
 function deleteAttachment(id){const entry=state.attachments[id];if(!entry)throw Object.assign(Error('Lampiran tidak ditemukan.'),{status:404});const filepath=attachmentPath(id);try{fs.unlinkSync(filepath);}catch(e){if(e.code!=='ENOENT')throw e;}delete state.attachments[id];for(const list of Object.values(state.messages)){const removed=new Set(list.filter(m=>m.attachmentIds?.includes(id)).map(m=>m.id));for(const message of list)if(message.replyTo&&removed.has(message.replyTo))removed.add(message.id);for(let i=list.length-1;i>=0;i--)if(list[i].attachmentIds?.includes(id)||removed.has(list[i].id))list.splice(i,1);}persist();return true;}
 function historyKey(id,settings={}){return native?'native-'+crypto.createHash('sha256').update(JSON.stringify([actorHash(settings.actor),id])).digest('hex'):id;}
 function messages(id,settings={}){profile(id);return clone(state.messages[historyKey(id,settings)]||[]);}
 async function send(id,text,attachmentIds=[],settings={}){
  const p=profile(id),prefs=agentSettings(id);if(typeof text!=='string'||!text.trim()||text.length>4000)throw Error('Pesan kosong atau terlalu panjang.');if(!Array.isArray(attachmentIds)||attachmentIds.length>10||new Set(attachmentIds).size!==attachmentIds.length)throw Error('Daftar lampiran tidak valid.');
  const key=historyKey(id,settings);
  if(native){
   if(native.enabled!==true)throw Object.assign(Error('Native chat belum diaktifkan.'),{status:503});
   if(typeof settings.requestId!=='string'||!/^[A-Za-z0-9_-]{8,100}$/.test(settings.requestId))throw Object.assign(Error('Request ID chat tidak valid.'),{status:400});
   if(p.enabled!==true||p.lifecycle!=='active'||!Number.isInteger(p.version)||p.version<1||typeof p.digest!=='string'||!/^[a-f0-9]{64}$/.test(p.digest))throw Object.assign(Error('Profil karyawan standby atau versi tidak valid.'),{status:409});
   if(attachmentIds.length)throw Object.assign(Error('Native chat hanya mendukung teks; lampiran tetap tersimpan dan tidak dikirim.'),{status:415});
  }
  const attachments=attachmentIds.map(attachmentId=>readAttachment(attachmentId).metadata),payload={agentId:id,sessionId:'dats-'+id,preset:native?p.combo:prefs.preset,soul:p.role,skills:prefs.skills,text:text.trim(),attachments};
  if(native){
   if(typeof native.validate!=='function')throw Object.assign(Error('Validasi native chat belum tersedia.'),{status:503});
   native.validate(payload,{actor:settings.actor,requestId:settings.requestId,signal:settings.signal});
  }
  const history=state.messages[key]||(state.messages[key]=[]);
  let user=native?history.find(m=>m.role==='user'&&m.requestId===settings.requestId):null;
  if(user){
   if(user.text!==text.trim()||JSON.stringify(user.attachmentIds)!==JSON.stringify(attachmentIds)||user.profileVersion!==p.version||user.profileDigest!==p.digest)throw Object.assign(Error('Request chat berubah; rekonsiliasi request lama dahulu.'),{status:409});
   const existing=history.find(m=>m.replyTo===user.id&&m.role==='assistant');if(existing)return {messages:clone(history),reply:clone(existing)};
   user.status='sending';
  }else{user={id:crypto.randomUUID(),role:'user',text:text.trim(),attachmentIds:[...attachmentIds],at:clock(),status:'sending',...(native?{requestId:settings.requestId,profileVersion:p.version,profileDigest:p.digest}:{})};history.push(user);}
  persist();
  try{
   const response=native?await native.invoke(payload,{actor:settings.actor,requestId:settings.requestId,signal:settings.signal}):await invoke(payload,{signal:settings.signal});
   if(native)native.validate(payload,{actor:settings.actor,requestId:settings.requestId,signal:settings.signal});
   if(!response||typeof response.text!=='string'||!response.text.trim()||response.text.length>16000||native&&response.model!==p.combo)throw Error('Respons Hermes tidak valid.');
   user.status='sent';let assistant=native?history.find(m=>m.replyTo===user.id&&m.role==='assistant'):null;
   if(!assistant){assistant={id:crypto.randomUUID(),role:'assistant',text:response.text,model:String(response.model||(native?p.combo:prefs.preset)).slice(0,120),replyTo:user.id,at:clock(),...(native?{requestId:settings.requestId,runId:response.runId}:{})};history.push(assistant);}
   persist();return {messages:clone(history),reply:clone(assistant)};
  }catch(error){user.status='failed';if(native)user.retryable=![400,409,413,415].includes(error.status);persist();throw Object.assign(Error(error.status?error.message:'Hermes tidak tersedia; pesan tersimpan dan dapat dikirim ulang.'),{status:error.status||502});}
 }
 function cleanup(){const expired=Object.values(state.attachments).filter(a=>a.expiresAt&&a.expiresAt<=clock());for(const item of expired){const full=path.resolve(files,item.storedName);if(path.dirname(full)===files)try{fs.unlinkSync(full);}catch(e){if(e.code!=='ENOENT')throw e;}delete state.attachments[item.id];if(state.settings.expiryAction==='delete-messages')for(const id of Object.keys(state.messages))state.messages[id]=state.messages[id].filter(m=>!m.attachmentIds?.includes(item.id)&&m.replyTo!==state.messages[id].find(x=>x.attachmentIds?.includes(item.id))?.id);}
  if(expired.length)persist();return expired.length;
 }
 cleanup();
 return {settings,updateSettings,validateAgentPatch,updateAgent,addAttachment,readAttachment,deleteAttachment,attachmentPath,messages,send,cleanup,profile,allowedSkills,close(){native?.close();}};
}
module.exports={createOfficeChat,SKILLS,UPLOAD_PRESETS,RETENTION,defaultDirectory,safeFilename};
