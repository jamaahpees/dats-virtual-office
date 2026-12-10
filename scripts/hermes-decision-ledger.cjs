'use strict';
// Planning records only. A settled decision never grants execution or deployment authority.
const crypto=require('node:crypto');
const LIMITS=Object.freeze({questions:64,tickets:64,revisions:512,history:256,bytes:1024*1024,text:4000});
const ID=/^[A-Za-z0-9][A-Za-z0-9_.-]{0,79}$/;
const KINDS=new Set(['observed_fact','derived_fact','proposed_assumption','needs_commander','unsupported']);
const CATEGORIES=new Set(['goal','target','fact','preference','authority','privacy','money','acceptance','budget','deployment','rollback']);
const fail=(message,status=400)=>{throw Object.assign(Error(message),{status});};
const record=x=>x&&typeof x==='object'&&!Array.isArray(x)&&[Object.prototype,null].includes(Object.getPrototypeOf(x));
const sensitive=value=>/-----BEGIN [^-]*PRIVATE KEY-----|\bsk-[A-Za-z0-9_-]{16,}|\bgh[pousr]_[A-Za-z0-9]{20,}|\bgithub_pat_[A-Za-z0-9_]{20,}|\bglpat-[A-Za-z0-9_-]{16,}|\bAKIA[A-Z0-9]{16}\b|\bAIza[A-Za-z0-9_-]{30,}|\bxai-[A-Za-z0-9_-]{20,}|\bhf_[A-Za-z0-9]{20,}|\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}|(?:https?|postgres(?:ql)?):\/\/[^\s/:]+:[^\s/@]+@|(?:api[_-]?key|password|passwd|access[_-]?token|secret|authorization)\s*["']?\s*[:=]\s*["']?[^\s"',;]{6,}|\bBearer\s+[A-Za-z0-9_.-]{16,}/i.test(value);
function object(x,allowed,required=allowed){if(!record(x)||Object.keys(x).some(k=>!allowed.includes(k))||required.some(k=>!Object.hasOwn(x,k)))fail('Struktur planning tidak valid.');}
function text(x,max=LIMITS.text){if(typeof x!=='string'||!x.trim()||x.length>max||sensitive(x))fail('Teks planning tidak valid atau mengandung credential.');return x;}
function id(x){if(typeof x!=='string'||!ID.test(x)||['__proto__','constructor','prototype'].includes(x))fail('ID planning tidak valid.');return x;}
function refs(x,max=64){if(!Array.isArray(x)||x.length>max||new Set(x).size!==x.length||x.some(r=>typeof r!=='string'||!r||r.length>512||/[\x00-\x20\x7f]/.test(r)))fail('Referensi planning tidak valid.');x.forEach(r=>text(r,512));return [...x];}
function canonical(x){if(Array.isArray(x))return '['+x.map(canonical).join(',')+']';if(record(x))return '{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+canonical(x[k])).join(',')+'}';return JSON.stringify(x);}
const digest=x=>'sha256:'+crypto.createHash('sha256').update(canonical(x)).digest('hex');
const copy=x=>JSON.parse(JSON.stringify(x));
function freeze(x){if(x&&typeof x==='object'){for(const v of Object.values(x))freeze(v);Object.freeze(x);}return x;}
function bounded(x){if(Buffer.byteLength(JSON.stringify(x))>LIMITS.bytes)fail('Batas ledger tercapai.',413);function scan(v){if(typeof v==='string'&&sensitive(v))fail('Teks planning tidak valid atau mengandung credential.');if(v&&typeof v==='object')for(const child of Object.values(v))scan(child);}scan(x);return x;}
function validateDag(items,key='depends_on'){
 const all=new Map(items.map(q=>[q.id,q]));if(all.size!==items.length)fail('ID DAG duplikat.');
 const visiting=new Set(),done=new Set();
 function visit(q){if(visiting.has(q.id))fail('Siklus dependensi planning.');if(done.has(q.id))return;visiting.add(q.id);for(const dep of q[key]){if(!all.has(dep)||dep===q.id)fail('Dependensi planning tidak ditemukan.');visit(all.get(dep));}visiting.delete(q.id);done.add(q.id);}
 items.forEach(visit);
}
function createDecisionLedger(options={}){
 const {actor,message,planId,project,now=Date.now,evidenceResolver=()=>null,messageResolver=()=>null,derivedVerifier=()=>false,onCommit=()=>{}}=options;
 function trusted(a){if(!record(a)||a.role!=='commander'||typeof a.id!=='string'||!a.id||a.id.length>80)fail('Sesi Commander tepercaya diperlukan.',403);}
 trusted(actor);id(planId);id(project);object(message,['id','text']);id(message.id);text(message.text);
 let state={schemaVersion:1,planId,project,owner:actor.id,revision:1,intent:{messageId:message.id,text:message.text,capturedAt:now()},questions:[],critiques:[],specs:[],history:[]};
 const messages=new Map([[message.id,{actorId:actor.id,text:message.text,project}]]);
 function context(ctx){object(ctx,['actor','expectedRevision']);trusted(ctx.actor);if(ctx.actor.id!==state.owner)fail('Planning bukan milik sesi ini.',404);if(ctx.expectedRevision!==state.revision)fail('Revisi planning berubah.',409);}
 function source(ref){
  const e=evidenceResolver(ref);if(!record(e)||e.ref!==ref||!/^sha256:[a-f0-9]{64}$/.test(e.digest)||e.project!==state.project||!Number.isFinite(e.observedAt)||!Number.isFinite(e.expiresAt)||e.observedAt>now()||e.expiresAt<=now()||e.expiresAt<=e.observedAt)return null;
  if(sensitive(e.ref)||typeof e.value==='string'&&(e.value.length>LIMITS.text||sensitive(e.value)))return null;
  return {ref:e.ref,digest:e.digest,observedAt:e.observedAt,expiresAt:e.expiresAt,...(typeof e.value==='string'?{value:e.value}:{})};
 }
 function answerState(q,all,memo=new Map()){
  if(memo.has(q.id))return memo.get(q.id);
  const result=evaluateAnswer(q,all,memo);memo.set(q.id,result);return result;
 }
 function evaluateAnswer(q,all,memo){
  if(!q.answer||q.answer.kind==='needs_commander'||q.answer.kind==='unsupported'||q.answer.invalidated)return 'unresolved';
  if(q.depends_on.some(dep=>!['settled','assumed'].includes(answerState(all.find(row=>row.id===dep),all,memo))))return 'unresolved';
  if(q.answer.kind==='commander_explicit')return 'settled';
  if(['authority','privacy','money','deployment'].includes(q.category))return 'unresolved';
  if(q.answer.kind==='proposed_assumption')return q.critical?'unresolved':'assumed';
  const evidence=q.answer.sourceRefs.map(source);if(!evidence.length||evidence.some(e=>!e))return 'stale';
  if(evidence.some((e,i)=>e.digest!==q.answer.evidence[i]?.digest))return 'stale';
  if(q.answer.kind==='observed_fact'&&evidence.some(e=>e.value!==q.answer.answer))return 'contradiction';
  if(new Set(evidence.filter(e=>e.value!==undefined).map(e=>e.value)).size>1)return 'contradiction';
  if(q.answer.uncertainty!=='low')return 'uncertain';
  if(q.answer.kind==='derived_fact'&&derivedVerifier(copy(q),copy(q.answer),copy(evidence))!==true)return 'unresolved';
  return 'settled';
 }
 function snapshot(){
  const memo=new Map(),rows=state.questions.map(q=>({...copy(q),status:answerState(q,state.questions,memo)}));
  const settled=new Set(rows.filter(q=>['settled','assumed'].includes(q.status)).map(q=>q.id));
  return freeze({...copy(state),plan_only:true,executable:false,authority_verified:false,questions:rows,frontier:rows.filter(q=>!settled.has(q.id)&&q.depends_on.every(dep=>settled.has(dep))).map(q=>q.id),blocked:rows.filter(q=>q.critical&&!settled.has(q.id)).map(q=>q.id)});
 }
 function commit(ctx,kind,fn){
  context(ctx);if(state.revision>=LIMITS.revisions)fail('Batas revisi planning tercapai.',409);
  const next=copy(state),result=fn(next);next.revision++;next.history.push({revision:next.revision,kind,at:now()});if(next.history.length>LIMITS.history)next.history.shift();bounded(next);
  // The backend may atomically persist here; failed persistence leaves memory unchanged.
  onCommit(freeze(copy(next)));state=next;return result===undefined?snapshot():freeze(copy(result));
 }
 function row(next,qid){id(qid);const q=next.questions.find(q=>q.id===qid);if(!q)fail('Pertanyaan tidak ditemukan.',404);return q;}
 function invalidate(next,qid){const affected=new Set([qid]);let changed=true;while(changed){changed=false;for(const q of next.questions)if(!affected.has(q.id)&&q.depends_on.some(dep=>affected.has(dep))){affected.add(q.id);if(q.answer)q.answer.invalidated=true;changed=true;}}for(const spec of next.specs)spec.superseded=true;}
 function addQuestions(rows,ctx){return commit(ctx,'questions',next=>{
  if(!Array.isArray(rows)||!rows.length||rows.length+next.questions.length>LIMITS.questions)fail('Batas pertanyaan planning.');
  for(const q of rows){object(q,['id','question','depends_on','category','critical','consequence']);id(q.id);text(q.question);refs(q.depends_on).forEach(id);if(!CATEGORIES.has(q.category)||typeof q.critical!=='boolean')fail('Kategori pertanyaan tidak valid.');text(q.consequence);next.questions.push({...copy(q),answer:null});}
  validateDag(next.questions);for(const spec of next.specs)spec.superseded=true;
 });}
 function proposeAnswer(qid,proposal,ctx){return commit(ctx,'proposal',next=>{
  object(proposal,['answer','kind','sourceRefs','uncertainty']);if(!KINDS.has(proposal.kind)||!['low','medium','high','unknown'].includes(proposal.uncertainty))fail('Jenis jawaban model tidak valid.');
  if(proposal.answer!==null)text(proposal.answer);refs(proposal.sourceRefs);const q=row(next,qid);
  if(q.answer?.kind==='commander_explicit')fail('Keputusan Commander hanya dapat diganti Commander.',409);
  if(q.depends_on.some(dep=>!['settled','assumed'].includes(answerState(row(next,dep),next.questions))))fail('Prasyarat pertanyaan belum settled.',409);
  const evidence=proposal.sourceRefs.map(source);if(['observed_fact','derived_fact'].includes(proposal.kind)&&(!evidence.length||evidence.some(e=>!e)))fail('Evidence tidak terverifikasi atau kedaluwarsa.',409);
  if(['observed_fact','derived_fact'].includes(proposal.kind)&&['authority','privacy','money','deployment'].includes(q.category))fail('Fakta tidak memberikan izin Commander.',403);
  if(proposal.kind==='observed_fact'&&evidence.some(e=>e.value!==proposal.answer))fail('Jawaban tidak sesuai evidence.',409);
  if(proposal.kind==='derived_fact'&&derivedVerifier(copy(q),copy(proposal),copy(evidence))!==true)fail('Deduksi belum memiliki validator deterministik.',409);
  invalidate(next,qid);q.answer={...copy(proposal),evidence:evidence.filter(Boolean),at:now(),revision:next.revision+1,invalidated:false};
 });}
 function commanderDecision(qid,decision,ctx){return commit(ctx,'commander_decision',next=>{
  object(decision,['answer','messageId']);text(decision.answer);id(decision.messageId);
  const receipt=messages.get(decision.messageId)||messageResolver(decision.messageId);
  if(!record(receipt)||receipt.actorId!==state.owner||receipt.project!==state.project||receipt.text!==decision.answer)fail('Jawaban bukan pesan Commander terverifikasi.',403);
  const q=row(next,qid);if(q.depends_on.some(dep=>!['settled','assumed'].includes(answerState(row(next,dep),next.questions))))fail('Prasyarat pertanyaan belum settled.',409);
  invalidate(next,qid);q.answer={answer:decision.answer,kind:'commander_explicit',sourceRefs:['message://'+decision.messageId],uncertainty:'low',evidence:[],at:now(),revision:next.revision+1,invalidated:false};
 });}
 function critique(input,ctx){return commit(ctx,'critique',next=>{
  object(input,['evidenceRefs','findings']);refs(input.evidenceRefs);if(!Array.isArray(input.findings)||input.findings.length>32)fail('Temuan critique tidak valid.');input.findings.forEach(v=>text(v,1000));
  if(next.critiques.length>=2)fail('Maksimum dua ronde critique.',409);
  const evidence=input.evidenceRefs.map(source);if(evidence.some(e=>!e))fail('Evidence critique belum terverifikasi.',409);
  const prior=new Set(next.critiques.flatMap(c=>c.evidence.map(e=>e.ref+':'+e.digest)));
  if(next.critiques.length&&!evidence.some(e=>!prior.has(e.ref+':'+e.digest)))fail('Ronde kedua perlu evidence baru.',409);
  next.critiques.push({round:next.critiques.length+1,evidence,findings:[...input.findings],at:now()});
 });}
 function synthesize(input,ctx){return commit(ctx,'synthesis',next=>{
  object(input,['goal','tickets']);text(input.goal);if(!next.questions.length)fail('Decision ledger kosong.',409);
  const blocked=next.questions.filter(q=>q.critical&&!['settled','assumed'].includes(answerState(q,next.questions)));if(blocked.length)fail('Keputusan kritis belum settled: '+blocked.map(q=>q.id).join(', '),409);
  if(!Array.isArray(input.tickets)||!input.tickets.length||input.tickets.length>LIMITS.tickets)fail('Ticket DAG tidak valid.');
  for(const t of input.tickets){object(t,['id','depends_on','instruction','acceptance','worker','reviewer','maxRetries','decisionRefs']);id(t.id);refs(t.depends_on).forEach(id);text(t.instruction);id(t.worker);id(t.reviewer);if(t.worker===t.reviewer)fail('Reviewer harus independen.');if(!Number.isInteger(t.maxRetries)||t.maxRetries<0||t.maxRetries>2)fail('Retry ticket tidak valid.');if(!Array.isArray(t.acceptance)||!t.acceptance.length||t.acceptance.length>8)fail('Acceptance wajib.');t.acceptance.forEach(a=>text(a,1000));refs(t.decisionRefs);if(!t.decisionRefs.length||t.decisionRefs.some(ref=>!next.questions.some(q=>q.id===ref&&['settled','assumed'].includes(answerState(q,next.questions)))))fail('Ticket memiliki keputusan belum settled.',409);}
  validateDag(input.tickets);if(next.specs.length>=64)fail('Batas versi spec.',409);
  const body={schemaVersion:1,planId:next.planId,project:next.project,version:next.specs.length+1,ledgerRevision:next.revision+1,intent:copy(next.intent),goal:input.goal,decisions:next.questions.filter(q=>['settled','assumed'].includes(answerState(q,next.questions))).map(q=>({id:q.id,category:q.category,answer:copy(q.answer)})),tickets:copy(input.tickets),plan_only:true,executable:false,authority_verified:false,dispatch_allowed:false};
  const spec={...body,digest:digest(body),superseded:false};for(const old of next.specs)old.superseded=true;next.specs.push(spec);return spec;
 });}
 function exportState(){return freeze(copy(state));}
 if(options.snapshot!==undefined){
  const saved=options.snapshot;bounded(saved);object(saved,['schemaVersion','planId','project','owner','revision','intent','questions','critiques','specs','history']);
  if(saved.schemaVersion!==1||saved.owner!==actor.id||saved.planId!==planId||saved.project!==project||!Number.isInteger(saved.revision)||saved.revision<1||saved.revision>LIMITS.revisions||!record(saved.intent)||saved.intent.messageId!==message.id||saved.intent.text!==message.text)fail('Binding snapshot planning tidak valid.',409);
  if(!Array.isArray(saved.questions)||saved.questions.length>LIMITS.questions||!Array.isArray(saved.critiques)||saved.critiques.length>2||!Array.isArray(saved.specs)||saved.specs.length>64||!Array.isArray(saved.history)||saved.history.length>LIMITS.history)fail('Snapshot planning tidak valid.');
  // Only backend-produced persisted snapshots are accepted; reject altered immutable specs.
  for(const q of saved.questions){object(q,['id','question','depends_on','category','critical','consequence','answer']);id(q.id);text(q.question);refs(q.depends_on).forEach(id);if(!CATEGORIES.has(q.category)||typeof q.critical!=='boolean')fail('Pertanyaan snapshot tidak valid.');text(q.consequence);if(q.answer){object(q.answer,['answer','kind','sourceRefs','uncertainty','evidence','at','revision','invalidated']);if(!KINDS.has(q.answer.kind)&&q.answer.kind!=='commander_explicit')fail('Jawaban snapshot tidak valid.');if(q.answer.answer!==null)text(q.answer.answer);refs(q.answer.sourceRefs);if(!Array.isArray(q.answer.evidence)||q.answer.evidence.length>64||typeof q.answer.invalidated!=='boolean'||!['low','medium','high','unknown'].includes(q.answer.uncertainty))fail('Evidence snapshot tidak valid.');}}
  for(const q of saved.questions)if(q.answer?.kind==='commander_explicit'){
   if(q.answer.sourceRefs.length!==1||!q.answer.sourceRefs[0].startsWith('message://'))fail('Receipt Commander snapshot tidak valid.',409);
   const mid=q.answer.sourceRefs[0].slice(10),receipt=messages.get(mid)||messageResolver(mid);
   if(!record(receipt)||receipt.actorId!==actor.id||receipt.project!==project||receipt.text!==q.answer.answer)fail('Receipt Commander snapshot belum terverifikasi.',409);
  }
  validateDag(saved.questions);for(const spec of saved.specs){if(!record(spec))fail('Spec snapshot tidak valid.',409);const {digest:expected,superseded,...body}=spec;if(expected!==digest(body)||body.plan_only!==true||body.executable!==false||body.authority_verified!==false||body.dispatch_allowed!==false||typeof superseded!=='boolean'||body.planId!==planId||body.project!==project)fail('Digest spec snapshot berubah.',409);}
  state=copy(saved);
 }
 return Object.freeze({addQuestions,proposeAnswer,commanderDecision,critique,synthesize,snapshot,exportState});
}
module.exports={createDecisionLedger,digest,LIMITS};
