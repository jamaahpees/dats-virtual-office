'use strict';
const fs=require('node:fs'),path=require('node:path'),{spawnSync}=require('node:child_process');
const root=path.resolve(__dirname,'..');
const common=['dist/app.js','dist/office-core.js','scripts/dev-server.cjs','scripts/check.cjs','scripts/test.cjs','tests/office-core.test.cjs','tests/ceo-coordinator.test.cjs','tests/exterior-office.test.cjs','tests/render-quality.test.cjs','tests/command-ui.test.cjs'];
const modules=['dist/viewer.js','dist/assets/base.js','dist/assets/office.js','dist/assets/statues.js','dist/assets/quality.js'];
for(const file of [...common,...modules]){
 const result=spawnSync(process.execPath,modules.includes(file)?['--input-type=module','--check']:['--check',file],{cwd:root,encoding:'utf8',input:modules.includes(file)?fs.readFileSync(path.join(root,file),'utf8'):undefined});
 if(result.status!==0){console.error('FAIL '+file+'\n'+(result.stderr||result.error?.message||''));process.exit(1);}
}
for(const file of ['package.json','package-lock.json','dist/assets/office-config.json','dist/assets/manifest.base.json'])JSON.parse(fs.readFileSync(path.join(root,file),'utf8'));
console.log('PASS JavaScript syntax and JSON configuration');
