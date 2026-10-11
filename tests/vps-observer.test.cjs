'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const {spawnSync}=require('node:child_process');
const {normalizeEvidence,cleanOutput}=require('../scripts/vps-observer.cjs');

function stripSecrets(text){
 return cleanOutput(text);
}

test('evidence normalizer marks active service only when systemctl says active',()=>{
 const evidence=normalizeEvidence('preskal',null,{checks:[
  {kind:'service',runner:'systemctl',code:0,output:'active\n',unit:'nginx',args:['systemctl','is-active','nginx']},
  {kind:'service',runner:'systemctl',code:3,output:'inactive\n',unit:'pm2-root',args:['systemctl','is-active','pm2-root']},
  {kind:'service',runner:'docker',code:0,output:'true\n',container:'9router',args:['docker','inspect','--format','{{.State.Running}}','9router']},
  {kind:'service',runner:'zfs',code:0,output:'tank 10G 20G ONLINE',dataset:'tank',args:['zfs','list','-H','tank']}
 ]});
 assert.equal(evidence[0].verified,true);
 assert.equal(evidence[1].verified,false);
 assert.equal(evidence[2].verified,true);
 assert.equal(evidence[3].verified,true);
});

test('evidence normalizer verifies tcp dependencies from ss output',()=>{
 const evidence=normalizeEvidence('router',null,{checks:[
  {kind:'dependencies',runner:'tcp',port:20128,listening:true,host:'127.0.0.1'},
  {kind:'dependencies',runner:'tcp',port:22999,listening:false,host:'127.0.0.1'}
 ]});
 assert.equal(evidence[0].verified,true);
 assert.equal(evidence[1].verified,false);
});

test('evidence normalizer detects errors and strips secret lines from logs',()=>{
 const raw='INFO start\nERROR something failed\npassword=hunter2-secret\ntoken=[REDACTED]';
 const evidence=normalizeEvidence('preskal',null,{checks:[
  {kind:'errors',runner:'journalctl',code:0,output:raw,unit:'nginx',args:['journalctl','-u','nginx','-n','200']}
 ]});
 assert.equal(evidence[0].verified,false);
 assert.ok(evidence[0].logExcerpt.length<=600);
 assert.ok(!evidence[0].logExcerpt.includes('hunter2-secret'));
 assert.ok(!evidence[0].logExcerpt.includes('token=[REDACTED]'));
});

test('observer returns null without configured credentials',async()=>{
 const observer=require('../scripts/vps-observer.cjs');
 delete process.env.DATS_VPS_PRESKAL_KEY;
 delete process.env.DATS_VPS_PRESKAL_KEY_PASSWORD;
 const result=await observer.observeVps('preskal');
 assert.equal(result,null);
});

test('observer payload rejects unknown fields before connecting',()=>{
 const result=spawnSync(process.env.HERMES_PYTHON||'python',['-X','utf8','scripts/vps-observer-ssh.py'],{
  input:JSON.stringify({host:'100.74.78.52',user:'root',authEnv:'DATS_VPS_PRESKAL_KEY',hostKeyEnv:'X',checks:[],extra:'evil'}),
  encoding:'utf8',timeout:5000,windowsHide:true
 });
 assert.equal(result.status,1);
 const body=JSON.parse(result.stdout);
 assert.equal(body.error,'VPS observation failed');
});
