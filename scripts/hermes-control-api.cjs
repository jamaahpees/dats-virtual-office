'use strict';
// Authenticated local extension records; never a second task dispatcher.
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
const {createPolicyStore}=require('./hermes-policy-store.cjs');
const {createDecisionLedger}=require('./hermes-decision-ledger.cjs');
const {createHermesArtifactStore}=require('./hermes-artifact-store.cjs');
const {createBudgetLedger,COMBOS}=require('./hermes-budget-router.cjs');
const {createReleaseContract}=require('./hermes-release-gates.cjs');
const {createDataConnector}=require('./hermes-data-connector.cjs');
const quant=require('./hermes-quant-validation.cjs');
const hash=x=>crypto.createHash('sha256').update(x).digest('hex');
const ID=/^[A-Za-z0-9][A-Za-z0-9_.-]{0,79}$/;
const fail=(message,status=400)=>Object.assign(Error(message),{status});
function exact(value,keys){if(!value||typeof value!=='object'||Array.isArray(value)||Object.keys(value).some(k=>!keys.includes(k)))throw fail('Unknown extension fields.');}
function safeDirectory(directory,create=true){
 const full=path.resolve(directory),root=path.parse(full).root;let current=root;
 for(const part of full.slice(root.length).split(path.sep).filter(Boolean)){
  current=path.join(current,part);if(!fs.existsSync(current)&&create)fs.mkdirSync(current,{mode:0o700});
  if(fs.lstatSync(current).isSymbolicLink()||!fs.statSync(current).isDirectory())throw fail('Unsafe extension directory.',503);
 }
 return full;
}
function regular(file){let stat;try{stat=fs.lstatSync(file);}catch(error){if(error.code==='ENOENT')return;throw error;}if(stat.isSymbolicLink()||!stat.isFile())throw fail('Unsafe extension file.',503);}
function readRegular(file,max=2*1024*1024){
 regular(file);const fd=fs.openSync(file,fs.constants.O_RDONLY|(fs.constants.O_NOFOLLOW||0));
 try{const stat=fs.fstatSync(fd),after=fs.lstatSync(file);if(!stat.isFile()||after.isSymbolicLink()||stat.ino!==after.ino||stat.dev!==after.dev||stat.size>max)throw fail('Unsafe extension read.',503);return fs.readFileSync(fd,'utf8');}finally{fs.closeSync(fd);}
}
async function body(req){
 if(!/^application\/json(?:\s*;|$)/i.test(req.headers['content-type']||''))throw fail('JSON required.',415);
 const chunks=[];let size=0;for await(const chunk of req){size+=chunk.length;if(size>65536)throw fail('Extension request too large.',413);chunks.push(chunk);}
 try{return JSON.parse(Buffer.concat(chunks).toString('utf8'));}catch{throw fail('Invalid extension JSON.');}
}
function createHepControlApi({directory,authorize,projects=['development'],now=Date.now,operationalRuntime,peekOperationalRuntime}={}){
 if(typeof directory!=='string'||!Array.isArray(projects)||!projects.length||projects.some(p=>!ID.test(p))||projects.length>100)throw fail('Invalid extension configuration.',503);
 const trusted=new WeakSet(),plans=new Map();let stores=null,closed=false,lock=null;
 function releaseLock(){if(!lock)return;try{safeDirectory(directory,false);const saved=JSON.parse(readRegular(lock.file,4096));if(saved.token===lock.token)fs.unlinkSync(lock.file);}catch{}lock=null;}
 function init(){
  if(closed)throw fail('Extension closed.',503);if(stores){safeDirectory(directory,false);if(JSON.parse(readRegular(lock.file,4096)).token!==lock.token)throw fail('Extension lock lost.',503);return stores;}
  const dir=safeDirectory(directory);for(const name of ['policy.sqlite','budget.sqlite'])for(const suffix of ['','-wal','-shm','-journal'])regular(path.join(dir,name+suffix));
  const lockFile=path.join(dir,'extension.lock'),token=crypto.randomUUID();regular(lockFile);let fd;
  try{fd=fs.openSync(lockFile,'wx',0o600);fs.writeFileSync(fd,JSON.stringify({token,pid:process.pid,host:require('node:os').hostname()}));fs.closeSync(fd);fd=undefined;lock={file:lockFile,token};}catch{if(fd!==undefined)fs.closeSync(fd);throw fail('Extension already owned; reconcile owner before recovery.',503);}
  let artifacts;try{artifacts=createHermesArtifactStore({directory:path.join(dir,'evidence'),now});}catch(error){releaseLock();throw error;}
  let policy;try{policy=createPolicyStore({filename:path.join(dir,'policy.sqlite'),actions:{'artifact.write':{risk:'low'}},authenticateCommander:context=>trusted.has(context)?{id:context.user,role:'commander',human:true}:null,reconcile:()=>true,now});}catch(error){artifacts.close();releaseLock();throw error;}
  let budget,data;try{budget=createBudgetLedger({filename:path.join(dir,'budget.sqlite')});data=createDataConnector({artifactStore:artifacts});}catch(error){budget?.close();policy.close();artifacts.close();releaseLock();throw error;}
  stores={dir,artifacts,policy,budget,data};return stores;
 }
 function session(req,mutating){const s=authorize?.(req,{mutating});if(!s||typeof s!=='object'||typeof s.user!=='string'||!s.user||s.user.length>80)throw fail('Commander login required.',401);trusted.add(s);return s;}
 async function readBody(req,s){const input=await body(req);if(session(req,true).user!==s.user)throw fail('Commander session changed.',403);init();return input;}
 const actor=s=>({id:s.user,role:'commander'});
 const context=s=>({actor:s.user,projects:[...projects],clearance:'restricted'});
 function project(id){if(!projects.includes(id))throw fail('Project outside configured extension scope.',403);return id;}
 function save(file,envelope){
  init();regular(file);const temp=file+'.'+crypto.randomUUID()+'.tmp';let fd;
  try{fd=fs.openSync(temp,'wx',0o600);fs.writeFileSync(fd,JSON.stringify(envelope));fs.fsyncSync(fd);fs.closeSync(fd);fd=undefined;fs.renameSync(temp,file);}finally{if(fd!==undefined)fs.closeSync(fd);if(fs.existsSync(temp))fs.unlinkSync(temp);}
 }
 function plan(id,s,initial){
  if(!ID.test(id))throw fail('Invalid planning ID.');const {dir}=init(),file=path.join(dir,'plan-'+id+'.json');
  let envelope=plans.get(id);
  if(!envelope){regular(file);if(initial)envelope=initial;else{if(!fs.existsSync(file))throw fail('Planning record not found.',404);envelope=JSON.parse(readRegular(file));}}
  if(envelope.owner!==s.user)throw fail('Planning owner mismatch.',403);project(envelope.project);
  const messages=envelope.messages;
  const ledger=createDecisionLedger({planId:id,actor:actor(s),project:envelope.project,message:envelope.message,snapshot:envelope.state,now,messageResolver:ref=>messages[ref]||null,onCommit:state=>{const next={...envelope,messages,state};save(file,next);Object.assign(envelope,next);plans.set(id,envelope);}});
  return {ledger,envelope,file};
 }
 const send=(res,status,data)=>{res.writeHead(status,{'Content-Type':'application/json','Cache-Control':'no-store','X-Content-Type-Options':'nosniff'});res.end(JSON.stringify(data));};
 async function handle(req,res){
  const url=new URL(req.url,'http://localhost');if(!url.pathname.startsWith('/api/office/hep/'))return false;
  try{
   const mutating=req.method!=='GET',s=session(req,mutating);
   if(mutating&&req.headers.origin!==`http://${req.headers.host}`)throw fail('Extension origin rejected.',403);
   const {policy,artifacts,dir,budget,data}=init();
   if(req.method==='GET'&&url.pathname==='/api/office/hep/migration'){
    if(typeof peekOperationalRuntime!=='function')throw fail('Passive operational runtime adapter missing.',503);
    const runtime=peekOperationalRuntime();
    if(!runtime){send(res,200,{owner:'legacy-dats',runtimeInitialized:false,frozen:null,activeWorkers:null,oracleBusy:null,planning:null,nativeCutoverComplete:false,historyDigest:null,taskCount:null,historyPreserved:null,approvalImported:false,dispatchAllowed:false,blockers:['legacy-runtime-not-initialized','native-dispatch-adapter-not-configured','native-ownership-reconciliation-missing']});return true;}
    const state=runtime.snapshot(),migration=runtime.migrationStatus();
    send(res,200,{...migration,historyDigest:hash(JSON.stringify(state.tasks)),taskCount:state.tasks.length,historyPreserved:true,approvalImported:false,dispatchAllowed:false,blockers:['native-dispatch-adapter-not-configured','native-ownership-reconciliation-missing',...(!migration.frozen?['legacy-scheduler-not-frozen']:[]),...(migration.activeWorkers||migration.oracleBusy||migration.planning?['legacy-work-still-in-flight']:[])]});return true;
   }
   if(req.method==='POST'&&url.pathname==='/api/office/hep/migration/freeze'){
    const input=await readBody(req,s);exact(input,['frozen']);if(typeof input.frozen!=='boolean')throw fail('Explicit frozen boolean required.');if(typeof operationalRuntime!=='function')throw fail('Operational runtime adapter missing.',503);
    send(res,200,operationalRuntime().setMigrationFreeze(input.frozen));return true;
   }
   if(req.method==='GET'&&url.pathname==='/api/office/hep/readiness'){send(res,200,{scope:'local-extension-only',combos:COMBOS,nativeLifecycleActive:false,budget:{localLedger:true,nativeProviderEnforced:false,liveMeterVerified:false},data:data.readiness(),quant:quant.readiness(),release:{contractValidation:true,deployEnabled:false,approvalVerifierConfigured:false},sandbox:{hostExecutionAllowed:false}});return true;}
   if(req.method==='POST'&&url.pathname==='/api/office/hep/budgets'){
    const input=await readBody(req,s);exact(input,['planId','tokenLimit','costLimitMicros']);const p=plan(input.planId,s),spec=p.ledger.exportState().specs.findLast(row=>!row.superseded);
    if(!spec)throw fail('Current synthesized specification required.',409);
    const id='budget-'+hash(s.user).slice(0,20)+'-'+hash(spec.digest).slice(0,32);
    send(res,201,{...budget.createParent({id,specDigest:spec.digest,tokenLimit:input.tokenLimit,costLimitMicros:input.costLimitMicros}),nativeProviderEnforced:false});return true;
   }
   const budgetRoute=/^\/api\/office\/hep\/budgets\/(budget-[a-f0-9]{20}-[a-f0-9]{32})$/.exec(url.pathname);
   if(req.method==='GET'&&budgetRoute){if(!budgetRoute[1].startsWith('budget-'+hash(s.user).slice(0,20)+'-'))throw fail('Budget owner mismatch.',403);send(res,200,{...budget.snapshot(budgetRoute[1]),nativeProviderEnforced:false});return true;}
   if(req.method==='POST'&&url.pathname==='/api/office/hep/releases/validate'){
    const input=await readBody(req,s);exact(input,['projectId','contract']);project(input.projectId);let contract;try{contract=createReleaseContract(input.contract);}catch{throw fail('Invalid release contract.');}
    send(res,200,{contract,projectId:input.projectId,validationOnly:true,sourceVerified:false,deployAllowed:false});return true;
   }
   if(req.method==='POST'&&url.pathname==='/api/office/hep/quant/fixture'){
    const input=await readBody(req,s);exact(input,['projectId','manifest','dataset','experiment','partition']);project(input.projectId);if(typeof input.dataset!=='string')throw fail('UTF-8 fixture dataset required.');
    const result=quant.runFixtureBacktest({manifest:input.manifest,bytes:Buffer.from(input.dataset),experiment:input.experiment,partition:input.partition});
    send(res,200,{result,fixtureOnly:true,liveTradingAuthorized:false,profitEvidence:false});return true;
   }
   if(req.method==='GET'&&url.pathname==='/api/office/hep/status'){send(res,200,{schemaVersion:1,scope:'local-extension-only',nativeLifecycleActive:false,projects:[...projects],policy:policy.snapshot(),planningRecords:fs.readdirSync(dir).filter(f=>/^plan-[\w.-]+\.json$/.test(f)).length});return true;}
   if(req.method==='GET'&&url.pathname==='/api/office/hep/artifacts'){send(res,200,{artifacts:artifacts.list(context(s),{projectId:project(url.searchParams.get('project'))})});return true;}
   const artifact=/^\/api\/office\/hep\/artifacts\/([A-Za-z0-9_.:-]+)$/.exec(url.pathname);
   if(req.method==='GET'&&artifact){send(res,200,artifacts.metadata(context(s),artifact[1]));return true;}
   if(req.method==='POST'&&url.pathname==='/api/office/hep/artifacts'){
    const input=await readBody(req,s);exact(input,['projectId','text','mime','classification','parents','refs']);project(input.projectId);if(typeof input.text!=='string')throw fail('Artifact text required.');
    const binding={action:'artifact.write',profile:'local-evidence',project:input.projectId,connector:'local-extension',version:1,targetDigest:hash(input.text),specDigest:hash(JSON.stringify(input))};
    const owner='bff-'+crypto.randomUUID(),handle=policy.commander(s),grant=policy.grant(handle,{binding,ttlMs:30000}),lease=policy.acquireLease({binding,owner,ttlMs:30000});
    let result;try{const receipt=policy.assertEffect({binding,grantId:grant.grantId,leaseId:lease.leaseId,owner});result={artifact:artifacts.put(context(s),{projectId:input.projectId,bytes:input.text,mime:input.mime,classification:input.classification,parents:input.parents,refs:input.refs,producer:'commander-bff'}),policyReceipt:receipt};}finally{policy.releaseLease({leaseId:lease.leaseId,owner});}
    send(res,201,result);return true;
   }
   if(req.method==='POST'&&url.pathname==='/api/office/hep/decisions'){
    const input=await readBody(req,s);exact(input,['projectId','text']);project(input.projectId);
    if(fs.readdirSync(dir).filter(f=>/^plan-.*\.json$/.test(f)).length>=100)throw fail('Planning quota reached.',429);
    const id='plan-'+crypto.randomUUID(),message={id:'message-'+crypto.randomUUID(),text:input.text},envelope={owner:s.user,project:input.projectId,message,messages:{}};
    envelope.messages[message.id]={actorId:s.user,text:input.text,project:input.projectId};
    const p=plan(id,s,envelope);envelope.state=p.ledger.exportState();save(p.file,envelope);plans.set(id,envelope);send(res,201,p.ledger.snapshot());return true;
   }
   const decision=/^\/api\/office\/hep\/decisions\/([A-Za-z0-9_.-]+)(?:\/(questions|answer|synthesize))?$/.exec(url.pathname);
   if(decision){if(req.method==='GET'&&!decision[2]){send(res,200,plan(decision[1],s).ledger.snapshot());return true;}
    if(req.method==='POST'&&decision[2]){
     const input=await readBody(req,s),p=plan(decision[1],s),ctx={actor:actor(s),expectedRevision:input.expectedRevision};let result;
     if(decision[2]==='questions'){exact(input,['rows','expectedRevision']);result=p.ledger.addQuestions(input.rows,ctx);}
     else if(decision[2]==='synthesize'){exact(input,['goal','tickets','expectedRevision']);result=p.ledger.synthesize({goal:input.goal,tickets:input.tickets},ctx);}
     else{exact(input,['questionId','answer','expectedRevision']);const id='message-'+crypto.randomUUID();p.envelope.messages[id]={actorId:s.user,text:input.answer,project:p.envelope.project};try{result=p.ledger.commanderDecision(input.questionId,{answer:input.answer,messageId:id},ctx);}catch(error){delete p.envelope.messages[id];throw error;}}
     send(res,200,result);return true;
    }
   }
   const stop=/^\/api\/office\/hep\/policy\/(stop|resume)$/.exec(url.pathname);
   if(req.method==='POST'&&stop){const input=await readBody(req,s);exact(input,['scope','id']);if(input.scope==='project')project(input.id);send(res,200,{...policy[stop[1]](policy.commander(s),input),scope:'local-extension-only',nativeProcessesStopped:false});return true;}
   throw fail('Extension route not found.',404);
  }catch(error){send(res,error.status||503,{error:error.status?error.message:'Extension operation unavailable.'});return true;}
 }
 function close(){if(closed)return;closed=true;if(stores){stores.data.close();stores.budget.close();stores.policy.close();stores.artifacts.close();}releaseLock();plans.clear();}
 return {handle,close};
}
module.exports={createHepControlApi};
