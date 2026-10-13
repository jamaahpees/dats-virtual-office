const fs=require('node:fs'),assert=require('node:assert/strict'),THREE=require('three');
const noop=()=>{},ctx=new Proxy({measureText:t=>({width:t.length*12})},{get:(o,k)=>o[k]||noop,set:(o,k,v)=>(o[k]=v,true)});global.document={createElement:()=>({getContext:()=>ctx})};
(async()=>{
 const {buildOffice}=await import('data:text/javascript;base64,'+Buffer.from(fs.readFileSync(__dirname+'/../dist/assets/office.js')).toString('base64'));
 const office=buildOffice(THREE,new THREE.Scene()),Core=require('../dist/office-core.js'),config=require('../dist/assets/office-config.json'),core=new Core(config);office.update(core.snapshot());
 const navigation={prayerSlots:Array.from({length:24},(_,i)=>({id:'saf-'+i,position:[22+i%6,8.812,-30+Math.floor(i/6)*1.7],forward:[-1,0,0]})),imam:{position:[20,8.812,-30],forward:[-1,0,0]},waypoints:{entry:[20,8.7,-27],porch:[21,8.8,-27],door:[22,8.8,-27],aisle:[24,8.812,-27]},approach:[[4,8.48,-16.5],[14,8.48,-17],[20,8.48,-20]]};
 assert(office.setMosqueNavigation(navigation));const stateBefore=JSON.stringify(core.s);assert(office.prayer({agentIds:['ceo','vps_ops'],durationMs:120000}));assert.equal(office.prayerReservations().length,2);assert(office.agents.get('vps_ops').path.some(p=>p.y>5),'Must ascend upper staircase');
 office.update(core.snapshot());assert.equal(office.agents.get('vps_ops').activity,'prayer','Snapshot task status must not overwrite prayer projection');
 for(let i=0;i<3000;i++)office.anim.forEach(f=>f(i*.04,.04));assert.equal(JSON.stringify(core.s),stateBefore,'Visual prayer must not mutate task/runtime state');
 office.cancelPrayer('vps_ops');office.cancelPrayer('ceo');assert.equal(office.prayerReservations().length,0);for(let i=0;i<1500;i++)office.anim.forEach(f=>f(120+i*.04,.04));
 office.applyVisualEvent({id:'r1',agentId:'vps_ops',kind:'reporting',progress:0,finished:false});assert.equal(office.agents.get('vps_ops').activity,'visual-report');office.update(core.snapshot());assert.equal(office.agents.get('vps_ops').activity,'visual-report');
 office.clearVisuals();assert.equal(office.agents.get('vps_ops').activity,'desk');
 assert(office.prayer({agentIds:['vps_ops'],imamAgentId:'ceo'}));assert(office.prayerReservations().some(r=>r.slotId==='imam'&&r.agentId==='ceo'));office.setReducedMotion(true);assert.equal(office.prayer({agentIds:['ceo']}),false);assert.equal(office.prayerReservations().length,0);
 assert.equal(office.animationCapabilities().clips.length,0);assert(office.animationCapabilities().procedural.includes('walk'));
 office.dispose();assert.equal(office.root.parent,null);
 console.log('PASS prayer office: world-space anchors, stairs, reservations, independent task state, projection persistence, disposal.');
})().catch(e=>{console.error(e);process.exitCode=1;});
