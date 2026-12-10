'use strict';
// AgentFactory owns employee/SOUL/version state. This adapter only binds trusted native profiles.
const legacy=require('../config/agent-profiles.json').profiles;
const policy=require('../config/agent-factory/policy.json');
const defaultMap=require('../config/hermes-ecosystem/native-profile-map.json');
const {ID,COMBOS}=require('./agent-factory.cjs');
const LIMITS=Object.freeze({mappings:1000,templates:1000,employees:300,mapBytes:262144,metadataBytes:131072,bindingBytes:65536});
const LIFECYCLES=new Set(['draft','active','disabled','draining','archived']);
const record=x=>x&&typeof x==='object'&&!Array.isArray(x)&&[Object.prototype,null].includes(Object.getPrototypeOf(x));
const exact=(value,fields)=>record(value)&&Object.keys(value).sort().join(',')===fields.slice().sort().join(',');
const fail=(message,status=503)=>{throw Object.assign(Error(message),{status});};
const freeze=value=>{for(const child of Object.values(value))if(child&&typeof child==='object')freeze(child);return Object.freeze(value);};
const sensitive=x=>/(?:-----BEGIN .*PRIVATE KEY-----|\bsk-[\w-]{16,}|\bgh[pousr]_[\w]{20,}|(?:https?|postgres(?:ql)?):\/\/[^\s/:]+:[^\s/@]+@)/.test(JSON.stringify(x));
const keyFor=id=>'HERMES_NATIVE_'+id.toUpperCase().replace(/-/g,'_')+'_API_KEY';
const modelAllowed=(id,model)=>COMBOS.includes(model)&&policy.policies[id]?.allowedPresets.includes(model);
function bounded(value,max){try{if(Buffer.byteLength(JSON.stringify(value))>max)fail('Metadata native melewati batas.');}catch(error){if(error.status)throw error;fail('Metadata native tidak valid.');}return value;}
function createHermesProfileRegistry({factory,map=defaultMap,provisionedProfiles=legacy.map(p=>({templateId:p.id,nativeProfile:'dats-'+p.id,defaultModel:p.combo}))}={}){
 if(!factory||['get','profile','snapshot'].some(method=>typeof factory[method]!=='function'))fail('Agent Factory kanonik diperlukan.');
 const templateIds=new Set((factory.catalog||[]).map(t=>t.id));
 if(!templateIds.size||templateIds.size>LIMITS.templates||[...templateIds].some(id=>typeof id!=='string'||!ID.test(id)))fail('Katalog template tidak valid.');
 if(!exact(map,['schemaVersion','source','profiles'])||map.schemaVersion!==1||typeof map.source!=='string'||!/^[a-zA-Z0-9._-]{1,120}$/.test(map.source)||!Array.isArray(map.profiles)||map.profiles.length>LIMITS.mappings)fail('Allowlist native tidak valid.');
 bounded(map,LIMITS.mapBytes);if(sensitive(map))fail('Credential tidak boleh berada pada metadata mapping.');
 const source=map.source;
 if(!Array.isArray(provisionedProfiles)||provisionedProfiles.length>LIMITS.mappings)fail('Inventory native tidak valid.');
 const inventory=new Map();
 for(const item of provisionedProfiles){
  if(!exact(item,['templateId','nativeProfile','defaultModel'])||!templateIds.has(item.templateId)||item.nativeProfile!=='dats-'+item.templateId||!modelAllowed(item.templateId,item.defaultModel)||inventory.has(item.nativeProfile))fail('Inventory native tidak valid.');
  inventory.set(item.nativeProfile,{...item});
 }
 const mappings=new Map();
 for(const item of map.profiles){
  if(!exact(item,['templateId','nativeProfile','keyRef','defaultModel','status'])||!templateIds.has(item.templateId)||item.nativeProfile!=='dats-'+item.templateId||item.keyRef!==keyFor(item.templateId)||!modelAllowed(item.templateId,item.defaultModel)||!['proposed','provisioned'].includes(item.status)||mappings.has(item.templateId))fail('Mapping profile native tidak valid.');
  const actual=inventory.get(item.nativeProfile);
  if(item.status==='provisioned'&&(!actual||actual.templateId!==item.templateId||actual.defaultModel!==item.defaultModel))fail('Profile native belum diprovision pada inventory.');
  mappings.set(item.templateId,Object.freeze({...item}));
 }
 function employee(id){
  if(typeof id!=='string'||!ID.test(id))fail('ID employee tidak valid.',400);
  let a;try{a=factory.get(id);}catch{fail('Employee tidak ditemukan.',404);}
  if(!record(a)||a.id!==id||!templateIds.has(a.templateId)||!LIFECYCLES.has(a.lifecycle))fail('Metadata employee tidak valid.',409);
  return a;
 }
 function metadata(a){
  const mapping=mappings.get(a.templateId),version=a.activeVersion??null;
  if(version!==null&&(!Number.isSafeInteger(version)||version<1))fail('Versi employee tidak valid.',409);
  const p=version===null?null:factory.profile(a.id);
  if(version!==null&&(!p||p.version!==version||typeof p.digest!=='string'||!/^[a-f0-9]{64}$/.test(p.digest)))fail('Versi employee tidak konsisten.',409);
  return {id:a.id,templateId:a.templateId,lifecycle:a.lifecycle,version,digest:p?.digest||null,mappingState:mapping?.status||'existing',nativeProfile:mapping?.nativeProfile||null,available:a.lifecycle==='active'&&version!==null&&mapping?.status==='provisioned'};
 }
 function resolve(id,expectations={}){
  if(!record(expectations)||Object.keys(expectations).some(key=>!['expectedVersion','expectedDigest'].includes(key)))fail('Parameter binding tidak valid.',400);
  if(expectations.expectedVersion!==undefined&&(!Number.isSafeInteger(expectations.expectedVersion)||expectations.expectedVersion<1)||expectations.expectedDigest!==undefined&&(typeof expectations.expectedDigest!=='string'||!/^[a-f0-9]{64}$/.test(expectations.expectedDigest)))fail('Ekspektasi versi/digest tidak valid.',400);
  const a=employee(id);if(a.lifecycle!=='active'||!a.activeVersion)fail('Employee standby/draft/arsip; aktivasi eksplisit diperlukan.',409);
  const p=factory.profile(id);
  if(!p||p.id!==id||p.templateId!==a.templateId||p.enabled!==true||p.lifecycle!=='active'||p.version!==a.activeVersion||!Number.isSafeInteger(p.version)||p.version<1||typeof p.digest!=='string'||!/^[a-f0-9]{64}$/.test(p.digest)||!modelAllowed(a.templateId,p.combo)||!Array.isArray(p.allowedTools)||p.allowedTools.length)fail('Profil kanonik tidak aman untuk native chat.',409);
  if(expectations.expectedVersion!==undefined&&expectations.expectedVersion!==p.version||expectations.expectedDigest!==undefined&&expectations.expectedDigest!==p.digest)fail('Versi/digest profil berubah; rekonsiliasi diperlukan.',409);
  for(const [key,max]of [['role',12000],['instructions',12000],['mission',2000]])if(typeof p[key]!=='string'||!p[key].trim()||p[key].length>max)fail('Metadata persona tidak valid.',409);
  if(!Array.isArray(p.deliverables)||!p.deliverables.length||p.deliverables.length>20||p.deliverables.some(item=>typeof item!=='string'||!item.trim()||item.length>2000))fail('Deliverables persona tidak valid.',409);
  const mapping=mappings.get(a.templateId);if(mapping?.status!=='provisioned')fail('Profile native belum diprovision; tidak beralih ke engine lain.');
  const binding={agentId:id,templateId:a.templateId,nativeProfile:mapping.nativeProfile,keyRef:mapping.keyRef,model:p.combo,version:p.version,digest:p.digest,soul:p.role,instructions:p.instructions,mission:p.mission,deliverables:[...p.deliverables],allowedTools:[],toolPolicy:'disabled'};
  if(sensitive(binding))fail('Credential tidak boleh berada pada persona.',409);
  return freeze(bounded(binding,LIMITS.bindingBytes));
 }
 function describe(id){return metadata(employee(id));}
 function snapshot(){
  const canonical=factory.snapshot();if(!Array.isArray(canonical.employees)||canonical.employees.length>LIMITS.employees)fail('Batas metadata employee tercapai.');
  const employees=canonical.employees.map(a=>metadata(employee(a.id)));
  const profiles=[...mappings.values()].map(({templateId,nativeProfile,defaultModel,status})=>({templateId,nativeProfile,defaultModel,status}));
  return bounded({schemaVersion:1,authority:'agent-factory',nativeAuthority:'hermes',source,counts:{templates:templateIds.size,employees:employees.length,provisionedMappings:profiles.filter(p=>p.status==='provisioned').length,proposedMappings:profiles.filter(p=>p.status==='proposed').length},employees,profiles,limits:{maxEmployees:LIMITS.employees,maxMappings:LIMITS.mappings},provisioning:{automatic:false,restAvailable:false}},LIMITS.metadataBytes);
 }
 return Object.freeze({resolve,describe,snapshot});
}
module.exports={createHermesProfileRegistry,LIMITS};
