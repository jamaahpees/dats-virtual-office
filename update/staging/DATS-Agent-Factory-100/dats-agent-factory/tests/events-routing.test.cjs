'use strict';
const test=require('node:test'), assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const {routeEvent,selectRoute}=require('../src/event-router.cjs');
const catalog=require('../config/catalog.json'), events=require('../config/events.json'), routing=require('../config/model-routing.json');
const contract=id=>JSON.parse(fs.readFileSync(path.join(__dirname,'../profiles',id+'.json'),'utf8'));
const now=Date.parse('2026-10-12T08:00:00Z');
function fixture(){
 const config=structuredClone(events); config.enabled=true; config.types['social.copy.requested'].enabled=true;
 return {config,event:{eventId:'e1',eventType:'social.copy.requested',occurredAt:'2026-10-12T07:59:00Z',expiresAt:'2026-10-12T08:10:00Z',idempotencyKey:'copy-1',correlationId:'campaign-1',payload:{brief:'Draft caption from project facts.',sourceRefs:['artifact:brief-1']}},context:{trustedSource:true,sourceKind:'backend',nowMs:now,dedupKeys:new Set()}};
}
test('all 100 profiles have matching role contract, SOUL, valid routing, event targets and reviewers',()=>{
 const ids=new Set(catalog.agents.map(a=>a.id));
 for(const a of catalog.agents){
   const c=contract(a.id);
   assert.equal(c.profileName,a.profileName); assert.equal(c.routing.combo,a.modelPreset);
   assert.ok(routing.bindings[c.routing.combo]); assert.ok(ids.has(c.escalation.target)); assert.ok(ids.has(c.escalation.reviewer));
   for(const e of c.events.subscribe) assert.equal(events.types[e].targetAgentId,a.id);
   assert.ok(fs.readFileSync(path.join(__dirname,'../personas',a.id+'.md'),'utf8').includes(a.displayName));
   assert.equal(c.guards.effectiveCapabilities.length,0);
   assert.equal(c.parameters.maxExternalMutationsPerTask,0);
 }
 assert.equal(Object.keys(events.types).length,122);
});
test('events are disabled by default and untrusted input cannot dispatch',()=>{
 const {event,config,context}=fixture();
 assert.throws(()=>routeEvent(event,events,context),/event-bus-disabled/);
 assert.throws(()=>routeEvent(event,config,{...context,trustedSource:false}),/untrusted-event-source/);
});
test('event maps to constrained proposal, deduplicates and rejects override target',()=>{
 const {event,config,context}=fixture(); const out=routeEvent(event,config,context);
 assert.equal(out.task.agentId,'social-copywriter'); assert.equal(out.task.mode,'draft-only');
 context.dedupKeys.add(out.dedupKey); assert.equal(routeEvent(event,config,context).status,'duplicate');
 assert.throws(()=>routeEvent({...event,targetAgentId:'ceo'},config,context),/event-target-mismatch/);
});
test('reject expired, future and recursively generated events',()=>{
 const {event,config,context}=fixture();
 assert.throws(()=>routeEvent({...event,expiresAt:'2026-10-12T07:59:30Z'},config,context),/stale-event/);
 assert.throws(()=>routeEvent({...event,occurredAt:'2026-10-12T08:02:00Z'},config,context),/stale-event/);
 assert.throws(()=>routeEvent({...event,depth:3},config,context),/event-depth-limit/);
});
test('route requires probe evidence, feature support, sufficient context and cost budget',()=>{
 const c=contract('social-copywriter'), r=structuredClone(routing);
 assert.throws(()=>selectRoute(c,r),/route-unverified/);
 Object.assign(r.bindings[c.routing.combo],{enabled:true,runtimeVerified:true,capabilityEvidence:'fixture-probe-only',supportedFeatures:[],maxContextTokens:64000,maxOutputTokens:16000});
 assert.throws(()=>selectRoute(c,r),/route-capability-missing/);
 r.bindings[c.routing.combo].supportedFeatures=['structured-output'];
 assert.throws(()=>selectRoute(c,r),/task-cost-budget-required/);
 c.parameters.maxCostUSDPerTask=0.25;
 assert.equal(selectRoute(c,r).requestModel,'dashboard-low');
 r.bindings[c.routing.combo].maxContextTokens=1000;
 assert.throws(()=>selectRoute(c,r),/route-context-insufficient/);
});
test('CEO never falls back to a worker combo',()=>{
 const c=contract('ceo'); c.routing.combo='dashboard-low';
 assert.throws(()=>selectRoute(c,routing),/ceo-combo-locked/);
});
