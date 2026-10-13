'use strict';
const fs=require('node:fs'),assert=require('node:assert/strict'),THREE=require('three');
const noop=()=>{},gradient={addColorStop:noop},ctx=new Proxy({measureText:t=>({width:t.length*12}),createLinearGradient:()=>gradient,createRadialGradient:()=>gradient},{get:(o,k)=>o[k]||noop,set:(o,k,v)=>(o[k]=v,true)});global.document={createElement:()=>({getContext:()=>ctx})};
const load=async file=>import('data:text/javascript;base64,'+Buffer.from(fs.readFileSync(__dirname+'/../dist/assets/'+file)).toString('base64'));
(async()=>{
 const [{OfficeLayoutManager},{registerSceneAssets},{buildDatsBase},{buildStatues},{buildOffice}]=await Promise.all(['office-layout.js','scene-layout.js','base.js','statues.js','office.js'].map(load));
 const state=new Map(),storage={getItem:k=>state.get(k)||null,setItem:(k,v)=>state.set(k,v),removeItem:k=>state.delete(k)},scene=new THREE.Scene();
 const manifest=Object.fromEntries(require('../dist/assets/manifest.base.json').map(x=>[x.id,x])),base=buildDatsBase(THREE,scene,{shadowMap:{}},manifest),statues=buildStatues(THREE,scene),office=buildOffice(THREE,scene,OfficeLayoutManager);office.layoutManager.storage=storage;office.update(new (require('../dist/office-core.js'))(require('../dist/assets/office-config.json')).snapshot());
 const layout=office.layoutManager,registry=registerSceneAssets({THREE,layout,base,statues,manifest});
 for(const item of base.REG)assert(layout.getItem('base-'+item.id),'Missing Base asset '+item.id);
 for(const item of statues.entries)assert(layout.getItem('statue-'+item.id),'Missing statue '+item.id);
 const before=base.REG[0].g.getWorldPosition(new THREE.Vector3());layout.move('base-'+base.REG[0].id,2,1,3);scene.updateMatrixWorld(true);assert(base.REG[0].g.getWorldPosition(new THREE.Vector3()).distanceTo(before.clone().add(new THREE.Vector3(2,1,3)))<1e-5);
 const dynamic=base.REG.find(x=>x.id==='FX-101');layout.move('base-FX-101',4,2,3);base.anim.forEach(f=>f(10,.04));assert.equal(layout.getItem('base-FX-101').position.y,2,'Animation cannot overwrite the layout wrapper');
 layout.remove('statue-agumon');assert.equal(statues.entries[0].g.parent.visible,false);layout.restore('statue-agumon');assert.equal(statues.entries[0].g.parent.visible,true);
 layout.saveToStorage();const saved=JSON.parse(state.get(layout.storageKey));saved.items.mosque={x:5,y:0,z:2,rotY:1,visible:false};state.set(layout.storageKey,JSON.stringify(saved));const mosque=new THREE.Group();scene.add(mosque);layout.register('mosque',{group:mosque,bounds:{minX:-100,maxX:100,minY:-5,maxY:60,minZ:-100,maxZ:100}});assert(layout.loadItemFromStorage('mosque'));assert.equal(mosque.position.x,5);assert.equal(mosque.visible,false);layout.move('mosque',50,0,0);assert.equal(mosque.position.x,55,'World assets must not be clamped to office local bounds');
 layout.resetDefaults();assert.equal(mosque.visible,true);assert.equal(mosque.position.x,0);registry.dispose();office.dispose();
 console.log('PASS scene layout: every Base registry asset and statue, independent animation wrappers, hide/restore, per-item bounds, late mosque persistence.');
})().catch(error=>{console.error(error);process.exitCode=1;});
