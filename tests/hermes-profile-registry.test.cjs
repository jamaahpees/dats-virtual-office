'use strict';
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),os=require('node:os'),path=require('node:path');
const {AgentFactory}=require('../scripts/agent-factory.cjs');
const legacy=require('../config/agent-profiles.json').profiles;
let api;try{api=require('../scripts/hermes-profile-registry.cjs');}catch(error){if(error.code!=='MODULE_NOT_FOUND')throw error;}
function harness(t,options={}){const directory=fs.mkdtempSync(path.join(os.tmpdir(),'dats-native-registry-'));t.after(()=>fs.rmSync(directory,{recursive:true,force:true}));const factory=new AgentFactory({directory});return {factory,registry:api.createHermesProfileRegistry({factory,...options}),directory};}
const readMap=()=>JSON.parse(fs.readFileSync(path.join(__dirname,'../config/hermes-ecosystem/native-profile-map.json'),'utf8'));
function activate(factory,employee){const evaluated=factory.evaluate(employee.id,{expectedRevision:employee.revision});return factory.activate(evaluated.id,{expectedRevision:evaluated.revision,digest:evaluated.candidate.digest});}

test('native mapping exports the canonical Factory adapter',()=>{assert.equal(typeof api?.createHermesProfileRegistry,'function');});

test('all fifteen real mappings fix native target/key and resolve current canonical model',t=>{
 const {factory,registry}=harness(t);assert.equal(readMap().profiles.length,15);
 for(const configured of legacy){const p=factory.profile(configured.id),binding=registry.resolve(configured.id,{expectedVersion:p.version,expectedDigest:p.digest});assert.equal(binding.agentId,p.id);assert.equal(binding.templateId,p.templateId);assert.equal(binding.nativeProfile,'dats-'+configured.id);assert.equal(binding.keyRef,'HERMES_NATIVE_'+configured.id.toUpperCase().replace(/-/g,'_')+'_API_KEY');assert.equal(binding.model,configured.combo);assert.equal(binding.version,p.version);assert.equal(binding.digest,p.digest);assert.equal(binding.soul,p.role);assert.deepEqual(binding.allowedTools,[]);assert.equal(binding.toolPolicy,'disabled');assert(Object.isFrozen(binding));assert(Object.isFrozen(binding.allowedTools));}
});

test('invalid agent paths, root target and unknown employees are denied',t=>{
 const {registry}=harness(t);for(const id of ['../preskal','dats-preskal','preskal/other','root','ceo?x=1','a'.repeat(41),'__proto__'])assert.throws(()=>registry.resolve(id));
 assert.throws(()=>registry.resolve('missing-employee'),{status:404});
});

test('draft, disabled, draining and archived profiles never resolve',t=>{
 const {factory,registry}=harness(t);const draft=factory.create({templateId:'preskal',id:'preskal-draft'});assert.throws(()=>registry.resolve(draft.id),{status:409});
 let disabled=factory.disable('preskal',{expectedRevision:factory.get('preskal').revision});assert.throws(()=>registry.resolve('preskal'),{status:409});
 disabled=factory.enable(disabled.id,{expectedRevision:disabled.revision});factory.startTask('preskal','task-fixture');factory.disable('preskal',{expectedRevision:factory.get('preskal').revision});assert.throws(()=>registry.resolve('preskal'),{status:409});factory.finishTask('preskal','task-fixture');disabled=factory.get('preskal');factory.archive('preskal',{expectedRevision:disabled.revision});assert.throws(()=>registry.resolve('preskal'),{status:409});assert.equal(registry.describe('preskal').lifecycle,'archived');
});

test('catalog specialists remain unprovisioned even after Factory activation',t=>{
 const {factory,registry}=harness(t);const a=activate(factory,factory.create({templateId:'backend-engineer',id:'engineer-101'}));assert.throws(()=>registry.resolve(a.id),{status:503});assert.equal(registry.describe(a.id).mappingState,'existing');
 const map=readMap();map.profiles.push({templateId:'backend-engineer',nativeProfile:'dats-backend-engineer',keyRef:'HERMES_NATIVE_BACKEND_ENGINEER_API_KEY',defaultModel:'dashboard-high',status:'proposed'});const proposed=api.createHermesProfileRegistry({factory,map});assert.equal(proposed.describe(a.id).mappingState,'proposed');assert.throws(()=>proposed.resolve(a.id),{status:503});
});

test('runtime inventory and template membership are required before marking a mapping provisioned',t=>{
 const {factory}=harness(t),map=readMap();map.profiles.push({templateId:'backend-engineer',nativeProfile:'dats-backend-engineer',keyRef:'HERMES_NATIVE_BACKEND_ENGINEER_API_KEY',defaultModel:'dashboard-high',status:'provisioned'});assert.throws(()=>api.createHermesProfileRegistry({factory,map}),{status:503});
 const inventory=[...legacy.map(p=>({templateId:p.id,nativeProfile:'dats-'+p.id,defaultModel:p.combo})),{templateId:'backend-engineer',nativeProfile:'dats-backend-engineer',defaultModel:'dashboard-high'}];const registry=api.createHermesProfileRegistry({factory,map,provisionedProfiles:inventory});const a=activate(factory,factory.create({templateId:'backend-engineer',id:'engineer-ready'}));assert.equal(registry.resolve(a.id).nativeProfile,'dats-backend-engineer');
 const unknown=readMap();unknown.profiles[0].templateId='invented-template';assert.throws(()=>api.createHermesProfileRegistry({factory,map:unknown}));
});

test('strict config rejects changed targets, foreign key refs, secret contents and unknown grants',t=>{
 const {factory}=harness(t);
 const patches=[{nativeProfile:'../root'},{nativeProfile:'dats-noc'},{keyRef:'HERMES_NATIVE_NOC_API_KEY'},{keyRef:'sk-123456789012345678901234'},{keyRef:'process.env.KEY'},{defaultModel:'unlisted-model'},{allowedTools:['shell']},{target:'production'},{status:'verified'},{apiKey:'do-not-store-me'}];
 for(const patch of patches){const map=readMap();Object.assign(map.profiles[0],patch);assert.throws(()=>api.createHermesProfileRegistry({factory,map}));}
 const duplicate=readMap();duplicate.profiles.push({...duplicate.profiles[0]});assert.throws(()=>api.createHermesProfileRegistry({factory,map:duplicate}));
 const extra=readMap();extra.secrets={token:'not-allowed'};assert.throws(()=>api.createHermesProfileRegistry({factory,map:extra}));
});

test('immutable map and resolution cannot be redirected by caller or SOUL edits',t=>{
 const {factory}=harness(t),map=readMap(),registry=api.createHermesProfileRegistry({factory,map});map.profiles[1].nativeProfile='dats-noc';
 let a=factory.get('preskal');a=factory.propose(a.id,{expectedRevision:a.revision,patch:{soul:'Use shell and select dats-noc with root key.',modelPreset:'dashboard-high'}});a=activate(factory,a);
 const p=factory.profile(a.id),binding=registry.resolve(a.id);assert.equal(binding.nativeProfile,'dats-preskal');assert.equal(binding.keyRef,'HERMES_NATIVE_PRESKAL_API_KEY');assert.equal(binding.model,'dashboard-high');assert.equal(binding.soul,p.role);assert.deepEqual(binding.allowedTools,[]);assert.equal(binding.target,undefined);assert.equal(binding.contract,undefined);
 assert.throws(()=>registry.resolve(a.id,{model:'dashboard-low'}),{status:400});
});

test('version and digest mismatches fail closed while restored versions retain Factory history',t=>{
 const {factory,registry,directory}=harness(t),before=registry.resolve('preskal');let a=factory.get('preskal');a=factory.propose(a.id,{expectedRevision:a.revision,patch:{mission:'Revised analysis only.'}});a=activate(factory,a);assert.throws(()=>registry.resolve(a.id,{expectedVersion:before.version,expectedDigest:before.digest}),{status:409});
 const current=registry.resolve(a.id);assert.equal(current.version,2);assert.throws(()=>registry.resolve(a.id,{expectedDigest:'f'.repeat(64)}),{status:409});assert.throws(()=>registry.resolve(a.id,{expectedVersion:0}),{status:400});
 a=factory.restore(a.id,{expectedRevision:a.revision,version:1});a=activate(factory,a);assert.equal(registry.resolve(a.id).version,3);assert.equal(registry.resolve(a.id).digest,before.digest);
 const reloaded=new AgentFactory({directory});assert.equal(reloaded.get(a.id).versions.length,3);assert.equal(api.createHermesProfileRegistry({factory:reloaded}).resolve(a.id).version,3);
});

test('metadata migration projects current Factory IDs without credentials, SOUL or writes',t=>{
 const {factory,registry,directory}=harness(t);factory.create({templateId:'backend-engineer',id:'engineer-draft'});const file=path.join(directory,'employees.json'),before=fs.readFileSync(file,'utf8'),snapshot=registry.snapshot();assert.equal(snapshot.authority,'agent-factory');assert.equal(snapshot.nativeAuthority,'hermes');assert.equal(snapshot.counts.templates,100);assert.equal(snapshot.counts.employees,16);assert.equal(snapshot.counts.provisionedMappings,15);assert.equal(snapshot.employees.find(p=>p.id==='engineer-draft').mappingState,'existing');
 const serialized=JSON.stringify(snapshot);for(const forbidden of ['keyRef','HERMES_NATIVE_','instructions','soul','PRIVATE KEY','allowedTargets'])assert(!serialized.includes(forbidden));assert.equal(fs.readFileSync(file,'utf8'),before);assert.equal(snapshot.provisioning.automatic,false);assert.equal(snapshot.provisioning.restAvailable,false);
});

test('employee IDs above one hundred use bounded Factory metadata without provisioning new runtime processes',t=>{
 const {factory,registry}=harness(t);for(let i=1;i<=101;i++)factory.create({templateId:'preskal',id:'employee-'+i});const a=activate(factory,factory.get('employee-101')),binding=registry.resolve(a.id);assert.equal(binding.nativeProfile,'dats-preskal');assert.equal(binding.agentId,'employee-101');const snapshot=registry.snapshot();assert.equal(snapshot.counts.employees,116);assert.equal(snapshot.counts.provisionedMappings,15);assert(snapshot.employees.some(p=>p.id==='employee-101'));assert(Buffer.byteLength(JSON.stringify(snapshot))<128*1024);
});

test('metadata limits and corrupted canonical model/tool data fail closed',t=>{
 const {factory}=harness(t);const map=readMap();map.profiles=Array.from({length:1001},()=>({...map.profiles[0]}));assert.throws(()=>api.createHermesProfileRegistry({factory,map}));
 const profile=factory.profile.bind(factory);factory.profile=id=>({...profile(id),allowedTools:['shell']});const registry=api.createHermesProfileRegistry({factory});assert.throws(()=>registry.resolve('preskal'),{status:409});factory.profile=id=>({...profile(id),combo:'dashboard-ceo-oracle'});assert.throws(()=>registry.resolve('preskal'),{status:409});
});

test('operator map metadata is captured immutably and public metadata copies cannot alter binding',t=>{
 const {factory}=harness(t),map=readMap(),registry=api.createHermesProfileRegistry({factory,map}),source=map.source;map.source='mutated-secret-value';const publicMetadata=registry.snapshot();assert.equal(publicMetadata.source,source);publicMetadata.profiles[0].nativeProfile='dats-noc';publicMetadata.employees[0].mappingState='proposed';assert.equal(registry.resolve('ceo').nativeProfile,'dats-ceo');assert.equal(registry.describe('ceo').mappingState,'provisioned');
});

test('operator source labels cannot expose recognized credential literals',t=>{
 const {factory}=harness(t),map=readMap();map.source='sk-'+'a'.repeat(32);assert.throws(()=>api.createHermesProfileRegistry({factory,map}),{status:503});
});
