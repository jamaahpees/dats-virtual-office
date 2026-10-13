'use strict';
const fs=require('node:fs'),path=require('node:path'),{spawnSync}=require('node:child_process');
const root=path.resolve(__dirname,'..');
const common=['dist/app.js','dist/office-core.js','scripts/dev-server.cjs','scripts/check.cjs','scripts/test.cjs','tests/office-core.test.cjs','tests/ceo-coordinator.test.cjs','tests/exterior-office.test.cjs','tests/render-quality.test.cjs','tests/command-ui.test.cjs','tests/ceo-discussion-ui.test.cjs'];
const modules=['dist/viewer.js','dist/assets/base.js','dist/assets/office.js','dist/assets/statues.js','dist/assets/quality.js','dist/assets/office-layout.js','dist/assets/scene-layout.js','dist/assets/mosque.js'];
common.push('scripts/truenas-repair.cjs','tests/truenas-repair.test.cjs','tests/repair-oracle.test.cjs','tests/orchestration-ui.test.cjs');
common.push('dist/noc.js','dist/router.js','dist/orchestration.js','scripts/office-orchestrator.cjs','scripts/office-planner.cjs','scripts/hermes-workers.cjs','scripts/development-fixer.cjs','scripts/auth-gate.cjs','scripts/github-pr.cjs','scripts/noc-relay.cjs','scripts/hermes-ceo.cjs','scripts/router-advisor.cjs','scripts/crypto-relay.cjs','tests/crypto-relay.test.cjs','tests/noc-relay.test.cjs','tests/noc-ui.test.cjs','tests/router-advisor.test.cjs');
common.push('scripts/agent-factory.cjs','scripts/factory-progression.cjs','scripts/factory-governance.cjs','scripts/reset-agent-factory.cjs','scripts/factory-worker.cjs','dist/factory-ui.js','tests/factory-reset.test.cjs','tests/factory-progression.test.cjs');
for(const file of [...common,...modules]){
 const result=spawnSync(process.execPath,modules.includes(file)?['--input-type=module','--check']:['--check',file],{cwd:root,encoding:'utf8',input:modules.includes(file)?fs.readFileSync(path.join(root,file),'utf8'):undefined});
 if(result.status!==0){console.error('FAIL '+file+'\n'+(result.stderr||result.error?.message||''));process.exit(1);}
}
for(const file of ['package.json','package-lock.json','dist/assets/office-config.json','dist/assets/manifest.base.json','config/agent-profiles.json','config/vps-targets.json'])JSON.parse(fs.readFileSync(path.join(root,file),'utf8'));
console.log('PASS JavaScript syntax and JSON configuration');
