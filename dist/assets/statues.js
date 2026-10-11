// Original procedural chibi sculptures inspired by the supplied collection reference.
// Each figure is real geometry, with a fixed pedestal and no staff/agent behavior.
export const STATUES=[
 {id:'agumon',name:'Agumon',x:-32,body:0xf6b624,eye:0x4eb254,type:'dinosaur'},
 {id:'biyomon',name:'Biyomon',x:-25,body:0xe48cb6,eye:0x40c9df,type:'bird'},
 {id:'tentomon',name:'Tentomon',x:-18,body:0xb8394e,eye:0xb4d73b,type:'insect'},
 {id:'gabumon',name:'Gabumon',x:-11,body:0xa6c6dc,eye:0xe04b47,type:'horn'},
 {id:'gatomon',name:'Gatomon',x:11,body:0xe2e8e7,eye:0x55c8ee,type:'cat'},
 {id:'patamon',name:'Patamon',x:18,body:0xe69a23,eye:0x60c9ea,type:'wings'},
 {id:'gomamon',name:'Gomamon',x:25,body:0xd9e4df,eye:0xa5c653,type:'seal'},
 {id:'palmon',name:'Palmon',x:32,body:0x96bc3d,eye:0x438e62,type:'plant'}
];
export function buildStatues(THREE,scene){
 const entries=[];const material=c=>new THREE.MeshStandardMaterial({color:c,roughness:.34,metalness:.08});
 const dark=material(0x12283b),edge=material(0x547d8e),ivory=material(0xf2e9d8),black=material(0x121920),pink=material(0xe57791),cyan=new THREE.MeshBasicMaterial({color:0x62ddea});
 function shape(g,geo,m,x,y,z,sx=1,sy=1,sz=1){const o=new THREE.Mesh(geo,m);o.position.set(x,y,z);o.scale.set(sx,sy,sz);o.castShadow=true;o.receiveShadow=true;g.add(o);return o;}
 const ball=(g,m,x,y,z,sx,sy,sz)=>shape(g,new THREE.SphereGeometry(1,20,14),m,x,y,z,sx,sy,sz);
 const cone=(g,m,x,y,z,r,h)=>shape(g,new THREE.ConeGeometry(r,h,12),m,x,y,z);
 function tube(g,points,r,m){const curve=new THREE.CatmullRomCurve3(points.map(p=>new THREE.Vector3(...p)));return shape(g,new THREE.TubeGeometry(curve,18,r,8,false),m,0,0,0);}
 function eye(g,x,y,z,iris,scale=1){ball(g,black,x,y,z,.3*scale,.4*scale,.12);ball(g,iris,x,y,z+.09,.235*scale,.32*scale,.07);ball(g,black,x,y-.02,z+.15,.14*scale,.23*scale,.035);ball(g,ivory,x+.075*scale,y+.15*scale,z+.18,.1*scale,.13*scale,.035);ball(g,ivory,x-.08*scale,y-.17*scale,z+.18,.045*scale,.055*scale,.025);}
 function ear(g,m,points){const s=new THREE.Shape();points.forEach(([x,y],i)=>i?s.lineTo(x,y):s.moveTo(x,y));s.closePath();const o=new THREE.Mesh(new THREE.ExtrudeGeometry(s,{depth:.2,bevelEnabled:true,bevelThickness:.08,bevelSize:.07,bevelSegments:2,steps:1}),m);g.add(o);return o;}
 for(const [index,spec] of STATUES.entries()){
 const g=new THREE.Group();g.position.set(spec.x,4.84,3.4);scene.add(g);const plinth=shape(g,new THREE.CylinderGeometry(1.65,1.85,.62,8),dark,0,.31,0);shape(g,new THREE.CylinderGeometry(1.5,1.5,.09,40),edge,0,.665,0);const rim=shape(g,new THREE.TorusGeometry(1.58,.035,8,48),cyan,0,.65,0);rim.rotation.x=Math.PI/2;
 const figure=new THREE.Group();figure.position.y=.72;figure.scale.setScalar(1.08);g.add(figure);const body=material(spec.body),iris=material(spec.eye),cream=material(0xebdcb3),orange=material(0xec7b32),purple=material(0x665496),blue=material(0x205c87),yellow=material(0xefc949);
 let headY=1.95;
 ball(figure,body,0,.8,0,.68,.77,.55);ball(figure,body,0,headY,.04,.94,.86,.7);
 for(const side of [-1,1]){ball(figure,body,side*.52,.24,.47,.4,.25,.47);ball(figure,body,side*.75,.85,.12,.24,.44,.24);}
 if(spec.type==='dinosaur'){
 ball(figure,body,0,1.72,.59,.87,.47,.56);ball(figure,pink,0,1.49,.89,.52,.1,.19);for(const x of [-.39,.39]){cone(figure,ivory,x,1.49,.96,.06,.16).rotation.z=Math.PI;ball(figure,body,x,1.95,.99,.07,.055,.035);}tube(figure,[[0,.5,-.4],[.45,.45,-.9],[.85,.55,-1.05]],.19,body);ball(figure,cream,0,.87,.5,.41,.5,.08);
 }else if(spec.type==='bird'){
 cone(figure,orange,0,1.72,.9,.29,.65).rotation.x=Math.PI/2;for(const side of [-1,1]){for(let j=0;j<3;j++){const feather=ball(figure,body,side*(.83+j*.07),.9-j*.17,.15,.18,.39,.13);feather.rotation.z=side*.45;}ball(figure,yellow,side*.48,.22,.69,.33,.18,.45);}tube(figure,[[0,2.63,0],[.16,3.2,0],[-.1,3.22,.04],[-.18,2.95,.1]],.12,body);for(const x of [-.65,.65])cone(figure,material(0x21b8d0),x,2.5,-.18,.17,.48).rotation.z=-x;
 }else if(spec.type==='wings'){
 ball(figure,cream,0,.8,.41,.63,.65,.22);ball(figure,cream,0,1.55,.62,.62,.34,.2);for(const side of [-1,1]){const wing=ear(figure,body,[[side*.67,2.25],[side*1.38,3.15],[side*1.85,2.3],[side*1.8,1.15],[side*1.38,1.75],[side*1.05,1.53]]);wing.position.z=-.08;}ball(figure,pink,0,1.43,.84,.19,.12,.04);
 }else if(spec.type==='insect'){
 ball(figure,orange,0,.8,.52,.48,.66,.13);for(let j=0;j<5;j++)tube(figure,[[-.43,.4+j*.19,.58],[0,.4+j*.19,.67],[.43,.4+j*.19,.58]],.025,dark);for(const side of [-1,1]){ball(figure,iris,side*.52,2.09,.57,.44,.52,.27);tube(figure,[[side*.34,2.61,0],[side*.52,3.16,0],[side*.82,3.29,0]],.075,orange);for(let k=0;k<2;k++){const leg=ball(figure,body,side*(.68+k*.28),.33+k*.37,.07,.27,.25,.4);cone(figure,dark,side*(.71+k*.28),.58+k*.37,.29,.12,.32);}for(let k=0;k<3;k++)shape(figure,new THREE.BoxGeometry(.27,.065,.05),dark,side*.58,1.7+k*.15,.77);}ball(figure,orange,0,1.63,.76,.35,.26,.1);
 }else if(spec.type==='horn'){
 cone(figure,yellow,0,2.94,.01,.22,.95);for(let j=0;j<5;j++){const r=shape(figure,new THREE.TorusGeometry(.19-j*.027,.018,6,16),orange,0,2.59+j*.15,.01);r.rotation.x=Math.PI/2;}ball(figure,cream,0,.81,.48,.47,.54,.12);const jewel=ball(figure,material(0x46b8c5),0,.78,.64,.29,.36,.04);ball(figure,pink,0,.78,.69,.15,.22,.025);for(const side of [-1,1]){const e=ball(figure,body,side*.95,2.04,0,.55,.2,.2);e.rotation.z=-side*.35;for(let j=0;j<3;j++)tube(figure,[[side*.78,1.98-j*.34,.38],[side*.5,1.9-j*.34,.66],[side*.65,1.81-j*.34,.5]],.045,blue);ball(figure,yellow,side*.52,.23,.73,.33,.19,.26);}ball(figure,black,0,1.77,.77,.14,.09,.08);
 }else if(spec.type==='cat'){
 for(const side of [-1,1]){ear(figure,body,[[side*.36,2.55],[side*1.22,3.12],[side*.89,2.17]]).position.z=-.1;ear(figure,material(0xc99b91),[[side*.56,2.56],[side*1.04,2.9],[side*.85,2.37]]).position.z=.15;ball(figure,yellow,side*.98,1.3,.36,.35,.39,.2);for(let j=0;j<3;j++)ball(figure,black,side*(.78+j*.18),1.65,.38,.07,.12,.08);for(const y of [1.78,1.63])tube(figure,[[side*.54,y,.66],[side*.81,y-.02,.59]],.016,black);ball(figure,pink,side*.51,.23,.87,.13,.1,.035);}tube(figure,[[.2,.35,-.45],[1,.22,-.5],[1.52,.28,0],[1.55,.46,.3]],.1,body);const tailring=shape(figure,new THREE.TorusGeometry(.13,.045,6,16),yellow,1.55,.4,.2);ball(figure,black,0,1.75,.77,.1,.06,.05);ball(figure,pink,0,1.52,.73,.18,.15,.035);
 }else if(spec.type==='seal'){
 for(const side of [-1,1]){const fin=ball(figure,body,side*.83,.23,.2,.46,.16,.38);fin.rotation.z=side*.25;for(let j=0;j<3;j++)ball(figure,black,side*(.72+j*.14),.24,.58,.06,.08,.12);tube(figure,[[side*.49,2.26,.52],[side*.73,2.1,.56],[side*.77,1.91,.45]],.055,purple);ear(figure,body,[[side*.48,2.48],[side*.94,2.84],[side*1.08,2.36]]);}for(let j=0;j<5;j++){const hair=cone(figure,orange,(j-2)*.12,2.85,.02,.13,.67);hair.rotation.z=-(j-2)*.2;}ball(figure,body,0,1.72,.74,.37,.23,.19);ball(figure,pink,0,1.53,.84,.15,.1,.03);
 }else if(spec.type==='plant'){
 for(let i=0;i<7;i++){const a=i*Math.PI*2/7,petal=ball(figure,pink,Math.sin(a)*.58,2.66,Math.cos(a)*.47,.27,.5,.17);petal.rotation.z=-Math.sin(a)*.48;petal.rotation.x=Math.cos(a)*.4;}ball(figure,yellow,0,2.96,0,.27,.16,.25);tube(figure,[[0,3.04,0],[.16,3.45,0],[.45,3.4,0],[.36,3.21,0]],.07,orange);for(let i=0;i<5;i++){const leaf=ball(figure,body,(i-2)*.27,.17,.44,.23,.18,.65);leaf.rotation.y=(i-2)*.3;ball(figure,purple,(i-2)*.27,.16,.94,.14,.08,.19);}ball(figure,pink,0,1.51,.68,.49,.18,.14);for(const side of [-1,1])cone(figure,ivory,side*.35,1.54,.8,.05,.12).rotation.z=Math.PI;
 }
 if(spec.type!=='insect'){const ey=spec.type==='dinosaur'?2.12:2.02;eye(figure,-.43,ey,.64,iris,spec.type==='plant'?1.03:1);eye(figure,.43,ey,.64,iris,spec.type==='plant'?1.03:1);}
 if(['dinosaur','horn'].includes(spec.type))for(const side of [-1,1])for(let j=0;j<3;j++){const claw=cone(figure,ivory,side*.52+(j-1)*.17,.2,.89,.075,.24);claw.rotation.x=Math.PI/2;}
 const canvas=document.createElement('canvas');canvas.width=512;canvas.height=128;const c=canvas.getContext('2d');c.fillStyle='#102536';c.fillRect(0,0,512,128);c.textAlign='center';c.fillStyle='#7edee8';c.font='bold 39px sans-serif';c.fillText(spec.name.toUpperCase(),256,58);c.font='18px monospace';c.fillStyle='#bd9c69';c.fillText('DIGITAL MONSTER / '+String(index+1).padStart(2,'0'),256,98);const tex=new THREE.CanvasTexture(canvas);tex.encoding=THREE.sRGBEncoding;shape(g,new THREE.PlaneGeometry(2.6,.65),new THREE.MeshBasicMaterial({map:tex}),0,.38,1.66);
 g.traverse(o=>{if(o.isMesh)o.userData.objectId='statue-'+spec.id;});entries.push({...spec,g,figure,title:spec.name+' statue',action:'statue',description:'Patung chibi 3D dari geometri prosedural, mengikuti bentuk dan palet referensi koleksi. Tidak berperan sebagai agen.'});
 }
 return {entries};
}
