'use strict';
const PYTHON=process.env.HERMES_PYTHON||(process.platform==='win32'?'python':'python3');
const {spawn}=require('node:child_process');
const path=require('node:path');
const config=require('../config/vps-targets.json');

const SENSITIVE=/password|secret|key|token|auth|bearer/i;

function cleanOutput(text){
 return String(text||'')
  .split('\n')
  .filter(line=>!SENSITIVE.test(line))
  .slice(-30)
  .join('\n')
  .slice(0,2048);
}

function normalizeEvidence(targetKey,targetSpec,rawResults){
 const evidence=[];
 if(!rawResults||!Array.isArray(rawResults.checks))return evidence;

 for(const check of rawResults.checks){
  const raw=String(check.output||'');
  const readable=check.code===0&&check.truncated!==true&&raw.trim().length>0;
  if(check.kind==='service'){
   const running=readable&&(check.runner==='systemctl'?raw.trim()==='active':
                 check.runner==='docker'?raw.trim()==='true':
                 check.runner==='zfs'?!/FAULTED|UNAVAIL/i.test(raw):false);
   evidence.push({
    type:'service',
    target:targetKey,
    name:check.unit||check.container||check.dataset||check.runner,
    verified:running,
    detail:cleanOutput(raw).trim().slice(0,160)
   });
  } else if(check.kind==='errors'){
   const text=cleanOutput(check.output);
   // Classify the original text before redacting secret-bearing lines.
   const hasError=/\b(?:ERR|error|fatal|exception|panic)\b|fail/i.test(raw);
   const logWindowRead=check.code===0&&check.truncated!==true;
   const status=!logWindowRead?'unknown':hasError?'unhealthy':'healthy';
   const reason=status==='unknown'?(check.truncated===true?'truncated':'read_failed'):hasError?'recent_error':'no_recent_errors';
   evidence.push({
    type:'errors',
    target:targetKey,
    name:check.unit||check.container||'logs',
    verified:status==='healthy',
    status,
    reason,
    logExcerpt:text.slice(0,600)
   });
  } else if(check.kind==='dependencies'){
   const verified=check.runner==='tcp'?check.listening===true:readable;
   evidence.push({
    type:'dependencies',
    target:targetKey,
    port:check.port,
    verified,
    detail:verified?'Listening':'Not listening'
   });
  }
 }
 return evidence;
}

function observeVps(targetKey,options={}){
 const targetSpec=config.targets[targetKey];
 if(!targetSpec||targetSpec.transport!=='ssh')return Promise.resolve(null);

 const host=process.env[targetSpec.hostEnv]||targetSpec.hostDefault;
 const authEnv=targetSpec.authEnv;
 const hostKeyEnv=targetSpec.hostKeyEnv;

 // If no credentials are configured for this target, return null to fall back gracefully.
 const hasCredential=Boolean(process.env[authEnv]||process.env[authEnv+'_PASSWORD']);
 if(!hasCredential){
  return Promise.resolve(null);
 }

 const payload={
  host,
  user:targetSpec.user||'root',
  authEnv,
  hostKeyEnv,
  checks:targetSpec.checks
 };

 return new Promise(resolve=>{
  const child=spawn(
   PYTHON,
   ['-X','utf8',path.join(__dirname,'vps-observer-ssh.py')],
   {windowsHide:true,stdio:['pipe','pipe','pipe']}
  );

  let done=false;
  const chunks=[];let size=0;
  const timer=setTimeout(()=>{
   if(done)return;
   done=true;
   child.kill();
   resolve(null);
  },30000);

  if(options.signal){
   options.signal.addEventListener('abort',()=>{
    if(done)return;
    done=true;
    clearTimeout(timer);
    child.kill();
    resolve(null);
   },{once:true});
  }

  child.stdout.on('data',chunk=>{
   size+=chunk.length;
   if(size>160000&&!done){done=true;clearTimeout(timer);child.kill();resolve(null);return;}
   if(!done)chunks.push(chunk);
  });
  child.stderr.resume();
  child.stdin.on('error',()=>{});
  child.on('error',()=>{
   if(done)return;
   done=true;
   clearTimeout(timer);
   resolve(null);
  });

  child.on('close',code=>{
   if(done)return;
   done=true;
   clearTimeout(timer);
   if(code!==0)return resolve(null);
   try{
    const raw=JSON.parse(Buffer.concat(chunks).toString('utf8'));
    resolve(normalizeEvidence(targetKey,targetSpec,raw));
   }catch{
    resolve(null);
   }
  });

  child.stdin.end(JSON.stringify(payload));
 });
}


function configuredObserveTargets(){
 return Object.keys(config.targets).filter(key=>{
  const spec=config.targets[key];
  if(!spec||spec.transport!=='ssh')return false;
  return Boolean(process.env[spec.authEnv]||process.env[spec.authEnv+'_PASSWORD']);
 });
}

module.exports={observeVps,normalizeEvidence,cleanOutput,configuredObserveTargets};
