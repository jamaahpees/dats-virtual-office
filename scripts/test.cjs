'use strict';
const path=require('node:path'),{spawnSync}=require('node:child_process');
const root=path.resolve(__dirname,'..');
const python=process.env.HERMES_PYTHON||(process.platform==='win32'?'python':'python3');
{
 const files=['hermes-policy-store.test.cjs','hermes-decision-ledger.test.cjs','hermes-artifact-store.test.cjs','hermes-control-api.test.cjs','hermes-control-extensions.test.cjs','hermes-server-control.test.cjs','hermes-budget-router.test.cjs','hermes-release-gates.test.cjs','hermes-data-connector.test.cjs','hermes-quant-validation.test.cjs','hermes-dependency-provisioning.test.cjs'];
 const result=spawnSync(process.execPath,['--test',...files.map(file=>path.join(root,'tests',file))],{cwd:root,stdio:'inherit'});
 if(result.status!==0)process.exit(result.status||1);
}
for(const file of ['hermes-capabilities.test.py','hermes-contracts.test.py','hermes-lan.test.py','hermes-skill-bundle.test.py','hermes-skill-install.test.py']){
 const result=spawnSync(python,['-B','-X','utf8',path.join(root,'tests',file)],{cwd:root,stdio:'inherit',windowsHide:true});
 if(result.status!==0)process.exit(result.status||1);
}
{
 const result=spawnSync(process.execPath,['--test',path.join(root,'tests/hermes-native-api.test.cjs'),path.join(root,'tests/hermes-native-advisory.test.cjs'),path.join(root,'tests/native-advisory-security.test.cjs'),path.join(root,'tests/native-discussion-ui.test.cjs'),path.join(root,'tests/native-events.test.cjs'),path.join(root,'tests/native-event-http.test.cjs')],{cwd:root,stdio:'inherit'});
 if(result.status!==0)process.exit(result.status||1);
}
{
 const files=['hermes-native-chat.test.cjs','hermes-profile-registry.test.cjs','hermes-development-readiness.test.cjs','native-chat-http.test.cjs','native-chat-ui.test.cjs','vps-knowledge.test.cjs'];
 const result=spawnSync(process.execPath,['--test',...files.map(file=>path.join(root,'tests',file))],{cwd:root,stdio:'inherit'});
 if(result.status!==0)process.exit(result.status||1);
}
const executorTests=spawnSync(python,['-X','utf8',path.join(root,'tests/truenas-executor.test.py')],{cwd:root,stdio:'inherit',windowsHide:true});
if(executorTests.status!==0){if(executorTests.error)console.error(executorTests.error.message);process.exit(executorTests.status||1);}
const privateEnvTests=spawnSync(python,['-X','utf8','-m','unittest','tests.test_ct105_private_env','-v'],{cwd:root,stdio:'inherit',windowsHide:true});
if(privateEnvTests.status!==0){if(privateEnvTests.error)console.error(privateEnvTests.error.message);process.exit(privateEnvTests.status||1);}
const factoryAdapterTests=spawnSync(python,['-X','utf8',path.join(root,'tests/factory-adapter.test.py')],{cwd:root,stdio:'inherit',windowsHide:true});
if(factoryAdapterTests.status!==0){if(factoryAdapterTests.error)console.error(factoryAdapterTests.error.message);process.exit(factoryAdapterTests.status||1);}
for(const file of ['truenas-repair.test.cjs','repair-oracle.test.cjs','camera-controls.test.cjs','glb-assets.test.cjs']){
 const result=spawnSync(process.execPath,[path.join(root,'tests',file)],{cwd:root,stdio:'inherit'});
 if(result.status!==0)process.exit(result.status||1);
}
for(const file of ['office-core.test.cjs','ceo-coordinator.test.cjs','oracle-delegation.test.cjs','exterior-office.test.cjs','render-quality.test.cjs','command-ui.test.cjs','ceo-discussion-ui.test.cjs','crypto-subdashboard.test.cjs','crypto-relay.test.cjs','dev-server-network.test.cjs','noc-relay.test.cjs','noc-ui.test.cjs','router-advisor.test.cjs','hermes-workers.test.cjs','hermes-chat.test.cjs','office-chat.test.cjs','development-fixer.test.cjs','orchestration-ui.test.cjs','office-orchestrator.test.cjs','office-api.test.cjs','office-live-ui.test.cjs','vps-observer.test.cjs','auth-gate.test.cjs','github-pr.test.cjs','factory-reset.test.cjs','factory-governance.test.cjs','factory-progression.test.cjs','factory-backend.test.cjs','factory-api.test.cjs','factory-integration.test.cjs','factory-ui.test.cjs','mosque-assets.test.cjs','prayer-office.test.cjs','prayer-schedule.test.cjs','equran-prayer.test.cjs','office-integrations.test.cjs','audio-player.test.cjs','office-visual-controls.test.cjs','office-visual-actions.test.cjs','office-layout-menu.test.cjs','visual-events.test.cjs','office-layout.test.cjs','scene-layout.test.cjs']){
 const result=spawnSync(process.execPath,[path.join(root,'tests',file)],{cwd:root,stdio:'inherit'});
 if(result.status!==0){if(result.error)console.error(result.error.message);process.exit(result.status||1);}
}
console.log('PASS all DATS Office tests');
