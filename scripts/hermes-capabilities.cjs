'use strict';
// Explicit maintenance command. Opening DATS never runs this probe.
const path=require('node:path'),{spawnSync}=require('node:child_process');
if(process.argv.slice(2).join(' ')!=='--live'){
 console.error('Usage: node scripts/hermes-capabilities.cjs --live (read-only, configured pinned SSH)');
 process.exitCode=2;
}else{
 try{process.loadEnvFile(path.resolve(__dirname,'../.env.local'));}catch(error){if(error.code!=='ENOENT')throw error;}
 const result=spawnSync(process.env.HERMES_PYTHON||(process.platform==='win32'?'python':'python3'),['-B','-X','utf8',path.join(__dirname,'hermes-capability-ssh.py'),'--live'],{windowsHide:true,encoding:'utf8',timeout:40000,maxBuffer:65536});
 if(result.status===0){process.stdout.write(result.stdout);}else{
  console.error('Hermes capability probe unavailable; no model call or remote mutation requested.');
  process.exitCode=1;
 }
}
