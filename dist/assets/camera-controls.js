export const cameraKeyDirections=Object.freeze({
  w:[0,1],arrowup:[0,1],
  s:[0,-1],arrowdown:[0,-1],
  a:[-1,0],arrowleft:[-1,0],
  d:[1,0],arrowright:[1,0]
});

export function cameraPanSpeed(distance,reduced=false){
  if(!Number.isFinite(distance)||distance<=0)return 0;
  return Math.max(.4,Math.min(8,distance*.1))*(reduced?.65:1);
}

export function cameraEaseFactor(dt){
  if(!Number.isFinite(dt)||dt<=0)return 0;
  return 1-Math.exp(-4.5*Math.min(dt,.1));
}

export function easeCameraPanInput(currentX,currentZ,targetX,targetZ,dt,reduced=false){
  if(!Number.isFinite(dt)||dt<=0)return {x:currentX,z:currentZ};
  const targetLength=Math.hypot(targetX,targetZ);
  if(targetLength>1){targetX/=targetLength;targetZ/=targetLength;}
  const factor=1-Math.exp(-(reduced?6:8)*Math.min(dt,.1));
  return {x:currentX+(targetX-currentX)*factor,z:currentZ+(targetZ-currentZ)*factor};
}

export function panCameraXZ(camera,target,x,z,dt,reduced,forward,right){
  const length=Math.hypot(x,z);
  if(!length||!Number.isFinite(dt)||dt<=0)return;
  const speed=cameraPanSpeed(camera.position.distanceTo(target),reduced)*dt*Math.min(1,length);
  x/=length;z/=length;
  forward.set(target.x-camera.position.x,0,target.z-camera.position.z).normalize();
  right.set(-forward.z,0,forward.x);
  const dx=(right.x*x+forward.x*z)*speed,dz=(right.z*x+forward.z*z)*speed;
  target.x+=dx;target.z+=dz;camera.position.x+=dx;camera.position.z+=dz;
}
