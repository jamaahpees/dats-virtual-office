'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const {spawnSync}=require('node:child_process');
const {normalizeEvidence,cleanOutput}=require('../scripts/vps-observer.cjs');
const targets=require('../config/vps-targets.json').targets;
const agents=require('../config/agent-profiles.json');

function stripSecrets(text){
 return cleanOutput(text);
}

test('TrueNAS observation targets both Docker tunnels and the Tailnet endpoint',()=>{
 const checks=targets.truenas.checks;
 assert.ok(checks.some(c=>c.kind==='service'&&c.runner==='docker'&&c.container==='ix-nextcloud-nextcloud-1'));
 for(const container of ['dats-nas-truenas-root-tunnel','dats-docker-trunas-tunnel']){
  assert.ok(checks.some(c=>c.kind==='service'&&c.runner==='docker'&&c.container===container));
  assert.ok(checks.some(c=>c.kind==='errors'&&c.runner==='docker-logs'&&c.container===container));
 }
 assert.ok(checks.some(c=>c.kind==='errors'&&c.runner==='docker-logs'&&c.container==='ix-nextcloud-nextcloud-1'));
 assert.ok(!checks.some(c=>c.runner==='systemctl'&&c.unit==='cloudflared'));
 assert.ok(!checks.some(c=>c.runner==='systemctl'&&c.unit==='nextcloud'));
 assert.equal(agents.healthTargets.truenas.url,'http://100.64.84.58:30027/status.php');
});

test('CT101 storage audit checks only the root filesystem and the two registered Router containers',()=>{
 const checks=targets.router.checks;
 assert.ok(checks.some(c=>c.kind==='storage'&&c.runner==='disk'&&c.mount==='/'));
 assert.ok(checks.some(c=>c.kind==='storage'&&c.runner==='docker-df'));
 for(const container of ['9router','10router'])assert.ok(checks.some(c=>c.kind==='storage'&&c.runner==='docker-size'&&c.container===container));
 assert.ok(checks.every(c=>!['9router-data','10router-data'].includes(c.dataset)));
});

test('storage evidence parses only bounded numeric and mount metadata, never raw command output',()=>{
 const evidence=normalizeEvidence('router',null,{checks:[
  {kind:'storage',runner:'disk',code:0,output:'SIZE USED AVAIL USE%\n1000 700 300 70%\n'},
  {kind:'storage',runner:'docker-df',code:0,output:'Images|4|4|8.2GB|1.1GB (13%)\nContainers|2|2|200MB|0B (0%)\nLocal Volumes|2|2|18GB|0B (0%)\nBuild Cache|0|0|0B|0B\n'},
  {kind:'storage',runner:'docker-size',container:'9router',code:0,output:'true|1024|2048|volume=9router-data@/data\n'},
  {kind:'storage',runner:'docker-size',container:'10router',code:0,output:'true|4096|8192|volume=10router-data@/data\n'}
 ]});
 assert.equal(evidence.filter(e=>e.type==='storage-host').length,1);
 assert.equal(evidence.find(e=>e.type==='storage-host').availableBytes,300);
 assert.equal(evidence.filter(e=>e.type==='container-storage').length,2);
 assert.deepEqual(evidence.filter(e=>e.type==='container-storage').map(e=>e.expectedVolume),['9router-data','10router-data']);
 assert.ok(evidence.every(e=>!Object.hasOwn(e,'raw')&&!JSON.stringify(e).includes('1000 700')));
});

test('healthy Nextcloud does not mask either stopped tunnel',()=>{
 const evidence=normalizeEvidence('truenas',targets.truenas,{checks:[
  {kind:'service',runner:'docker',container:'ix-nextcloud-nextcloud-1',code:0,output:'true\n'},
  {kind:'service',runner:'docker',container:'dats-nas-truenas-root-tunnel',code:0,output:'true\n'},
  {kind:'service',runner:'docker',container:'dats-docker-trunas-tunnel',code:1,output:'false\n'}
 ]});
 assert.deepEqual(evidence.map(item=>item.verified),[true,true,false]);
});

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

test('secret-bearing errors remain failures after redaction',()=>{
 const [item]=normalizeEvidence('truenas',null,{checks:[{kind:'errors',runner:'docker-logs',container:'tunnel',code:0,output:'ERROR token=private-value authentication failed'}]});
 assert.equal(item.verified,false);
 assert.ok(!item.logExcerpt.includes('private-value'));
});

test('log evidence distinguishes confirmed errors from incomplete observations',()=>{
 const [healthy]=normalizeEvidence('truenas',null,{checks:[{kind:'errors',runner:'docker-logs',container:'tunnel',code:0,output:'INFO connected'}]});
 const [failed]=normalizeEvidence('truenas',null,{checks:[{kind:'errors',runner:'docker-logs',container:'tunnel',code:0,output:'ERROR connection failed'}]});
 const [unknown]=normalizeEvidence('truenas',null,{checks:[{kind:'errors',runner:'docker-logs',container:'tunnel',code:-1,output:'INFO connected',truncated:true}]});
 const [quiet]=normalizeEvidence('truenas',null,{checks:[{kind:'errors',runner:'docker-logs',container:'tunnel',code:0,output:''}]});
 assert.equal(healthy.status,'healthy');
 assert.equal(failed.status,'unhealthy');
 assert.equal(unknown.status,'unknown');
 assert.equal(unknown.reason,'truncated');
 assert.equal(unknown.verified,false);
 assert.equal(quiet.status,'healthy');
 assert.equal(quiet.reason,'no_recent_errors');
 assert.equal(quiet.verified,true);
});

test('unreadable and truncated logs stay unknown',()=>{
 for(const check of [{code:1,output:'INFO running'},{code:0,output:'INFO running',truncated:true}]){
  const [item]=normalizeEvidence('truenas',null,{checks:[{kind:'errors',runner:'docker-logs',...check}]});
  assert.equal(item.verified,false);
  assert.equal(item.status,'unknown');
 }
});

test('service details redact credentials',()=>{
 const [item]=normalizeEvidence('truenas',null,{checks:[{kind:'service',runner:'docker',code:1,output:'ERROR token=private-value'}]});
 assert.equal(item.verified,false);
 assert.ok(!item.detail.includes('private-value'));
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
