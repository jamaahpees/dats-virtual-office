'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),os=require('node:os'),path=require('node:path');
const {AgentFactory}=require('../scripts/agent-factory.cjs');
const {system}=require('../scripts/factory-worker.cjs');
const setup=t=>{const directory=fs.mkdtempSync(path.join(os.tmpdir(),'dats-reset-'));t.after(()=>fs.rmSync(directory,{recursive:true,force:true}));return new AgentFactory({directory});};
test('new package supplies 100 command contracts; CEO escalates to Commander',t=>{
 const f=setup(t);for(const p of f.snapshot().catalog){assert.equal(p.contract.templateVersion,'1.1.0');assert.equal(p.contract.commandChain.cannotReviewOwnOutput,true);assert.deepEqual(p.contract.authorization.effectiveActions,[]);assert.deepEqual(p.allowedTools,[]);assert.equal(p.contract.escalation.target,p.id==='ceo'?'commander':'ceo');}
 assert.match(system(f.profile('ceo'),'chat'),/Escalate to Commander/);assert.match(system(f.profile('preskal'),'chat'),/Escalate to CEO/);
});
test('reset creates named staff from templates, archives old instances and retains history',t=>{
 const f=setup(t),old=f.get('ceo');let custom=f.create({templateId:'backend-engineer',id:'custom-engineer'});
 const before=fs.readFileSync(f.file,'utf8');const result=f.resetToPackage();
 assert.equal(result.changed,true);assert.equal(fs.readFileSync(result.backup,'utf8'),before);
 assert.equal(f.snapshot().employees.length,30);assert.equal(f.get(custom.id).lifecycle,'archived');assert.equal(f.get(custom.id).candidate.version,1);
 const ceo=f.get('ceo');assert.equal(ceo.versions.length,old.versions.length+1);assert.equal(ceo.activeVersion,2);assert.equal(ceo.runtimeStatus,'unverified');assert.deepEqual(ceo.versions[0].spec,old.versions[0].spec);
 assert.equal(f.get('preskal').lifecycle,'archived');assert.equal(f.get('emp-preskal-1').templateId,'preskal');assert.equal(f.profile('emp-preskal-1').label,f.template('preskal').displayName);assert.equal(f.profiles().length,15);assert.equal(f.snapshot().catalog.length,100);
 const restored=new AgentFactory({directory:f.directory});assert.equal(restored.get('ceo').activeVersion,2);assert.equal(restored.resetToPackage().changed,false);
});

test('Commander names a new template-based draft without changing the Soul or permissions',t=>{
 const f=setup(t),a=f.create({templateId:'backend-engineer',id:'budi',displayName:'Budi API'});
 assert.equal(a.candidate.spec.displayName,'Budi API');assert.equal(a.candidate.spec.soul,f.template('backend-engineer').soul);assert.equal(a.lifecycle,'draft');assert.deepEqual(a.candidate.contract.authorization.effectiveActions,[]);
 assert.throws(()=>f.create({templateId:'backend-engineer',id:'bad-name',displayName:' '}),/invalid-displayName/);
});

test('archive lifecycle and version contract survive reload; standby never activates during reset',t=>{
 const f=setup(t),a=f.get('preskal');f.disable(a.id,{expectedRevision:a.revision});f.resetToPackage();assert.equal(f.get('emp-preskal-1').lifecycle,'disabled');
 const restored=new AgentFactory({directory:f.directory});assert.equal(restored.get('preskal').lifecycle,'archived');assert.equal(restored.get('emp-preskal-1').lifecycle,'disabled');
});
test('busy or forged reset cannot change persisted state',t=>{
 const f=setup(t);f.startTask('preskal','still-running');const before=fs.readFileSync(f.file,'utf8');
 assert.throws(()=>f.resetToPackage(),/busy/);assert.equal(fs.readFileSync(f.file,'utf8'),before);
 f.finishTask('preskal','still-running');assert.throws(()=>f.resetToPackage({actor:'ceo'}),/invalid-reset/);
});
test('profile version keeps its own immutable contract when the catalog changes',t=>{
 const f=setup(t),before=f.profile('preskal').contract;
 f.template('preskal').contract.guards.deny.push('invented.future.action');
 assert.deepEqual(f.profile('preskal').contract,before);
 let a=f.get('preskal');a=f.propose(a.id,{expectedRevision:a.revision,patch:{mission:'Versi berikutnya'}});assert.deepEqual(a.candidate.contract,before);
});
