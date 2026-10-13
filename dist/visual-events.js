(function(root,factory){if(typeof module==='object'&&module.exports)module.exports=factory();else root.DatsVisualEvents=factory();})(typeof globalThis!=='undefined'?globalThis:this,function(){
 'use strict';
 const TYPES=Object.freeze({'task.started':'working','task.completed':'reporting','task.failed':'attention','task.blocked':'attention','task.escalated':'reporting','meeting.started':'meeting','agent.idle':'idle','prayer.started':'prayer'});
 const DEFAULTS=Object.freeze({maxQueued:80,maxConcurrent:4,maxAgeMs:15000,dedupLimit:2000,frameBudgetMs:2,maxEventsPerFrame:8,durations:{working:900,reporting:1800,attention:1000,meeting:1600,idle:600,prayer:1800}});
 const monotonic=()=>typeof performance!=='undefined'?performance.now():Date.now();
 class VisualEventQueue{
  constructor(options={}){
   this.config={...DEFAULTS,...options,durations:{...DEFAULTS.durations,...options.durations}};
   for(const key of ['maxQueued','maxConcurrent','maxAgeMs','dedupLimit','frameBudgetMs','maxEventsPerFrame'])if(!Number.isFinite(this.config[key])||this.config[key]<=0)throw Error('invalid-visual-config');
   for(const key of ['maxQueued','maxConcurrent','dedupLimit','maxEventsPerFrame'])if(!Number.isInteger(this.config[key]))throw Error('invalid-visual-config');
   for(const n of Object.values(this.config.durations))if(!Number.isFinite(n)||n<=0)throw Error('invalid-visual-duration');
   this.wallNow=options.wallNow||(()=>Date.now());this.onFrame=options.onFrame||(()=>{});this.pending=[];this.active=new Map();this.states=new Map();this.seen=new Set();this.order=new Map();this.revision=-1;this.initialized=false;this.visible=true;this.reducedMotion=!!options.reducedMotion;this.disposed=false;this.metrics={dropped:0,coalesced:0,errors:0,finished:0};
  }
  stateOf(id){return {...(this.states.get(id)||{status:'unknown',taskId:null})};}
  syncStates(rows=[]){const next=new Map();for(const row of rows)if(row&&typeof row.agentId==='string')next.set(row.agentId,{status:row.status,taskId:row.taskId||null});this.states=next;}
  reconcile(snapshot={},options={}){
   if(this.disposed)return false;const revision=options.revision??snapshot.revision;
   if(Number.isFinite(revision)&&(revision<this.revision||(revision===this.revision&&!options.reconnect)))return false;
   if(Number.isFinite(revision))this.revision=revision;
   this.syncStates(snapshot.agentStates||[]);
   const events=Array.isArray(snapshot.events)?snapshot.events:[];
   if(!this.initialized||options.reconnect){this.clear();for(const event of events)if(typeof event?.id==='string')this.remember(event.id);this.initialized=true;return true;}
   for(const event of events)this.enqueue(event);return true;
  }
  remember(id){this.seen.add(id);if(this.seen.size>this.config.dedupLimit)this.seen.delete(this.seen.values().next().value);}
  enqueue(event){
   if(this.disposed)return false;const kind=TYPES[event?.type],at=typeof event?.at==='number'?event.at:Date.parse(event?.at),now=this.wallNow();
   if(!kind||typeof event.id!=='string'||!event.id||event.id.length>200||typeof event.agentId!=='string'||!event.agentId||event.agentId.length>100||!Number.isFinite(at)||at>now+30000||now-at>this.config.maxAgeMs){this.metrics.dropped++;return false;}
   if(this.seen.has(event.id))return false;
   const sequence=Number.isFinite(event.sequence)?event.sequence:at,prior=this.order.get(event.agentId);
   if(prior!==undefined&&sequence<prior){this.metrics.dropped++;return false;}
   this.order.delete(event.agentId);this.order.set(event.agentId,sequence);if(this.order.size>this.config.dedupLimit)this.order.delete(this.order.keys().next().value);this.remember(event.id);
   if(!this.visible){this.metrics.dropped++;return false;}
   // Only display metadata crosses this boundary. No commands, logs, prompts, or callbacks.
   const item={id:event.id,agentId:event.agentId,taskId:typeof event.taskId==='string'?event.taskId:null,kind,at,sequence};
   const previous=this.pending.length;this.pending=this.pending.filter(p=>!(p.agentId===item.agentId&&(p.kind===kind||(item.taskId&&p.taskId===item.taskId))));this.metrics.coalesced+=previous-this.pending.length;
   const active=this.active.get(item.agentId);if(active&&item.sequence>=active.item.sequence&&item.kind!==active.item.kind)this.active.delete(item.agentId);
   if(this.pending.length>=this.config.maxQueued){this.pending.shift();this.metrics.dropped++;}this.pending.push(item);this.pending.sort((a,b)=>a.at-b.at||a.sequence-b.sequence);return true;
  }
  valid(item){const state=this.states.get(item.agentId);if(item.kind==='working')return ['running','working'].includes(state?.status)&&state.taskId===item.taskId;if(item.kind==='idle')return state?.status==='idle';return true;}
  emit(frame){try{this.onFrame(frame);}catch{this.metrics.errors++;}}
  tick(frameTime=monotonic()){
   if(this.disposed||!this.visible||!Number.isFinite(frameTime))return;const start=monotonic(),now=this.wallNow();let processed=0;
   this.pending=this.pending.filter(item=>{const keep=now-item.at<=this.config.maxAgeMs&&this.valid(item);if(!keep)this.metrics.dropped++;return keep;});
   for(const [id,a]of this.active){if(!this.valid(a.item)){this.active.delete(id);continue;}const progress=Math.max(0,Math.min(1,(frameTime-a.startedAt)/a.duration));this.emit({...a.item,progress,finished:progress===1,canonicalState:this.stateOf(id)});processed++;if(progress===1){this.active.delete(id);this.metrics.finished++;}if(processed>=this.config.maxEventsPerFrame||monotonic()-start>=this.config.frameBudgetMs)return;}
   while(this.active.size<this.config.maxConcurrent&&this.pending.length){const index=this.pending.findIndex(item=>!this.active.has(item.agentId));if(index<0)break;const item=this.pending.splice(index,1)[0],duration=this.reducedMotion?0:this.config.durations[item.kind];if(duration)this.active.set(item.agentId,{item,startedAt:frameTime,duration});else this.metrics.finished++;this.emit({...item,progress:duration?0:1,finished:!duration,canonicalState:this.stateOf(item.agentId)});processed++;if(processed>=this.config.maxEventsPerFrame||monotonic()-start>=this.config.frameBudgetMs)return;}
  }
  clear(){this.pending=[];this.active.clear();}
  setVisible(value){this.visible=!!value;if(!this.visible)this.clear();}
  setReducedMotion(value){this.reducedMotion=!!value;if(value)this.clear();}
  stats(){return {pending:this.pending.length,active:this.active.size,...this.metrics};}
  dispose(){this.clear();this.states.clear();this.seen.clear();this.order.clear();this.onFrame=()=>{};this.disposed=true;}
 }
 return {VisualEventQueue,AnimationQueue:VisualEventQueue,DEFAULTS};
});
