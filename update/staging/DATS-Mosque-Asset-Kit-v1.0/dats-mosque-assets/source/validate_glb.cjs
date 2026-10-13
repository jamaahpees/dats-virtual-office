// Install npm package gltf-validator before use. Run: node source/validate_glb.cjs
const fs=require('fs'),path=require('path'),validator=require('gltf-validator');
const root=path.resolve(__dirname,'..');
async function main(){
  const manifest=JSON.parse(fs.readFileSync(path.join(root,'config/asset-manifest.json'),'utf8'));
  const files=[...manifest.models,...manifest.modules].map(x=>x.file);
  const checks=[];
  for(const file of files){const result=await validator.validateBytes(new Uint8Array(fs.readFileSync(path.join(root,file))),{uri:file,maxIssues:100});checks.push({file,errors:result.issues.numErrors,warnings:result.issues.numWarnings,infos:result.issues.numInfos,messages:result.issues.messages});}
  const report={validator:validator.version(),files:checks,passed:checks.every(x=>x.errors===0)};
  fs.writeFileSync(path.join(root,'docs/GLTF-VALIDATION.json'),JSON.stringify(report,null,2)+'\n');
  console.log(JSON.stringify({files:checks.length,errors:checks.reduce((n,x)=>n+x.errors,0),warnings:checks.reduce((n,x)=>n+x.warnings,0),passed:report.passed}));
  if(!report.passed)process.exitCode=1;
}main().catch(e=>{console.error(e);process.exitCode=1;});
