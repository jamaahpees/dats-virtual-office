'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict');
const {probeSandboxReadiness,sandboxConfigForTarget}=require('../scripts/hermes-development-readiness.cjs');
const image='node@sha256:'+'a'.repeat(64),id='sha256:'+'b'.repeat(64);
function dockerInfo(extra={}){return {OSType:'linux',SecurityOptions:['name=rootless'],CgroupVersion:'2',CgroupDriver:'systemd',...extra};}
function executor(info=dockerInfo(),images=[{Id:id,RepoDigests:[image],Os:'linux'}]){
 const calls=[];
 const execute=async (engine,args,options)=>{calls.push({engine,args,options});return {code:0,stdout:JSON.stringify(args[0]==='info'?info:images),stderr:''};};
 return {execute,calls};
}
test('rootless readiness rejects rootful engines before image lookup',async()=>{
 const fixture=executor(dockerInfo({SecurityOptions:['name=seccomp']}));
 const result=await probeSandboxReadiness({image},{execute:fixture.execute});
 assert.equal(result.ready,false);assert.equal(result.code,'rootless-required');assert.equal(fixture.calls.length,1);
});
test('readiness requires Linux and cgroup v2 resource control',async()=>{
 for(const info of [dockerInfo({OSType:'windows'}),dockerInfo({CgroupVersion:'1'}),dockerInfo({CgroupDriver:'none'})]){
  assert.equal((await probeSandboxReadiness({image},{execute:executor(info).execute})).ready,false);
 }
});
test('readiness accepts exact local digest without pulling and does not inherit credentials',async()=>{
 const fixture=executor(),result=await probeSandboxReadiness({image},{execute:fixture.execute});
 assert.equal(result.ready,true);assert.equal(result.imageId,id);assert.equal(result.rootless,true);
 assert.deepEqual(fixture.calls.map(c=>c.args),[['info','--format','{{json .}}'],['image','inspect',image]]);
 assert.equal(fixture.calls.some(c=>c.args.includes('pull')),false);
 for(const call of fixture.calls){assert.equal(call.options.timeout,5000);assert.equal(call.options.maxBuffer,65536);assert.equal(call.options.env.HOME,undefined);assert.equal(call.options.env.DOCKER_HOST,undefined);}
});
test('missing engine, malformed output, unpinned or missing/mismatched image fail closed',async()=>{
 assert.equal((await probeSandboxReadiness({image:'node:latest'},{execute:executor().execute})).code,'image-invalid');
 assert.equal((await probeSandboxReadiness({image},{execute:async()=>({code:null,spawnError:'ENOENT'})})).code,'engine-unavailable');
 assert.equal((await probeSandboxReadiness({image},{execute:async()=>({code:0,stdout:'broken'})})).code,'engine-info-invalid');
 for(const images of [[],[{Id:id,RepoDigests:['other@sha256:'+'a'.repeat(64)],Os:'linux'}],[{Id:id,RepoDigests:[image],Os:'windows'}]]){
  assert.equal((await probeSandboxReadiness({image},{execute:executor(dockerInfo(),images).execute})).code,'image-unverified');
 }
});
test('rootless Podman requires reported cpu memory and pids controllers',async()=>{
 const info={host:{os:'linux',security:{rootless:true},cgroupVersion:'v2',cgroupManager:'systemd',cgroupControllers:['cpu','memory','pids']}};
 assert.equal((await probeSandboxReadiness({image,engine:'podman'},{execute:executor(info).execute})).ready,true);
 info.host.cgroupControllers=['cpu'];
 assert.equal((await probeSandboxReadiness({image,engine:'podman'},{execute:executor(info).execute})).code,'resource-control-unverified');
 assert.equal((await probeSandboxReadiness({image,engine:'sh'},{execute:executor(info).execute})).code,'engine-invalid');
});
test('cancelled readiness performs no probe and does not expose private engine errors',async()=>{
 const controller=new AbortController();controller.abort();const fixture=executor();
 await assert.rejects(probeSandboxReadiness({image},{execute:fixture.execute,signal:controller.signal}),/cancelled/);assert.equal(fixture.calls.length,0);
 const result=await probeSandboxReadiness({image},{execute:async()=>({code:1,stderr:'secret remote daemon address'})});
 assert.equal(JSON.stringify(result).includes('secret'),false);
});

test('malformed resource metadata fails closed instead of throwing',async()=>{
 for(const Warnings of ['unexpected',{},[null]]){
  const result=await probeSandboxReadiness({image},{execute:executor(dockerInfo({Warnings})).execute});
  assert.equal(result.ready,false);assert.equal(result.code,'resource-control-unverified');
 }
 const info={host:{os:'linux',security:{rootless:true},cgroupVersion:'v2',cgroupManager:'systemd',cgroupControllers:'cpu memory pids'}};
 assert.equal((await probeSandboxReadiness({image,engine:'podman'},{execute:executor(info).execute})).ready,false);
});

test('sandbox config resolves only backend target configuration and defaults to docker',()=>{
 assert.equal(sandboxConfigForTarget('preskal',{}),undefined);
 const env={DATS_TEST_SANDBOX_IMAGE:image,DATS_TEST_SANDBOX_TEST_ENTRYPOINTS:JSON.stringify({preskal:['tests/run.cjs','tests/helper.js'],crypto:['test.py']})};
 assert.deepEqual(sandboxConfigForTarget('preskal',env),{image,engine:'docker',testEntrypoints:['tests/run.cjs','tests/helper.js']});
 assert.deepEqual(sandboxConfigForTarget('crypto',{...env,DATS_TEST_SANDBOX_ENGINE:'podman'}),{image,engine:'podman',testEntrypoints:['test.py']});
 assert.throws(()=>sandboxConfigForTarget('vps',env),/sandbox configuration/i);
 assert.throws(()=>sandboxConfigForTarget('unknown',{}),/sandbox configuration/i);
});

test('sandbox config rejects partial malformed oversized and unknown operator settings',()=>{
 const valid={DATS_TEST_SANDBOX_IMAGE:image,DATS_TEST_SANDBOX_TEST_ENTRYPOINTS:'{"preskal":["test.js"]}'};
 for(const env of [
  {DATS_TEST_SANDBOX_IMAGE:image},{DATS_TEST_SANDBOX_ENGINE:'docker'},
  {DATS_TEST_SANDBOX_TEST_ENTRYPOINTS:valid.DATS_TEST_SANDBOX_TEST_ENTRYPOINTS},
  {...valid,DATS_TEST_SANDBOX_IMAGE:'node:latest'},{...valid,DATS_TEST_SANDBOX_ENGINE:'sh'},
  {...valid,DATS_TEST_SANDBOX_TEST_ENTRYPOINTS:'bad'},
  ...['null','[]','{}','{"unknown":["test.js"]}','{"__proto__":["test.js"]}','{"preskal":[]}','{"preskal":"test.js"}'].map(value=>({...valid,DATS_TEST_SANDBOX_TEST_ENTRYPOINTS:value})),
  {...valid,DATS_TEST_SANDBOX_TEST_ENTRYPOINTS:JSON.stringify({preskal:Array.from({length:129},(_,i)=>`test${i}.js`)})},
  {...valid,DATS_TEST_SANDBOX_TEST_ENTRYPOINTS:' '.repeat(16385)}
 ])assert.throws(()=>sandboxConfigForTarget('preskal',env),/sandbox configuration/i);
});

test('sandbox config rejects traversal credentials ambiguous paths and duplicate entries',()=>{
 for(const file of ['../test.js','/test.js','tests\\run.js','tests//run.js','tests/./run.js','C:test.js','tests/.env','tests/.env.local','credentials/key.js','tests/api_token.js','tests/test.js.','tests/CON.js','tests/a\u0000.js']){
  assert.throws(()=>sandboxConfigForTarget('preskal',{DATS_TEST_SANDBOX_IMAGE:image,DATS_TEST_SANDBOX_TEST_ENTRYPOINTS:JSON.stringify({preskal:[file]})}),/sandbox configuration/i);
 }
 for(const files of [['test.js','test.js'],['Test.js','test.js']]){
  assert.throws(()=>sandboxConfigForTarget('preskal',{DATS_TEST_SANDBOX_IMAGE:image,DATS_TEST_SANDBOX_TEST_ENTRYPOINTS:JSON.stringify({preskal:files})}),/sandbox configuration/i);
 }
});
