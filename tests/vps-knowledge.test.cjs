'use strict';
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {buildPlannerSystem,validatePlan,invokePlanner}=require('../scripts/office-planner.cjs');
const inventoryFile=path.join(__dirname,'..','config','vps-inventory.json');

test('VPS knowledge keeps Tailscale hosts unique and treats status as last-known only',()=>{
 assert.ok(fs.existsSync(inventoryFile),'sanitized VPS inventory is missing');
 const inventory=JSON.parse(fs.readFileSync(inventoryFile,'utf8'));
 const hosts=inventory.nodes.map(node=>node.tailscaleIPv4).filter(Boolean);
 assert.equal(new Set(hosts).size,hosts.length);
 assert.ok(inventory.nodes.some(node=>node.id==='ct101'&&node.tailscaleIPv4==='100.112.195.84'));
 assert.ok(inventory.nodes.find(node=>node.id==='ct101').workloads.includes('9router'));
 assert.ok(inventory.nodes.find(node=>node.id==='ct101').workloads.includes('10router'));
 assert.ok(inventory.nodes.every(node=>['last-known-documentation','repository-operations-documentation'].includes(node.statusBasis)));
 assert.equal(JSON.stringify(inventory).match(/"(?:password|token|secret|privateKey|hostKey|authEnv)"\s*:/i),null);
});

test('CEO planning context contains safe VPS facts and warns that documentation is not live evidence',()=>{
 const system=buildPlannerSystem('Cek CT101',require('../config/agent-profiles.json').profiles);
 assert.match(system,/100\.112\.195\.84/);
 assert.match(system,/9router/);assert.match(system,/10router/);
 assert.match(system,/bukan bukti status live/i);
 assert.doesNotMatch(system,/1@241223|I4\+;|private-key/i);
});

test('CEO planner delegates inference to the Hermes Oracle combo before validating the proposed plan',async()=>{
 let received;
 const result=await invokePlanner({prompt:'preskal aman',profiles:require('../config/agent-profiles.json').profiles},{modelInvoke:async request=>{
  received=request;
  return {model:'dashboard-ceo-oracle',combo:'dashboard-ceo-oracle',tools_enabled:false,text:JSON.stringify({reply:'Usulan pemeriksaan PresKal.',steps:[{skill:'application_health',params:{target:'preskal'},depends:[]}]})};
 }});
 assert.equal(received.combo,'dashboard-ceo-oracle');assert.match(received.system,/engine Hermes/i);assert.equal(received.base,undefined);
 assert.equal(result.steps[0].skill,'application_health');assert.equal(result.model,'dashboard-ceo-oracle');
});

test('Oracle routes vague router cleanup to a read-only storage audit first',()=>{
 const plan=validatePlan({reply:'Saya akan audit storage CT101 untuk 9router dan 10router terlebih dahulu; belum menghapus file.',steps:[
  {skill:'storage_audit',params:{target:'router'},depends:[]}
 ]});
 assert.equal(plan.steps[0].skill,'storage_audit');
 assert.deepEqual(plan.steps[0].params,{target:'router'});
 assert.throws(()=>validatePlan({reply:'Hapus semua cache.',steps:[
  {skill:'storage_cleanup',params:{target:'router',path:'/app/data'},depends:[]}
 ]}));
});

test('VPS inventory source is documentation only; credentials and status never become runtime auth',()=>{
 assert.ok(fs.existsSync(inventoryFile),'sanitized VPS inventory is missing');
 const source=fs.readFileSync(inventoryFile,'utf8');
 assert.match(source,/vps_manajemen\\\\data_vps_detail/);
 assert.doesNotMatch(source,/authEnv|hostKey|password|token|secret|private.?key/i);
});
