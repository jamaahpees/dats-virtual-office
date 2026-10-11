'use strict';
const path=require('node:path'),{spawnSync}=require('node:child_process');
const root=path.resolve(__dirname,'..');
for(const file of ['office-core.test.cjs','ceo-coordinator.test.cjs','exterior-office.test.cjs','render-quality.test.cjs','command-ui.test.cjs']){
 const result=spawnSync(process.execPath,[path.join(root,'tests',file)],{cwd:root,stdio:'inherit'});
 if(result.status!==0){if(result.error)console.error(result.error.message);process.exit(result.status||1);}
}
console.log('PASS all DATS Office tests');
