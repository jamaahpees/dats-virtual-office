#!/usr/bin/env python3
"""Optional offscreen asset renders. Requires pyrender and EGL/OpenGL, besides build dependencies."""
import os
import io
os.environ.setdefault('PYOPENGL_PLATFORM','egl')
from pathlib import Path
import numpy as np
if not hasattr(np,'infty'): np.infty=np.inf  # pyrender 0.1.45 / NumPy 2 compatibility
import trimesh
import pyrender
from PIL import Image
ROOT=Path(__file__).resolve().parents[1]

def camera_pose(eye,target):
    eye=np.array(eye,float);target=np.array(target,float)
    z=eye-target;z/=np.linalg.norm(z);x=np.cross([0,1,0],z);x/=np.linalg.norm(x);y=np.cross(z,x)
    pose=np.eye(4);pose[:3,:3]=np.stack([x,y,z],axis=1);pose[:3,3]=eye
    return pose

def render(mode,eye,target,mag):
    source=trimesh.load(ROOT/'models/mosque-standard.glb',force='scene')
    scene=pyrender.Scene(bg_color=[.77,.81,.76,1],ambient_light=[.5,.5,.5])
    for name in source.graph.nodes_geometry:
        layer=name.split('__')[0]
        if mode!='exterior' and layer in ['roof','front-shell','doors','minarets']:continue
        pose,geo=source.graph[name];mesh=pyrender.Mesh.from_trimesh(source.geometry[geo],smooth=False)
        scene.add(mesh,pose=pose)
    ground=trimesh.creation.box(extents=[200,.1,200]);ground.apply_translation([0,-.13,0]);ground.visual.vertex_colors=[155,174,153,255]
    scene.add(pyrender.Mesh.from_trimesh(ground))
    camera=pyrender.OrthographicCamera(xmag=mag*4/3,ymag=mag,zfar=150)
    scene.add(camera,pose=camera_pose(eye,target))
    for pos,power,color in [([12,25,15],3.2,[1,.9,.72]),([-12,10,5],1.6,[.75,.86,1]),([0,12,-10],1.2,[1,1,.88])]:
        scene.add(pyrender.DirectionalLight(color=color,intensity=power),pose=camera_pose(pos,[0,0,0]))
    renderer=pyrender.OffscreenRenderer(1280,960)
    color,depth=renderer.render(scene,flags=pyrender.RenderFlags.SHADOWS_DIRECTIONAL)
    dest=ROOT/'preview/images';dest.mkdir(exist_ok=True)
    output=io.BytesIO();Image.fromarray(color).save(output,format='PNG')
    payload=output.getvalue();Image.open(io.BytesIO(payload)).verify()
    temporary=dest/(mode+'.tmp');temporary.write_bytes(payload);temporary.replace(dest/(mode+'.png'))
    renderer.delete();print(mode,flush=True)

if __name__=='__main__':
    render('exterior',[22,17,27],[0,3.3,0],11.5)
    render('interior',[17,20,26],[0,2,0],10.5)
    render('mihrab',[0,4.5,14],[0,2.5,-4],6.2)
