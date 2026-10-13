'use strict';
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict'),{pathToFileURL,fileURLToPath}=require('node:url'),THREE=require('three');
const root=path.resolve(__dirname,'..'),assetRoot=path.join(root,'dist/assets/mosque');
const noop=()=>{},gradient={addColorStop:noop};
const context=new Proxy({measureText:t=>({width:t.length*12}),createLinearGradient:()=>gradient,createRadialGradient:()=>gradient},{get:(o,k)=>o[k]||noop,set:(o,k,v)=>(o[k]=v,true)});
global.document={createElement:()=>({width:0,height:0,getContext:()=>context})};global.self=globalThis;
// Test geometry with the real loader; image decode is stubbed (no GPU/browser claim).
global.createImageBitmap=async()=>({width:2,height:2,close:noop});global.__mosqueThree=THREE;
const importSource=source=>import('data:text/javascript;base64,'+Buffer.from(source).toString('base64'));
const fileSource=name=>fs.readFileSync(path.join(root,name),'utf8');
async function readAsset(url){const bytes=fs.readFileSync(fileURLToPath(url));return {ok:true,status:200,json:async()=>JSON.parse(bytes.toString()),arrayBuffer:async()=>bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength)};}
function inspectGlb(name){const b=fs.readFileSync(path.join(assetRoot,'models',name));assert.equal(b.toString('ascii',0,4),'glTF');assert.equal(b.readUInt32LE(4),2);assert.equal(b.readUInt32LE(8),b.length);const json=JSON.parse(b.toString('utf8',20,20+b.readUInt32LE(12)));assert.equal((json.animations||[]).length,0,'Mosque contains no character clips');return json;}

(async()=>{
 const loaderText=fileSource('dist/assets/vendor/GLTFLoader.js');assert(loaderText.includes("from './three.module.js'"));assert(!loaderText.includes("from 'three'"));
 const loader=await importSource(loaderText.replace(/import \{([\s\S]*?)\} from '\.\/three\.module\.js';/,(_,names)=>'const {'+names+'}=globalThis.__mosqueThree;'));
 global.__mosqueLoader=loader;
 const module=await importSource(fileSource('dist/assets/mosque.js').replace("import { GLTFLoader } from './vendor/GLTFLoader.js';",'const {GLTFLoader}=globalThis.__mosqueLoader;').replaceAll('import.meta.url',JSON.stringify(pathToFileURL(path.join(root,'dist/assets/mosque.js')).href)));
 const {buildDatsBase}=await importSource(fileSource('dist/assets/base.js')),{buildOffice}=await importSource(fileSource('dist/assets/office.js'));
 const scene=new THREE.Scene(),manifest=Object.fromEntries(JSON.parse(fileSource('dist/assets/manifest.base.json')).map(x=>[x.id,x]));
 const base=buildDatsBase(THREE,scene,{shadowMap:{}},manifest);scene.updateMatrixWorld(true);
 const podium=base.REG.find(x=>x.id==='BLD-004').g.children[0];
 const bounds=new THREE.Box3().setFromObject(podium),surfaceY=bounds.max.y;
 assert(Math.abs(surfaceY-8.4)<1e-5);assert.equal(bounds.min.x,-34);assert.equal(bounds.max.x,34);
 const polygon=podium.geometry.parameters.shapes.getPoints().map(p=>{const v=podium.localToWorld(new THREE.Vector3(p.x,p.y,0));return [v.x,v.z];});
 const podiumPlatform={surfaceY,polygon};
 await assert.rejects(module.createMosque({THREE,scene,platform:podiumPlatform,placement:{x:24,z:0},fetch:readAsset}),/outside/);
 await assert.rejects(module.createMosque({THREE,scene,platform:{polygon},placement:{x:27,z:-27.9}}),/surfaceY/);
 assert.equal(module.footprintInside([[-2,-2],[2,-2],[2,2],[-2,2]].map(([x,z])=>({x,z})),[[-3,-3],[3,-3],[3,3],[1,3],[1,-1],[-1,-1],[-1,3],[-3,3]]),false,'Reject concave intrusion although four corners inside');
 const standardJson=inspectGlb('mosque-standard.glb'),lowJson=inspectGlb('mosque-low.glb');assert(standardJson.nodes.length>80);assert(lowJson.meshes.length>0);
 const manifestKit=JSON.parse(fs.readFileSync(path.join(assetRoot,'config/asset-manifest.json'),'utf8'));
 const muhammad=manifestKit.instances.find(x=>x.asset==='medallion-muhammad'&&x.layer==='interior'),allah=manifestKit.instances.find(x=>x.asset==='medallion-allah'&&x.layer==='interior');
 assert(muhammad.position[0]<0);assert(allah.position[0]>0);assert(allah.position[1]>muhammad.position[1]);assert(manifestKit.instances.some(x=>x.asset==='mihrab-geometric'&&x.position[0]===0));
 const office=buildOffice(THREE,scene);office.update({roster:[{id:'ceo',name:'CEO',kind:'ceo',deskIndex:0,color:'#ffbf66',status:'idle'}],active:1,running:0,review:0});scene.updateMatrixWorld(true);
 const placementConfig=JSON.parse(fileSource('dist/assets/mosque/config/placement-ceo-left.json')),ceoDesk=office.agents.get('ceo').desk,ceoAnchor=ceoDesk.getWorldPosition(new THREE.Vector3()),offset=placementConfig.offsetFromAnchor;
 assert.equal(placementConfig.anchor,'ceo-desk');const placement={x:ceoAnchor.x+offset.x,y:ceoAnchor.y,z:ceoAnchor.z+offset.z,yaw:placementConfig.yaw,scale:placementConfig.scale,approach:placementConfig.approach};
 const landing=module.createMosqueLanding({THREE,scene,anchor:ceoAnchor,offset,...placementConfig.landing}),platform=landing.platform;assert(Math.abs(platform.surfaceY-ceoAnchor.y)<1e-6,'Landing shares the CEO desk floor elevation');
 const mosque=await module.createMosque({THREE,scene,platform,placement,fetch:readAsset});assert.equal(mosque.status().state,'ready');assert.equal(mosque.root.parent,scene);
 const modelBounds=new THREE.Box3().setFromObject(mosque.root);assert(modelBounds.min.x>-19);assert(modelBounds.max.x<-6);assert(modelBounds.min.y>=platform.surfaceY-1e-4);assert(modelBounds.max.y<platform.surfaceY+10.144);
 assert(placement.x<ceoAnchor.x&&Math.abs(placement.z-ceoAnchor.z)<1e-6&&Math.abs(placement.yaw-Math.PI/2)<1e-6,'Mosque sits immediately to the CEO left with its entrance facing inward');
 const ceoBounds=new THREE.Box3().setFromObject(ceoDesk);assert(!ceoBounds.intersectsBox(modelBounds),'Mosque clears the CEO desk');
 const entrance=new THREE.Vector3(0,.29,4.6).applyMatrix4(mosque.root.matrixWorld),front=new THREE.Vector3(0,0,1).transformDirection(mosque.root.matrixWorld),towardCeo=ceoAnchor.clone().sub(entrance).setY(0).normalize();assert(front.dot(towardCeo)>.99,'Mosque entrance faces the CEO');
 assert(module.footprintInside(mosque.footprintWorld,platform.polygon));
 const hq=base.REG.find(x=>x.id==='BLD-001').g;assert(!new THREE.Box3().setFromObject(hq).intersectsBox(modelBounds),'Main HQ must remain clear');const annex=base.REG.find(x=>x.id==='BLD-008').g;for(const object of annex.children)assert(!new THREE.Box3().setFromObject(object).intersectsBox(modelBounds),'Original annexes remain clear of the CEO-side mosque');
 const nav=mosque.getWorldNavigation();assert.equal(nav.prayerSlots.length,24);assert.equal(nav.capacity,24);assert.equal(nav.space,'world');assert.equal(nav.approach.length,4);assert(nav.approach.every(p=>p[1]>=platform.surfaceY));assert(new THREE.Vector3(...nav.approach[0]).distanceTo(new THREE.Vector3(0,platform.surfaceY,4))<1e-5,'Mosque approach starts at the CEO stair landing');
 const slot=nav.prayerSlots[0],expected=new THREE.Vector3(-5,.412,-2.4).applyMatrix4(mosque.root.matrixWorld);assert(new THREE.Vector3(...slot.position).distanceTo(expected)<1e-6);assert(Math.abs(slot.forward[0]+1)<1e-6,'Mirrored mosque qibla faces west in world space');
 assert.equal(mosque.routeToSlot(slot.id).length,6);for(let i=0;i<24;i++)assert(mosque.reserveSlot('worker-'+i));assert.equal(mosque.reserveSlot('overflow'),null);assert.equal(mosque.reserveSlot('worker-0').id,slot.id);assert(mosque.releaseSlot('worker-0'));assert(mosque.reserveSlot('overflow'));assert.equal(Object.keys(mosque.reservations()).length,24);
 let originals=new Map();mosque.root.traverse(o=>{if(o.isMesh)originals.set(o,o.material);});
 mosque.setMode('transparent');let changed=0;for(const [o,m]of originals){if(o.material!==m){changed++;assert.equal(o.material.opacity,.16);assert.equal(o.material.depthWrite,false);assert.equal(o.castShadow,false);}}assert(changed>20,'Shell layer must resolve through GLTF ancestor groups');
 mosque.setMode('interior');let hidden=0;for(const [o,m]of originals){assert.equal(o.material,m,'Restore original materials');if(!o.visible)hidden++;}assert(hidden>20);
 mosque.setMode('exterior');for(const [o,m]of originals){assert.equal(o.material,m);assert.equal(o.visible,true);if(o.userData.objectId==='mosque')assert.equal(o.castShadow,true);}
 assert.equal(module.formatWita(new Date('2026-10-12T00:01:02Z')),'08:01:02');mosque.updateClock(new Date('2026-10-12T00:01:02Z'));
 let disposedGeometries=0,disposedMaterials=0,disposedTextures=0;const seen=new Set();
 for(const [o,m]of originals){if(o.geometry&&!seen.has(o.geometry)){seen.add(o.geometry);o.geometry.addEventListener('dispose',()=>disposedGeometries++);}for(const item of [].concat(m)){if(!seen.has(item)){seen.add(item);item.addEventListener('dispose',()=>disposedMaterials++);}Object.values(item).forEach(t=>{if(t?.isTexture&&!seen.has(t)){seen.add(t);t.addEventListener('dispose',()=>disposedTextures++);}});}}
 assert.equal(await mosque.setQuality('low'),true);assert.equal(mosque.status().quality,'low');assert(disposedGeometries>0);assert(disposedMaterials>0);assert(disposedTextures>0);
 const originalRead=readAsset;let fail=false;const recovered=await module.createMosque({THREE,scene,platform,placement,fetch:async url=>{if(fail&&url.includes('mosque-low'))throw new Error('offline');return originalRead(url);}});fail=true;assert.equal(await recovered.setQuality('low'),false);assert.equal(recovered.status().quality,'standard');assert.equal(recovered.status().state,'ready');assert.equal(recovered.status().error,'offline');recovered.dispose();
 const childrenBefore=scene.children.length,cancelled=new AbortController();cancelled.abort();await assert.rejects(module.createMosque({THREE,scene,platform,placement,fetch:readAsset,signal:cancelled.signal}),/cancelled/);assert.equal(scene.children.length,childrenBefore,'Cancelled initial load never attaches');
 await assert.rejects(module.createMosque({THREE,scene,platform,placement,fetch:async url=>url.includes('navigation.json')?{ok:false,status:404}:readAsset(url)}),/navigation.json/);assert.equal(scene.children.length,childrenBefore,'Failed navigation never attaches');
 const late=mosque.setQuality('standard');mosque.dispose();assert.equal(await late,false);assert.equal(mosque.root.parent,null);assert.equal(mosque.root.children.length,0);assert.equal(mosque.status().state,'disposed');assert.deepEqual(mosque.reservations(),{});mosque.dispose();landing.dispose();office.dispose();
 console.log('PASS mosque: real r128 GLBs, CEO-left landing at measured CEO floor, inward entrance, CEO/annex clearance, 24 transformed/reserved saf, modes, quality disposal/recovery/cancel, WITA. Image decoder stubbed; no GPU claim.');
})().catch(error=>{console.error(error);process.exitCode=1;});
