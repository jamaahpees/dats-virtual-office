#!/usr/bin/env python3
"""Procedural game-asset mosque; dependencies: trimesh, numpy, Pillow. Y-up, +Z entry."""
from pathlib import Path
from collections import defaultdict
import math, json, argparse
import numpy as np
import trimesh as tm
from PIL import Image, ImageDraw, ImageFont

ROOT=Path(__file__).resolve().parents[1]
MAT={}
PI=math.pi

def material(name,color,metal=0,rough=.65,emissive=None,image=None):
    kw=dict(name=name,baseColorFactor=list(color)+[255],metallicFactor=metal,roughnessFactor=rough,doubleSided=True)
    if emissive: kw['emissiveFactor']=emissive
    if image: kw['baseColorTexture']=Image.open(image)
    MAT[name]=tm.visual.material.PBRMaterial(**kw)

def appearance(mesh,mat,uv=None):
    mesh.metadata['material_key']=mat
    if uv is None:
        v=mesh.vertices
        uv=np.column_stack([v[:,0],v[:,1]])
    mesh.visual=tm.visual.TextureVisuals(uv=uv,material=MAT[mat])
    return mesh

def box(size,pos=(0,0,0),mat='stone'):
    m=tm.creation.box(extents=size);m.apply_translation(pos);return appearance(m,mat)

def cyl(radius,height,pos=(0,0,0),mat='gold',sections=24):
    m=tm.creation.cylinder(radius,height,sections=sections)
    m.apply_transform(tm.transformations.rotation_matrix(-PI/2,[1,0,0]));m.apply_translation(pos)
    return appearance(m,mat)

def beam(a,b,r=.025,mat='gold',sections=6):
    a=np.array(a,float);b=np.array(b,float);d=b-a
    m=tm.creation.cylinder(r,float(np.linalg.norm(d)),sections=sections)
    T=tm.geometry.align_vectors([0,0,1],d);T[:3,3]=(a+b)/2;m.apply_transform(T)
    return appearance(m,mat)

def lathe(points,mat='gold',segments=40):
    v=[];f=[]
    for r,y in points:
        for j in range(segments):
            a=2*PI*j/segments;v.append([r*math.cos(a),y,r*math.sin(a)])
    for i in range(len(points)-1):
        for j in range(segments):
            a=i*segments+j;b=i*segments+(j+1)%segments;c=b+segments;d=a+segments
            f.extend([[a,b,c],[a,c,d]])
    m=tm.Trimesh(v,f,process=False);m.fix_normals();return appearance(m,mat)

def moved(mesh,p):
    m=mesh.copy();m.apply_translation(p);return m

def archpath(width,height,n=24):
    spring=height-width*.60
    return [(-width/2,0),(-width/2,spring)]+[(float(x),spring+(height-spring)*max(0,1-(abs(x)/(width/2))**.85)) for x in np.linspace(-width/2,width/2,n+1)[1:-1]]+[(width/2,spring),(width/2,0)]

def archframe(width,height,thickness=.18,depth=.18,mat='stone',n=24):
    inner=archpath(width,height,n);outer=[(x+(thickness if x>=0 else -thickness),y+thickness) for x,y in inner]
    outer[0]=(outer[0][0],0);outer[-1]=(outer[-1][0],0)
    v=[];f=[]
    for z in [-depth/2,depth/2]:
        v += [[x,y,z] for x,y in inner]+[[x,y,z] for x,y in outer]
    l=len(inner)
    for i in range(l-1):
        for off in [0,2*l]:
            f.extend([[off+i,off+i+1,off+l+i+1],[off+i,off+l+i+1,off+l+i]])
        for off in [0,l]:
            f.extend([[off+i,off+i+1,2*l+off+i+1],[off+i,2*l+off+i+1,2*l+off+i]])
    m=tm.Trimesh(v,f,process=False);m.fix_normals();return appearance(m,mat)

def star(x,y,z,r=.25,mat='gold',points=8):
    pts=[]
    for j in range(points*2):
        a=PI/2+j*PI/points;rr=r if j%2==0 else r*.48
        pts.append([x+rr*math.cos(a),y+rr*math.sin(a),z])
    return [beam(pts[j],pts[(j+1)%len(pts)],.018,mat,4) for j in range(len(pts))]

def lattice(width,height,z=0,step=.58,low=False):
    out=[]; spring=height-width*.60
    for x in np.arange(-width/2+.22,width/2,.48 if low else step):
        for y in np.arange(.35,height,.64 if low else step):
            if y+.25<spring+(height-spring)*max(0,1-(abs(x)/(width/2))**.85):
                out+=star(x,y,z,.21,'gold',4 if low else 8)
    return out

def quad(width,height,mat,pos=(0,0,0),horizontal=False):
    v=np.array([[-width/2,0,0],[width/2,0,0],[width/2,height,0],[-width/2,height,0]],float)
    if horizontal: v=np.array([[-width/2,0,-height/2],[width/2,0,-height/2],[width/2,0,height/2],[-width/2,0,height/2]])
    v+=pos
    return appearance(tm.Trimesh(v,[[0,1,2],[0,2,3]],process=False),mat,np.array([[0,0],[1,0],[1,1],[0,1]]))

def make_textures():
    out=ROOT/'materials';out.mkdir(exist_ok=True,parents=True)
    # Deterministic code-native material maps, not edited/extracted reference photographs.
    n=512;rng=np.random.default_rng(8)
    y,x=np.mgrid[0:n,0:n];vein=np.sin(x*.032+np.sin(y*.027)*1.8+np.sin(x*.009+y*.006)*2)
    base=np.zeros((n,n,3),float)+np.array([235,224,202]);base+=rng.normal(0,1.2,(n,n,1));base-=((vein>.96)*13)[...,None]
    Image.fromarray(np.uint8(np.clip(base,0,255))).save(out/'stone-marble-basecolor.png')
    im=Image.new('RGB',(512,512),(14,62,46));d=ImageDraw.Draw(im)
    for pad,w in [(14,4),(29,2),(48,4)]:d.rectangle((pad,pad,511-pad,511-pad),outline=(185,145,59),width=w)
    for xx in range(50,470,30):
        for yy in [21,490]:d.polygon([(xx,yy-5),(xx+5,yy),(xx,yy+5),(xx-5,yy)],outline=(205,164,74))
    for yy in range(50,470,30):
        for xx in [21,490]:d.polygon([(xx,yy-5),(xx+5,yy),(xx,yy+5),(xx-5,yy)],outline=(205,164,74))
    for yy in range(82,440,36):
        for xx in range(80,440,36):d.ellipse((xx-5,yy-7,xx+5,yy+7),outline=(20,74,55),width=2)
    im.save(out/'emerald-prayer-rug-basecolor.png')
    font_path='/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
    if not Path(font_path).exists():raise RuntimeError('Provide an Arabic-capable font at font_path in make_textures')
    for file,text in [('allah','الله'),('muhammad','محمد')]:
        im=Image.new('RGBA',(512,512),(0,0,0,0));d=ImageDraw.Draw(im)
        d.ellipse((6,6,506,506),fill=(7,43,33,255),outline=(215,173,76,255),width=18)
        d.ellipse((34,34,478,478),outline=(159,122,45,255),width=3)
        ft=ImageFont.truetype(font_path,210 if file=='allah' else 175)
        bounds=d.textbbox((0,0),text,font=ft,direction='rtl');w=bounds[2]-bounds[0];h=bounds[3]-bounds[1]
        d.text(((512-w)/2-bounds[0],(512-h)/2-bounds[1]-5),text,font=ft,fill=(235,188,85),direction='rtl')
        im.save(out/f'medallion-{file}.png')
    # Source vector word labels: editable and unambiguous; no pseudo-calligraphy.
    for file,text in [('allah','الله'),('muhammad','محمد')]:
        (out/f'medallion-{file}.svg').write_text(f'<svg xmlns="http://www.w3.org/2000/svg" width="512" height="512" viewBox="0 0 512 512"><circle cx="256" cy="256" r="245" fill="#072b21" stroke="#d7ad4c" stroke-width="18"/><text x="256" y="315" text-anchor="middle" font-family="DejaVu Sans, sans-serif" font-size="180" fill="#ebbc55">{text}</text></svg>')
    material('stone',(239,228,205),rough=.6,image=out/'stone-marble-basecolor.png')
    material('cream',(238,226,198),rough=.64)
    material('gold',(205,156,55),metal=.72,rough=.3)
    material('goldlight',(235,186,82),metal=.48,rough=.35)
    material('green',(10,48,35),rough=.8)
    material('rug',(255,255,255),rough=.95,image=out/'emerald-prayer-rug-basecolor.png')
    material('wood',(61,35,20),rough=.65)
    material('leaf',(31,88,51),rough=.85)
    material('leaflight',(64,121,60),rough=.85)
    material('light',(255,225,155),rough=.5,emissive=[1,.67,.28])
    material('metal',(98,103,100),metal=.85,rough=.28)
    material('dark',(12,22,24),rough=.7)
    for word in ['allah','muhammad']:
        material(word,(255,255,255),rough=.75,image=out/f'medallion-{word}.png')
        MAT[word].alphaMode='MASK';MAT[word].alphaCutoff=.5

def build_library(low=False):
    S=12 if low else 32
    assets={}
    def add(name,parts): assets[name]=parts
    add('foundation',[box([18,.18,14.5],[0,.09,0]),box([17.8,.1,14.3],[0,.23,0],'cream')])
    add('hall-floor',[box([15.5,.12,10.4],[0,.34,-.5],'stone')])
    add('front-steps',[box([6.2,.10,2],[0,.05,0],'stone'),box([5.9,.10,1.45],[0,.15,-.25],'stone'),box([5.6,.08,.9],[0,.24,-.52],'stone'),box([6.05,.025,.025],[0,.10,.97],'light'),box([5.75,.025,.025],[0,.20,.46],'light')])
    # Full-height wall, arch opening remains physically open.
    def window(w=3,h=4.5):
        parts=[box([.30,h,.28],[-w/2+.15,h/2,0]),box([.30,h,.28],[w/2-.15,h/2,0]),box([w,.45,.28],[0,h-.225,0]),archframe(w-.8,h-.75,.22,.36)]
        parts+=[moved(archframe(w-.8,h-.75,.045,.10,'gold'),[0,0,.22])]
        parts+=lattice(w-.85,h-.78,.03,low=low)
        # Fill triangular spandrels with upper strips rather than opaque panes.
        return parts
    add('arched-window',window())
    add('plain-wall',[box([3,4.5,.28],[0,2.25,0]),box([3,.14,.38],[0,.25,0],'goldlight'),box([3,.16,.38],[0,4.35,0],'goldlight')])
    add('rear-wall',[box([15.5,4.65,.3],[0,2.325,0]),box([15.6,.18,.42],[0,4.55,0],'goldlight')])
    add('entrance-portal',[archframe(4.3,5.0,.42,.65,'stone',S),moved(archframe(4.3,5.0,.065,.12,'light',S),[0,.025,.37]),moved(archframe(4.55,5.23,.075,.10,'gold',S),[0,0,.36]),box([5.3,.26,.8],[0,5.50,0]),box([5.5,.13,.96],[0,5.70,0],'goldlight')])
    add('column',[box([.74,.22,.74],[0,.11,0]),box([.59,.16,.59],[0,.30,0],'goldlight'),cyl(.23,3.55,[0,2.15,0],'stone',S),cyl(.30,.16,[0,.55,0],'gold',S),cyl(.30,.18,[0,3.95,0],'gold',S),box([.64,.25,.64],[0,4.16,0]),box([.78,.12,.78],[0,4.35,0],'goldlight')])
    # Continuous rectangular roof slab around a circular dome opening.
    angles=sorted(set(list(np.linspace(0,2*PI,65)[:-1])+[math.atan2(z,x)%(2*PI) for x in [-7.75,7.75] for z in [-5.4,5.4]]))
    verts=[];faces=[]
    for a in angles:
        c,s=math.cos(a),math.sin(a);r=min(7.75/max(abs(c),1e-9),5.4/max(abs(s),1e-9))
        verts.extend([[3.47*c,0,3.47*s],[r*c,0,r*s],[3.47*c,.24,3.47*s],[r*c,.24,r*s]])
    for j in range(len(angles)):
        a=j*4;b=((j+1)%len(angles))*4
        for u,v,w,x in [(a,b,b+1,a+1),(a+2,a+3,b+3,b+2),(a,a+2,b+2,b),(a+1,b+1,b+3,a+3)]:faces.extend([[u,v,w],[u,w,x]])
    slab=tm.Trimesh(verts,faces,process=False);slab.fix_normals();parts=[appearance(slab,'stone')]
    parts += [box([16,.20,.38],[0,.22,z],'goldlight') for z in [-5.5,5.5]]
    parts += [box([.38,.20,11.0],[x,.22,0],'goldlight') for x in [-7.9,7.9]]
    add('roof-ring',parts)
    dome=[lathe([(3.55,0),(3.60,.18),(3.5,.35),(3.42,.75),(3.15,1.35),(2.70,2.0),(2.05,2.60),(1.30,3.10),(.60,3.48),(.12,3.65)],'goldlight',S*2)]
    dome += [cyl(3.66,.12,[0,.1,0],'gold',S*2)]
    for j in range(12 if low else 24):
        a=j*2*PI/(12 if low else 24)
        points=[(3.60,.22),(3.45,.75),(3.18,1.35),(2.73,2.0),(2.08,2.60),(1.33,3.10),(.63,3.48),(.15,3.65)]
        for (r,y),(r2,y2) in zip(points,points[1:]):dome.append(beam([r*math.cos(a),y,r*math.sin(a)],[r2*math.cos(a),y2,r2*math.sin(a)],.035,'gold',5))
    dome += [lathe([(.12,3.6),(.16,3.75),(.09,3.9),(.03,4.1)],'gold',S)]
    add('main-dome',dome)
    # Crescent is a slender partial torus, no text.
    cres=[];pts=[[.28*math.cos(t),.28*math.sin(t)+.28,0] for t in np.linspace(.5,2*PI-.5,24)]
    for a,b in zip(pts,pts[1:]):cres.append(beam(a,b,.04,'goldlight',6))
    cres.append(beam([0,-.18,0],[0,.01,0],.025,'gold',6));add('crescent',cres)
    mini=[lathe([(.62,0),(.66,.1),(.61,.35),(.44,.64),(.18,.82),(.02,.98)],'gold',S)]
    add('small-dome',mini)
    minaret=[box([1.35,.28,1.35],[0,.14,0]),cyl(.49,5.65,[0,3.08,0],'stone',S),cyl(.68,.20,[0,5.65,0],'goldlight',S),cyl(.76,.20,[0,5.9,0],'stone',S),cyl(.66,.18,[0,7.3,0],'stone',S),cyl(.56,.12,[0,7.47,0],'gold',S)]
    for a in np.linspace(0,2*PI,8,endpoint=False):
        x,z=.48*math.cos(a),.48*math.sin(a)
        minaret.append(cyl(.075,1.35,[x,6.61,z],'cream',8))
        minaret.append(beam([x,1,z],[x,5.35,z],.025,'goldlight',4))
    minaret += [moved(m,[0,7.5,0]) for m in mini]
    minaret += [moved(m,[0,8.55,0]) for m in cres]
    add('minaret',minaret)
    mihrab=[box([3.6,4.4,.20],[0,2.2,-.12],'cream'),archframe(2.55,3.7,.27,.2,'stone',S),moved(archframe(2.55,3.7,.045,.08,'light',S),[0,0,.14]),box([2.5,3.5,.06],[0,1.8,.02],'green')]
    mihrab+=lattice(2.5,3.65,.15,step=.40 if not low else .7,low=low)
    mihrab+=[box([3.05,.12,.5],[0,.06,.24]),box([2.75,.12,.38],[0,.18,.18])]
    add('mihrab-geometric',mihrab)
    for word in ['allah','muhammad']: add('medallion-'+word,[quad(1.4,1.4,word,[0,-.7,0])])
    add('prayer-rug',[quad(1.65,1.55,'rug',horizontal=True)])
    shelf=[box([1.6,.12,.48],[0,y,.0],'wood') for y in [.08,.55,1.02]]+[box([.1,1.1,.48],[x,.55,0],'wood') for x in [-.78,.78]]
    for x in [-.48,-.18,.16,.45]:shelf.append(box([.18,.30,.24],[x,.78,0],'green'))
    add('bookshelf',shelf)
    shoe=[box([1.8,.10,.55],[0,y,0],'wood') for y in [.08,.40,.72]]+[box([.08,.76,.55],[x,.38,0],'wood') for x in [-.87,0,.87]]
    add('shoe-rack',shoe)
    rehal=[]
    for a in [-.55,.55]:
        m=box([.68,.08,.48],[0,0,0],'wood');m.apply_transform(tm.transformations.rotation_matrix(a,[0,0,1]));m.apply_translation([0,.38,0]);rehal.append(m)
    rehal.append(box([.44,.045,.32],[0,.58,0],'green'));add('rehal',rehal)
    minbar=[]
    for i in range(5):minbar.append(box([1.1,.20*(i+1),.4],[0,.1*(i+1),.8-i*.4],'wood'))
    for x in [-.53,.53]:
        minbar+=[beam([x,.3,1],[x,1.5,-.9],.045,'gold',6),beam([x,0,-.9],[x,1.65,-.9],.05,'wood',6)]
    minbar+=[box([1.1,.8,.10],[0,1.5,-.9],'wood')]+star(0,1.53,-.83,.31)
    add('minbar',minbar)
    lantern=[cyl(.20,.58,[0,.43,0],'light',6),lathe([(.0,0),(.25,.10),(.19,.17)],'gold',6),lathe([(.19,.74),(.27,.78),(.07,.98)],'gold',6)]
    for a in np.linspace(0,2*PI,6,endpoint=False):lantern.append(beam([.205*math.cos(a),.14,.205*math.sin(a)],[.205*math.cos(a),.77,.205*math.sin(a)],.022,'gold',4))
    add('lantern',lantern)
    chandelier=[moved(m,[0,-1.0,0]) for m in lantern]+[beam([0,0,0],[0,.8,0],.024,'gold',6)]
    for a in np.linspace(0,2*PI,6,endpoint=False):
        x,z=.7*math.cos(a),.7*math.sin(a);chandelier.append(beam([0,-.3,0],[x,-.3,z],.035,'gold',6))
        chandelier.append(cyl(.075,.28,[x,-.17,z],'light',8))
    add('chandelier',chandelier)
    planter=[lathe([(.37,0),(.43,.08),(.43,.55),(.48,.65),(.40,.69)],'stone',S)]
    for j in range(7 if low else 11):
        a=j*2*PI/(7 if low else 11);h=1.35+.3*math.sin(j*2);reach=.70
        end=np.array([reach*math.cos(a),h,reach*math.sin(a)])
        planter.append(beam([0,.60,0],end,.018,'wood',5))
        side=np.array([-math.sin(a),0,math.cos(a)])
        for t in [.35,.55,.75,.92]:
            c=np.array([0,.60,0])*(1-t)+end*t
            for sign in [-1,1]:
                tip=c+side*sign*.26+np.array([.12*math.cos(a),-.12,.12*math.sin(a)])
                v=[c,c+np.array([.10*math.cos(a),.055,.10*math.sin(a)]),tip,c-np.array([.07*math.cos(a),.03,.07*math.sin(a)])]
                planter.append(appearance(tm.Trimesh(v,[[0,1,2],[0,2,3]],process=False),'leaf' if j%2 else 'leaflight'))
    add('palm-planter',planter)
    wudu=[box([2.5,.12,1.25],[0,.06,0],'stone'),box([2.5,.7,.20],[0,.40,-.48],'cream'),box([2.2,.04,.12],[0,.145,-.22],'dark')]
    for x in [-.8,0,.8]:
        wudu += [cyl(.18,.28,[x,.28,.32],'stone',S),beam([x,.75,-.38],[x,.75,-.05],.026,'metal',8),beam([x,.75,-.05],[x,.67,-.05],.03,'metal',8)]
    add('wudu-station',wudu)
    add('bench',[box([1.8,.12,.5],[0,.45,0],'wood')]+[box([.1,.45,.45],[x,.225,0],'gold') for x in [-.65,.65]])
    add('digital-panel',[box([1.65,.65,.09],[0,0,0],'gold'),box([1.51,.51,.03],[0,0,.055],'dark')])
    add('clock',[cyl(.37,.08,[0,0,0],'gold',S)])
    # Door module hinge at origin, panel extends +X; rotation driven by integration if needed.
    door=[box([1.6,3.3,.12],[.8,1.65,0],'wood'),box([1.45,3.1,.04],[.8,1.65,.08],'green')]
    for x in [.14,1.46]:door.append(box([.055,3.1,.05],[x,1.65,.12],'gold'))
    for y in [.15,3.15]:door.append(box([1.35,.055,.05],[.8,y,.12],'gold'))
    for y in [.65,1.45,2.25]:door+=star(.8,y,.13,.32,'gold',8)
    door.append(beam([1.35,1.35,.18],[1.35,1.65,.18],.025,'gold',8));add('door-leaf',door)
    return assets

def pack_meshes(parts):
    groups=defaultdict(list)
    for m in parts:groups[m.metadata['material_key']].append(m)
    out={}
    for mat,meshes in groups.items():
        # All meshes within group share the exact material and UV channel.
        vertices=[];faces=[];uv=[];offset=0
        for m in meshes:
            vertices.extend(m.vertices);faces.extend(np.asarray(m.faces)+offset);uv.extend(m.visual.uv);offset+=len(m.vertices)
        combined=tm.Trimesh(vertices,faces,process=False);combined.fix_normals()
        out[mat]=appearance(combined,mat,np.array(uv))
    return out

def layout():
    items=[]
    def put(asset,pos=(0,0,0),yaw=0,layer='structure',name=None):
        items.append(dict(id=name or f'{asset}-{len(items):03}',asset=asset,position=list(pos),yaw=yaw,layer=layer))
    put('foundation',layer='floor');put('hall-floor',layer='floor')
    put('front-steps',(0,0,6.23),layer='floor')
    put('entrance-portal',(0,.29,4.6),layer='front-shell')
    put('rear-wall',(0,.40,-5.5),layer='rear-shell')
    for x in [-5.5,5.5]:put('arched-window',(x,.4,4.6),layer='front-shell')
    for x in [-7.7,7.7]:
        for z in [-3.55,-.5,2.55]:put('arched-window',(x,.4,z),PI/2,layer='side-shell')
    for x in [-7.2,-2.8,2.8,7.2]:
        for z in [-5.0,4.45]:put('column',(x,.4,z),layer='columns')
    put('roof-ring',(0,5.04,-.5),layer='roof');put('main-dome',(0,5.29,-.5),layer='roof')
    put('crescent',(0,9.55,-.5),layer='roof')
    for x in [-7.75,7.75]:
        put('minaret',(x,.28,3.7),layer='minarets')
        put('small-dome',(x,5.30,-4.9),layer='roof')
    put('mihrab-geometric',(0,.4,-5.12),layer='interior')
    for z in [-5.27,4.83]:
        layer='interior' if z<0 else 'front-shell'
        put('medallion-muhammad',(-5.45,3.24,z),layer=layer)
        put('medallion-allah',(5.45,3.36,z),layer=layer)
    for z in [-2.4,-.7,1.0,2.7]:
        for x in [-5.0,-3.2,-1.4,1.4,3.2,5.0]:put('prayer-rug',(x,.411,z),layer='carpet')
    for x in [-5.45,5.45]:put('bookshelf',(x,.4,-4.80),layer='interior')
    put('rehal',(-1.95,.4,-4.55),layer='interior');put('minbar',(2.85,.4,-4.30),layer='interior')
    put('chandelier',(0,4.30,-.5),layer='lighting')
    for x in [-4.5,4.5]:
        for z in [-2.8,2.0]:put('lantern',(x,3.50,z),layer='lighting')
    for x in [-2.55,2.55]:put('lantern',(x,2.4,5.03),layer='lighting')
    for x in [-8.0,8.0]:
        put('palm-planter',(x,.28,6.2),layer='landscape')
        put('palm-planter',(x,.28,-6.1),layer='landscape')
    for x in [-6.6,6.6]:put('palm-planter',(x,.4,-4.7),layer='landscape')
    put('shoe-rack',(-5.6,.28,5.35),layer='furniture');put('bench',(-5.6,.28,6.3),layer='furniture')
    put('wudu-station',(5.6,.28,5.85),layer='furniture')
    put('digital-panel',(-3.3,3.0,-5.25),layer='interior')
    put('door-leaf',(-2.12,.4,4.46),-1.3,layer='doors',name='door-left-hinge')
    put('door-leaf',(2.12,.4,4.46),PI+1.3,layer='doors',name='door-right-hinge')
    return items

def export(assets,items,low=False):
    meshes={asset:pack_meshes(parts) for asset,parts in assets.items()}
    scene=tm.Scene();moduleinfo=[]
    for asset,parts in meshes.items():
        if not low:
            sub=tm.Scene()
            for mat,m in parts.items():sub.add_geometry(m,geom_name=asset+'__'+mat,node_name=asset+'__'+mat)
            (ROOT/'models/modules'/f'{asset}.glb').write_bytes(sub.export(file_type='glb'))
            moduleinfo.append(dict(id=asset,file=f'models/modules/{asset}.glb',bounds=sub.bounds.tolist(),triangles=sum(len(m.faces) for m in parts.values())))
        for mat,m in parts.items():scene.geometry[asset+'__'+mat]=m
    for item in items:
        T=tm.transformations.rotation_matrix(item['yaw'],[0,1,0]);T[:3,3]=item['position']
        parent=item['layer']+'__'+item['id']
        scene.graph.update(frame_to=parent,frame_from=scene.graph.base_frame,matrix=T,metadata={'assetId':item['asset'],'layer':item['layer']})
        for mat in meshes[item['asset']]:scene.graph.update(frame_to=parent+'__'+mat,frame_from=parent,matrix=np.eye(4),geometry=item['asset']+'__'+mat)
    dest=ROOT/'models'/('mosque-low.glb' if low else 'mosque-standard.glb')
    dest.write_bytes(scene.export(file_type='glb'))
    stats=dict(file=str(dest.relative_to(ROOT)),bounds=scene.bounds.tolist(),instances=len(items),uniqueMeshes=len(scene.geometry),trianglesInstanced=sum(sum(len(m.faces) for m in meshes[item['asset']].values()) for item in items),bytes=dest.stat().st_size)
    return stats,moduleinfo

def main():
    for p in ['materials','models/modules','config']: (ROOT/p).mkdir(parents=True,exist_ok=True)
    make_textures();items=layout();stats,modules=export(build_library(False),items);low,_=export(build_library(True),items,True)
    manifest=dict(schemaVersion=1,name='DATS Golden Mosque Modular Kit',version='1.0.0',coordinateSystem={'up':'+Y','front':'+Z','qiblaVisual':'-Z','origin':'foundation-center-at-platform-level','unit':'one scene unit; no real-world structural scale asserted'},models=[stats,low],modules=modules,instances=items)
    (ROOT/'config/asset-manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    placement=dict(area={'width':20,'depth':16,'side':'right','platformTotalWidth':68,'platformXMin':-34,'platformXMax':34},assumedRegion={'xMin':14,'xMax':34,'zMin':-8,'zMax':8,'verifiedAgainstScene':False},root={'x':24,'y':None,'z':0,'yaw':0,'scale':1},floor2YRequired=True,footprint={'width':18,'depth':14.5},notes=['x=24 assumes rightmost 20 units of platform. Confirm right side against main camera.','Floor-2 elevation and actual platform polygon are unknown; do not guess y.','Resolve corner cutouts and access corridor using actual platform geometry before mounting.'])
    (ROOT/'config/placement-right-wing.json').write_text(json.dumps(placement,indent=2)+'\n')
    slots=[dict(id=f'saf-{row+1}-{col+1}',position=[x,.412,z],forward=[0,0,-1],row=row+1,column=col+1) for row,z in enumerate([-2.4,-.7,1.0,2.7]) for col,x in enumerate([-5.,-3.2,-1.4,1.4,3.2,5.])]
    nav=dict(schemaVersion=1,space='mosque-local',capacity=24,imam={'position':[0,.412,-4.15],'forward':[0,0,-1]},prayerSlots=slots,waypoints={'entry':[0,.30,7.05],'porch':[0,.4,5.8],'door':[0,.4,4.55],'aisle':[0,.412,2.9],'wudu':[5.6,.40,6.5],'shoes':[-5.6,.40,5.85],'exit':[0,.30,7.05]},centerAisle={'xMin':-.55,'xMax':.55,'zMin':-4.4,'zMax':5.0},requiresPathfindingIntegration=True,notes=['No walking/salat character animations included; anchors only.','Do not use visual prayer occupancy to block backend agent tasks.'])
    (ROOT/'config/navigation.json').write_text(json.dumps(nav,indent=2)+'\n')
    print(json.dumps({'standard':stats,'low':low,'modules':len(modules)},indent=2))

if __name__=='__main__':main()
