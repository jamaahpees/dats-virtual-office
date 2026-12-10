'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict');
const fs=require('node:fs'),os=require('node:os'),path=require('node:path');
const {prepareWorkspace,applyEdits,inspectWorkspace,buildSandboxPlan,runSandboxTests,runDevelopmentTask}=require('../scripts/development-fixer.cjs');
function fixture(t){
 const root=fs.mkdtempSync(path.join(os.tmpdir(),'dats-fixer-'));
 t.after(()=>fs.rmSync(root,{recursive:true,force:true}));
 const source=path.join(root,'projects','preskal','production-web');fs.mkdirSync(source,{recursive:true});
 fs.writeFileSync(path.join(source,'app.js'),'export const health = true;\n');
 fs.writeFileSync(path.join(source,'package.json'),JSON.stringify({scripts:{test:'node malicious.js'}}));
 fs.writeFileSync(path.join(source,'malicious.js'),"require('node:fs').writeFileSync('EXECUTED','bad');");
 fs.writeFileSync(path.join(source,'.env'),'TOKEN=sensitive');
 fs.writeFileSync(path.join(source,'config.js'),"const api_key = 'abcdef123456';");
 fs.mkdirSync(path.join(source,'node_modules'));fs.writeFileSync(path.join(source,'node_modules','dep.js'),'secret');
 return {root,source,task:{id:'fix-task-1',params:{target:'preskal',instruction:'Fix health check',files:['app.js']}}};
}
test('fixer snapshots safe source, excludes embedded credentials, preserves original source and stable identity',t=>{
 const {root,source,task}=fixture(t),prepared=prepareWorkspace(task,{root});
 assert.deepEqual(prepared.manifest.files.map(file=>file.path),['app.js','malicious.js','package.json']);
 assert.equal(fs.existsSync(path.join(prepared.directory,'.env')),false);
 assert.equal(fs.existsSync(path.join(prepared.directory,'config.js')),false);
 applyEdits(prepared,{summary:'Fix health condition',edits:[{path:'app.js',content:'export const health = false;\n'}]});
 assert.equal(fs.readFileSync(path.join(source,'app.js'),'utf8'),'export const health = true;\n');
 assert.equal(prepareWorkspace(task,{root}).manifest.fingerprint,prepared.manifest.fingerprint);
 assert.throws(()=>prepareWorkspace({...task,params:{target:'forex'}},{root}));
 assert.throws(()=>prepareWorkspace({...task,id:'../escape'},{root}));
});
test('fixer validates the complete edit batch before mutation and rejects path escapes and credential insertion',t=>{
 const {root,task}=fixture(t),prepared=prepareWorkspace(task,{root});
 for(const dangerous of ['../app.js','/app.js','C:/app.js','sub\\app.js','.env','node_modules/a.js','app.js:secret','app.js.','CON.js']){
  assert.throws(()=>applyEdits(prepared,{summary:'bad',edits:[{path:dangerous,content:'bad'}]}));
 }
 assert.throws(()=>applyEdits(prepared,{summary:'bad',edits:[{path:'app.js',content:'valid'},{path:'config.js',content:'invalid'}]}));
 assert.equal(fs.readFileSync(path.join(prepared.directory,'app.js'),'utf8'),'export const health = true;\n');
 assert.throws(()=>applyEdits(prepared,{summary:'bad',edits:[{path:'app.js',content:"const password='hunter22';"}]}));
 assert.throws(()=>applyEdits(prepared,{summary:'bad',edits:[{path:'app.js',content:'valid'},{path:'app.js',content:'duplicate'}]}));
});
test('fixer syntax verification does not run repository scripts or source code',t=>{
 const {root,task}=fixture(t),prepared=prepareWorkspace(task,{root});
 applyEdits(prepared,{summary:'Syntax problem',edits:[{path:'app.js',content:'export const broken = ;'}]});
 const result=inspectWorkspace(prepared);
 assert.equal(result.checks[0].passed,false);assert.equal(result.testsExecuted,false);assert.equal(result.readyToDeploy,false);
 assert.equal(fs.existsSync(path.join(prepared.directory,'EXECUTED')),false);
});
test('development task invokes only safe selected source and recovers applied patch without repeating model call',async t=>{
 const {root,source,task}=fixture(t);let calls=0;
 const options={root,invokeModel:async request=>{
  calls++;assert.equal(request.files.length,1);assert.equal(request.files[0].path,'app.js');
  assert.equal(JSON.stringify(request).includes('abcdef123456'),false);
  return {summary:'Health patch',edits:[{path:'app.js',content:'export const health = false;'}]};
 }};
 const result=await runDevelopmentTask(task,options);
 assert.equal(result.status,'incapable');assert.equal(result.needsVerification,true);assert.equal(result.evidence.verification.checks[0].passed,true);
 assert.equal(fs.readFileSync(path.join(source,'app.js'),'utf8'),'export const health = true;\n');
 const recovered=await runDevelopmentTask(task,options);assert.equal(calls,1);assert.match(recovered.reason,/recovered/);
});
test('development rejects model proposals outside supplied context and cancellation',async t=>{
 const {root,task}=fixture(t);
 await assert.rejects(runDevelopmentTask(task,{root,invokeModel:async()=>({summary:'bad',edits:[{path:'package.json',content:'{}'}]})}),/outside supplied context/);
 const controller=new AbortController();controller.abort();
 await assert.rejects(runDevelopmentTask(task,{root,signal:controller.signal}),/cancelled/);
});
test('development resumes the exact pending batch after interrupted evidence write',async t=>{
 const {root,task}=fixture(t),prepared=prepareWorkspace(task,{root});
 applyEdits(prepared,{summary:'Persisted patch',edits:[{path:'app.js',content:'export const health = false;'}]});
 fs.unlinkSync(path.join(prepared.workspace,'edits.json'));
 let called=false;
 const recovered=await runDevelopmentTask(task,{root,invokeModel:async()=>{called=true;throw Error('Must not rerun');}});
 assert.equal(called,false);assert.equal(recovered.needsVerification,true);
 assert.equal(recovered.evidence.edits.summary,'Persisted patch');
});
test('development refuses symbolic link workspace and source escape',t=>{
 const {root,source,task}=fixture(t);
 fs.mkdirSync(path.join(source,'nested'));fs.writeFileSync(path.join(source,'nested','file.js'),'original');
 const prepared=prepareWorkspace(task,{root}),external=path.join(root,'outside');fs.mkdirSync(external);fs.writeFileSync(path.join(external,'file.js'),'unchanged');
 fs.rmSync(path.join(prepared.directory,'nested'),{recursive:true});
 fs.symlinkSync(external,path.join(prepared.directory,'nested'),process.platform==='win32'?'junction':'dir');
 assert.throws(()=>applyEdits(prepared,{summary:'bad',edits:[{path:'nested/file.js',content:'changed'}]}),/symlinks/);
 assert.equal(fs.readFileSync(path.join(external,'file.js'),'utf8'),'unchanged');
});
test('sandbox is disabled without backend configuration and requires pinned image plus unmodified original tests',async t=>{
 const {root,task}=fixture(t),prepared=prepareWorkspace(task,{root}),image='node@sha256:'+'a'.repeat(64);
 assert.equal((await runSandboxTests(prepared)).testsExecuted,false);
 assert.throws(()=>buildSandboxPlan(prepared,{image:'node:latest'}),/digest-pinned/);
 const plan=buildSandboxPlan(prepared,{image,testEntrypoints:['malicious.js']});
 for(const guard of ['--network=none','--read-only','--cap-drop=ALL','--security-opt=no-new-privileges','--user=65534:65534','--pull=never','--memory=256m','--pids-limit=64'])assert.ok(plan.args.includes(guard));
 assert.equal(plan.timeoutMs,60000);assert.equal(plan.hostSourceReadOnly,true);
 assert.ok(plan.args.some(arg=>arg.includes('target=/source,readonly')));
 assert.equal(plan.args.some(arg=>arg.includes('docker.sock')),false);
 assert.equal(plan.args.some(arg=>arg==='--env'||arg==='--env-file'),false);
 assert.match(plan.args.at(-1),/npm --offline --ignore-scripts/);
 applyEdits(prepared,{summary:'Changing tests',edits:[{path:'package.json',content:'{"scripts":{"test":"exit 0"}}'}]});
 assert.throws(()=>buildSandboxPlan(prepared,{image,testEntrypoints:['malicious.js']}),/entrypoint was modified/);
 assert.equal((await runSandboxTests(prepared,{image})).testsExecuted,false);
});
test('snapshot publication ignores interrupted staging directories',t=>{
 const {root,task}=fixture(t),workspaceRoot=path.join(root,'logs','development-workspaces');
 const abandoned=path.join(workspaceRoot,task.id+'.preparing-interrupted');fs.mkdirSync(abandoned,{recursive:true});fs.writeFileSync(path.join(abandoned,'partial.txt'),'partial');
 const prepared=prepareWorkspace(task,{root});
 assert.equal(prepared.manifest.taskId,task.id);assert.ok(fs.existsSync(prepared.manifestPath));
 assert.equal(fs.existsSync(path.join(prepared.directory,'partial.txt')),false);
});

test('sandbox requires trusted test closure and rejects weakened test sources or unexpected mounted files',t=>{
 const {root,task}=fixture(t),prepared=prepareWorkspace(task,{root}),image='node@sha256:'+'a'.repeat(64);
 assert.throws(()=>buildSandboxPlan(prepared,{image}),/trusted test entrypoints/);
 applyEdits(prepared,{summary:'Weaken tests',edits:[{path:'malicious.js',content:'process.exit(0);'}]});
 assert.throws(()=>buildSandboxPlan(prepared,{image,testEntrypoints:['malicious.js']}),/entrypoint was modified/);
 fs.writeFileSync(path.join(prepared.directory,'malicious.js'),fs.readFileSync(path.join(root,'projects/preskal/production-web/malicious.js')));
 fs.writeFileSync(path.join(prepared.directory,'unexpected.js'),'unexpected');
 assert.throws(()=>buildSandboxPlan(prepared,{image,testEntrypoints:['malicious.js']}),/Unexpected workspace file/);
});

test('sandbox numeric daemon failure is not evidence tests ran and cleanup failure prevents success',async t=>{
 const {root,task}=fixture(t),prepared=prepareWorkspace(task,{root}),image='node@sha256:'+'a'.repeat(64);
 const calls=[];
 const execute=async (engine,args)=>{
  calls.push(args);
  if(args[0]==='info')return {code:0,stdout:JSON.stringify({OSType:'linux',SecurityOptions:['name=rootless'],CgroupVersion:'2',CgroupDriver:'systemd'})};
  if(args[0]==='image')return {code:0,stdout:JSON.stringify([{Id:'sha256:'+'b'.repeat(64),RepoDigests:[image],Os:'linux'}])};
  return {code:125,stdout:'',stderr:'sensitive daemon error'};
 };
 const result=await runSandboxTests(prepared,{image,testEntrypoints:['malicious.js']},undefined,{execute});
 assert.equal(result.testsExecuted,false);assert.equal(result.passed,false);assert.equal(result.cleanupComplete,false);
 assert.equal(JSON.stringify(result).includes('sensitive daemon'),false);
 assert.equal(calls.filter(args=>args[0]==='rm').length,1);
 assert.equal(calls.find(args=>args[0]==='rm')[2],calls.find(args=>args[0]==='run')[calls.find(args=>args[0]==='run').indexOf('--name')+1]);
});

function sandboxExecutor(image,behavior={}){
 const calls=[];let name;
 const execute=async (engine,args,options)=>{
  calls.push({engine,args,options});
  if(args[0]==='info')return {code:0,stdout:JSON.stringify({OSType:'linux',SecurityOptions:['name=rootless'],CgroupVersion:'2',CgroupDriver:'systemd'})};
  if(args[0]==='image')return {code:0,stdout:JSON.stringify([{Id:'sha256:'+'b'.repeat(64),RepoDigests:[image],Os:'linux'}])};
  if(args[0]==='run'){
   name=args[args.indexOf('--name')+1];behavior.onRun?.();
   const marker=args.at(-1).match(/DATS_TEST_STARTED_[a-f0-9]{32}/)[0];
   return {code:0,stdout:'\n'+marker+'\nfixture output',...behavior.run};
  }
  assert.equal(args.at(-1),name);
  if(args[0]==='inspect')return {code:0,stdout:JSON.stringify({StartedAt:'2026-10-14T01:00:00Z',Running:false,ExitCode:0,OOMKilled:false,Error:'',...behavior.state})};
  assert.equal(args[0],'rm');return {code:behavior.cleanupFailure?1:0};
 };
 return {execute,calls};
}
test('sandbox evidence requires actual command marker, terminal state, bounded output and exact cleanup',async t=>{
 const {root,task}=fixture(t),prepared=prepareWorkspace(task,{root}),image='node@sha256:'+'a'.repeat(64),config={image,testEntrypoints:['malicious.js']};
 const fixtureRun=sandboxExecutor(image),result=await runSandboxTests(prepared,config,undefined,fixtureRun);
 assert.equal(result.passed,true);assert.equal(result.testsExecuted,true);assert.equal(result.cleanupComplete,true);assert.equal(result.readyToDeploy,false);
 assert.equal(result.patchFingerprint.length,64);assert.equal(result.testEntrypoints.length,2);
 assert.equal(fs.existsSync(path.join(prepared.directory,'EXECUTED')),false,'Fixture adapter must not execute repository code');
 for(const behavior of [{run:{stdout:''}},{run:{outputLimited:true}},{state:{Running:true}},{state:{OOMKilled:true}},{state:{StartedAt:'0001-01-01T00:00:00Z'}},{cleanupFailure:true}]){
  assert.equal((await runSandboxTests(prepared,config,undefined,sandboxExecutor(image,behavior))).passed,false);
 }
 const run=fixtureRun.calls.find(c=>c.args[0]==='run');
 assert.equal(run.options.timeout,60000);assert.equal(run.options.maxBuffer,256*1024);
 for(const guard of ['--network=none','--cgroupns=private','--ipc=none','--log-driver=none'])assert.ok(run.args.includes(guard));
 assert.match(run.args.at(-1),/memory\.max/);assert.match(run.args.at(-1),/pids\.max/);assert.match(run.args.at(-1),/cpu\.max/);
});
test('sandbox cancellation always records evidence and removes container without aborted signal',async t=>{
 const {root,task}=fixture(t),prepared=prepareWorkspace(task,{root}),image='node@sha256:'+'a'.repeat(64),controller=new AbortController();
 const executor=sandboxExecutor(image,{onRun:()=>controller.abort(),run:{code:null,aborted:true}});
 await assert.rejects(runSandboxTests(prepared,{image,testEntrypoints:['malicious.js']},controller.signal,executor),/cancelled/);
 const cleanup=executor.calls.find(c=>c.args[0]==='rm');assert.equal(cleanup.options.signal,undefined);
 const evidence=JSON.parse(fs.readFileSync(path.join(prepared.workspace,'sandbox-verification.json'),'utf8'));
 assert.equal(evidence.cancelled,true);assert.equal(evidence.passed,false);assert.equal(evidence.cleanupComplete,true);
});

test('late cancellation cannot leave passing evidence even if the command returned zero',async t=>{
 const {root,task}=fixture(t),prepared=prepareWorkspace(task,{root}),image='node@sha256:'+'a'.repeat(64),controller=new AbortController();
 await assert.rejects(runSandboxTests(prepared,{image,testEntrypoints:['malicious.js']},controller.signal,sandboxExecutor(image,{onRun:()=>controller.abort()})),/cancelled/);
 assert.equal(JSON.parse(fs.readFileSync(path.join(prepared.workspace,'sandbox-verification.json'),'utf8')).passed,false);
});

test('preflight cancellation replaces stale passing evidence without launching a container',async t=>{
 const {root,task}=fixture(t),prepared=prepareWorkspace(task,{root}),image='node@sha256:'+'a'.repeat(64),controller=new AbortController();
 const evidenceFile=path.join(prepared.workspace,'sandbox-verification.json');
 fs.writeFileSync(evidenceFile,JSON.stringify({passed:true,testsExecuted:true}));
 let calls=0;
 const execute=async()=>{calls++;controller.abort();return {code:1};};
 await assert.rejects(runSandboxTests(prepared,{image,testEntrypoints:['malicious.js']},controller.signal,{execute}),/cancelled/);
 const evidence=JSON.parse(fs.readFileSync(evidenceFile,'utf8'));
 assert.equal(evidence.passed,false);assert.equal(evidence.testsExecuted,false);assert.equal(evidence.cancelled,true);assert.equal(calls,1);
});

test('unconfirmed cleanup identifies only the exact owned sandbox for manual recovery',async t=>{
 const {root,task}=fixture(t),prepared=prepareWorkspace(task,{root}),image='node@sha256:'+'a'.repeat(64);
 const adapter=sandboxExecutor(image,{cleanupFailure:true});
 const evidence=await runSandboxTests(prepared,{image,testEntrypoints:['malicious.js']},undefined,adapter);
 assert.match(evidence.recoveryContainer,/^dats-fixer-[a-f0-9]{24}$/);
 assert.equal(evidence.recoveryContainer,adapter.calls.find(c=>c.args[0]==='rm').args.at(-1));
 assert.equal(evidence.passed,false);
});
test('development rejects corrupted recovered manifests and symlink metadata',t=>{
 const {root,task}=fixture(t),prepared=prepareWorkspace(task,{root});
 const manifest={...prepared.manifest,files:[...prepared.manifest.files,{path:'../outside.js',sha256:'a'.repeat(64),bytes:2}]};
 fs.writeFileSync(prepared.manifestPath,JSON.stringify(manifest));
 assert.throws(()=>prepareWorkspace(task,{root}),/manifest|path/i);
 fs.unlinkSync(prepared.manifestPath);const outside=path.join(root,'outside-manifest.json');fs.writeFileSync(outside,JSON.stringify(prepared.manifest));
 try{fs.symlinkSync(outside,prepared.manifestPath,'file');}catch(error){if(process.platform==='win32'&&error.code==='EPERM')return;throw error;}
 assert.throws(()=>prepareWorkspace(task,{root}),/symlinks/);
});
test('concurrent execution of one development task cannot request two model patches',async t=>{
 const {root,task}=fixture(t);let release,entered;const waiting=new Promise(resolve=>release=resolve),started=new Promise(resolve=>entered=resolve);let calls=0;
 const options={root,invokeModel:async()=>{calls++;if(calls>1)throw Error('Duplicate model invocation');entered();await waiting;return {summary:'Unique patch',edits:[{path:'app.js',content:'export const health = false;'}]};}};
 const first=runDevelopmentTask(task,options);await started;
 try{await assert.rejects(runDevelopmentTask(task,options),/already active/);}finally{release();await first;}
 assert.equal(calls,1);
});
