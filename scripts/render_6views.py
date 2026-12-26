"""Six material views in a disposable background session. No scene writes."""
from pathlib import Path
import argparse
import sys
import json
import hashlib
import bpy
import numpy as np
from mathutils import Vector, Matrix

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/"scripts"))
from png_privacy import strip_png
ap=argparse.ArgumentParser()
ap.add_argument("--size",type=int,default=960)
ap.add_argument("--samples",type=int,default=16)
ap.add_argument("--frame",type=int,default=1)
ap.add_argument("--out",default="work/preview_v003/views")
ap.add_argument("--device",choices=("OPTIX","CPU"),default="OPTIX")
args=ap.parse_args(sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else [])
if not (400<=args.size<=960 and 1<=args.samples<=48 and args.frame==1):
    ap.error("Six review stills only. Frame 1, 400-960 px, 1-48 samples.")
out=(root/args.out).resolve()
assert out.is_relative_to(root) and bpy.app.background and bpy.app.version==(4,5,18)
assert Path(bpy.data.filepath).resolve()==root/"gt_studio_headphones.blend"
out.mkdir(exist_ok=True,parents=True)
if list(out.glob("*.png")) or (out/"views.json").exists():
    raise FileExistsError("Use a new preview directory")
N=args.size
sc=bpy.context.scene
assert sc.get("Revision")=="v002"
sc.frame_set(args.frame)
sc.render.engine="CYCLES"
sc.cycles.samples=args.samples
sc.cycles.use_denoising=True
sc.cycles.denoiser='OPENIMAGEDENOISE'
sc.cycles.use_adaptive_sampling=False
sc.cycles.max_bounces=5
sc.cycles.seed=23292
sc.render.film_transparent=True
sc.render.use_stamp=False
sc.render.use_stamp_filename=False
sc.render.image_settings.file_format="PNG"
sc.render.image_settings.color_mode="RGBA"
sc.render.image_settings.color_depth="8"
sc.render.resolution_x=sc.render.resolution_y=N
sc.render.resolution_percentage=100
sc.render.use_persistent_data=True
devices=["CPU"]
if args.device=="OPTIX":
    p=bpy.context.preferences.addons["cycles"].preferences
    p.compute_device_type="OPTIX"
    p.refresh_devices()
    for d in p.devices: d.use=(d.type=="OPTIX")
    devices=[d.name for d in p.devices if d.use]
    if not devices: raise RuntimeError("No OptiX device enabled")
    sc.cycles.device="GPU"
else:
    sc.cycles.device="CPU"
print("Cycles",sc.cycles.device,args.device,devices,"samples",args.samples,flush=True)
cam=sc.camera
cam.data.type='ORTHO'
dg=bpy.context.evaluated_depsgraph_get()
# Curve bounding boxes can include their unit-radius control points.
# Measure the tessellated surfaces, including all trim, stitches and cable.
points=[]
for ob in sc.objects:
    if ob.type in {"MESH","CURVE"} and not ob.hide_render:
        assert ob.visible_camera and ob.visible_get(),ob.name
        o=ob.evaluated_get(dg)
        surface=o.to_mesh()
        try:
            v=np.empty(3*len(surface.vertices),np.float32)
            surface.vertices.foreach_get('co',v)
            matrix=np.asarray(o.matrix_world)
            xyz=v.reshape(-1,3)@matrix[:3,:3].T+matrix[:3,3]
            assert np.isfinite(xyz).all() and len(xyz),ob.name
            points.extend((xyz.min(axis=0),xyz.max(axis=0)))
        finally:
            o.to_mesh_clear()
points=np.array(points)
center=Vector((points.min(axis=0)+points.max(axis=0))*.5)
dims=np.ptp(points,axis=0)
span=float(dims.max()*1.135)
assert .27<span<.4,span
print("Surface size mm",np.round(dims*1000,3),"ortho mm",round(span*1000,3),flush=True)
cam.data.ortho_scale=span
views=[("front",(0,-1,0),(0,0,1)),("right",(1,0,0),(0,0,1)),
       ("back",(0,1,0),(0,0,1)),("left",(-1,0,0),(0,0,1)),
       ("top",(0,0,1),(0,1,0)),("bottom",(0,0,-1),(0,-1,0))]
meta=dict(frame=args.frame,engine="Cycles",backend=args.device,devices=devices,samples=args.samples,
          resolution=N,projection="ORTHO",center_m=list(center),span_m=span,
          view_transform=sc.view_settings.view_transform,look=sc.view_settings.look,
          dimensions_mm=list(dims*1000),surface_objects=len(points)//2,
          source_sha256=hashlib.sha256(Path(bpy.data.filepath).read_bytes()).hexdigest(),
          material_override=False,mask_origin="top left",views=[])
def read_png(path,w,h):
    img=bpy.data.images.load(str(path),check_existing=False)
    assert tuple(img.size)==(w,h) and img.channels==4,path.name
    pixels=np.empty(w*h*4,dtype=np.float32)
    img.pixels.foreach_get(pixels)
    bpy.data.images.remove(img)
    assert np.isfinite(pixels).all()
    return pixels.reshape(h,w,4)[::-1]
# A small pixel alphabet keeps the contact sheet independent of installed fonts.
glyphs={
'A':[14,17,17,31,17,17,17],'B':[30,17,17,30,17,17,30],'C':[15,16,16,16,16,16,15],
'E':[31,16,16,30,16,16,31],'F':[31,16,16,30,16,16,16],'G':[15,16,16,23,17,17,15],
'H':[17,17,17,31,17,17,17],'I':[31,4,4,4,4,4,31],'K':[17,18,20,24,20,18,17],
'L':[16,16,16,16,16,16,31],'M':[17,27,21,21,17,17,17],'N':[17,25,25,21,19,19,17],
'O':[14,17,17,17,17,17,14],'P':[30,17,17,30,16,16,16],'R':[30,17,17,30,20,18,17],
'T':[31,4,4,4,4,4,4]}
glyphs.update({'0':[14,17,19,21,25,17,14],'1':[4,12,4,4,4,4,14],
               '2':[14,17,1,2,4,8,31],'3':[30,1,1,14,1,1,30],
               '4':[2,6,10,18,31,2,2],'5':[31,16,16,30,1,1,30],
               '6':[14,16,16,30,17,17,14]})
def label(tile,name,number):
    s=max(1,T//320)
    tile[10*s:17*s,12*s:15*s,:3]=[.68,.39,.21]
    for k,c in enumerate(f"{number:02d} "+name.upper()):
        if c==" ": continue
        for j,row in enumerate(glyphs[c]):
            for i in range(5):
                if row & (16>>i):
                    x=(21+k*8+i)*s
                    y=(10+j)*s
                    tile[y:y+s,x:x+s,:3]=[.12,.22,.25]
# Keep all original pixels and label only the empty upper-left margin.
T=N
sheet=np.ones((2*T,3*T,4),dtype=np.float32)
gy,gx=np.mgrid[-1:1:complex(T),-1:1:complex(T)]
backdrop=np.array([.954,.959,.949])-(gx*gx+gy*gy)[:,:,None]*.032
for i,(name,direction,up) in enumerate(views):
    direction=Vector(direction)
    up=Vector(up)
    cam.location=center+direction*.8
    cam.rotation_euler=Matrix((up.cross(direction),up,direction)).transposed().to_euler()
    path=out/f"{i+1:02d}_{name}.png"
    sc.render.filepath=str(path)
    assert 'FINISHED' in bpy.ops.render.render(write_still=True)
    strip_png(path)
    pixels=read_png(path,N,N)
    alpha=pixels[:,:,3:]
    y,x=np.where(alpha[:,:,0]>0)
    assert x.size>0 and pixels[alpha[:,:,0]>.9,:3].std()>.001,name
    rect=[int(a) for a in (x.min(),y.min(),x.max(),y.max())]
    margin=min(rect[0],rect[1],N-1-rect[2],N-1-rect[3])
    extent=[rect[2]-rect[0]+1,rect[3]-rect[1]+1]
    expected=np.array([np.abs(np.asarray(up.cross(direction)))@dims,np.abs(np.asarray(up))@dims])*N/span
    assert margin>=N*.045 and max(extent)>=N*.56 and x.size>N*N*.041,(name,rect)
    assert max(abs(expected-extent))<max(6,N*.012),(name,extent,expected)
    print("QA",path.name,N,N,"alpha_bounds",rect,"margin_px",margin,flush=True)
    meta["views"].append(dict(file=path.name,direction=list(direction),up=list(up),
        alpha_bounds=rect,extent_px=extent,margin_px=margin,visible_pixels=int(x.size),sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
    row,col=divmod(i,3)
    tile=sheet[row*T:(row+1)*T,col*T:(col+1)*T]
    assert not alpha[:18*max(1,T//320),:100*max(1,T//320)].any()
    tile[:,:,:3]=pixels[:,:,:3]*alpha+backdrop*(1-alpha)
    tile[:,0,:3]=tile[0,:,:3]=[.75,.79,.79]
    label(tile,name,i+1)
assert len(set(v["sha256"] for v in meta["views"]))==6
img=bpy.data.images.new("Audit",width=3*T,height=2*T,alpha=True,float_buffer=False)
img.colorspace_settings.name="sRGB"
img.pixels.foreach_set(sheet[::-1].copy().ravel())
img.filepath_raw=str(out/"six_view_audit.png")
img.file_format='PNG'
img.save()
strip_png(img.filepath_raw)
audit=read_png(Path(img.filepath_raw),3*T,2*T)
assert audit[:,:,:3].std()>.005
meta["sheet"]={"file":"six_view_audit.png","size":[3*T,2*T],"sha256":hashlib.sha256(Path(img.filepath_raw).read_bytes()).hexdigest()}
(out/"views.json").write_text(json.dumps(meta,indent=2),encoding="utf8")
print("PASS six original PNG files and six_view_audit.png",3*T,2*T,"minimum margin",min(v["margin_px"] for v in meta["views"]))
