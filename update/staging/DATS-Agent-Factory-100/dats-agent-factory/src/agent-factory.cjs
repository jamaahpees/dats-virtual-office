'use strict';
// Offline reference only. actor must be supplied by trusted server auth,
// never copied from a model response or HTTP request body.
const { createHash } = require('node:crypto');
const copy = x => structuredClone(x);
const digest = x => createHash('sha256').update(JSON.stringify(x)).digest('hex');
const requireRole = (actor, roles) => {
  if (!roles.includes(actor)) throw new Error('forbidden');
};
const editable = ['displayName', 'mission', 'instructions', 'deliverables', 'modelPreset'];

class AgentFactory {
  constructor(catalog, policy) {
    this.catalog = copy(catalog);
    this.policy = copy(policy);
    this.agents = new Map();
    this.audit = [];
  }
  event(action, id, actor) {
    this.audit.push({ action, id, actor, at: new Date().toISOString() });
  }
  get(id) {
    if (!this.agents.has(id)) throw new Error('unknown-agent');
    return copy(this.agents.get(id));
  }
  save(agent, action, actor) {
    agent.revision++;
    this.agents.set(agent.id, copy(agent));
    this.event(action, agent.id, actor);
    return copy(agent);
  }
  create(templateId, id, actor = 'ceo') {
    requireRole(actor, ['ceo', 'commander']);
    if (!/^[a-z][a-z0-9-]{1,63}$/.test(id)) throw new Error('invalid-id');
    if (this.agents.has(id)) throw new Error('duplicate-id');
    const template = this.catalog.agents.find(a => a.id === templateId);
    if (!template || !this.policy.policies[templateId]) throw new Error('unknown-template');
    const spec = { ...copy(template), id, profileName: `dats-${id}` };
    // Dependency IDs require resolution against real DATS registry at integration.
    const candidate = { version: 1, spec, digest: digest(spec), evaluation: null };
    return this.save({ id, templateId, revision: 0, lifecycle: 'draft',
      activeVersion: null, nextVersion: 2, candidate,
      versions: [], tasks: [] }, 'create-draft', actor);
  }
  propose(id, patch, expectedRevision, actor = 'ceo') {
    requireRole(actor, ['ceo', 'commander']);
    const agent = this.get(id);
    if (agent.revision !== expectedRevision) throw new Error('revision-conflict');
    if (agent.lifecycle === 'retired') throw new Error('retired');
    if (!patch || Array.isArray(patch) || typeof patch !== 'object' || !Object.keys(patch).length) throw new Error('empty-patch');
    if (Object.keys(patch).some(k => !editable.includes(k))) throw new Error('protected-field');
    const base = agent.candidate?.spec || agent.versions.find(v => v.version === agent.activeVersion)?.spec;
    const spec = { ...copy(base), ...copy(patch) };
    for (const key of ['displayName','mission','instructions','modelPreset']) {
      if (typeof spec[key] !== 'string' || !spec[key].trim() || spec[key].length > 16000) throw new Error('invalid-spec');
    }
    if (!Array.isArray(spec.deliverables) || !spec.deliverables.length || spec.deliverables.length > 20 || spec.deliverables.some(v => typeof v !== 'string' || !v.trim() || v.length > 2000)) throw new Error('invalid-deliverables');
    if (!this.policy.policies[agent.templateId].allowedPresets.includes(spec.modelPreset)) throw new Error('preset-denied');
    // Capabilities, template, dependencies and profile are never changed by this path.
    agent.candidate = { version: agent.nextVersion++, spec, digest: digest(spec), evaluation: null };
    return this.save(agent, 'propose-candidate', actor);
  }
  evaluate(id, report, actor) {
    requireRole(actor, ['backend']);
    const agent = this.get(id);
    if (!agent.candidate || report.digest !== agent.candidate.digest) throw new Error('candidate-mismatch');
    if (!['sandbox','fixture'].includes(report.evidenceType) || typeof report.suiteId !== 'string' || !report.suiteId || typeof report.passed !== 'boolean') throw new Error('invalid-evaluation');
    agent.candidate.evaluation = copy(report);
    return this.save(agent, 'evaluate-candidate', actor);
  }
  activate(id, expectedDigest, actor) {
    requireRole(actor, ['commander']);
    const agent = this.get(id), candidate = agent.candidate;
    if (agent.lifecycle === 'retired') throw new Error('retired');
    if (agent.tasks.length) throw new Error('agent-busy');
    if (!candidate || candidate.digest !== expectedDigest) throw new Error('candidate-mismatch');
    if (!candidate.evaluation?.passed) throw new Error('evaluation-required');
    // Activation here means local reference-registry activation ONLY.
    agent.versions.push(copy(candidate));
    agent.activeVersion = candidate.version;
    agent.candidate = null;
    agent.lifecycle = 'active';
    return this.save(agent, 'activate-reference', actor);
  }
  startTask(id, taskId, actor) {
    requireRole(actor, ['backend']);
    const agent = this.get(id);
    if (typeof taskId !== 'string' || !taskId.trim()) throw new Error('invalid-task');
    if (agent.lifecycle !== 'active') throw new Error('not-active');
    const all = [...this.agents.values()];
    if (all.some(a => a.tasks.some(t => t.id === taskId))) throw new Error('duplicate-task');
    if (all.reduce((n,a) => n+a.tasks.length,0) >= this.policy.maxWorkers) throw new Error('global-worker-limit');
    if (agent.tasks.length >= this.policy.maxWorkersPerProfile) throw new Error('profile-busy');
    agent.tasks.push({ id: taskId, version: agent.activeVersion });
    return this.save(agent, 'start-task-reference', actor);
  }
  finishTask(id, taskId, actor) {
    requireRole(actor, ['backend']);
    const agent = this.get(id);
    if (!agent.tasks.some(t => t.id === taskId)) throw new Error('unknown-task');
    agent.tasks = agent.tasks.filter(t => t.id !== taskId);
    if (agent.lifecycle === 'draining' && !agent.tasks.length) agent.lifecycle = 'disabled';
    return this.save(agent, 'finish-task-reference', actor);
  }
  disable(id, actor) {
    requireRole(actor, ['commander']);
    const agent = this.get(id);
    if (agent.templateId === 'ceo') throw new Error('ceo-protected');
    if (agent.lifecycle === 'retired') throw new Error('retired');
    agent.lifecycle = agent.tasks.length ? 'draining' : 'disabled';
    return this.save(agent, 'disable', actor);
  }
  retire(id, actor) {
    requireRole(actor, ['commander']);
    const agent = this.get(id);
    if (agent.templateId === 'ceo') throw new Error('ceo-protected');
    if (agent.tasks.length) throw new Error('agent-busy');
    if (agent.lifecycle !== 'disabled' && agent.lifecycle !== 'draft') throw new Error('disable-first');
    const dependent = [...this.agents.values()].find(a => a.id !== id && ['active','draining'].includes(a.lifecycle) && a.versions.find(v=>v.version===a.activeVersion)?.spec.dependencies.includes(id));
    if (dependent) throw new Error('active-dependent');
    agent.lifecycle = 'retired';
    return this.save(agent, 'retire-preserve-history', actor);
  }
  restoreVersion(id, version, expectedRevision, actor = 'ceo') {
    requireRole(actor, ['ceo','commander']);
    const agent = this.get(id);
    if (agent.revision !== expectedRevision) throw new Error('revision-conflict');
    if (agent.lifecycle === 'retired') throw new Error('retired');
    const previous = agent.versions.find(v => v.version === version);
    if (!previous) throw new Error('unknown-version');
    // Rollback is a new candidate requiring a fresh evaluation/activation.
    agent.candidate = { version: agent.nextVersion++, spec: copy(previous.spec), digest: previous.digest, evaluation: null };
    return this.save(agent, 'restore-candidate', actor);
  }
}
module.exports = { AgentFactory, digest };
