'use strict';
const path=require('node:path'),{spawnSync}=require('node:child_process');
const root=path.resolve(__dirname,'..');
for(const file of ['office-core.test.cjs','ceo-coordinator.test.cjs','oracle-delegation.test.cjs','exterior-office.test.cjs','render-quality.test.cjs','command-ui.test.cjs','noc-relay.test.cjs','noc-ui.test.cjs','router-advisor.test.cjs','hermes-workers.test.cjs','development-fixer.test.cjs','orchestration-ui.test.cjs','office-orchestrator.test.cjs','office-api.test.cjs','office-live-ui.test.cjs','vps-observer.test.cjs','auth-gate.test.cjs','github-pr.test.cjs']){
 const result=spawnSync(process.execPath,[path.join(root,'tests',file)],{cwd:root,stdio:'inherit'});
 if(result.status!==0){if(result.error)console.error(result.error.message);process.exit(result.status||1);}
}
console.log('PASS all DATS Office tests');
