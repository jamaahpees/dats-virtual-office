'use strict';
// Backend-only probes. Never pulls an image or starts repository code.
const {execFile}=require('node:child_process');
const IMAGE=/^[a-z0-9][a-z0-9./:_-]*@sha256:[a-f0-9]{64}$/;
const SANDBOX_TARGETS=new Set(['preskal','vps','forex','crypto','store']);
const UNSAFE_PATH=/^(?:\.git|\.env(?:\..*)?|node_modules|vendor|target|dist|build|logs?|runtime|sessions?|data|backups?|coverage|__pycache__|\.venv|venv|\.ssh|\.hermes|.*(?:credential|secret|private[_-]?key|access[_-]?key|token|password).*)$/i;
function sandboxConfigForTarget(target,env=process.env){
 const invalid=()=>{throw Error('Invalid backend sandbox configuration');};
 if(!SANDBOX_TARGETS.has(target))invalid();
 const image=env.DATS_TEST_SANDBOX_IMAGE,engine=env.DATS_TEST_SANDBOX_ENGINE,raw=env.DATS_TEST_SANDBOX_TEST_ENTRYPOINTS;
 if(!image&&!engine&&!raw)return undefined;
 if(typeof image!=='string'||!IMAGE.test(image)||engine!==undefined&&engine!==''&&!['docker','podman'].includes(engine)||typeof raw!=='string'||!raw||Buffer.byteLength(raw)>16384)invalid();
 let entries;try{entries=JSON.parse(raw);}catch{invalid();}
 if(!entries||typeof entries!=='object'||Array.isArray(entries)||!Object.keys(entries).length)invalid();
 for(const [key,files] of Object.entries(entries)){
  if(!SANDBOX_TARGETS.has(key)||!Array.isArray(files)||!files.length||files.length>128)invalid();
  const seen=new Set();
  for(const file of files){
   if(typeof file!=='string'||!file||file.length>240||file.includes('\\')||file.includes(':')||/[\x00-\x1f\x7f]/.test(file))invalid();
   const parts=file.split('/');
   if(parts.some(part=>!part||part==='.'||part==='..'||UNSAFE_PATH.test(part)||/[. ]$/.test(part)||/^(?:con|prn|aux|nul|com\d|lpt\d)(?:\.|$)/i.test(part)))invalid();
   const normalized=file.toLowerCase();if(seen.has(normalized))invalid();seen.add(normalized);
  }
 }
 if(!Object.hasOwn(entries,target))invalid();
 return {image,engine:engine||'docker',testEntrypoints:[...entries[target]]};
}
function cleanEnvironment(){return process.platform==='win32'?{SystemRoot:process.env.SystemRoot||'C:\\Windows'}:{};}
function executeBounded(executable,args,options={}){
 return new Promise(resolve=>execFile(executable,args,{timeout:5000,maxBuffer:65536,windowsHide:true,env:cleanEnvironment(),...options},(error,stdout,stderr)=>resolve({
  code:!error?0:typeof error.code==='number'?error.code:null,stdout:String(stdout||''),stderr:String(stderr||''),
  spawnError:typeof error?.code==='string'?error.code:null,timedOut:!!error?.killed,aborted:error?.name==='AbortError',outputLimited:error?.code==='ERR_CHILD_PROCESS_STDIO_MAXBUFFER'
 })));
}
async function probeSandboxReadiness(config={},options={}){
 if(options.signal?.aborted)throw Error('Development task cancelled');
 const engine=config.engine||'docker';
 const blocked=code=>({ready:false,code,engine:['docker','podman'].includes(engine)?engine:null,rootless:false,network:false,readyToDeploy:false});
 if(!['docker','podman'].includes(engine))return blocked('engine-invalid');
 if(typeof config.image!=='string'||!IMAGE.test(config.image))return blocked('image-invalid');
 const execute=options.execute||executeBounded,probeOptions={timeout:5000,maxBuffer:65536,windowsHide:true,env:cleanEnvironment(),signal:options.signal};
 let infoResult;
 try{infoResult=await execute(engine,['info','--format','{{json .}}'],probeOptions);}catch{return blocked('engine-unavailable');}
 if(options.signal?.aborted)throw Error('Development task cancelled');
 if(infoResult.code!==0||infoResult.outputLimited)return blocked('engine-unavailable');
 let info;try{info=JSON.parse(infoResult.stdout);}catch{return blocked('engine-info-invalid');}
 if(!info||typeof info!=='object')return blocked('engine-info-invalid');
 const rootless=engine==='docker'?Array.isArray(info.SecurityOptions)&&info.SecurityOptions.some(v=>typeof v==='string'&&/(?:^|,)name=rootless(?:,|$)/.test(v)):info.host?.security?.rootless===true;
 if(!rootless)return blocked('rootless-required');
 const linux=engine==='docker'?info.OSType==='linux':info.host?.os==='linux';
 if(!linux)return blocked('linux-required');
 const cgroups=engine==='docker'?String(info.CgroupVersion)==='2'&&info.CgroupDriver==='systemd':info.host?.cgroupVersion==='v2'&&info.host?.cgroupManager==='systemd'&&Array.isArray(info.host?.cgroupControllers)&&['cpu','memory','pids'].every(v=>info.host.cgroupControllers.includes(v));
 const warnings=info.Warnings??[];
 if(!cgroups||!Array.isArray(warnings)||warnings.some(v=>typeof v!=='string'||/no (?:memory|cpu|pids)|not support.*(?:memory|cpu|pids)/i.test(v)))return blocked('resource-control-unverified');
 let imageResult;
 try{imageResult=await execute(engine,['image','inspect',config.image],probeOptions);}catch{return blocked('image-unverified');}
 if(options.signal?.aborted)throw Error('Development task cancelled');
 if(imageResult.code!==0||imageResult.outputLimited)return blocked('image-unverified');
 let images;try{images=JSON.parse(imageResult.stdout);}catch{return blocked('image-unverified');}
 const image=Array.isArray(images)&&images.length===1?images[0]:null;
 if(!image||image.Os!=='linux'||!/^sha256:[a-f0-9]{64}$/.test(image.Id)||!Array.isArray(image.RepoDigests)||!image.RepoDigests.includes(config.image))return blocked('image-unverified');
 return {ready:true,code:'ready',engine,rootless:true,cgroupVersion:2,image:config.image,imageId:image.Id,network:false,readyToDeploy:false};
}
module.exports={IMAGE,cleanEnvironment,executeBounded,probeSandboxReadiness,sandboxConfigForTarget};
