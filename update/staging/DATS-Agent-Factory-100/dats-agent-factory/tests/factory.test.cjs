'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const { AgentFactory } = require('../src/agent-factory.cjs');
const catalog = require('../config/catalog.json'), policy = require('../config/policy.json');
const fresh = () => new AgentFactory(catalog, policy);
function activate(f, id, template = 'social-media-manager') {
  let a = f.create(template, id);
  f.evaluate(id, { digest: a.candidate.digest, passed: true, suiteId: 'fixture-regression', evidenceType: 'fixture' }, 'backend');
  return f.activate(id, a.candidate.digest, 'commander');
}
test('catalog has 100 unique profiles, all supported policies and preserved existing IDs', () => {
  assert.equal(catalog.agents.length, 100);
  assert.equal(new Set(catalog.agents.map(a=>a.id)).size, 100);
  assert.equal(catalog.agents.filter(a=>a.origin==='readme-existing').length,15);
  assert.equal(catalog.agents.filter(a=>a.origin==='proposed-new').length,85);
  for (const a of catalog.agents) {
    assert.equal(a.profileName, `dats-${a.id}`);
    assert.deepEqual(a.capabilities, policy.policies[a.id].allowedCapabilities);
    assert.ok(policy.policies[a.id].allowedPresets.includes(a.modelPreset));
  }
});
test('CEO can create and improve draft but cannot activate it', () => {
  const f=fresh(); let a=f.create('social-media-manager','social-brand');
  a=f.propose(a.id,{instructions:'Draft content for the brand only.'},a.revision);
  assert.equal(a.lifecycle,'draft');
  assert.throws(()=>f.activate(a.id,a.candidate.digest,'ceo'),/forbidden/);
});
test('CEO cannot grant tools, change profile, dependencies or policy', () => {
  const f=fresh(), a=f.create('social-media-manager','social-brand');
  for (const patch of [{capabilities:['shell']},{profileName:'dats-ceo'},{dependencies:[]},{templateId:'ceo'}]) {
    assert.throws(()=>f.propose(a.id,patch,a.revision),/protected-field/);
  }
});
test('reject stale revision, invalid spec, unsupported preset, duplicate ID and unknown template', () => {
  const f=fresh(), a=f.create('social-media-manager','social-brand');
  assert.throws(()=>f.propose(a.id,{mission:'X'},0),/revision-conflict/);
  assert.throws(()=>f.propose(a.id,{mission:''},a.revision),/invalid-spec/);
  assert.throws(()=>f.propose(a.id,{modelPreset:'dashboard-ceo-oracle'},a.revision),/preset-denied/);
  assert.throws(()=>f.create('social-media-manager','social-brand'),/duplicate-id/);
  assert.throws(()=>f.create('fake','new-agent'),/unknown-template/);
});
test('activation requires evaluated exact candidate; model cannot attest evaluation', () => {
  const f=fresh(); let a=f.create('social-media-manager','social-brand');
  const old=a.candidate.digest;
  assert.throws(()=>f.activate(a.id,old,'commander'),/evaluation-required/);
  assert.throws(()=>f.evaluate(a.id,{digest:old,passed:true},'ceo'),/forbidden/);
  a=f.propose(a.id,{mission:'New scope for draft content.'},a.revision);
  assert.throws(()=>f.evaluate(a.id,{digest:old,passed:true},'backend'),/candidate-mismatch/);
  assert.throws(()=>f.activate(a.id,old,'commander'),/candidate-mismatch/);
});
test('candidate work preserves active version until approved and idle', () => {
  const f=fresh(); let a=activate(f,'social-brand');
  f.startTask(a.id,'task-1','backend'); a=f.get(a.id);
  a=f.propose(a.id,{mission:'Improved content scope.'},a.revision);
  assert.equal(a.activeVersion,1);
  f.evaluate(a.id,{digest:a.candidate.digest,passed:true,suiteId:'regression',evidenceType:'fixture'},'backend');
  assert.throws(()=>f.activate(a.id,a.candidate.digest,'commander'),/agent-busy/);
  f.finishTask(a.id,'task-1','backend');
  a=f.activate(a.id,a.candidate.digest,'commander');
  assert.equal(a.activeVersion,2);
});
test('global three-worker limit, one worker per profile, duplicate task protection', () => {
  const f=fresh(); for(const id of ['aa','bb','cc','dd']) activate(f,id);
  f.startTask('aa','t1','backend');
  assert.throws(()=>f.startTask('aa','t2','backend'),/profile-busy/);
  assert.throws(()=>f.startTask('bb','t1','backend'),/duplicate-task/);
  f.startTask('bb','t2','backend'); f.startTask('cc','t3','backend');
  assert.throws(()=>f.startTask('dd','t4','backend'),/global-worker-limit/);
});
test('disable drains work, refuses new tasks and preserves history after retirement', () => {
  const f=fresh(); activate(f,'social-brand');
  f.startTask('social-brand','t1','backend');
  assert.equal(f.disable('social-brand','commander').lifecycle,'draining');
  assert.throws(()=>f.startTask('social-brand','t2','backend'),/not-active/);
  assert.throws(()=>f.retire('social-brand','commander'),/agent-busy/);
  assert.equal(f.finishTask('social-brand','t1','backend').lifecycle,'disabled');
  const a=f.retire('social-brand','commander');
  assert.equal(a.lifecycle,'retired'); assert.equal(a.versions.length,1);
  assert.throws(()=>f.propose(a.id,{mission:'Revive'},a.revision),/retired/);
});
test('CEO cannot be disabled or retired', () => {
  const f=fresh(); f.create('ceo','ceo');
  assert.throws(()=>f.disable('ceo','commander'),/ceo-protected/);
  assert.throws(()=>f.retire('ceo','commander'),/ceo-protected/);
});
test('rollback is fresh candidate requiring new evaluation; snapshots are detached', () => {
  const f=fresh(); let a=activate(f,'social-brand');
  const previousInstructions=a.versions[0].spec.instructions;
  a.versions[0].spec.instructions='external mutation';
  assert.equal(f.get(a.id).versions[0].spec.instructions,previousInstructions);
  a=f.restoreVersion(a.id,1,a.revision);
  assert.equal(a.candidate.evaluation,null);
  assert.throws(()=>f.activate(a.id,a.candidate.digest,'commander'),/evaluation-required/);
});
