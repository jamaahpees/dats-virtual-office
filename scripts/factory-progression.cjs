'use strict';
// Achievement affects routing advice only. It is never an authorization grant.
const MAX_LEVEL=999,XP_PER_LEVEL=100;
const empty=()=>({xp:0,level:1,completedTasks:0,rewards:[],achievements:[]});
function rewardFor(task){
 if(task.status!=='completed'||typeof task.id!=='string')throw Error('Completed task required for XP');
 const evidence=Array.isArray(task.evidence)?task.evidence:[];
 const review=evidence.find(e=>e?.type==='ceo-review'&&e.verified===true&&e.taskId===task.id&&e.model==='dashboard-ceo-oracle'&&Array.isArray(e.criteria)&&e.criteria.length&&e.criteria.every(c=>c.passed===true));
 const analysis=evidence.find(e=>e?.type==='specialist-analysis'&&e.verified===true&&e.taskId===task.id);
 const sandbox=evidence.find(e=>e?.verification?.testsExecuted===true&&e.verification.sandbox?.passed===true);
 const health=['http','service','errors','dependencies'].every(type=>evidence.some(e=>e?.type===type&&e.verified===true));
 if(task.skill==='factory_task'&&(!review||(task.params?.project==='analysis'?!analysis:!sandbox)))throw Error('Verified task evidence required for XP');
 if(task.skill!=='factory_task'&&!(task.skill==='application_health'&&health||task.skill==='development_fix'&&sandbox||task.skill==='infra_repair'&&evidence.some(e=>e?.type==='tunnel-observation'&&e.verified===true)))throw Error('Verified task evidence required for XP');
 const complexity=task.params?.complexity||'medium',base={low:25,medium:50,high:100}[complexity];
 if(!base)throw Error('Invalid task complexity');
 const assessment=review?.staffDevelopment;
 const validAssessment=assessment&&['low','medium','high'].includes(assessment.recommendedComplexity)&&typeof assessment.notes==='string'&&assessment.notes.length<=1500&&Array.isArray(assessment.focus)&&assessment.focus.length<=5&&assessment.focus.every(x=>typeof x==='string'&&x.length<=200);
 return {taskId:task.id,xp:base+(sandbox?50:0),complexity,evidenceType:sandbox?'sandbox-test':analysis?'reviewed-tool-free-analysis':'executor-observation',skill:task.skill,...(validAssessment?{oracleAssessment:structuredClone(assessment)}:{})};
}
function applyReward(current,reward,at){
 const p=structuredClone(current||empty());if(p.rewards.some(r=>r.taskId===reward.taskId))return p;
 p.xp=Math.min((MAX_LEVEL-1)*XP_PER_LEVEL,p.xp+reward.xp);p.level=Math.min(MAX_LEVEL,1+Math.floor(p.xp/XP_PER_LEVEL));p.completedTasks++;p.rewards.push({...reward,at});
 if(reward.oracleAssessment)p.oracleAssessment={...reward.oracleAssessment,taskId:reward.taskId,at};
 if(!p.achievements.includes(reward.skill))p.achievements.push(reward.skill);return p;
}
function advice(profile,progression){return {level:progression.level,xp:progression.xp,maxLevel:MAX_LEVEL,nextLevelXp:progression.level===MAX_LEVEL?null:progression.level*XP_PER_LEVEL,achievements:progression.achievements,permissionSource:'backend-policy-and-explicit-grants',automaticPermissionExpansion:false,capabilityCeiling:profile.contract.guards.capabilityCeiling,allowedTools:[]};}
module.exports={empty,rewardFor,applyReward,advice,MAX_LEVEL,XP_PER_LEVEL};
