'use strict';
// PURE OFFLINE REFERENCE. ctx comes ONLY from trusted server records.
// This does not authenticate ctx, reserve a lease/budget, execute a tool or persist audit.
const {createHash}=require('node:crypto');
const policy=require('../config/agent-factory/governance-policy.json');
const object=x=>x!==null&&typeof x==='object'&&!Array.isArray(x);
const string=x=>typeof x==='string'&&x.trim().length>0&&x.length<=500;
const uniqueStrings=x=>Array.isArray(x)&&x.length<=100&&x.every(string)&&new Set(x).size===x.length;
function stable(x){if(Array.isArray(x))return x.map(stable);if(object(x))return Object.fromEntries(Object.keys(x).sort().map(k=>[k,stable(x[k])]));return x;}
function actionDigest(action){return createHash('sha256').update(JSON.stringify(stable(action))).digest('hex');}
function validTime(x){return typeof x==='string'&&/(Z|[+-]\d\d:\d\d)$/.test(x)&&Number.isFinite(Date.parse(x));}
function validateTask(t){
 if(!object(t))return ['task-object-required'];const errors=[];
 const required=['schemaVersion','taskId','correlationId','parentTaskId','tenantId','projectId','requesterId','coordinatorId','assigneeId','profileTemplateId','profileVersion','policyVersion','status','goal','inputs','deliverables','acceptanceCriteria','scope','budget','createdAt','deadlineAt','grantId','review'];
 for(const k of required)if(!(k in t))errors.push('missing-'+k);
 for(const k of Object.keys(t))if(!required.includes(k))errors.push('unknown-'+k);
 for(const k of ['taskId','correlationId','tenantId','projectId','requesterId','assigneeId','profileTemplateId','profileVersion','policyVersion','grantId'])if(!string(t[k]))errors.push('invalid-'+k);
 if(t.schemaVersion!==1||t.coordinatorId!=='ceo'||!(t.parentTaskId===null||string(t.parentTaskId)))errors.push('invalid-command-fields');
 if(!['draft','needs-input','ready','running','needs-review','completed','blocked','failed','cancelled','reconciling'].includes(t.status))errors.push('invalid-status');
 if(typeof t.goal!=='string'||!t.goal.trim()||t.goal.length>16000)errors.push('invalid-goal');
 if(!Array.isArray(t.inputs)||t.inputs.length>20||t.inputs.some(i=>!object(i)||!string(i.ref)||!string(i.purpose)||Object.keys(i).some(k=>!['ref','purpose'].includes(k))))errors.push('invalid-inputs');
 if(!uniqueStrings(t.deliverables)||!t.deliverables.length)errors.push('invalid-deliverables');
 if(!uniqueStrings(t.acceptanceCriteria)||!t.acceptanceCriteria.length)errors.push('invalid-acceptance');
 const s=t.scope;
 if(!object(s)||Object.keys(s).some(k=>!['targetIds','resourceIds','environment','allowedActions','maxClassification','outOfScope'].includes(k))||!uniqueStrings(s.targetIds)||!s.targetIds.length||!uniqueStrings(s.resourceIds)||!s.resourceIds.length||!uniqueStrings(s.allowedActions)||!s.allowedActions.length||!policy.allowedEnvironments.includes(s.environment)||!policy.classificationOrder.slice(0,-1).includes(s.maxClassification)||!uniqueStrings(s.outOfScope))errors.push('invalid-scope');
 const b=t.budget;
 if(!object(b)||Object.keys(b).some(k=>!['maxModelCalls','maxToolCalls','maxCostUSD','maxTransportRetries','maxSelfRevisionRounds','maxInputTokens','maxOutputTokens','maxDelegationDepth'].includes(k))||['maxModelCalls','maxToolCalls','maxInputTokens','maxOutputTokens'].some(k=>!Number.isInteger(b[k])||b[k]<1)||['maxTransportRetries','maxSelfRevisionRounds','maxDelegationDepth'].some(k=>!Number.isInteger(b[k])||b[k]<0)||!Number.isFinite(b.maxCostUSD)||b.maxCostUSD<=0)errors.push('invalid-budget');
 if(!validTime(t.createdAt)||!validTime(t.deadlineAt)||Date.parse(t.deadlineAt)<=Date.parse(t.createdAt))errors.push('invalid-deadline');
 if(!object(t.review)||Object.keys(t.review).some(k=>!['reviewerProfileId','required','acceptanceAuthority'].includes(k))||!string(t.review.reviewerProfileId)||t.review.reviewerProfileId===t.profileTemplateId||typeof t.review.required!=='boolean'||!['ceo','commander'].includes(t.review.acceptanceAuthority))errors.push('invalid-review');
 return errors;
}
function authorizeAction(action,ctx){
 const deny=reason=>({decision:'deny',reason,execute:false});
 try{
  if(!object(ctx)||ctx.emergencyStop!==false)return deny('stop-or-missing-trusted-context');
  const t=ctx.task,p=ctx.profile,g=ctx.grant;const errors=validateTask(t);
  if(errors.length)return {...deny('invalid-task-contract'),errors};
  if(!object(action)||Object.keys(action).some(k=>!['actionId','taskId','agentId','type','targetId','resourceId','payload','idempotencyKey'].includes(k))||['actionId','taskId','agentId','type','targetId','resourceId','idempotencyKey'].some(k=>!string(action[k])))return deny('invalid-action');
  const rule=policy.actions[action.type];
  if(policy.hardDeny.includes(action.type)||p?.guards?.deny?.includes(action.type))return deny('hard-denied-action');
  if(!rule)return deny('unknown-action');
  if(!['ready','running'].includes(t.status))return deny('task-not-executable');
  if(action.taskId!==t.taskId||action.agentId!==t.assigneeId||p?.id!==t.profileTemplateId||p.templateVersion!==t.profileVersion||t.policyVersion!==policy.version||ctx.policyVersion!==policy.version)return deny('identity-or-version-mismatch');
  if(t.review.reviewerProfileId!==p.commandChain.reviewerProfileId||t.review.acceptanceAuthority!==p.commandChain.finalAcceptance)return deny('review-authority-mismatch');
  if(['workspace.patch','test.run','profile.candidate.write'].includes(action.type)&&t.review.required!==true)return deny('independent-review-required');
  if(ctx.runtime?.agentId!==t.assigneeId||ctx.runtime?.profileVersion!==t.profileVersion||ctx.runtime?.verified!==true||ctx.runtime?.evidenceType!=='sandbox'||!string(ctx.runtime?.evidenceRef))return deny('runtime-unverified');
  const now=ctx.nowMs;
  if(!Number.isFinite(now)||Date.parse(t.createdAt)>now+30000||Date.parse(t.deadlineAt)<=now)return deny('task-time-invalid');
  if((Date.parse(t.deadlineAt)-Date.parse(t.createdAt))/1000>p.parameters.deadlineSeconds)return deny('profile-deadline-exceeded');
  if(!object(g)||g.id!==t.grantId||g.taskId!==t.taskId||g.tenantId!==t.tenantId||g.projectId!==t.projectId||g.assigneeId!==t.assigneeId||g.profileVersion!==t.profileVersion||g.policyVersion!==t.policyVersion||g.rootIssuerType!=='commander'||!string(g.rootGrantId)||g.revoked!==false||!validTime(g.expiresAt)||Date.parse(g.expiresAt)<=now)return deny('grant-invalid-or-expired');
  const ceiling=ctx.backendCapabilities;
  const caps=rule.capabilityAnyOf||[rule.capability];
  if(!Array.isArray(ceiling)||!caps.some(cap=>p.guards.capabilityCeiling.includes(cap)&&ceiling.includes(cap)&&ctx.runtime.capabilities?.includes(cap))||!t.scope.allowedActions.includes(action.type)||!g.allowedActions?.includes(action.type))return deny('capability-or-action-outside-grant');
  if(!t.scope.targetIds.includes(action.targetId)||!g.targetIds?.includes(action.targetId)||!t.scope.resourceIds.includes(action.resourceId)||!g.resourceIds?.includes(action.resourceId)||g.environment!==t.scope.environment)return deny('target-or-resource-outside-grant');
  const resource=ctx.resources?.[action.resourceId];
  if(!object(resource)||resource.tenantId!==t.tenantId||resource.projectId!==t.projectId||resource.targetId!==action.targetId||resource.environment!==t.scope.environment)return deny('resource-binding-mismatch');
  if(!p.taskContract.allowedResourceTypes.includes(resource.resourceType))return deny('resource-type-outside-role');
  const rank=policy.classificationOrder.indexOf(resource.classification);
  if(rank<0||rank>=policy.classificationOrder.length-1||rank>policy.classificationOrder.indexOf(t.scope.maxClassification)||resource.sanitized!==true)return deny('data-classification-denied');
  for(const input of t.inputs){const ref=ctx.artifacts?.[input.ref];const inputRank=policy.classificationOrder.indexOf(ref?.classification);if(!g.allowedSourceRefs?.includes(input.ref)||!object(ref)||ref.tenantId!==t.tenantId||ref.projectId!==t.projectId||!(ref.taskId===t.taskId||ref.authorizedTaskIds?.includes(t.taskId))||ref.sanitized!==true||inputRank<0||inputRank>=policy.classificationOrder.length-1||inputRank>policy.classificationOrder.indexOf(t.scope.maxClassification))return deny('input-reference-denied');}
  if(rule.effect!=='read'&&(resource.environment!=='sandbox'||resource.sandboxed!==true))return deny('write-requires-isolated-sandbox');
  const payload=action.payload;
  if(!object(payload)||Object.keys(payload).length!==rule.payloadKeys.length||Object.keys(payload).some(k=>!rule.payloadKeys.includes(k))||rule.payloadKeys.some(k=>typeof payload[k]!=='string'||!payload[k].trim()||payload[k].length>(k==='text'?64000:500)))return deny('invalid-action-payload');
  for(const key of rule.payloadKeys.filter(k=>k.endsWith('Ref'))){const ref=ctx.artifacts?.[payload[key]];if(!object(ref)||ref.taskId!==t.taskId||ref.tenantId!==t.tenantId||ref.projectId!==t.projectId||ref.sanitized!==true||!policy.classificationOrder.slice(0,rank+1).includes(ref.classification))return deny('artifact-reference-denied');}
  if(action.type==='test.run'&&!ctx.registeredTestIds?.includes(payload.testId))return deny('unregistered-test');
  const u=ctx.usage,b=t.budget;
  if(!object(u)||['modelCalls','toolCalls','transportRetries','selfRevisionRounds','delegationDepth'].some(k=>!Number.isInteger(u[k])||u[k]<0)||!Number.isFinite(u.costUSD)||u.costUSD<0||!Number.isFinite(ctx.estimatedActionCostUSD)||ctx.estimatedActionCostUSD<0)return deny('missing-usage-accounting');
  for(const k of ['maxModelCalls','maxToolCalls','maxTransportRetries','maxSelfRevisionRounds','maxInputTokens','maxOutputTokens','maxDelegationDepth'])if(b[k]>p.parameters[k])return deny('task-budget-exceeds-profile');
  if(!Number.isFinite(ctx.profileCostLimitUSD)||ctx.profileCostLimitUSD<=0||b.maxCostUSD>ctx.profileCostLimitUSD||!Number.isFinite(ctx.parentPlanRemainingUSD)||ctx.parentPlanRemainingUSD<ctx.estimatedActionCostUSD)return deny('cost-authority-missing-or-exceeded');
  if(u.toolCalls+1>b.maxToolCalls||u.modelCalls>b.maxModelCalls||u.transportRetries>b.maxTransportRetries||u.selfRevisionRounds>b.maxSelfRevisionRounds||u.delegationDepth>b.maxDelegationDepth||u.costUSD+ctx.estimatedActionCostUSD>b.maxCostUSD)return deny('budget-exhausted');
  const hash=actionDigest(action),receipt=ctx.receipts?.[action.idempotencyKey];
  if(receipt){if(receipt.actionDigest!==hash)return deny('idempotency-payload-conflict');if(receipt.status==='succeeded')return {decision:'deduplicated',execute:false,actionDigest:hash};return deny('reconcile-before-retry');}
  return {decision:'allow-reference',execute:false,requiresAtomicExecutorCommit:true,taskId:t.taskId,grantId:g.id,profileVersion:t.profileVersion,policyVersion:policy.version,actionDigest:hash,effect:rule.effect};
 }catch{return deny('malformed-or-incomplete-trusted-context');}
}
module.exports={validateTask,authorizeAction,actionDigest};
