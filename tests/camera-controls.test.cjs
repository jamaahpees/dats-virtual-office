'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../dist/assets/camera-controls.js'),'utf8');
(async()=>{const controls=await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64'));
const directions=controls.cameraKeyDirections;
assert.deepEqual(directions.w,[0,1],'W moves forward');
assert.deepEqual(directions.s,[0,-1],'S moves backward');
assert.deepEqual(directions.arrowup,[0,1]);assert.deepEqual(directions.arrowdown,[0,-1]);
let eased=controls.easeCameraPanInput(0,0,0,1,1/60,false);assert(eased.z>0&&eased.z<.2,'pan ramps in smoothly');for(let i=0;i<120;i++)eased=controls.easeCameraPanInput(eased.x,eased.z,0,1,1/60,false);assert(eased.z>.99,'pan reaches steady speed');const released=controls.easeCameraPanInput(eased.x,eased.z,0,0,1/60,false);assert(released.z>0&&released.z<eased.z,'pan eases out after key release');
for(const [x,z]of [[0,1],[0,-1],[-1,0],[1,0],[1,1]]){
 const position={x:12,y:10,z:0,distanceTo(other){return Math.hypot(this.x-other.x,this.y-other.y,this.z-other.z);}},camera={position},target={x:0,y:0,z:0};
 const forward={set(a,b,c){this.x=a;this.y=b;this.z=c;return this;},normalize(){const n=Math.hypot(this.x,this.z)||1;this.x/=n;this.z/=n;return this;}};
 const right={set(x,y,z){this.x=x;this.y=y;this.z=z;return this;}};
 const distance=Math.hypot(12,10),dt=1/60;
 controls.panCameraXZ(camera,target,x,z,dt,false,forward,right);
 assert(Math.hypot(target.x,target.z)>0,'input moves target');
 assert(Math.abs(Math.hypot(camera.position.x-target.x,camera.position.y-target.y,camera.position.z-target.z)-distance)<1e-9,'pan preserves camera offset');
 assert(Math.hypot(target.x,target.z)<=controls.cameraPanSpeed(distance,false)*dt+1e-9,'pan speed is bounded');
}
assert(controls.cameraEaseFactor(1/60)>0&&controls.cameraEaseFactor(1/60)<.1,'camera easing is gradual per frame');
assert(controls.cameraEaseFactor(1/30)>controls.cameraEaseFactor(1/60),'camera easing follows elapsed time');
console.log('PASS camera controls: W/S forward direction, smooth bounded pan, preserved orbit offset, frame-rate-independent easing.');
})().catch(error=>{console.error(error);process.exitCode=1;});
