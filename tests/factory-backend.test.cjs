'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),os=require('node:os'),path=require('node:path');
const {AgentFactory}=require('../scripts/agent-factory.cjs');
const directory=fs.mkdtempSync(path.join(os.tmpdir(),'dats-factory-'));
try {
 const f=new AgentFactory({directory});
 assert.equal(f.snapshot().catalog.length,100);assert.equal(f.snapshot().employees.length,15);
 for(const t of f.snapshot().catalog){assert(t.soul);assert(t.contract.scope.inputsRequired.length);assert.deepEqual(t.allowedTools,[]);assert(t.contract.guards.deny.includes('trade.live'));}
 let a=f.create({templateId:'backend-engineer',id:'api-engineer'});
 assert.equal(a.lifecycle,'draft');assert.throws(()=>f.activate(a.id,{expectedRevision:a.revision,digest:a.candidate.digest}),/evaluation/);
 assert.throws(()=>f.propose(a.id,{expectedRevision:a.revision,patch:{allowedTools:['shell']}}),/protected/);
 assert.throws(()=>f.propose(a.id,{expectedRevision:a.revision,patch:{guards:{}}}),/protected/);
 a=f.evaluate(a.id,{expectedRevision:a.revision});assert.equal(a.candidate.evaluation.evidenceType,'fixture');
 a=f.activate(a.id,{expectedRevision:a.revision,digest:a.candidate.digest});assert.equal(a.lifecycle,'active');assert.equal(a.runtimeStatus,'unverified');
 assert.equal(f.profile(a.id).combo,'dashboard-high');
 f.startTask(a.id,'task-1');a=f.get(a.id);assert.throws(()=>f.propose(a.id,{expectedRevision:a.revision-1,patch:{mission:'new'}}),/revision/);
 a=f.disable(a.id,{expectedRevision:a.revision});assert.equal(a.lifecycle,'draining');assert.throws(()=>f.archive(a.id,{expectedRevision:a.revision}),/busy/);
 f.finishTask(a.id,'task-1');a=f.get(a.id);assert.equal(a.lifecycle,'disabled');
 a=f.enable(a.id,{expectedRevision:a.revision});a=f.propose(a.id,{expectedRevision:a.revision,patch:{soul:'Persona revisi; guard backend tetap berlaku.',modelPreset:'dashboard-medium'}});
 assert.equal(f.profile(a.id).combo,'dashboard-high');assert.throws(()=>f.activate(a.id,{expectedRevision:a.revision,digest:a.candidate.digest,actor:'ceo'}),/commander/);
 a=f.evaluate(a.id,{expectedRevision:a.revision});a=f.activate(a.id,{expectedRevision:a.revision,digest:a.candidate.digest});assert.equal(f.profile(a.id).combo,'dashboard-medium');
 a=f.restore(a.id,{expectedRevision:a.revision,version:1});assert.equal(a.candidate.spec.modelPreset,'dashboard-high');assert.equal(a.candidate.evaluation,null);
 a=f.disable(a.id,{expectedRevision:a.revision});a=f.archive(a.id,{expectedRevision:a.revision});assert.equal(a.lifecycle,'archived');assert.equal(a.versions.length,2);
 const g=new AgentFactory({directory});assert.equal(g.get(a.id).lifecycle,'archived');assert.equal(g.snapshot().catalog.length,100);
 assert.throws(()=>g.create({templateId:'backend-engineer',id:'../escape'}),/id/);
 assert.throws(()=>g.create({templateId:'backend-engineer',id:'ceo'}),/duplicate/);
 console.log('factory backend lifecycle, persistence, security and catalog passed');
}finally{fs.rmSync(directory,{recursive:true,force:true});}
