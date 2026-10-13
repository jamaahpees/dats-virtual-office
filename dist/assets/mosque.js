import { GLTFLoader } from './vendor/GLTFLoader.js';

// Visual-only adapter. The caller supplies the measured platform and placement.
export const MOSQUE_MODES = ['exterior','transparent','interior'];
const SHELL = new Set(['roof','front-shell','side-shell','rear-shell','doors','minarets']);
const HIDDEN_INTERIOR = new Set(['roof','front-shell','doors','minarets']);

export function createMosqueLanding(options) {
 const {THREE,scene,anchor,offset,width,depth,thickness}=options||{};
 if(!THREE||!scene||![anchor?.x,anchor?.y,anchor?.z,offset?.x,offset?.z,width,depth,thickness].every(Number.isFinite)||width<=0||depth<=0||thickness<=0)throw new Error('Mosque landing requires a finite CEO anchor and positive dimensions');
 const geometry=new THREE.BoxGeometry(width,thickness,depth),material=new THREE.MeshStandardMaterial({color:0x263b49,metalness:.22,roughness:.78}),mesh=new THREE.Mesh(geometry,material);
 mesh.name='DATS_MOSQUE_CEO_LEFT_LANDING';mesh.position.set(anchor.x+offset.x,anchor.y-thickness/2,anchor.z+offset.z);mesh.receiveShadow=true;scene.add(mesh);mesh.updateMatrixWorld(true);
 const bounds=new THREE.Box3().setFromObject(mesh),polygon=[[-width/2,-depth/2],[width/2,-depth/2],[width/2,depth/2],[-width/2,depth/2]].map(([x,z])=>{const p=mesh.localToWorld(new THREE.Vector3(x,thickness/2,z));return [p.x,p.z];});let disposed=false;
 return {mesh,platform:{surfaceY:bounds.max.y,polygon},dispose(){if(disposed)return;disposed=true;mesh.parent?.remove(mesh);geometry.dispose();material.dispose();}};
}

export function pointInPolygon(point, polygon) {
 const [x,z]=point;let inside=false;
 for(let i=0,j=polygon.length-1;i<polygon.length;j=i++){
  const [ax,az]=polygon[j],[bx,bz]=polygon[i],cross=(x-ax)*(bz-az)-(z-az)*(bx-ax);
  if(Math.abs(cross)<1e-7&&x>=Math.min(ax,bx)-1e-7&&x<=Math.max(ax,bx)+1e-7&&z>=Math.min(az,bz)-1e-7&&z<=Math.max(az,bz)+1e-7)return true;
  if((az>z)!==(bz>z)&&x<(bx-ax)*(z-az)/(bz-az)+ax)inside=!inside;
 }
 return inside;
}

// Sampling alone is insufficient for a concave polygon: reject crossing edges too.
export function footprintInside(corners, polygon) {
 if(!Array.isArray(polygon)||polygon.length<3||corners.some(p=>!pointInPolygon([p.x,p.z],polygon)))return false;
 const side=(a,b,p)=>(b[0]-a[0])*(p[1]-a[1])-(b[1]-a[1])*(p[0]-a[0]);
 for(let i=0;i<corners.length;i++){
  const a=[corners[i].x,corners[i].z],b=[corners[(i+1)%corners.length].x,corners[(i+1)%corners.length].z];
  if(!pointInPolygon([(a[0]+b[0])/2,(a[1]+b[1])/2],polygon))return false;
  for(let j=0;j<polygon.length;j++){
   const c=polygon[j],d=polygon[(j+1)%polygon.length];
   if(side(a,b,c)*side(a,b,d)<-1e-9&&side(c,d,a)*side(c,d,b)<-1e-9)return false;
  }
 }
 return true;
}

export function disposeMosqueTree(tree) {
 const geometries=new Set(),materials=new Set(),textures=new Set(),images=new Set();
 tree.traverse(o=>{if(o.geometry)geometries.add(o.geometry);for(const m of [].concat(o.material||[]))materials.add(m);});
 materials.forEach(m=>Object.values(m).forEach(t=>{if(t?.isTexture)textures.add(t);}));
 geometries.forEach(g=>g.dispose());materials.forEach(m=>m.dispose());
 textures.forEach(t=>{if(t.image?.close)images.add(t.image);t.dispose();});images.forEach(i=>i.close());
}

export function formatWita(date=new Date()) {
 return new Intl.DateTimeFormat('id-ID',{timeZone:'Asia/Makassar',hour:'2-digit',minute:'2-digit',second:'2-digit',hour12:false}).format(date).replaceAll('.',':');
}

export async function createMosque(options) {
 const {THREE,scene,placement,platform}=options;
 if(!THREE||!scene||!Number.isFinite(platform?.surfaceY)||!Array.isArray(platform?.polygon))throw new Error('Mosque requires the actual platform polygon and surfaceY');
 if(!placement||![placement.x,placement.z,placement.yaw||0,placement.scale??1].every(Number.isFinite)||(placement.scale??1)<=0)throw new Error('Invalid mosque placement');
 const root=new THREE.Group();root.name='DATS_MOSQUE_CEO_LEFT';
 root.position.set(placement.x,platform.surfaceY,placement.z);root.rotation.y=placement.yaw||0;root.scale.setScalar(placement.scale??1);root.updateMatrixWorld(true);
 const footprintWorld=[[-9,0,-7.25],[9,0,-7.25],[9,0,7.25],[-9,0,7.25]].map(p=>root.localToWorld(new THREE.Vector3(...p)));
 if(!footprintInside(footprintWorld,platform.polygon))throw new Error('Mosque footprint is outside the actual platform polygon');
 const assetRoot=new URL('./mosque/',import.meta.url),fetcher=options.fetch||globalThis.fetch;
 const url=name=>new URL(name,assetRoot).href;
 const loader=options.loader||new GLTFLoader();
 let model=null,meshes=[],baseline=new Map(),privateMaterials=[],disposed=false,loadVersion=0,clockSecond=null;
 let quality=options.quality==='low'?'low':'standard',mode=MOSQUE_MODES.includes(options.mode)?options.mode:'exterior';
 const controller=new AbortController();const externalAbort=()=>controller.abort();
 options.signal?.addEventListener('abort',externalAbort,{once:true});if(options.signal?.aborted)controller.abort();
 const status={state:'loading',quality,mode,error:null,capacity:24};
 const notify=()=>options.onStatus?.({...status});
 async function read(name,json=false){const r=await fetcher(url(name),{signal:controller.signal});if(!r.ok)throw new Error('Cannot load mosque asset: '+name+' ('+r.status+')');return json?r.json():r.arrayBuffer();}
 async function loadModel(detail){const bytes=await read('models/mosque-'+detail+'.glb');return new Promise((resolve,reject)=>loader.parse(bytes,url('models/'),resolve,reject));}
 function clearPrivate(){meshes.forEach(o=>{o.material=baseline.get(o);});privateMaterials.splice(0).forEach(m=>m.dispose());}
 function layerOf(object){for(let o=object;o&&o!==root;o=o.parent){const layer=o.userData.layer||o.name.split('__')[0];if(SHELL.has(layer)||['floor','columns','interior','carpet','furniture','landscape'].includes(layer))return layer;}return '';}
 function setMode(value){
  if(disposed)return false;if(!MOSQUE_MODES.includes(value))throw new Error('Unknown mosque mode');
  mode=value;clearPrivate();meshes.forEach(o=>{
   const layer=layerOf(o);o.visible=!(mode==='interior'&&HIDDEN_INTERIOR.has(layer));o.castShadow=true;
   if(mode==='transparent'&&SHELL.has(layer)){
    const copies=[].concat(o.material).map(m=>{const copy=m.clone();copy.transparent=true;copy.opacity=.16;copy.depthWrite=false;privateMaterials.push(copy);return copy;});
    o.material=Array.isArray(o.material)?copies:copies[0];o.castShadow=false;
   }
  });status.mode=mode;notify();return true;
 }
 function attach(gltf){
  model=gltf.scene;root.add(model);meshes=[];baseline=new Map();
  model.traverse(o=>{if(!o.isMesh)return;o.castShadow=true;o.receiveShadow=true;o.userData.objectId='mosque';meshes.push(o);baseline.set(o,o.material);});
  root.updateMatrixWorld(true);setMode(mode);
 }
 let navigation;
 try{
  const loaded=await Promise.allSettled([read('config/navigation.json',true),loadModel(quality)]);
  if(loaded.some(r=>r.status==='rejected')){if(loaded[1].status==='fulfilled')disposeMosqueTree(loaded[1].value.scene);throw loaded.find(r=>r.status==='rejected').reason;}
  if(controller.signal.aborted){disposeMosqueTree(loaded[1].value.scene);throw new Error('Mosque load cancelled');}
  navigation=loaded[0].value;
  if(navigation.prayerSlots?.length!==24||!navigation.imam||!navigation.waypoints){disposeMosqueTree(loaded[1].value.scene);throw new Error('Invalid mosque navigation configuration');}
  attach(loaded[1].value);scene.add(root);
 }catch(error){controller.abort();options.signal?.removeEventListener('abort',externalAbort);status.state='error';status.error=error.message;notify();throw error;}

 const worldPoint=p=>{root.updateMatrixWorld(true);return root.localToWorld(new THREE.Vector3(...p));};
 const worldDirection=p=>{root.updateMatrixWorld(true);return new THREE.Vector3(...p).transformDirection(root.matrixWorld);};
 const getPrayerSlots=()=>navigation.prayerSlots.map(s=>({...s,position:worldPoint(s.position),forward:worldDirection(s.forward)}));
 function getWorldNavigation(){
  const anchor=s=>({...s,position:worldPoint(s.position).toArray(),forward:worldDirection(s.forward).toArray()});
  return {space:'world',capacity:24,prayerSlots:navigation.prayerSlots.map(anchor),imam:anchor(navigation.imam),
   waypoints:Object.fromEntries(Object.entries(navigation.waypoints).map(([id,p])=>[id,worldPoint(p).toArray()])),
   approach:(placement.approach||[]).map(p=>worldPoint(p).toArray()),footprint:footprintWorld.map(p=>p.toArray())};
 }
 const reservations=new Map();
 function reserveSlot(agentId,slotId){
  if(disposed||typeof agentId!=='string'||!agentId)return null;
  const current=[...reservations].find(([,owner])=>owner===agentId);if(current)return getPrayerSlots().find(s=>s.id===current[0]);
  const slot=getPrayerSlots().find(s=>(!slotId||s.id===slotId)&&!reservations.has(s.id));if(!slot)return null;reservations.set(slot.id,agentId);return slot;
 }
 function releaseSlot(agentId){let changed=false;for(const [id,owner]of reservations)if(owner===agentId){reservations.delete(id);changed=true;}return changed;}
 function routeToSlot(slotId){
  const slot=navigation.prayerSlots.find(s=>s.id===slotId);if(!slot)return [];
  return ['entry','porch','door','aisle'].map(id=>worldPoint(navigation.waypoints[id])).concat([worldPoint([0,slot.position[1],slot.position[2]]),worldPoint(slot.position)]);
 }
 const canvas=globalThis.document?.createElement('canvas'),context=canvas?.getContext('2d');let clockTexture=null;
 if(context){canvas.width=768;canvas.height=192;clockTexture=new THREE.CanvasTexture(canvas);clockTexture.encoding=THREE.sRGBEncoding;
  const clock=new THREE.Mesh(new THREE.PlaneGeometry(1.49,.49),new THREE.MeshBasicMaterial({map:clockTexture,toneMapped:false}));clock.position.set(-3.3,3,-5.175);clock.userData.nopick=true;root.add(clock);
 }
 function updateClock(date=new Date()){
  const second=Math.floor(date.getTime()/1000);if(disposed||second===clockSecond)return;clockSecond=second;
  if(context){context.fillStyle='#062e25';context.fillRect(0,0,768,192);context.fillStyle='#efd38c';context.textAlign='center';context.font='bold 86px monospace';context.fillText(formatWita(date),384,112);context.font='24px sans-serif';context.fillText('MAKASSAR / WITA UTC+8',384,164);clockTexture.needsUpdate=true;}
 }
 async function setQuality(value){
  if(disposed)return false;const detail=value==='low'?'low':'standard';if(detail===quality&&status.state==='ready')return true;
  const version=++loadVersion;status.state='loading';status.error=null;notify();
  try{const gltf=await loadModel(detail);if(disposed||version!==loadVersion){disposeMosqueTree(gltf.scene);return false;}
   clearPrivate();if(model){root.remove(model);disposeMosqueTree(model);}attach(gltf);quality=detail;status.quality=quality;status.state='ready';notify();return true;
  }catch(error){if(disposed||version!==loadVersion)return false;status.state='ready';status.error=error.message;notify();return false;}
 }
 function dispose(){if(disposed)return;disposed=true;loadVersion++;controller.abort();options.signal?.removeEventListener('abort',externalAbort);clearPrivate();reservations.clear();root.parent?.remove(root);disposeMosqueTree(root);root.clear();model=null;meshes=[];baseline.clear();status.state='disposed';notify();}
 updateClock();status.state='ready';notify();
 return {root,navigation,footprintWorld,worldPoint,getPrayerSlots,getWorldNavigation,setMode,setQuality,updateClock,
  reserveSlot,releaseSlot,routeToSlot,reservations:()=>Object.fromEntries(reservations),status:()=>({...status}),dispose};
}
