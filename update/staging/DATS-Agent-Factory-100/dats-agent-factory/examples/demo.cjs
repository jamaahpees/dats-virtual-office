'use strict';
const { AgentFactory } = require('../src/agent-factory.cjs');
const factory = new AgentFactory(require('../config/catalog.json'), require('../config/policy.json'));
let agent = factory.create('social-media-manager', 'social-kaliman', 'ceo');
agent = factory.propose(agent.id, {
  displayName: 'Social Media PT Kaliman Karya',
  instructions: 'Rencanakan konten portofolio konstruksi. Pisahkan fakta proyek, draft dan usulan. Siapkan brief ke copywriter/designer. Publikasi hanya melalui task publisher yang memiliki izin.'
}, agent.revision, 'ceo');
agent = factory.evaluate(agent.id, { digest: agent.candidate.digest, passed: true, suiteId: 'demo-fixture-only', evidenceType: 'fixture' }, 'backend');
agent = factory.activate(agent.id, agent.candidate.digest, 'commander');
factory.startTask(agent.id, 'demo-calendar-001', 'backend');
factory.disable(agent.id, 'commander');
factory.finishTask(agent.id, 'demo-calendar-001', 'backend');
console.log(JSON.stringify({ warning: 'SIMULASI LOKAL. Tidak memanggil Hermes, tidak posting, bukan evidence live.', agent: factory.get(agent.id), events: factory.audit }, null, 2));
