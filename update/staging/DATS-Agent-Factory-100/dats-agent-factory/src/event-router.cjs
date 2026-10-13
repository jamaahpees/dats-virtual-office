'use strict';
// Pure proposal builder; no worker execution, network, scheduling or database writes.
function routeEvent(event, config, context) {
  if (!context?.trustedSource) throw new Error('untrusted-event-source');
  if (!config.enabled) throw new Error('event-bus-disabled');
  const rule=config.types[event?.eventType];
  if (!rule || !rule.enabled) throw new Error('event-type-disabled');
  if (context.sourceKind !== rule.sourceKind) throw new Error('event-source-mismatch');
  for(const key of config.envelopeRequired) {
    if (!(key in event)) throw new Error(`missing-${key}`);
  }
  for(const key of ['eventId','eventType','idempotencyKey','correlationId']) {
    if(typeof event[key]!=='string'||!event[key].trim()||event[key].length>200) throw new Error('invalid-event-field');
  }
  const now=context.nowMs ?? Date.now(), occurred=Date.parse(event.occurredAt), expires=Date.parse(event.expiresAt);
  if (!Number.isFinite(occurred)||!Number.isFinite(expires)||expires<=occurred) throw new Error('invalid-event-time');
  if (occurred>now+30000||now-occurred>rule.maxAgeSeconds*1000||expires<=now||expires-occurred>rule.maxAgeSeconds*1000) throw new Error('stale-event');
  const depth=event.depth ?? 0;
  if(!Number.isInteger(depth)||depth<0||depth>=config.runtime.maxEventDepth) throw new Error('event-depth-limit');
  if(event.targetAgentId && event.targetAgentId!==rule.targetAgentId) throw new Error('event-target-mismatch');
  const p=event.payload;
  if(!p||typeof p!=='object'||Array.isArray(p)) throw new Error('invalid-payload');
  for(const key of rule.requiredPayloadKeys) if(!(key in p)) throw new Error('missing-payload-field');
  if(typeof p.brief!=='string'||!p.brief.trim()||p.brief.length>16000) throw new Error('invalid-brief');
  if(!Array.isArray(p.sourceRefs)||p.sourceRefs.length>20||p.sourceRefs.some(x=>typeof x!=='string'||x.length>500)) throw new Error('invalid-source-refs');
  const dedupKey=JSON.stringify([context.sourceKind,event.eventType,event.idempotencyKey]);
  if(context.dedupKeys?.has(dedupKey)) return {status:'duplicate',dedupKey};
  const cooldownKey=JSON.stringify([event.eventType,rule.targetAgentId]);
  const last=context.cooldowns?.get(cooldownKey);
  if(last!==undefined && now-last<rule.cooldownSeconds*1000) return {status:'cooldown',dedupKey};
  return {status:'proposal',dedupKey,cooldownKey,recordedAt:now,
    task:{agentId:rule.targetAgentId,eventId:event.eventId,correlationId:event.correlationId,
      depth:depth+1,brief:p.brief,sourceRefs:[...p.sourceRefs],
      mode:'draft-only',requiresExistingDatsAuthorization:true}};
}

function selectRoute(contract, routing) {
  const combo=contract.routing.combo;
  if(contract.id==='ceo' && combo!=='dashboard-ceo-oracle') throw new Error('ceo-combo-locked');
  const binding=routing.bindings[combo];
  if(!binding?.enabled||!binding.runtimeVerified||!binding.capabilityEvidence) throw new Error('route-unverified');
  if(contract.routing.requiredFeatures.some(f=>!binding.supportedFeatures.includes(f))) throw new Error('route-capability-missing');
  const p=contract.parameters;
  if(!Number.isInteger(binding.maxContextTokens)||!Number.isInteger(binding.maxOutputTokens)||binding.maxContextTokens<p.maxInputTokens+p.maxOutputTokens||binding.maxOutputTokens<p.maxOutputTokens) throw new Error('route-context-insufficient');
  if(p.costBudgetRequiredBeforeLive && !(Number.isFinite(p.maxCostUSDPerTask)&&p.maxCostUSDPerTask>0)) throw new Error('task-cost-budget-required');
  return {requestModel:combo,maxInputTokens:p.maxInputTokens,maxOutputTokens:p.maxOutputTokens,
    maxModelCalls:p.maxModelCalls,deadlineSeconds:p.deadlineSeconds,maxCostUSDPerTask:p.maxCostUSDPerTask,
    reasoning:'inherit-9router-combo',temperature:undefined};
}
module.exports={routeEvent,selectRoute};
