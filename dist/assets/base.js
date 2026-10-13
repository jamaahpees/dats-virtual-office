/* eslint-disable */
// @ts-nocheck
/**
 * DATS Base exterior: symmetric compound with wedge sign buildings, plaza, HQ and tower.
 * GENERATED from the standalone viewer scene (dats-hq-room / dats-base). It targets the three r128 API,
 * so it is imported together with the `three128` alias package, never with the app's own `three`.
 */
export function buildDatsBase(THREE, scene, renderer, MI) {
const document = globalThis.document
// ---------- helpers
function rng(a){return()=>{a|=0;a=a+0x6D2B79F5|0;let t=Math.imul(a^a>>>15,1|a);t=t+Math.imul(t^t>>>7,61|t)^t;return((t^t>>>14)>>>0)/4294967296}}
function tex(w,h,fn){const c=document.createElement('canvas');c.width=w;c.height=h;fn(c.getContext('2d'),w,h);const t=new THREE.CanvasTexture(c);t.encoding=THREE.sRGBEncoding;t.anisotropy=4;return t}
function glow(x,t,px,py,font,col,blur){x.font=font;x.textAlign='center';x.textBaseline='middle';x.shadowColor=col;x.shadowBlur=blur||18;x.fillStyle=col;x.fillText(t,px,py);x.shadowBlur=0}
const sign=(t,col,w,h,f,bg)=>tex(w,h,(x,W,H)=>{x.fillStyle=bg||'#071018';x.fillRect(0,0,W,H);x.strokeStyle=col;x.lineWidth=4;x.strokeRect(6,6,W-12,H-12);glow(x,t,W/2,H/2,f,col)});
const BM=(c,o)=>new THREE.MeshBasicMaterial(Object.assign({color:c,side:THREE.DoubleSide},o));
const M={
 metal:new THREE.MeshStandardMaterial({color:0x2b323c,metalness:.85,roughness:.38}),
 dark:new THREE.MeshStandardMaterial({color:0x11161d,metalness:.6,roughness:.5}),
 carbon:new THREE.MeshStandardMaterial({color:0x0b0e13,metalness:.7,roughness:.35,side:THREE.DoubleSide}),
 cyan:BM(0x00f0ff),orange:BM(0xff6b00),white:BM(0xe6fbff),green:BM(0x34d399),mag:BM(0xff2bd6),vio:BM(0x9d4dff),red:BM(0xff2a4a),
 glass:new THREE.MeshStandardMaterial({color:0x7fdcff,transparent:true,opacity:.16,roughness:.05,metalness:.2,side:THREE.DoubleSide,depthWrite:false})
};
const bx=(w,h,d,m,x,y,z)=>{const o=new THREE.Mesh(new THREE.BoxGeometry(w,h,d),m);o.position.set(x,y,z);return o};
const pl=(w,h,m,x,y,z,rx,ry)=>{const o=new THREE.Mesh(new THREE.PlaneGeometry(w,h),m);o.position.set(x,y,z);o.rotation.set(rx||0,ry||0,0);return o};
const cyl=(r,h,m,x,y,z,seg,open,ts,tl)=>{const o=new THREE.Mesh(new THREE.CylinderGeometry(r,r,h,seg||32,1,!!open,ts||0,tl||Math.PI*2),m);o.position.set(x,y,z);return o};
const sph=(r,m,x,y,z)=>{const o=new THREE.Mesh(new THREE.SphereGeometry(r,12,8),m);o.position.set(x,y,z);return o};
const G=(...k)=>{const g=new THREE.Group();k.forEach(c=>g.add(c));return g};
const at=(g,x,y,z)=>{g.position.set(x,y,z);return g};
const REG=[],anim=[],blink=[];
function reg(id,g){scene.add(g);g.traverse(o=>{if(o.isMesh)o.userData.root=id});REG.push({id,g,m:MI[id]});return g}
const sm=m=>new THREE.MeshBasicMaterial({map:m,transparent:true,side:THREE.DoubleSide});
const hm=m=>new THREE.MeshBasicMaterial({map:m,transparent:true,opacity:.93,side:THREE.DoubleSide,depthWrite:false});
const PI=Math.PI;

// ---------- materials & tekstur (eksterior siang)
const ST=(c,r,m,o)=>new THREE.MeshStandardMaterial(Object.assign({color:c,roughness:r===undefined?.8:r,metalness:m||0},o));
const S={stone:ST(0x41556b,.9),pale:ST(0x304459,.85,0,{side:THREE.DoubleSide}),beige:ST(0xab834c,.55,.25),tan:ST(0x405367,.8),navy:ST(0x1b2740,.5,.3),dglass:ST(0x1f3550,.2,.6),steel:ST(0x718b9e,.4,.7),dgray:ST(0x3d4147,.6,.4),roofg:ST(0x376c75,.7,.1),white:ST(0x7292a8,.5,.1),rail:ST(0x567e98,.4,.6),wood:ST(0x5a4850,.8),red:ST(0xc23a32,.5,.3),hov:ST(0x364d65,.35,.3),glassB:ST(0x32899e,.15,.5,{side:THREE.DoubleSide}),pane:ST(0xbfe3ff,.05,.2,{transparent:true,opacity:.22,side:THREE.DoubleSide,depthWrite:false})};
const EM=c=>new THREE.MeshBasicMaterial({color:c,side:THREE.DoubleSide});
const shade=(h,v)=>{const n=parseInt(h.slice(1),16),c=k=>Math.max(0,Math.min(255,((n>>k)&255)+v));return `rgb(${c(16)},${c(8)},${c(0)})`};
function paveBase(base,joint,seed){const t=tex(512,512,(x,w,h)=>{const r=rng(seed);x.fillStyle=base;x.fillRect(0,0,w,h);
 const split=(a,b,c,d,dep)=>{const ww=c-a,hh=d-b;if(dep>3||(ww<110&&hh<110)||(dep>1&&r()<.25)){x.fillStyle=shade(base,Math.floor((r()-.5)*22));x.fillRect(a+1,b+1,ww-2,hh-2);x.strokeStyle=joint;x.lineWidth=2;x.strokeRect(a,b,ww,hh);return}
  if(ww>hh){const m=a+ww*(.35+r()*.3);split(a,b,m,d,dep+1);split(m,b,c,d,dep+1)}else{const m=b+hh*(.35+r()*.3);split(a,b,c,m,dep+1);split(a,m,c,d,dep+1)}};split(0,0,w,h,0);
 x.strokeStyle='rgba(60,50,40,.14)';for(let i=0;i<40;i++){x.lineWidth=1;x.beginPath();const px=r()*w,py=r()*h;x.moveTo(px,py);x.lineTo(px+(r()-.5)*90,py+(r()-.5)*90);x.stroke()}});t.wrapS=t.wrapT=THREE.RepeatWrapping;return t}
const tiled=(t,w,h,size)=>{const c=t.clone();c.needsUpdate=true;c.wrapS=c.wrapT=THREE.RepeatWrapping;c.repeat.set(w/size,h/size);return c};
const courtT=paveBase('#34495b','#203245',3),plazaT=paveBase('#2d3b50','#1b2a3d',9),inlayT=paveBase('#457583','#285b6b',5);
const wallT=tex(1024,256,(x,w,h)=>{x.fillStyle='#2c4054';x.fillRect(0,0,w,h);for(let i=0;i<8;i++){x.fillStyle=i%2?'#3a5367':'#32495d';x.fillRect(i*128+10,50,108,160);x.strokeStyle='#26394c';x.lineWidth=3;x.strokeRect(i*128+10,50,108,160)}
 x.fillStyle='#c9a04a';x.fillRect(0,18,w,16);x.fillRect(0,222,w,14);x.fillStyle='#4a3a30';for(let i=0;i<4;i++)x.fillRect(i*256-10,0,22,h);x.fillStyle='rgba(30,40,50,.55)';for(let i=0;i<8;i++)x.fillRect(i*128+30,70,68,14)});wallT.wrapS=wallT.wrapT=THREE.RepeatWrapping;
const glassT=tex(256,256,(x,w,h)=>{const g=x.createLinearGradient(0,0,0,h);g.addColorStop(0,'#367185');g.addColorStop(1,'#173d58');x.fillStyle=g;x.fillRect(0,0,w,h);x.fillStyle='rgba(255,255,255,.18)';x.beginPath();x.moveTo(20,h);x.lineTo(110,0);x.lineTo(150,0);x.lineTo(60,h);x.fill();x.strokeStyle='#4b8298';x.lineWidth=7;x.strokeRect(0,0,w,h)});glassT.wrapS=glassT.wrapT=THREE.RepeatWrapping;
const winT=tex(1024,128,(x,w,h)=>{x.fillStyle='#16283c';x.fillRect(0,0,w,h);for(let i=0;i<22;i++){const g=x.createLinearGradient(0,0,0,h);g.addColorStop(0,'#5d8fc4');g.addColorStop(1,'#1e3a5c');x.fillStyle=g;x.fillRect(i*46+6,10,34,h-20)}});
const signT=tex(2048,900,(x,w,h)=>{x.fillStyle='#1b3047';x.fillRect(0,0,w,h);for(let i=0;i<14;i++){x.fillStyle=i%2?'#2e4960':'#263d52';x.fillRect(0,i*30,w,26)}
 x.fillStyle='#152a40';x.fillRect(0,470,w,430);x.save();x.font='italic 900 400px "Chakra Petch"';x.textAlign='left';x.textBaseline='alphabetic';x.fillStyle='#baedf4';x.fillText('DATS',150,560);x.restore();
 x.font='700 80px "Plus Jakarta Sans"';x.textAlign='left';x.fillStyle='#95bdcd';x.fillText('Digital Accident Tactics Squad',90,720);
 const cx=1620,cy=700;x.fillStyle='#c9a24a';x.beginPath();x.arc(cx,cy,150,0,7);x.fill();x.fillStyle='#2a3350';x.beginPath();x.arc(cx,cy,118,0,7);x.fill();x.strokeStyle='#e9d18a';x.lineWidth=10;for(let i=-3;i<=3;i++){x.beginPath();x.moveTo(cx+i*20,cy+70);x.lineTo(cx+i*34,cy-80);x.stroke()}});
const gateDecal=tex(512,300,(x,w,h)=>{x.fillStyle='#4a4e54';x.fillRect(0,0,w,h);x.strokeStyle='#e0b020';x.lineWidth=14;x.strokeRect(7,7,w-14,h-14);x.save();x.translate(w/2,h/2);glow(x,'GATE 01',0,0,'700 110px "Chakra Petch"','#c9ccd0',0);x.restore()});
const numT=tex(256,320,(x,w,h)=>{x.fillStyle='rgba(0,0,0,0)';x.clearRect(0,0,w,h);glow(x,'01',w/2,h/2,'700 230px "Chakra Petch"','#d7dade',0)});
const stripT=()=>{const t=tex(512,32,(x,w,h)=>{x.fillStyle='#3a2f28';x.fillRect(0,0,w,h);for(let i=0;i<8;i++){x.fillStyle='#ffa030';x.shadowColor='#ff8a00';x.shadowBlur=8;x.fillRect(i*64+8,8,48,16)}});t.wrapS=THREE.RepeatWrapping;return t};
const roundEmb=tex(256,256,(x,w,h)=>{x.fillStyle='#e8eef5';x.beginPath();x.arc(128,128,120,0,7);x.fill();x.strokeStyle='#c9a24a';x.lineWidth=14;x.stroke();glow(x,'DATS',128,128,'700 64px "Chakra Petch"','#baedf4',0)});
const portalT=tex(256,256,(x,w,h)=>{const g=x.createRadialGradient(128,128,10,128,128,120);g.addColorStop(0,'#bfe8ff');g.addColorStop(.6,'#3a8fe0');g.addColorStop(1,'#0b3a7a');x.fillStyle=g;x.fillRect(0,0,w,h);x.strokeStyle='#e8f6ff';x.lineWidth=6;x.beginPath();x.moveTo(128,50);x.lineTo(190,90);x.lineTo(170,170);x.lineTo(128,200);x.lineTo(86,170);x.lineTo(66,90);x.closePath();x.stroke()});
const cloudT=s=>tex(512,256,(x,w,h)=>{const r=rng(s);for(let k=0;k<30;k++){const cx=70+r()*370,cy=150-Math.sin(cx/512*3.14)*60-r()*40,rad=28+r()*58,g=x.createRadialGradient(cx,cy,0,cx,cy,rad);g.addColorStop(0,'rgba(255,255,255,.96)');g.addColorStop(.6,'rgba(250,252,255,.7)');g.addColorStop(1,'rgba(255,255,255,0)');x.fillStyle=g;x.beginPath();x.arc(cx,cy,rad,0,7);x.fill()}
 x.globalCompositeOperation='destination-out';const m=x.createLinearGradient(0,150,0,230);m.addColorStop(0,'rgba(0,0,0,0)');m.addColorStop(1,'rgba(0,0,0,.95)');x.fillStyle=m;x.fillRect(0,150,w,106)});
const lab=(txt,x,y,z)=>label(txt,x,y,z,0);

// ---------- cahaya & langit
scene.add(new THREE.HemisphereLight(0xb9e3f4,0x203449,1.1));
const sun=new THREE.DirectionalLight(0xc3e3f5,1.3);sun.position.set(60,95,110);sun.target.position.set(0,0,5);scene.add(sun,sun.target);
renderer.shadowMap.enabled=true;renderer.shadowMap.type=THREE.PCFSoftShadowMap;sun.castShadow=true;sun.shadow.mapSize.set(2048,2048);{const c=sun.shadow.camera;c.left=-105;c.right=105;c.top=90;c.bottom=-90;c.near=5;c.far=340}sun.shadow.bias=-.0004;
{const sky=new THREE.Mesh(new THREE.SphereGeometry(900,32,16),new THREE.MeshBasicMaterial({map:tex(8,512,(x,w,h)=>{const g=x.createLinearGradient(0,0,0,h);g.addColorStop(0,'#0b1730');g.addColorStop(.25,'#162e48');g.addColorStop(.42,'#2d4e64');g.addColorStop(.5,'#547383');g.addColorStop(1,'#547383');x.fillStyle=g;x.fillRect(0,0,w,h)}),side:THREE.BackSide,fog:false,depthWrite:false}));sky.userData.nopick=true;sky.userData.keep=true;sky.renderOrder=-10;reg('SKY-001',G(sky))}
{const g=new THREE.Group(),r=rng(77),maps=[cloudT(1),cloudT(2),cloudT(3)];for(let i=0;i<16;i++){const a=(i<10?(r()-.5)*2.6:r()*6.28),R=430+r()*120,w=260+r()*180,s=new THREE.Sprite(new THREE.SpriteMaterial({map:maps[i%3],transparent:true,depthWrite:false,fog:false,opacity:.24}));s.position.set(R*Math.sin(a),110+r()*150,-R*Math.cos(a));s.scale.set(w,w*.5,1);g.add(s)}reg('SKY-002',g)}
{const g=new THREE.Group(),gulls=[];for(let i=0;i<7;i++){const b=new THREE.Group(),wm=ST(0xf4f4f2,.6,0,{side:THREE.DoubleSide}),body=sph(.25,wm,0,0,0);body.scale.set(2.2,.7,.7);const p1=new THREE.Group(),p2=new THREE.Group();p1.add(bx(.55,.03,1.7,wm,0,0,.85));p2.add(bx(.55,.03,1.7,wm,0,0,-.85));b.add(body,p1,p2,sph(.14,wm,.5,.05,0));g.add(b);gulls.push([b,p1,p2,i])}
 anim.push(t=>gulls.forEach(([b,p1,p2,i])=>{const a=t*(.08+i*.012)+i*1.7,R=70+i*18;b.position.set(R*Math.cos(a)*.9,42+i*5+Math.sin(t+i)*2,-40+R*Math.sin(a)*.6);b.rotation.y=-Math.atan2(Math.cos(a)*.6,-Math.sin(a)*.9);const f=Math.sin(t*7+i)*.55;p1.rotation.x=f;p2.rotation.x=-f}));reg('SKY-003',g)}

// ---------- DATS BASE: tanah, lapangan, tangga pendekat
const H=14.5,tan2=ST(0x41576c,.8,0,{side:THREE.DoubleSide}),green=ST(0x49707a,.7,.1);
const signG=tex(2048,900,(x,w,h)=>{x.fillStyle='#223a50';x.fillRect(0,0,w,h);for(let i=0;i<14;i++){x.fillStyle=i%2?'#304c62':'#243d54';x.fillRect(0,i*30,w,26)}
 x.fillStyle='#152a40';x.fillRect(0,470,w,430);x.font='italic 900 360px "Chakra Petch"';x.textAlign='center';x.textBaseline='middle';x.fillStyle='#baedf4';x.fillText('GATE 01',w/2,690)});
const slitT=tex(1024,64,(x,w,h)=>{x.fillStyle='#26394c';x.fillRect(0,0,w,h);for(let i=0;i<14;i++){x.fillStyle='#1d1f24';x.fillRect(i*73+8,10,58,44)}});
const shieldT=tex(256,300,(x,w,h)=>{x.strokeStyle='#8fd3ff';x.lineWidth=8;x.shadowColor='#3aa0ff';x.shadowBlur=16;x.beginPath();x.moveTo(30,30);x.lineTo(w-30,30);x.lineTo(w-30,150);x.quadraticCurveTo(w/2,280,w/2,270);x.quadraticCurveTo(w/2,280,30,150);x.closePath();x.stroke();x.fillStyle='rgba(58,160,255,.25)';x.fill();x.shadowBlur=0;glow(x,'DATS',w/2,120,'700 54px "Chakra Petch"','#bfe8ff',12)});
{const far=pl(3000,3000,ST(0x172738,1),0,-2.7,0,-PI/2);far.userData.nopick=true;scene.add(far)}
const courtMat=(w,h)=>new THREE.MeshStandardMaterial({map:tiled(courtT,w,h,8),roughness:.9});
reg('GND-001',G(pl(80,38,courtMat(80,38),0,0,27,-PI/2),pl(240,70,courtMat(240,70),0,-2.2,89,-PI/2)));
{const g=new THREE.Group(),dk=ST(0x374d62,.9);
 [[-22,36],[22,36]].forEach(([cx,w])=>{for(let i=0;i<8;i++){const top=-(i+1)*2.2/9,run=8/9;g.add(bx(w,top+2.2,run,dk,cx,(top-2.2)/2,46+(i+.5)*run),bx(w,.05,.08,ST(0x7797aa,.6),cx,top+.01,46+i*run+.04))}});
 const ramp=pl(8,8.4,courtMat(8,8.4),0,-1.1,50,-PI/2);ramp.rotation.x=-PI/2+.268;g.add(ramp);reg('GND-004',g)}
{const g=new THREE.Group();g.add(pl(80,44,new THREE.MeshStandardMaterial({map:tiled(plazaT,80,44,8),roughness:.85}),0,4.8,-14,-PI/2),bx(80,4.7,44,S.pale,0,2.4,-14));
 const poly=pts=>{const sh=new THREE.Shape();pts.forEach(([x,z],i)=>i?sh.lineTo(x,-z):sh.moveTo(x,-z));sh.closePath();const t=inlayT.clone();t.needsUpdate=true;t.wrapS=t.wrapT=THREE.RepeatWrapping;t.repeat.set(.125,.125);const m=new THREE.Mesh(new THREE.ShapeGeometry(sh),new THREE.MeshStandardMaterial({map:t,roughness:.8}));m.rotation.x=-PI/2;m.position.y=4.82;g.add(m)};
 poly([[-5,8],[5,8],[7,-2],[-7,-2]]);[-1,1].forEach(s=>{poly([[s*7,-2],[s*34,-7],[s*37,-14],[s*22,-15],[s*7,-9]].map(p=>p));poly([[s*8,-9],[s*8,-15.8],[s*2,-15.8],[s*2,-9]])});reg('GND-002',g)}
{const g=new THREE.Group(),st=ST(0x8d8d86,.6,.3);
 [-1,1].forEach(s=>{const cx=s*17;g.add(pl(15,15,new THREE.MeshStandardMaterial({map:tiled(courtT,15,15,5),roughness:.8,color:0x9cbac8}),cx,.02,26.5,-PI/2));
  [[15.5,.5,cx,19],[15.5,.5,cx,34],[.5,15,cx-7.5,26.5],[.5,15,cx+7.5,26.5]].forEach(([w,d,x,z])=>g.add(bx(w,.07,d,st,x,.04,z)));[[-7,19.4],[7,19.4],[-7,33.6],[7,33.6]].forEach(([dx,z])=>g.add(cyl(.2,.06,EM(0xffd34a),cx+dx,.06,z,12)))});
 g.add(bx(.8,.05,18,ST(0x55595e,.5,.5),0,.03,35));reg('GND-003',g)}
function wedge(zL,yL,zU,yU,width,xc,m){const s=new THREE.Shape();s.moveTo(-zL,yL);s.lineTo(-zU,yU);s.lineTo(-zU,yL);s.closePath();const o=new THREE.Mesh(new THREE.ExtrudeGeometry(s,{depth:width,bevelEnabled:false}),m);o.rotation.y=PI/2;o.position.x=xc-width/2;return o}
{const g=new THREE.Group(),N=26,rise=4.8/N,run=10.9/N,dk=ST(0x4a4f55,.6,.4),nz=ST(0x638196,.5,.4);g.add(wedge(19,0,8.1,4.8,14,0,S.pale));
 for(let i=0;i<N;i++){const top=(i+1)*rise,zc=19-(i+.5)*run;[-3.7,3.7].forEach(x=>g.add(bx(6.2,.12,run,dk,x,top-.06,zc),bx(6.2,.05,.1,nz,x,top+.01,zc+run/2-.04)))}
 const ang=Math.atan2(4.8,10.9),L=Math.hypot(4.8,10.9),d=bx(1.2,.55,L,ST(0xc9c2bc,.7),0,2.8,13.55);d.rotation.x=ang;g.add(d);[-7.15,7.15].forEach(x=>{const r=bx(.4,.9,L,ST(0xb9b0b0,.7),x,2.85,13.55);r.rotation.x=ang;g.add(r)});reg('STR-101',g)}
{const g=new THREE.Group(),sa=stripT(),sb=stripT();sa.repeat.x=sb.repeat.x=32.8/8;
 [[-23.6,sa],[23.6,sb]].forEach(([x,t])=>{const wm=wallT.clone();wm.needsUpdate=true;wm.repeat.set(32.8/32,.6);g.add(bx(32.8,4.8,1,S.tan,x,2.4,7.5),pl(32.8,4.8,new THREE.MeshStandardMaterial({map:wm,roughness:.8}),x,2.4,8.02),pl(32.8,.3,new THREE.MeshBasicMaterial({map:t}),x,4.35,8.04),bx(32.8,.5,1.3,S.pale,x,5.05,7.4))});reg('STR-102',g)}
{const g=new THREE.Group();[-23.6,23.6].forEach(cx=>{const len=32.8;g.add(bx(len,.08,.1,S.rail,cx,6.3,6.9),bx(len,.05,.06,S.rail,cx,5.75,6.9),bx(len,.8,.03,S.pane,cx,5.85,6.9));for(let i=0;i<=len/3;i++)g.add(bx(.08,1.0,.08,S.rail,cx-len/2+i*3,5.8,6.9))});reg('STR-103',g)}
{const g=new THREE.Group(),N=14,rise=3.6/N,run=9/N,dk=ST(0x4d5258,.6,.4);g.add(wedge(-7,4.8,-16,8.4,10,0,S.pale));
 for(let i=0;i<N;i++){const top=4.8+(i+1)*rise,zc=-7-(i+.5)*run;g.add(bx(10,.12,run,dk,0,top-.06,zc),bx(10,.05,.1,ST(0x638196,.5,.4),0,top+.01,zc+run/2-.04))}
 const ang=Math.atan2(3.6,9),L=Math.hypot(3.6,9);[-5.15,5.15].forEach(x=>{const r=bx(.4,.9,L,ST(0xb9b0b0,.7),x,6.6+.45,-11.5);r.rotation.x=ang;g.add(r)});reg('STR-104',g)}

// ---------- gerbang
function gate(x,z,w,numTxt,id,h,decal){const g=new THREE.Group();g.position.set(x,0,z);const dd=ST(0x2a2d33,.5,.5),pn=ST(0x1c1e22,.5,.5);
 g.add(bx(.6,h,.8,S.dgray,-w/2,h/2,.4),bx(.6,h,.8,S.dgray,w/2,h/2,.4),bx(w+.6,.6,.8,S.dgray,0,h+.3,.4),bx(w/2-.1,h-.2,.15,dd,-w/4,h/2,.45),bx(w/2-.1,h-.2,.15,dd,w/4,h/2,.45),bx(.05,h-.2,.2,EM(0xffa030),0,h/2,.5),bx(w/2-.6,h*.4,.08,pn,-w/4,h*.7,.55),bx(w/2-.6,h*.4,.08,pn,w/4,h*.7,.55),
  pl(w*.8,.5,sm(sign(numTxt,'#ffb000',768,96,'700 56px "Chakra Petch"','#2a2418')),0,h+.35,.82));
 if(decal)g.add(pl(1.3,1.6,sm(numT),w/4,h*.55,.56),pl(6.4,3.8,sm(gateDecal),0,.03,1.9,-PI/2));return g}
reg('GAT-001',gate(-15,8,4.4,'GATE 01 · SECTOR 1','GAT-001',4.2,true));reg('GAT-002',gate(15,8,4.4,'GATE 01 · SECTOR 1','GAT-002',4.2,true));
reg('GAT-003',gate(-47,46,3.4,'GATE 02','GAT-003',3.8,true));reg('GAT-004',gate(47,46,3.4,'GATE 03','GAT-004',3.8,true));

// ---------- bangunan sisi: wedge miring + sayap
const labels=new THREE.Group();scene.add(labels);const bob=[];
function slopePlane(s,w,h,mat,t,zc){const L=Math.hypot(14,H),d=new THREE.Vector3(s*14,H,0).divideScalar(L),n=new THREE.Vector3(-s*H,14,0).divideScalar(L),X=new THREE.Vector3(0,0,s),m=new THREE.Mesh(new THREE.PlaneGeometry(w,h),mat);m.quaternion.setFromRotationMatrix(new THREE.Matrix4().makeBasis(X,d,n));m.position.set(s*(40+14*t),H*t,zc).addScaledVector(n,.07);return m}
function wedgeBuilding(s){const g=new THREE.Group(),sh=new THREE.Shape(),L=Math.hypot(14,H),ang=Math.atan2(H,14);sh.moveTo(s*40,0);sh.lineTo(s*54,H);sh.lineTo(s*66,H);sh.lineTo(s*66,0);sh.closePath();
 const body=new THREE.Mesh(new THREE.ExtrudeGeometry(sh,{depth:34,bevelEnabled:false}),tan2);body.position.z=12;g.add(body);
 g.add(bx(.9,.9,34.4,S.beige,s*54.3,H+.1,29),bx(.9,.9,34.4,S.beige,s*40.4,.2,29));
 [12.2,45.8].forEach(z=>{const r=bx(L,.9,.9,S.beige,s*47,H/2,z);r.rotation.z=s<0?PI-ang:ang;g.add(r)});
 return g}
function signFace(s,tx){const g=new THREE.Group();g.add(slopePlane(s,30,13.2,new THREE.MeshStandardMaterial({map:tx,roughness:.5}),.55,29),slopePlane(s,31,1.7,new THREE.MeshStandardMaterial({map:slitT,roughness:.6}),.08,29));return g}
reg('SGN-001',wedgeBuilding(-1));reg('SGN-003',wedgeBuilding(1));reg('SGN-002',signFace(-1,signT));reg('SGN-004',signFace(1,signG));
function wing(s){const g=new THREE.Group(),wm=wallT.clone();wm.needsUpdate=true;wm.repeat.set(44/32,(H-4.8)/8);const wm2=wallT.clone();wm2.needsUpdate=true;wm2.repeat.set(4/32,H/8);
 g.add(bx(26,H,48,S.tan,s*53,H/2,-12),bx(26.6,.6,48.6,S.roofg,s*53,H+.3,-12));
 const f=pl(44,H-4.8,new THREE.MeshStandardMaterial({map:wm,roughness:.8}),s*39.98,4.8+(H-4.8)/2,-14);f.rotation.y=s<0?PI/2:-PI/2;g.add(f);
 const f2=pl(4,H,new THREE.MeshStandardMaterial({map:wm2,roughness:.8}),s*39.98,H/2,10);f2.rotation.y=s<0?PI/2:-PI/2;g.add(f2);
 return g}
{const g=wing(-1);g.add(bx(8,5,7,green,-52,H+3.1,-32),bx(6,1.2,5,green,-52,H+6.2,-32));reg('BLD-005',g)}
{const g=wing(1);g.add(bx(6,4.5,6,green,52,H+2.85,-26));reg('BLD-006',g)}
{const g=new THREE.Group();g.position.set(52,H+5.1,-26);const w=new THREE.Group();w.rotation.x=.7;const cap=new THREE.Mesh(new THREE.SphereGeometry(2.6,24,12,0,PI*2,0,PI/3.2),ST(0x6993a8,.4,.3,{side:THREE.DoubleSide}));cap.rotation.x=PI;const ring=new THREE.Mesh(new THREE.TorusGeometry(2.1,.06,6,28),S.red);ring.rotation.x=PI/2;ring.position.y=-1.1;w.add(cap,ring,bx(4.4,.06,.1,S.red,0,-.95,0),bx(.1,.06,4.4,S.red,0,-.95,0));w.position.y=2;g.add(bx(.3,1.8,.3,S.steel,0,.9,0),w);reg('BLD-007',g)}

// ---------- HQ: podium, gedung kaca, menara, annex
{const sh=new THREE.Shape();[[-14,16],[14,16],[22,20],[34,20],[34,36],[-34,36],[-34,20],[-22,20]].forEach(([x,v],i)=>i?sh.lineTo(x,v):sh.moveTo(x,v));sh.closePath();
 const g=new THREE.Group(),m=new THREE.Mesh(new THREE.ExtrudeGeometry(sh,{depth:3.6,bevelEnabled:false}),S.pale);m.rotation.x=-PI/2;m.position.y=4.8;g.add(m);
 const wmat=new THREE.MeshStandardMaterial({map:winT,roughness:.2,metalness:.4});g.add(pl(28,2.4,wmat,0,6.2,-16.02));[[18,-18,.4636],[-18,-18,-.4636]].forEach(([x,z,a])=>g.add(pl(8.9,2.4,wmat,x,6.2,z,0,a)));
 g.add(bx(28,.08,.08,S.rail,0,9.4,-16.3));[[18,-18.2,.4636],[-18,-18.2,-.4636]].forEach(([x,z,a])=>{const r=bx(8.9,.08,.08,S.rail,x,9.4,z);r.rotation.y=a>0?.4636:-.4636;g.add(r)});
 for(let i=0;i<=14;i++)g.add(bx(.07,1,.07,S.rail,-14+i*2,8.9,-16.3));reg('BLD-004',g)}
const gt=glassT.clone();gt.needsUpdate=true;gt.repeat.set(1/2.6,1/2.6);const glassTri=new THREE.MeshStandardMaterial({map:gt,roughness:.15,metalness:.45,side:THREE.DoubleSide});
{const g=new THREE.Group(),tri=new THREE.Shape();tri.moveTo(-19,0);tri.lineTo(19,0);tri.lineTo(0,17);tri.closePath();const m=new THREE.Mesh(new THREE.ShapeGeometry(tri),glassTri);m.position.set(0,8.4,-20.2);g.add(m);
 const quad=(a,b,c,d)=>{const q=new THREE.BufferGeometry();q.setAttribute('position',new THREE.Float32BufferAttribute([...a,...b,...c,...a,...c,...d],3));q.computeVertexNormals();return new THREE.Mesh(q,S.glassB)};
 g.add(quad([-19,8.4,-20.2],[0,25.4,-20.2],[0,25.4,-36],[-19,8.4,-36]),quad([19,8.4,-20.2],[0,25.4,-20.2],[0,25.4,-36],[19,8.4,-36]),bx(38,.6,.8,S.white,0,8.4,-20.2));
 const ang=Math.atan2(17,19),Ls=Math.hypot(19,17),gr=EM(0x6fd08a);[[-9.5,ang],[9.5,-ang]].forEach(([x,a])=>{const b=bx(Ls,.6,.6,S.pale,x,16.9,-20.2);b.rotation.z=a;g.add(b);[-24,-28,-32].forEach(z=>{const r=bx(Ls,.14,.14,gr,x,16.9+.2,z);r.rotation.z=a;g.add(r)})});
 for(let i=1;i<6;i++){const x=-19+i*6.33,h=Math.min(17,17*(1-Math.abs(x)/19));g.add(bx(.12,h,.12,S.white,x,8.4+h/2,-20.22))}reg('BLD-001',g)}
{const g=new THREE.Group(),gl=EM(0x8fe8a8);
 g.add(bx(6,18,5,S.pale,0,17.4,-22.2),pl(3.2,15,new THREE.MeshStandardMaterial({map:(()=>{const c=glassT.clone();c.needsUpdate=true;c.repeat.set(1.2,6);return c})(),roughness:.15,metalness:.4}),0,16.9,-19.68),bx(.22,16,.22,gl,-1.7,16.9,-19.6),bx(.22,16,.22,gl,1.7,16.9,-19.6),
  bx(1.1,20,1.6,S.pale,-3.55,18.4,-21),bx(1.1,20,1.6,S.pale,3.55,18.4,-21),bx(7,4.5,6,S.white,0,28.65,-22.2),pl(6,1.2,new THREE.MeshStandardMaterial({color:0x22364d,roughness:.3,metalness:.5}),0,29,-19.18),bx(4.6,1.8,4.2,S.pale,0,31.8,-22.2),pl(3.2,3.2,new THREE.MeshStandardMaterial({color:0x6fa6dc,roughness:.1,metalness:.5}),0,10.4,-19.7),bx(6.4,.1,3,gl,0,26.5,-18.2));reg('BLD-002',g)}
{const g=new THREE.Group(),lamp=sph(.28,EM(0xff3030),0,43.4,-22.2),mast=new THREE.Mesh(new THREE.CylinderGeometry(.25,1,9,4,6,true),new THREE.MeshBasicMaterial({color:0x56606a,wireframe:true}));mast.position.set(0,37.2,-22.2);mast.userData.keep=true;
 g.add(mast,cyl(.12,3.5,S.steel,0,43.2,-22.2,8),bx(3.2,.12,.12,S.steel,0,36.4,-22.2),bx(2.2,.12,.12,S.steel,0,39.4,-22.2),bx(1.6,1,.9,S.pale,1.2,33.4,-22.2),lamp,new THREE.Mesh(new THREE.CircleGeometry(1.1,24),sm(roundEmb)));g.children[g.children.length-1].position.set(0,31.8,-20.08);anim.push(t=>{lamp.visible=((t*1.1)%1)<.5});reg('BLD-003',g)}
{const g=new THREE.Group();[-1,1].forEach(s=>{g.add(bx(14,4.2,16,ST(0x353a41,.6,.2),s*27,10.5,-28),pl(13.4,15.4,ST(0x555b63,.5,.3),s*27,12.62,-28,-PI/2),bx(8,.6,5,green,s*28,13.1,-30))});reg('BLD-008',g)} // Both original annexes remain; the mosque has its own CEO-side landing.
{const g=new THREE.Group();[-1,1].forEach(s=>{[[-4,6,2.2,5],[-18,5,2,4]].forEach(([z,w,h,d])=>{g.add(bx(w,h,d,green,s*50,H+.6+h/2,z),bx(w-1.2,.6,d-1.2,green,s*50,H+.6+h+.3,z))});g.add(bx(8,.8,4,S.steel,s*50,H+1,2))});reg('BLD-009',g)}

// ---------- props, hologram, kendaraan
function crate(x,y,z,ry){const c=new THREE.Group();c.position.set(x,y,z);c.rotation.y=ry||0;c.add(bx(1.3,.9,1.7,ST(0x8a8250,.8),0,.45,0),bx(1.34,.12,1.74,ST(0x5d5a38,.8),0,.5,0),bx(1.34,.9,.14,ST(0x5d5a38,.8),0,.45,0));return c}
{const g=new THREE.Group();[[-14,4.8,-12,.3],[-16.5,4.8,-10.4,-.2],[14,4.8,-12,.5],[16.5,4.8,-11,.1],[-30,4.8,-4,.4],[-27.5,4.8,-2.8,0],[30,4.8,-4,-.3],[27.5,4.8,-2.5,.2],[-33,4.8,-14,.2],[33,4.8,-13,0],[-11,8.4,-18.6,.2],[11,8.4,-18.2,-.3]].forEach(([x,y,z,r])=>g.add(crate(x,y,z,r)));reg('PRP-003',g)}
function hover(sc){const g=new THREE.Group(),body=new THREE.Mesh(new THREE.SphereGeometry(1,20,12),S.hov);body.scale.set(2.6,.6,1.1);body.position.y=.9;
 const can=new THREE.Mesh(new THREE.SphereGeometry(.7,16,10,0,PI*2,0,PI/2),S.glassB);can.scale.set(1.4,.8,.9);can.position.set(.5,1.15,0);const navy=ST(0x2b4a8a,.5,.3);g.add(body,can,bx(3.7,.1,1.95,navy,0,.95,0),bx(4.4,.22,1.5,S.dgray,0,.5,0));
 [-.55,.55].forEach(z=>{const e=cyl(.32,.9,S.steel,-2.3,.9,z,12);e.rotation.z=PI/2;const f=cyl(.27,.05,EM(0xffa030),-2.78,.9,z,12);f.rotation.z=PI/2;g.add(e,f,bx(.9,.45,.08,navy,-1.5,1.45,z*1.15))});g.scale.setScalar(sc);return g}
[[-21,-9,.6,1],[19.5,-11,-.4,1.15],[-9,-3.5,2.2,1],[27,-5,-.9,1]].forEach(([x,z,ry,sc],i)=>{const h=hover(sc);h.rotation.y=ry;h.position.set(x,5.3,z);anim.push(t=>{h.position.y=5.3+Math.sin(t*1.5+i)*.08});reg('VEH-00'+(i+1),h)});
{const g=new THREE.Group();[-1,1].forEach(s=>{const l=new THREE.Group();l.position.set(s*27,4.8,2);const h=7;l.add(cyl(.5,.4,S.dgray,0,.2,0,12),cyl(.14,h,S.steel,0,h/2,0,10));const rot=new THREE.Group();rot.position.y=h;[0,PI/2].forEach(a=>{const b=bx(3.2,.1,.2,S.steel,0,0,0);b.rotation.y=a;rot.add(b)});[[1.6,0],[-1.6,0],[0,1.6],[0,-1.6]].forEach(([x,z])=>rot.add(sph(.22,EM(0xfffff0),x,-.1,z)));l.add(rot);anim.push((t,dt)=>{rot.rotation.y+=dt*1.2});g.add(l)});reg('PRP-001',g)}
{const g=new THREE.Group();[[-22,5.6],[-17,5.6],[17,5.6],[22,5.6],[-31,5.6],[31,5.6]].forEach(([x,z])=>{const b=new THREE.Group();b.position.set(x,4.8,z);[-.22,0,.22].forEach(d=>b.add(bx(2.4,.07,.18,S.wood,0,.5,d)));[0,.18].forEach((d,i)=>b.add(bx(2.4,.07,.15,S.wood,0,.85+i*.2,-.3)));[-1.1,1.1].forEach(s=>b.add(bx(.08,.5,.55,S.steel,s,.25,0),bx(.08,.5,.08,S.steel,s,.75,-.3)));g.add(b)});reg('PRP-002',g)}
{const g=new THREE.Group();[-1,1].forEach(s=>{const x=s*17;g.add(bx(.1,2.4,.1,S.steel,x,5.9+.3,-13.5),pl(3,3.4,new THREE.MeshBasicMaterial({map:shieldT,transparent:true,opacity:.95,side:THREE.DoubleSide,depthWrite:false}),x,8.4,-13.5),bx(.8,.3,.8,S.dgray,x,4.95,-13.5))});anim.push(t=>{g.position.y=Math.sin(t*1.6)*.12});reg('FX-101',g)}
{const g=new THREE.Group();g.position.set(0,8.4,-17.4);const m=ST(0xf2c315,.6);g.add(sph(.4,m,0,.55,0),sph(.32,m,0,1.1,.08),cyl(.1,.5,m,-.2,.12,0,8),cyl(.1,.5,m,.2,.12,0,8));reg('PRP-005',g)}

// ---------- label & bayangan
function label(t,x,y,z){const s=new THREE.Sprite(new THREE.SpriteMaterial({map:tex(380,72,(c,w,h)=>{c.fillStyle='rgba(5,10,16,.82)';c.fillRect(0,0,w,h);c.strokeStyle='#00f0ff';c.lineWidth=3;c.strokeRect(2,2,w-4,h-4);glow(c,t,w/2,h/2,'700 28px "Chakra Petch"','#00f0ff',6)}),depthTest:false,transparent:true}));s.position.set(x,y,z);s.scale.set(8,1.5,1);labels.add(s)}
[['DATS EXTERIOR OFFICE',0,47,-22],['PAPAN DATS',-47,17,29],['GATE 01',47,17,29],['TANGGA UTAMA',0,10,12],['GATE 01 (kiri)',-15,7.4,12],['GATE 01 (kanan)',15,7.4,12],['PODIUM HQ',0,12,-12],['DATS DATA TOWER',0,36.5,-19]].forEach(a=>label(...a));
REG.forEach(r=>r.g.traverse(o=>{if(o.isMesh&&!o.userData.nopick){const m=o.material;o.castShadow=!m.transparent&&!m.isMeshBasicMaterial;o.receiveShadow=!!m.isMeshStandardMaterial}}));

return { REG, anim, blink, bob, labels, sun }
}
