'use strict';
const fs=require('node:fs'),assert=require('node:assert/strict'),THREE=require('three');
const noop=()=>{},ctx=new Proxy({measureText:t=>({width:t.length*12})},{get:(o,k)=>o[k]||noop,set:(o,k,v)=>(o[k]=v,true)});global.document={createElement:()=>({getContext:()=>ctx})};
(async()=>{
 const {buildOffice}=await import('data:text/javascript;base64,'+Buffer.from(fs.readFileSync(__dirname+'/../dist/assets/office.js')).toString('base64'));
 const office=buildOffice(THREE,new THREE.Scene()),Core=require('../dist/office-core.js'),core=new Core(require('../dist/assets/office-config.json'));office.update(core.snapshot());let clock=0;
 const advance=seconds=>{for(let i=0;i<seconds*25;i++){clock+=.04;office.anim.forEach(f=>f(clock,.04));}};
 const before=JSON.stringify(core.s),a=office.agents.get('vps_ops'),destination=new THREE.Vector3(0,0,12);
 assert(office.walkAgentTo(a.id,destination));office.update(core.snapshot());assert.equal(a.activity,'manual-walk','Snapshot must not cancel the selected destination');
 advance(20);office.update(core.snapshot());assert(a.avatar.position.distanceTo(destination)<.05);assert.equal(a.path.length,0,'Idle snapshot must not send manually positioned staff back to desk');
 const task=core.createTask({agent:a.id,skill:'vps_diagnose'},true);core.tick();office.update(core.snapshot());assert.equal(a.activity,'desk');assert.equal(office.walkAgentTo(a.id,destination),false,'Busy staff may not be redirected');core.cancel(task.id);office.update(core.snapshot());advance(20);
 const nav={prayerSlots:Array.from({length:24},(_,i)=>({id:'saf-'+i,position:[-26+i%6,4.88,-2+Math.floor(i/6)*1.2],forward:[0,0,-1]})),waypoints:{entry:[-12,4.88,4],porch:[-14,4.88,4],door:[-16,4.88,4],aisle:[-20,4.88,3]},approach:[[0,4.88,4]],routeLevel:'ceo-terrace'};
 assert(office.setMosqueNavigation(nav));const taskState=JSON.stringify(core.s);assert(office.prayer({agentIds:[a.id],durationMs:18000}));
 let arrived=false;for(let i=0;i<2500;i++){advance(.04);office.update(core.snapshot());if(a.visual?.kind==='prayer'&&!a.path.length){arrived=true;break;}}
 assert(arrived,'Short demo prayer must reach the mosque before duration starts');advance(.04);assert(a.visual.startedAt!==undefined);
 assert(a.avatar.position.y<4,'CEO-side mosque route must not use the old upper podium staircase');
 const phases=new Set();for(let i=0;i<400;i++){advance(.04);if(a.prayerPhase)phases.add(a.prayerPhase);}
 for(const phase of ['standing','bow','kneeling','prostration'])assert(phases.has(phase),'Missing procedural prayer phase '+phase);
 assert.equal(JSON.stringify(core.s),taskState,'Prayer poses cannot change technical state');assert(office.animationCapabilities().procedural.includes('prostration-prayer'));
 office.cancelPrayer(a.id);assert.equal(office.prayerReservations().length,0);advance(30);assert.equal(a.rig.body.rotation.x,0);assert.equal(a.rig.g.rotation.x,0);
 office.setReducedMotion(true);assert.equal(office.prayer({agentIds:[a.id]}),false);assert.equal(office.walkAgentTo(a.id,destination),false);office.dispose();
 console.log('PASS visual actions: manual position survives snapshots, work preempts motion, travel before prayer timer, standing/bow/kneeling/prostration, no task mutation, reduced motion.');
})().catch(error=>{console.error(error);process.exitCode=1;});
