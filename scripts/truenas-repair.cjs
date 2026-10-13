'use strict';
const {spawn}=require('node:child_process'),path=require('node:path'),crypto=require('node:crypto');
const {invokeRepairDecision}=require('./hermes-workers.cjs');
const {cleanOutput}=require('./vps-observer.cjs');
const CONNECTORS=Object.freeze({nas:'dats-nas-truenas-root-tunnel',docker:'dats-docker-trunas-tunnel'});
const COOLDOWN=10*60000;
const clone=x=>JSON.parse(JSON.stringify(x));
function checkAbort(signal){if(signal?.aborted)throw Error('Tugas dibatalkan atau dijeda.');}
function validObservation(o){return o&&typeof o==='object'&&['exists','identityValid','running','logReadable','originHealthy'].every(k=>typeof o[k]==='boolean')&&(!o.exists||typeof o.id==='string'&&/^[a-f0-9]{64}$/.test(o.id)&&['created','running','paused','restarting','removing','exited','dead'].includes(o.state))&&(o.connections===null||Number.isInteger(o.connections)&&o.connections>=0&&o.connections<=4)&&Number.isInteger(o.errorCount)&&o.errorCount>=0;}
function healthyTunnel(o){return validObservation(o)&&o.exists===true&&o.identityValid===true&&o.running===true&&o.connections>0&&o.logReadable===true&&o.errorCount===0&&o.originHealthy===true;}
function validateDecision(value,o){
 if(!value||Object.keys(value).sort().join(',')!=='action,reason'||!['start','restart','none'].includes(value.action)||typeof value.reason!=='string'||!value.reason.trim()||value.reason.length>600)throw Error('Keputusan Oracle tidak valid.');
 if(value.action==='restart'&&healthyTunnel(o))throw Error('Konektor sehat tidak boleh direstart.');
 if(value.action==='start'&&o.running!==false||value.action==='restart'&&(o.running!==true||!(o.connections===0||o.errorCount>0)))throw Error('Keputusan tidak sesuai bukti konektor.');
 return value;
}
function invokeTunnel(request,{signal}={}){
 return new Promise((resolve,reject)=>{
  if(signal?.aborted)return reject(Error('Tugas dibatalkan.'));
  const python=process.env.HERMES_PYTHON||(process.platform==='win32'?'python':'python3');
  const child=spawn(python,['-X','utf8',path.join(__dirname,'truenas-tunnel-ssh.py')],{windowsHide:true,stdio:['pipe','pipe','pipe']});
  let done=false,size=0;const chunks=[];
  const finish=(err,data)=>{if(done)return;done=true;clearTimeout(timer);signal?.removeEventListener('abort',abort);err?reject(err):resolve(data);};
  const abort=()=>{child.kill();finish(Error('Tugas dibatalkan.'));};
  const timer=setTimeout(()=>{child.kill();finish(Error('Status operasi tidak diketahui; rekonsiliasi diperlukan.'));},55000);
  signal?.addEventListener('abort',abort,{once:true});child.stderr.resume();child.stdin.on('error',()=>{});
  child.stdout.on('data',part=>{size+=part.length;if(size>8192){child.kill();finish(Error('Bukti executor melebihi batas.'));}else chunks.push(part);});
  child.on('error',()=>finish(Error('Executor TrueNAS tidak tersedia.')));
  child.on('close',code=>{if(done)return;try{const result=JSON.parse(Buffer.concat(chunks).toString('utf8'));if(code||result.error)throw Error('Executor TrueNAS terhalang; tidak ada pengulangan spekulatif.');finish(null,result);}catch{finish(Error('Executor TrueNAS tidak menghasilkan bukti valid.'));}});
  child.stdin.end(JSON.stringify(request));
 });
}
function delay(ms,signal){return new Promise((resolve,reject)=>{
 checkAbort(signal);const abort=()=>{clearTimeout(timer);reject(Error('Tugas dibatalkan.'));};
 const timer=setTimeout(()=>{signal?.removeEventListener('abort',abort);resolve();},ms);signal?.addEventListener('abort',abort,{once:true});
});}
async function runTunnelRepair(task,options={}){
 const {signal,adapter=invokeTunnel,decide=invokeRepairDecision,clock=Date.now,save=()=>{},wait=delay}=options;
 if(task.target!=='truenas'||task.params?.target!=='truenas'||!['all',...Object.keys(CONNECTORS)].includes(task.params?.connector))throw Error('Scope perbaikan tidak valid.');
 const checkpoint=clone(task.checkpoint||{});checkpoint.repair??={};const evidence=[];
 const persist=stage=>{checkAbort(signal);checkpoint.stage=stage;save(clone(checkpoint));};
 const result=(status,summary)=>({status,summary,evidence});
 const inspect=async alias=>{checkAbort(signal);const o=await adapter({connector:alias,action:'inspect',expectedId:'',operationId:''},{signal});checkAbort(signal);if(!validObservation(o))throw Error('Bukti observasi tidak valid.');return o;};
 const record=(alias,o)=>{
  // Only schema-selected, non-secret fields may enter canonical state.
  const fields=['exists','id','identityValid','running','state','connections','logReadable','errorCount','originHealthy'];
  const observation=Object.fromEntries(fields.filter(k=>Object.hasOwn(o,k)).map(k=>[k,o[k]]));
  evidence.push({type:'tunnel-observation',target:'truenas',name:CONNECTORS[alias],verified:healthyTunnel(o),observedAt:clock(),...observation});
 };
 try{
  for(const alias of task.params.connector==='all'?Object.keys(CONNECTORS):[task.params.connector]){
   const entry=checkpoint.repair[alias]??={attempts:[]};persist('diagnosis');let o=await inspect(alias);record(alias,o);
   if(!o.exists||!o.identityValid||!o.logReadable)return result('incapable','Konektor tidak tersedia, identitas berubah, atau log tidak dapat dibaca; perlu Commander.');
   if(entry.attempts.some(a=>a.expectedId&&a.expectedId!==o.id))return result('incapable','Identitas konektor berbeda dari checkpoint; perlu Commander.');
   if(healthyTunnel(o)){for(const attempt of entry.attempts)if(['sent','unverified'].includes(attempt.state))attempt.state='verified';persist('verified');continue;}
   if(entry.attempts.some(a=>a.state==='sent'||a.state==='unverified'))return result('incapable','Operasi sebelumnya direkonsiliasi; hasil belum pulih. Operasi tidak dikirim ulang.');
   const last=typeof options.lastMutationAt==='function'?options.lastMutationAt(alias):options.lastMutationAt;
   if(Number.isFinite(last)&&clock()-last<COOLDOWN)return result('incapable','Cooldown sepuluh menit masih aktif; tindakan dihentikan.');
   persist('oracle_decision');const decision=validateDecision(await decide({taskId:task.id,connector:alias,observation:clone(o)},{signal}),o);checkAbort(signal);
   entry.decision={action:decision.action,reason:cleanOutput(decision.reason).slice(0,600)};persist('decision_saved');
   if(decision.action==='none')return result('incapable','Oracle belum menemukan tindakan tunnel yang sesuai bukti.');
   if(entry.attempts.some(a=>a.action===decision.action))return result('incapable','Batas satu tindakan per jenis pada insiden ini tercapai.');
   // Durable receipt precedes the SSH send. Recovery observes; it never replays this send.
   const operation={operationId:crypto.randomUUID(),action:decision.action,expectedId:o.id,at:clock(),state:'sent'};
   entry.attempts.push(operation);persist('executing');
   await adapter({connector:alias,action:decision.action,expectedId:o.id,operationId:operation.operationId},{signal});checkAbort(signal);
   evidence.push({type:'repair-operation',target:'truenas',name:CONNECTORS[alias],...operation});persist('verifying');
   for(let i=0;i<3;i++){o=await inspect(alias);if(o.id!==operation.expectedId)throw Error('Identitas konektor berubah saat verifikasi.');if(healthyTunnel(o))break;if(i<2)await wait(5000,signal);}
   record(alias,o);operation.state=healthyTunnel(o)?'verified':'unverified';persist(operation.state);
   evidence.find(e=>e.type==='repair-operation'&&e.operationId===operation.operationId).state=operation.state;
   if(operation.state!=='verified')return result('incapable','Tindakan terkirim; postcondition belum terverifikasi. Dihentikan tanpa restart berulang.');
  }
  persist('verified');return result('completed','Konektor dalam scope terverifikasi dan origin Nextcloud internal sehat. UI NAS dan hostname publik belum diuji.');
 }catch{
  checkAbort(signal);return result('incapable','Executor/Oracle tidak tersedia atau bukti tidak valid. Checkpoint disimpan; perlu tinjauan Commander.');
 }
}
module.exports={runTunnelRepair,invokeTunnel,validateDecision,healthyTunnel,CONNECTORS,COOLDOWN};
