'use strict';
const test=require('node:test'), assert=require('node:assert/strict');
const {AnimationQueue, OfficeClock, makassarTime}=require('../src/office-animation.js');
const now=Date.parse('2026-10-12T07:43:24Z');
const event=(id,type='task.completed',agentId='crypto',taskId='t1')=>({id,type,agentId,taskId,at:now});
test('Makassar clock uses UTC+8 and handles date rollover independent of device zone',()=>{
 assert.equal(makassarTime(now).time,'15:43:24');
 assert.equal(makassarTime(Date.parse('2026-10-12T17:00:00Z')).date,'2026-10-13');
 assert.equal(makassarTime(Date.parse('2026-10-12T17:00:00Z')).time,'01:00:00');
 assert.equal(makassarTime(now).phase,'day');
});
test('server clock estimate corrects device clock; invalid samples rejected',()=>{
 const clock=new OfficeClock(()=>10000);
 assert.equal(clock.sync(15000,9000,10000),true);
 assert.equal(clock.now(),15500); assert.equal(clock.read().source,'server-estimate');
 assert.equal(clock.sync('invalid',9000,10000),false); assert.equal(clock.now(),15500);
});
test('canonical completion is immediate even while working animation has not finished',()=>{
 const frames=[],q=new AnimationQueue({wallNow:()=>now,onFrame:f=>frames.push(f)});
 q.syncStates([{agentId:'crypto',status:'running',taskId:'t1'}]);
 q.enqueue(event('start','task.started')); q.tick(0);
 q.syncStates([{agentId:'crypto',status:'idle'}]);
 q.enqueue(event('done')); assert.equal(q.stateOf('crypto').status,'idle');
 q.tick(10); assert.equal(frames.at(-1).kind,'reporting');
 assert.equal(frames.at(-1).canonicalState.status,'idle');
 assert.equal(q.stateOf('crypto').taskId,null);
});
test('deduplication, coalescing and capacity keep burst bounded',()=>{
 const q=new AnimationQueue({wallNow:()=>now,maxQueued:3});
 assert.equal(q.enqueue(event('same')),true); assert.equal(q.enqueue(event('same')),false);
 q.enqueue(event('new')); assert.equal(q.stats().pending,1);
 for(let i=0;i<10;i++)q.enqueue(event(`id${i}`,'task.completed',`agent${i}`));
 assert.equal(q.stats().pending,3); assert.ok(q.stats().dropped>0);
});
test('stale events and mismatched working state are skipped',()=>{
 const q=new AnimationQueue({wallNow:()=>now});
 assert.equal(q.enqueue({...event('old'),at:now-16000}),false);
 q.syncStates([{agentId:'crypto',status:'running',taskId:'new-task'}]);
 q.enqueue(event('outdated-start','task.started')); q.tick(0);
 assert.equal(q.stats().active,0);
});
test('hidden tab clears visual backlog without changing canonical task state',()=>{
 const q=new AnimationQueue({wallNow:()=>now});
 q.syncStates([{agentId:'crypto',status:'running',taskId:'t1'}]);
 q.enqueue(event('a')); q.tick(0); q.setVisible(false);
 assert.equal(q.stats().active,0); assert.equal(q.stats().pending,0);
 q.enqueue(event('b')); assert.equal(q.stats().pending,0);
 assert.equal(q.stateOf('crypto').status,'running');
 q.setVisible(true); q.tick(5000); assert.equal(q.stats().active,0);
});
test('renderer error does not propagate or block future visual events',()=>{
 const q=new AnimationQueue({wallNow:()=>now,onFrame:()=>{throw new Error('GPU scene error');}});
 q.enqueue(event('a')); assert.doesNotThrow(()=>q.tick(0));
 assert.doesNotThrow(()=>q.tick(2000)); assert.equal(q.stats().active,0); assert.ok(q.stats().errors>0);
});
test('reduced motion completes gestures immediately; animation count distinct from worker count',()=>{
 const q=new AnimationQueue({wallNow:()=>now,reducedMotion:true});
 q.enqueue(event('a')); q.tick(0); assert.equal(q.stats().active,0); assert.equal(q.stats().finished,1);
 const normal=new AnimationQueue({wallNow:()=>now,maxConcurrent:2});
 for(let i=0;i<4;i++)normal.enqueue(event('e'+i,'task.completed','a'+i));
 normal.tick(0); assert.equal(normal.stats().active,2); assert.equal(normal.stats().pending,2);
});
