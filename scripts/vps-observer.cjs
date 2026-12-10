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
  if(check.kind==='storage'){
   if(check.runner==='disk'){
    const row=raw.trim().split(/\r?\n/).slice(1).find(Boolean)?.trim().split(/\s+/)||[];
    const values=row.length===4&&row.every((value,index)=>index<3?/^\d+$/.test(value):/^\d{1,3}%$/.test(value));
    evidence.push({type:'storage-host',target:targetKey,verified:readable&&values===true,...(values?{sizeBytes:Number(row[0]),usedBytes:Number(row[1]),availableBytes:Number(row[2]),usePercent:Number(row[3].slice(0,-1))}:{})});
   }else if(check.runner==='docker-df'){
    const rows=raw.trim().split(/\r?\n/).filter(Boolean).map(line=>line.split('|'));
    const parsed=rows.map(parts=>({type:parts[0],total:Number(parts[1]),active:Number(parts[2]),size:/^[\d.]+(?:B|kB|MB|GB|TB)$/.test(parts[3]||'')?parts[3]:null,reclaimable:/^[\d.]+(?:B|kB|MB|GB|TB)(?: \([\d.]+%\))?$/.test(parts[4]||'')?parts[4]:null}));
    const required=['Images','Containers','Local Volumes','Build Cache'];
    const valid=parsed.length===required.length&&required.every(type=>parsed.some(row=>row.type===type&&Number.isInteger(row.total)&&row.total>=0&&Number.isInteger(row.active)&&row.active>=0&&row.size&&row.reclaimable));
    evidence.push({type:'docker-storage',target:targetKey,verified:readable&&valid, ...(valid?{categories:parsed}:{})});
   }else if(check.runner==='docker-size'){
    const [running,rw,root,mountText]=raw.trim().split('|');
    const volumeMap={ '9router':'9router-data','10router':'10router-data' };
    const volumes=String(mountText||'').split(';').filter(Boolean).map(entry=>{
     const match=/^(volume|bind)=([A-Za-z0-9_.-]{1,100})@([A-Za-z0-9_./-]{1,160})$/.exec(entry);
     return match?{type:match[1],name:match[2],destination:match[3]}:null;
    });
    const valid=volumeMap[check.container]&&(running==='true'||running==='false')&&/^\d+$/.test(rw||'')&&/^\d+$/.test(root||'')&&volumes.length>0&&volumes.every(Boolean);
    evidence.push({type:'container-storage',target:targetKey,container:check.container,verified:readable&&valid===true,...(valid?{running:running==='true',readWriteBytes:Number(rw),rootFsBytes:Number(root),mounts:volumes,expectedVolume:volumeMap[check.container],expectedVolumeMounted:volumes.some(v=>v.type==='volume'&&v.name===volumeMap[check.container])}:{})});
   }
   continue;
  }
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

 const checks=targetSpec.checks.filter(check=>options.scope==='storage_audit'?check.kind==='storage':check.kind!=='storage');
 if(!checks.length)return Promise.resolve(null);
 const payload={
  host,
  user:targetSpec.user||'root',
  authEnv,
  hostKeyEnv,
  checks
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
