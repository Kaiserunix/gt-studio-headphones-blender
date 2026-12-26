"""Build the original millimetre-designed headphone assembly in a clean Blender process."""
from pathlib import Path
import shutil
import hashlib
import datetime
import argparse
import sys
from math import pi, sin, cos, radians, atan2, sqrt
import bpy
from mathutils import Vector, Matrix, Euler

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
from blend_ui import clean_new_build
parser = argparse.ArgumentParser(description="Build the GT headphone product scene")
parser.add_argument("--out",default="gt_studio_headphones.blend",help="new .blend inside the project")
parser.add_argument("--overwrite", action="store_true", help="back up and rebuild an existing blend")
args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
FILE = (ROOT/args.out).resolve()
if not (bpy.app.background and bpy.app.version == (4, 5, 18) and not bpy.data.filepath
        and "--factory-startup" in sys.argv and "--disable-autoexec" in sys.argv):
    raise RuntimeError("Start a clean, standalone Blender 4.5.18 background process")
if FILE.name!="gt_studio_headphones.blend" or (FILE.parent!=ROOT and not FILE.is_relative_to(ROOT/"work")):
    raise ValueError("Choose the default file or work/<directory>/gt_studio_headphones.blend")
FILE.parent.mkdir(parents=True,exist_ok=True)
def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
before=None
if FILE.exists():
    if not args.overwrite:
        raise FileExistsError("Use a new --out destination or opt into --overwrite")
    before=digest(FILE)
    backup=ROOT/"work"/"backup_v002_pre"/datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    backup.mkdir(parents=True)
    shutil.copy2(FILE,backup/FILE.name)
    assert digest(backup/FILE.name)==before
    print("Verified pre-build backup",backup.relative_to(ROOT),before)
# A new scene avoids carrying factory paint-tool asset references into the file.
factory=bpy.context.scene
sc=bpy.data.scenes.new("Studio | Foldable ANC")
bpy.context.window.scene=sc
bpy.data.scenes.remove(factory)
bpy.data.orphans_purge(do_recursive=True)
print("Version",bpy.app.version_string,sys.version,"offline",not bpy.app.online_access)
sc["Revision"]="v002"
sc["Inspection"]="For the driver, isolate the basket, diaphragm, suspension, voice coil, former, pole piece, magnet, return and pole plate of one side in Local View."
sc["Build source SHA256"]=digest(Path(__file__))
sc["Scale"]="1 BU = 1 m | 40 mm driver | 3.5 mm TRS"
sc.unit_settings.system = 'METRIC'
sc.unit_settings.scale_length = 1
sc.unit_settings.length_unit = 'MILLIMETERS'
sc.frame_start, sc.frame_end, sc.render.fps = 1, 120, 24
sc.render.engine = 'CYCLES'
sc.cycles.samples = 16
sc.render.filepath = "//"
sc.view_settings.view_transform = "AgX"
sc.view_settings.look = "AgX - Medium High Contrast"
groups = []
for name in ("01_Headband_Slider","02_Hinge_Yoke","03_Earcup_Acoustics",
             "04_Cushion_Controls","05_Cable_Accessories"):
    c = bpy.data.collections.new(name)
    sc.collection.children.link(c)
    groups.append(c)
tau, half = 2*pi, pi/2
O = (0,0,0)
def mm(v):
    return Vector(v)*.001

def finish(name, rgb, metal, rough, scale, depth, style="grain"):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    m.diffuse_color = (*rgb,1)
    nodes, links = m.node_tree.nodes, m.node_tree.links
    p = nodes.get("Principled BSDF")
    p.location = (220,80)
    nodes.get("Material Output").location = (560,80)
    p.inputs["Base Color"].default_value = (*rgb,1)
    p.inputs["Metallic"].default_value = metal
    p.inputs["Roughness"].default_value = rough
    def add(kind,x,y):
        n = nodes.new("ShaderNode"+kind)
        n.location=(x,y)
        return n
    coord = add("TexCoord",-1120,0)
    vect = coord.outputs["Object"]
    if style == "steel":
        stretch = add("VectorMath",-900,0)
        stretch.operation = 'MULTIPLY'
        stretch.inputs[1].default_value=(1,1,22)
        links.new(vect,stretch.inputs[0])
        vect = stretch.outputs[0]
        p.inputs["Anisotropic"].default_value=.62
    if style in ("weave","mesh","cloth"):
        waves=[]
        for i in range(2):
            rot=add("VectorRotate",-930,220-450*i)
            rot.rotation_type='X_AXIS'
            rot.inputs["Angle"].default_value=pi/4
            links.new(vect,rot.inputs["Vector"])
            w=add("TexWave",-690,220-450*i)
            w.bands_direction='Y' if i==0 else 'Z'
            w.inputs["Scale"].default_value=scale
            w.inputs["Distortion"].default_value=.38 if style!="mesh" else 0
            links.new(rot.outputs[0],w.inputs[0])
            waves.append(w.outputs["Fac"])
        cross=add("Math",-450,0)
        cross.operation='MAXIMUM' if style=="mesh" else 'MULTIPLY'
        for i,w in enumerate(waves): links.new(w,cross.inputs[i])
        fac=cross.outputs[0]
        if style != 'mesh': p.inputs["Sheen Weight"].default_value=.18
    else:
        n=add("TexNoise",-650,40)
        n.inputs["Scale"].default_value=scale
        n.inputs["Detail"].default_value=4 if style=="hide" else 2
        n.inputs["Roughness"].default_value=.68
        links.new(vect,n.inputs[0])
        fac=n.outputs["Fac"]
        if style=="hide":
            p.inputs["Sheen Weight"].default_value=.15
            p.inputs["Coat Weight"].default_value=.11
        if style=="lamp":
            p.inputs["Emission Color"].default_value=(*rgb,1)
            p.inputs["Emission Strength"].default_value=3.6
    ramp=add("ValToRGB",-215,260)
    for e,value in zip(ramp.color_ramp.elements,(max(.06,rough-.095),rough+.085)):
        e.color=(value,value,value,1)
    links.new(fac,ramp.inputs[0])
    links.new(ramp.outputs[0],p.inputs["Roughness"])
    bump=add("Bump",-104,-80)
    bump.inputs["Strength"].default_value=.32
    bump.inputs["Distance"].default_value=depth*1e-6
    links.new(fac,bump.inputs["Height"])
    links.new(bump.outputs[0],p.inputs["Normal"])
    return m

alu=finish("01 | Midnight anodized aluminium",(.074,.158,.188),.79,.27,4800,13)
steel=finish("02 | Satin brushed steel",(.48,.53,.56),.91,.29,540,9,"steel")
shell=finish("03 | Deep petrol acoustic ABS",(.022,.068,.083),.22,.34,2950,24)
hide=finish("04 | Ink nappa protein leather",(.028,.035,.044),.02,.47,1950,83,"hide")
nylon=finish("05 | Braided graphite nylon",(.055,.074,.084),0,.54,620,64,"weave")
mesh=finish("06 | Smoked nickel screen",(.105,.145,.16),.8,.4,850,47,"mesh")
gold=finish("07 | Gold plated contacts",(.91,.53,.14),.95,.21,4700,5)
lamp=finish("08 | Ice status diode",(.08,.88,.76),.02,.22,810,5,"lamp")
cloth=finish("09 | Driver dust felt",(.008,.014,.02),0,.68,700,82,"cloth")
rub=finish("10 | Soft black elastomer",(.009,.013,.018),0,.56,3900,17)
trim=finish("11 | Champagne bronze",(.77,.42,.19),.84,.265,2500,12)
ivory=finish("12 | Linen thread",(.47,.343,.213),.04,.53,800,38,"weave")
film=finish("13 | Titanium diaphragm",(.28,.37,.43),.66,.24,1600,12)
satin=finish("14 | Palladium edge",(.39,.46,.48),.85,.22,3300,7)
slate=finish("15 | Slate lambskin lining",(.048,.062,.068),0,.54,1550,95,"hide")
enamel=finish("16 | Porcelain legends",(.81,.75,.61),.16,.29,3200,9)
smoke=finish("17 | Graphite control ceramic",(.013,.021,.031),.25,.23,3600,6)
def place(g,name,data,parent=None,pos=O,rot=O,mat=None):
    o=bpy.data.objects.new(name,data)
    (groups[g] if g is not None else sc.collection).objects.link(o)
    o.parent=parent
    o.location=mm(pos)
    o.rotation_euler=rot
    if mat:
        data.materials.append(mat)
        o.color=mat.diffuse_color
    if data is None:
        o.empty_display_type='PLAIN_AXES'
        o.empty_display_size=.007
    return o

def geom(g,name,v,f,mat,parent=None,pos=O,rot=O,smooth=True):
    data=bpy.data.meshes.new(name)
    data.from_pydata([mm(p) for p in v],[],f)
    data.update()
    if smooth: data.polygons.foreach_set("use_smooth",[True]*len(f))
    return place(g,name,data,parent,pos,rot,mat)

def bevel(o,b,segments=3):
    if b:
        m=o.modifiers.new("Radiused edges","BEVEL")
        m.width=b*.001
        m.segments=segments
        m.limit_method='ANGLE'
        m.harden_normals=True
        m.angle_limit=.44
        o.modifiers.new("Machined normals","WEIGHTED_NORMAL").keep_sharp=True
    return o
def thickness(o,t):
    m=o.modifiers.new("Wall stock","SOLIDIFY")
    m.thickness=t*.001
    m.offset=0
    return o
def box(g,name,par,pos,dims,mat,b=.4,rot=O):
    v=[(i*dims[0]/2,j*dims[1]/2,k*dims[2]/2) for k in (-1,1) for i,j in ((-1,-1),(1,-1),(1,1),(-1,1))]
    f=[(3,2,1,0),(4,5,6,7)]+[(i,(i+1)%4,4+(i+1)%4,4+i) for i in range(4)]
    return bevel(geom(g,name,v,f,mat,par,pos,rot,False),b,5 if b>1 else 3)

def array(o,count,step):
    m=o.modifiers.new("Pitch | mm","ARRAY")
    m.count=count
    m.use_relative_offset=False
    m.use_constant_offset=True
    m.constant_offset_displace=mm(step)
    return m
def shell_faces(rows,n,loop=True):
    return [(j*n+i,j*n+(i+1)%n,((j+1)%rows)*n+(i+1)%n,((j+1)%rows)*n+i)
            for j in range(rows if loop else rows-1) for i in range(n)]
def lathe(g,name,par,pos,profile,mat,rot=O,n=96,wrinkle=0):
    v=[]
    for j,(x,r,s) in enumerate(profile):
        for i in range(n):
            a=tau*i/n
            w=wrinkle*(.6*sin(73*a+.42*j)+.24*sin(111*a-.3*j)+.36*sin(51*a+.58*j))
            v.append((x+w*.65,(r+w)*cos(a),(s+w)*sin(a)))
    return geom(g,name,v,shell_faces(len(profile),n),mat,par,pos,rot)
def ring(g,name,par,pos,r,s,w,d,mat,b=.2,rot=O,n=96):
    a=d/2
    o=lathe(g,name,par,pos,[(-a,r,s),(a,r,s),(a,r-w,s-w),(-a,r-w,s-w)],mat,rot,n)
    return bevel(o,b)
Z=(0,-half,0)
Y=(0,0,half)
def disk(g,name,par,pos,r,d,mat,b=.25,rot=O,s=None,n=80):
    s=r if s is None else s
    v=[(x,r*cos(tau*i/n),s*sin(tau*i/n)) for x in (-d/2,d/2) for i in range(n)]
    f=shell_faces(2,n,False)+[tuple(reversed(range(n))),tuple(range(n,2*n))]
    return bevel(geom(g,name,v,f,mat,par,pos,rot,False),b)
def cords(g,name,par,paths,r,mat,bezier=False):
    data=bpy.data.curves.new(name,'CURVE')
    data.dimensions='3D'
    data.resolution_u=16
    data.bevel_depth=r*.001
    data.bevel_resolution=3
    data.use_fill_caps=True
    for path in paths:
        s=data.splines.new("BEZIER" if bezier else "POLY")
        if bezier:
            s.bezier_points.add(len(path)-1)
            for pt,v in zip(s.bezier_points,path):
                pt.co=mm(v)
                pt.handle_left_type=pt.handle_right_type='AUTO'
        else:
            s.points.add(len(path)-1)
            for pt,v in zip(s.points,path): pt.co=(*mm(v),1)
    return place(g,name,data,par,mat=mat)

def rounded(u,v,r):
    return [(a*(u-r)+r*cos(k*half+i*pi/10),b*(v-r)+r*sin(k*half+i*pi/10))
            for k,(a,b) in enumerate(((1,1),(-1,1),(-1,-1),(1,-1))) for i in range(6)]
def band_point(t,u,y):
    a=min(pi,max(t,0))
    return ((94+u)*cos(a),y,83+(78+u)*sin(a)-94*abs(t-a))

def strap_width(t):
    return .82+.18*max(0,sin(t))**1.65

def band(name,u,h,w,r,mat,shorten=0,pad=False):
    n=360 if pad else 160
    cross=rounded(h,w,r)
    v=[]
    for i in range(n+1):
        t=-.216+shorten+(pi+.432-2*shorten)*i/n
        # The upholstery compresses at the ends and six transverse channels.
        roll=min(1,i/22,(n-i)/22)
        gather=(.5+.5*cos(tau*7*i/n))**18
        for a,b in cross:
            z=u+a
            if pad:
                loft=(h-a)/(2*h)
                z+=loft*(3.9*(1-roll)**2+2.35*gather+.7*(b/w)**2)
                b*=1-.036*gather
            v.append(band_point(t,z,b*strap_width(t)))
    k=len(cross)
    f=shell_faces(n+1,k,False)+[tuple(reversed(range(k))),tuple(range(n*k,n*k+k))]
    return geom(0,name,v,f,mat)
band("Crown | leather wrap",1,4.8,18,3.7,hide)
band("Crown | resilient lining",-8,5.15,16.45,4.85,slate,.107,True)
for side in (-1,1):
    cords(0,"Saddle seam "+str(side),None,
          [[band_point(t+.019*j,5.84,side*12*strap_width(t+.019*j)) for j in (0,.5,1)]
           for t in [-.155+i*.031 for i in range(111)]],.208,ivory)
    for nm,offset,width,r,mat in (("Piped edge ",-2.8,16.19,.68,rub),
                                  ("Welt thread ",-2.72,16.8,.235,trim),
                                  ("Skived edge ",.44,17.94,.34,smoke)):
        cords(0,nm+str(side),None,[[band_point(t,offset,side*width*strap_width(t))
              for t in [-.15+i*(pi+.3)/180 for i in range(181)]]],r,mat)
    cords(0,"Edge stitches "+str(side),None,
          [[band_point(u,2.12,side*17.94*strap_width(u)) for u in (t,t+.009,t+.018)]
           for t in [-.102+i*.03 for i in range(112)]],.18,ivory)

def capsule_profile(w,h,r,steps=12):
    return [(a*(w-r)+r*cos(k*half+i*half/steps),b*(h-r)+r*sin(k*half+i*half/steps))
            for k,(a,b) in enumerate(((1,1),(-1,1),(-1,-1),(1,-1))) for i in range(steps+1)]

def port(g,name,parent,pos,width,height,depth,mat,r,lip=0,rot=O,b=.07):
    # Obround cavity, oriented along local X. Each return wall is actual geometry.
    outline=capsule_profile(width/2,height/2,r)
    n=len(outline)
    v=[(x,y,z) for x in (-depth/2,depth/2) for y,z in outline]
    if lip:
        bore=capsule_profile(width/2-lip,height/2-lip,r-lip)
        v.extend((x,y,z) for x in (depth/2,-depth/2) for y,z in bore)
        f=shell_faces(4,n)
    else:
        f=shell_faces(2,n,False)+[tuple(reversed(range(n))),tuple(range(n,2*n))]
    return bevel(geom(g,name,v,f,mat,parent,pos,rot,False),b)

def cut_port(label,cup,x,y,z,w,h,r):
    helper=port(3,label+"Bore tool",cup,(x,y,z),w,h,16,None,r,rot=Z,b=0)
    helper["construction_only"]=True
    helper.display_type="WIRE"
    helper.hide_render=True
    helper.hide_set(True)
    host=bpy.data.objects[label+"Rear chamber"]
    m=host.modifiers.new("Service port | through wall","BOOLEAN")
    m.operation='DIFFERENCE'
    m.solver='EXACT'
    m.object=helper

def keys(o,path,index,seq):
    for frame,value in seq:
        getattr(o,path)[index]=value
        o.keyframe_insert(data_path=path,index=index,frame=frame)
    o.animation_data.action.name=o.name+" | travel"
def revolute(name,parent,pos,axis,limit,seq):
    obj=place(1,name,None,parent,pos)
    c=obj.constraints.new("LIMIT_ROTATION")
    c.name="Stop | 0 to %d deg"%limit
    c.owner_space='LOCAL'
    c.use_transform_limit=True
    for letter in "xyz": setattr(c,"use_limit_"+letter,True)
    setattr(c,"max_"+"xyz"[axis],radians(limit))
    keys(obj,"rotation_euler",axis,[(f,radians(v)) for f,v in seq])
    return obj

def perforations(tag,cup):
    # One annular cell with a through-hole, repeated by a local angular offset.
    for j in range(8):
        radius=13.6+j*2.43
        count=36+6*j
        step=tau/count
        pts=[]
        for outer in (True,False):
            for i in range(16):
                a=i*tau/16
                c,s=cos(a),sin(a)
                if outer:
                    k=max(abs(c),abs(s))
                    r=radius+1.215*c/k
                    phi=.5*step*s/k
                    pts.append((0,r*cos(phi),r*sin(phi)))
                else:
                    aperture=(.55,.67,.76,.82,.86,.83,.73,.6)[j]
                    pts.append((0,radius+aperture*c,aperture*s))
        o=geom(2,tag+"Vent cell %02d"%j,pts,shell_faces(2,16,False),alu,cup,(20.6,0,0),(j*.39,0,0),False)
        pivot=place(2,tag+"Pitch %02d"%j,None,cup,(20.6,0,0),(j*.39+step,0,0))
        pivot.empty_display_size=.001
        m=o.modifiers.new("Circular perforation","ARRAY")
        m.count=count
        m.use_relative_offset=False
        m.use_object_offset=True
        m.offset_object=pivot
        m.use_merge_vertices=True
        m.merge_threshold=.00001
        thickness(o,.68)
        bevel(o,.075,2)

def yoke_arm(tag,cup):
    # Swept rounded profile. Mirror the forward fork across the cup's XZ plane.
    v=[]
    cross=rounded(4.55,2.42,1.63)
    def fork(a,x,b,s=1):
        taper=1.0+.33*cos(a*2)**4-.14*sin(2*a)
        return (x*taper,s*(46.4+b)*sin(a),(55.2+b)*cos(a))
    for i in range(65):
        a=i*half/64
        for x,b in cross:
            v.append(fork(a,x,b))
    n=len(cross)
    f=[tuple(reversed(t)) for t in shell_faces(65,n,False)]
    f.append(tuple(reversed(range(64*n,65*n))))
    o=geom(1,tag+"Bifurcated yoke",v,f,alu,cup)
    m=o.modifiers.new("Opposed fork","MIRROR")
    m.use_axis=(False,True,False)
    m.merge_threshold=.00001
    bevel(o,.28)
    for s in (-1,1):
        suffix=" A" if s==1 else " B"
        disk(1,tag+"Trunnion"+suffix,cup,(0,s*45,0),6.62,8.4,alu,.76,Y)
        disk(1,tag+"Bearing"+suffix,cup,(0,s*49.25,0),5.24,.91,trim,.22,Y)
        disk(1,tag+"Torx cap"+suffix,cup,(0,s*49.82,0),4.32,.72,smoke,.26,Y)
        ring(1,tag+"Cap polish"+suffix,cup,(0,s*50.18,0),3.7,3.7,.25,.18,satin,.07,Y)
        disk(1,tag+"Hex socket"+suffix,cup,(0,s*50.18,0),2.07,.25,steel,.07,Y,n=6)
        disk(1,tag+"Hex keyway"+suffix,cup,(0,s*50.32,0),1.35,.12,rub,.045,Y,n=6)
        for label,x,b,r,mat in (("Fork chamfer",4.49,0,.32,satin),
                                  ("Fork groove",0,2.1,1.02,smoke),
                                  ("Fork fillet",0,3.02,.24,trim)):
            cords(1,tag+label+suffix,cup,[[fork(i*half/64,x,b,s)
                  for i in range(8,59)]],r,mat)

def cushion(tag,cup):
    profile=[(-35.5,30,38),(-34.9,35.8,44.6),(-31,39.5,48),(-27,40.55,49.1),
             (-22,40.24,48.88),(-19.5,39.9,48.55),(-17.5,39.6,48.25),(-13,37.8,46.4),
             (-12.6,31,40),(-14,23,31),(-19,21,30),(-26,20.8,30.4),(-32,22.4,32.1),(-35,26,35)]
    # Soft leather gathers. The sewn edge stays taut while the inner return puckers.
    n=336
    v=[]
    for j,(x,ry,rz) in enumerate(profile):
        for i in range(n):
            a=tau*i/n
            wave=60*a+2.2*sin(9*a)+sin(17*a)+.28*j
            fold=(.5+.5*cos(wave))**4*(.75+.25*sin(23*a))
            f=fold*(.6,.63,.58,.41,.18,.02,.03,.12,.16,.32,.76,1.15,1,.82)[j]
            radial=f*(-1 if j<8 else 1)
            v.append((x+f*.86,(ry+radial)*cos(a),(rz+radial)*sin(a)))
    o=geom(3,tag+"Memory foam",v,shell_faces(len(profile),n),hide,cup)
    m=o.modifiers.new("Upholstery tension","SUBSURF")
    m.levels=m.render_levels=2
    ring(3,tag+"Snap bezel",cup,(-12,0,0),39,47.5,5,2.4,shell,.6)
    ring(3,tag+"Cushion piping",cup,(-17.1,0,0),40.03,48.58,1.2,1.18,smoke,.48,n=144)
    cords(3,tag+"Sewn perimeter",cup,
          [[(-19.55,40.02*cos(t),48.66*sin(t)) for t in ((i+k)*tau/90 for k in (0,.31,.62))]
           for i in range(90)],.232,ivory)
    cords(3,tag+"Inner rolled edge",cup,[[(-34.95,25.95*cos(t),35.1*sin(t))
          for t in [tau*i/144 for i in range(145)]]],.59,slate)

def acoustic(tag,cup):
    ring(2,tag+"Front chamber",cup,(-5.25,0,0),41.7,50.4,4.1,11.8,shell,1.4)
    ring(2,tag+"Isolation gasket",cup,(.84,0,0),41.28,50,3.1,1.4,rub,.45)
    lathe(2,tag+"Rear chamber",cup,O,[(1.4,40.4,49),(2,41.6,50.2),(4,42,50.45),
          (10,41.9,50),(14,40.8,48),(17,39,45),(19.2,36,40),(19.8,33,34),
          (19.3,32.2,32.2),(17.5,32.2,32.2),(16,34,38),(12,37.5,44),
          (6,39,47),(1.4,38,46)],shell,n=144)
    ring(2,tag+"Parting line",cup,(4,0,0),42.26,50.71,1,.82,trim,.22)
    lathe(2,tag+"Outer bezel",cup,O,[(17.45,34,36),(18.93,35.6,36.8),
          (19.65,35.97,36.88),(20.4,35.6,36.24),(21.34,34.67,34.75),
          (21.55,33.96,33.96),(21.55,32.03,32.03),(21.19,31.66,31.66),
          (20.42,31.66,31.66),(19.21,32.1,32.1)],alu,n=168)
    ring(2,tag+"Hairline",cup,(21.58,0,0),33.04,33.04,.54,.38,trim,.11,n=168)
    ring(2,tag+"Bezel shadow",cup,(21.56,0,0),34,34,.71,.16,smoke,.055,n=168)
    for side in (-1,1):
        arcs=[]
        for j in range(-8,9):
            a=(j*4.5+90*(1-side))*pi/180
            arcs.append([(21.69,r*cos(a),r*sin(a)) for r in (33.34,34.11 if j%4==0 else 33.8)])
        cords(2,tag+"Radial notches "+str(side),cup,arcs,.115,satin)
    disk(2,tag+"Acoustic backing",cup,(19,0,0),33.5,1.25,cloth)
    perforations(tag,cup)
    disk(2,tag+"Dial core",cup,(20.8,0,0),12.84,2.6,alu,.52)
    ring(2,tag+"Dial highlight",cup,(22,0,0),12.14,12.14,.49,.48,satin,.12)
    disk(2,tag+"Floating badge",cup,(22.08,0,0),11.18,.73,smoke,.32)
    ring(2,tag+"Medallion",cup,(22.45,0,0),10.51,10.51,.18,.13,trim,.04)
    for i,h in enumerate((4.4,9.2,13.8,9.2,4.4)):
        port(2,tag+"Level inlay "+str(i),cup,(22.56,(i-2)*2.52,0),1.14,h,.44,trim,.56,b=.11)
    # Two external microphone windows, with separate lips, liners and port screens.
    for s in (-1,1):
        mic=place(3,tag+"Mic mount "+str(s),None,cup,(15.47,s*21.1,38.57),(-s*.42,-.62,s*.49))
        port(3,tag+"Mic gasket "+str(s),mic,O,9.88,3.34,3.75,alu,1.63,b=.24)
        port(3,tag+"Mic mesh "+str(s),mic,(1.91,0,0),8.57,2.18,.26,rub,1.08,b=.09)
        array(disk(3,tag+"Mic grille "+str(s),mic,(2.07,-3.24,0),.37,.08,mesh,.023,n=20),7,(0,1.08,0))
    basket=lathe(2,tag+"Driver basket",cup,(-1,0,0),[
        (-1.84,38.2,47),(1.5,38.2,47),(1.5,20.41,20.41),(-1.84,20.41,20.41)],alu)
    bevel(basket,.5)
    ring(2,tag+"Suspension",cup,(-3.6,0,0),22,22,2.4,2,rub,.65)
    # Thin domed 40 mm driver diaphragm with radial surround.
    profile=[(-4,20),(-4.65,19),(-4.85,18),(-4.28,17),(-3.9,16),(-4.25,12),(-4.7,9),
             (-5.4,7),(-6,5),(-6.4,2.5),(-6.47,.3)]
    v=[(x,r*cos(tau*i/96),r*sin(tau*i/96)) for x,r in profile for i in range(96)]
    o=geom(2,tag+"Diaphragm 40",v,shell_faces(len(profile),96,False)+[tuple(range(len(v)-96,len(v)))],film,cup)
    thickness(o,.085)
    ring(2,tag+"Voice coil",cup,(.5,0,0),9.7,9.7,1,10,gold,.16)
    ring(2,tag+"Coil former",cup,(-4.4,0,0),9.47,9.47,.49,.85,film,.065)
    ring(2,tag+"Magnet",cup,(5,0,0),17.5,17.5,7,9.6,mesh,.65)
    disk(2,tag+"Pole plate",cup,(10.3,0,0),17.5,1.9,steel,.42)
    disk(2,tag+"Pole piece",cup,(4,0,0),8.19,11,steel,.52)
    ring(2,tag+"Flux return",cup,(.05,0,0),18.18,18.18,8.05,.81,steel,.23)
    ring(2,tag+"Basket flange",cup,(.81,0,0),21.45,21.45,4.6,1.26,alu,.34)
    for j in range(6):
        a=pi/6+j*tau/6
        disk(2,tag+"Basket bolt "+str(j),cup,(.68,25*cos(a),25*sin(a)),1.55,.92,steel,.17,n=24)
        disk(2,tag+"Basket slot "+str(j),cup,(1.15,25*cos(a),25*sin(a)),.77,.12,rub,.03,n=6)
    disk(2,tag+"Dust screen",cup,(-9.2,0,0),37.85,1.08,cloth,.23,s=46.6)
    ring(2,tag+"Inner guard",cup,(-10,0,0),24.5,30,1.05,.8,mesh,.17)

for side,sgn in (("R",1),("L",-1)):
    tag=side+" | "
    base=place(0,tag+"Rail datum",None,None,(sgn*94,0,40),(pi,0,0 if sgn==1 else pi))
    slide=place(0,tag+"Extension",None,base)
    limit=slide.constraints.new("LIMIT_LOCATION")
    limit.name="Stroke | 32 mm"
    limit.owner_space='LOCAL'
    limit.use_transform_limit=True
    for a in "xyz":
        setattr(limit,"use_min_"+a,True)
        setattr(limit,"use_max_"+a,True)
    limit.max_z=.032
    keys(slide,"location",2,[(1,.016),(20,.016),(34,.032),(45,0),(120,0)])
    seat=place(0,tag+"Slider carriage",None,slide,O,(pi,0,0))
    box(0,tag+"Ferrule",base,(.2,0,-28),(15.2,33.4,18.5),alu,3.4)
    box(0,tag+"Ferrule line",base,(.2,0,-34),(15.48,33.7,1.16),trim,.55)
    box(0,tag+"Guide insert",base,(0,0,-18.95),(10.8,25,3.5),rub,1.45)
    # A physical badge, inlaid channel letter and mirrored border on each sleeve.
    port(0,tag+"Channel plaque",base,(7.88,0,-26.8),15.6,9.7,.68,smoke,3.9,b=.15)
    port(0,tag+"Plaque border",base,(8.17,0,-26.8),15.55,9.7,.18,trim,3.9,.31,b=.045)
    strokes=([[(1.5,-2.52),(1.5,2.52),(-1.65,2.52)]] if side=="L" else
             [[(1.52,2.52),(1.52,-2.52),(-.48,-2.52),(-1.31,-2.22),(-1.7,-1.43),
               (-1.7,-.86),(-1.3,-.12),(-.52,.2),(1.52,.2)],[(-.07,.2),(-1.85,2.59)]])
    cords(0,tag+"Channel letter",base,[[(8.27,y,-26.8+z) for y,z in path] for path in strokes],.352,enamel)
    for y in (-11,11):
        disk(0,tag+"Spanner "+str(y),base,(7.86,y,-26.8),1.31,.43,steel,.15)
        disk(0,tag+"Spanner inset "+str(y),base,(8.09,y,-26.8),.71,.1,rub,.04,n=6)
    box(0,tag+"Steel rail",seat,(0,0,32.8),(5.6,19.5,47.4),steel,1.2)
    box(0,tag+"Rail catch",seat,(0,0,55),(6.94,21.2,3),rub,.65)
    sleeve=box(0,tag+"Rail tool",base,(.13,0,-35.1),(7.49,21.72,45),None,.38)
    sleeve["construction_only"]=True
    sleeve.hide_render=True
    sleeve.hide_set(True)
    sleeve.display_type="WIRE"
    for name in ("Crown | leather wrap","Crown | resilient lining",tag+"Guide insert",tag+"Ferrule",tag+"Ferrule line"):
        diff=bpy.data.objects[name].modifiers.new(tag+"Travel pocket","BOOLEAN")
        diff.operation='DIFFERENCE'
        diff.object=sleeve
        diff.solver='EXACT'
    port(0,tag+"Ratchet seat",seat,(2.81,4,27),5.8,39.7,.26,alu,2.65,b=.09)
    array(port(0,tag+"Detents",seat,(2.98,4,10),3.92,1.48,.3,rub,.72,b=.1),9,(0,0,4))
    array(box(0,tag+"Index 2 mm",seat,(2.81,-5,10),(.16,4,.46),shell,.06),17,(0,0,2))
    array(box(0,tag+"Index 8 mm",seat,(2.81,-1,10),(.16,4,.46),rub,.06),5,(0,0,8))
    # A fixed bridge clears the rotating drum. Two cheeks carry a continuous pin.
    box(1,tag+"Upper clevis",seat,(0,0,9.33),(11.5,23,2.94),shell,1.04)
    box(1,tag+"Clevis collar",seat,(0,0,10.78),(10.85,22,.91),alu,.4)
    disk(1,tag+"Axle",seat,O,3.04,25.4,steel,.25,Y)
    barrel=ring(1,tag+"Hinge barrel",seat,(0,-9.95,0),7.6,7.6,4.64,4.7,alu,.55,Y)
    array(barrel,2,(19.9,0,0))
    for s in (-1,1):
        box(1,tag+"Bridge cheek "+str(s),seat,(0,s*9.72,6.82),(10.45,4.04,6.9),shell,1.16)
        disk(1,tag+"Damping pin "+str(s),seat,(0,s*12.6,0),5.55,1.6,steel,.47,Y)
        disk(1,tag+"Stop boss "+str(s),seat,(0,s*13.4,0),3.6,.6,trim,.23,Y,n=8)
    final_angle=84 if side=="L" else 26
    fold=revolute(tag+"Fold",seat,O,1,95,[(1,0),(70 if side=="L" else 79,0),
                 (103 if side=="L" else 111,final_angle),(120,final_angle)])
    ring(1,tag+"Hinge rotor",fold,O,7.42,7.42,4.23,14.86,alu,.45,Y)
    for s in (-1,1):
        ring(1,tag+"Rotor band "+str(s),fold,(0,s*6.52,0),7.54,7.54,.39,.56,trim,.16,Y)
    box(1,tag+"Knuckle",fold,(0,0,-7.6),(10.2,13.16,4),alu,1.28)
    ring(1,tag+"Thrust washer",fold,(0,0,-10.1),6.85,6.85,3.33,1.4,trim,.32,Z)
    yaw=revolute(tag+"Swivel",fold,(0,0,-13.4),2,90,[(1,0),(45,0),(70,90),(120,90)])
    # The pin reaches into the washer with 0.14 mm radial clearance.
    disk(1,tag+"Turn pin",yaw,(0,0,2.63),3.38,2.10,steel,.12,Z)
    disk(1,tag+"Swivel spindle",yaw,(0,0,.64),6.28,3.65,steel,.58,Z)
    cup=place(1,tag+"Capsule",None,yaw,(-6.74,0,-56.1),(0,radians(7),0))
    yoke_arm(tag,cup)
    acoustic(tag,cup)
    cushion(tag,cup)
    if side=="R":
        # The encoder sits below the array, with radial machined flutes.
        hub=place(3,tag+"Encoder axis",None,cup,(3.94,0,-43.0))
        disk(3,tag+"Encoder base",hub,(12.79,0,0),5.87,8.74,rub,.71)
        ring(3,tag+"Encoder lip",hub,(17.03,0,0),5.88,5.88,.51,.62,satin,.18)
        disk(3,tag+"Volume",hub,(18.96,0,0),5.19,5.54,trim,.52)
        disk(3,tag+"Volume face",hub,(21.75,0,0),4.26,.54,smoke,.21)
        box(3,tag+"Dial marker",hub,(22.08,0,2.41),(.18,.68,2.39),enamel,.08)
        teeth=box(3,tag+"Grip ridges",hub,(19.17,0,0),(3.56,.32,.32),steel,.12)
        teeth.data.transform(Matrix.Translation(mm((0,5.14,0))))
        offset=place(3,tag+"Knurl pitch",None,hub,(19.17,0,0),(tau/40,0,0))
        a=teeth.modifiers.new("Radial grip","ARRAY")
        a.use_relative_offset=False
        a.use_object_offset=True
        a.offset_object=offset
        a.count=40
        cut_port(tag,cup,8,0,-49,12.4,5.23,2.48)
        port(3,tag+"USB C surround",cup,(8,0,-49.8),13.41,6.12,3.33,steel,2.99,1.44,Z,.18)
        port(3,tag+"USB C recess",cup,(8,0,-48.78),10.87,3.62,.68,rub,1.73,rot=Z)
        port(3,tag+"USB C sleeve",cup,(8,0,-50.08),10.68,3.37,2.48,rub,1.64,.37,Z,.08)
        box(3,tag+"USB C tongue",cup,(8,0,-50.08),(.76,7.7,2.23),alu,.23)
        for i in (-1,1):
            array(box(3,tag+"USB C contact "+str(i),cup,(8+i*.38,-2.75,-50.52),(.12,.26,1.23),gold,.048),12,(0,.5,0))
    else:
        # Tangent seat on the forward lower quadrant. Local X points outwards.
        rocker=place(3,tag+"ANC tangent",None,cup,(6.68,33.9,-29.36),(.0,.0,0))
        rocker.rotation_euler=Matrix(((0,1,0),(.862,0,-.507),(-.507,0,-.862))).to_euler()
        port(3,tag+"ANC channel",rocker,O,9.43,18.7,3.75,rub,4.55,b=.53)
        port(3,tag+"ANC rim",rocker,(1.8,0,0),8.78,18.12,.5,satin,4.31,.58,b=.16)
        port(3,tag+"ANC switch",rocker,(2.4,0,-2.65),7,10.27,3.67,alu,3.22,b=.52)
        array(box(3,tag+"ANC grip",rocker,(4.25,0,-4.65),(.45,4.6,.53),smoke,.2),4,(0,0,1.3))
        box(3,tag+"ANC index",rocker,(4.26,0,.62),(.27,3.62,.62),trim,.12)
        disk(4,tag+"Diode seat",cup,(17.66,0,-41.66),3.75,5.23,smoke,.37)
        ring(4,tag+"Diode rim",cup,(20.24,0,-41.66),2.86,2.86,.39,.41,trim,.11)
        disk(4,tag+"Status",cup,(20.45,0,-41.66),1.41,.84,lamp,.31)
        cut_port(tag,cup,7,0,-49,6.48,6.48,3.23)
        ring(3,tag+"Socket tube",cup,(7,0,-43.66),3.2,3.2,1.32,14.2,smoke,.18,Z)
        ring(3,tag+"3.5 mm socket",cup,(7,0,-50.5),4.25,4.25,2.41,3.9,steel,.32,Z)
        ring(3,tag+"Jack collar",cup,(7,0,-52.45),3.29,3.29,.47,.34,trim,.07,Z)
        jack=place(4,"Jack | axis",None,cup,(7,0,-52.65))

dock=place(4,"Plug | travel",None,jack)
keys(dock,"location",2,[(1,0),(6,0),(19,-.035),(120,-.035)])
sc.frame_set(19)
parked=dock.matrix_world.copy()
plug=place(4,"Plug | alignment",None)
plug.matrix_world=parked
for kind in ("COPY_LOCATION","COPY_ROTATION"):
    c=plug.constraints.new(kind)
    c.target=dock
    c.name="Release | "+kind
    for frame,weight in ((1,1),(19,1),(20,0),(120,0)):
        c.influence=weight
        c.keyframe_insert(data_path="influence",frame=frame)
def connector(parent,prefix):
    disk(4,prefix+"TRS 3.5",parent,(0,0,6.5),1.75,14.2,gold,.3,Z)
    for i in (5,10):
        ring(4,prefix+"Insulator "+str(i),parent,(0,0,i),1.79,1.79,.27,.9,rub,.07,Z)
    disk(4,prefix+"Barrel",parent,(0,0,-7.7),4.06,15.4,alu,.67,Z)
    ring(4,prefix+"Collar",parent,(0,0,-2),4.18,4.18,.44,1.14,trim,.18,Z)
    for j in range(3):
        ring(4,prefix+"Turned groove "+str(j),parent,(0,0,-11.2-j*1.1),4.13,4.13,.36,.47,smoke,.16,Z)
    ring(4,prefix+"Tip collar",parent,(0,0,-.69),4.13,4.13,.4,.47,satin,.13,Z)
    disk(4,prefix+"Strain relief",parent,(0,0,-19.2),2.82,9.6,rub,.69,Z)
    array(ring(4,prefix+"Flex fins",parent,(0,0,-17),2.99,2.99,.41,.75,nylon,.15,Z,n=48),4,(-1.66,0,0))
connector(plug,"Source | ")
# Design the loose service loop in the connected pose, then mount it rigidly
# on the plug so that release remains continuous and both crimp ends coincide.
sc.frame_set(1)
inverse=plug.matrix_world.inverted()
def in_plug(x,y,z):
    return tuple((inverse@mm((x,y,z)))*1000)
end=place(4,"Remote | terminal",None,plug,in_plug(86,-24,-116),
          (inverse.to_3x3()@Euler((0,half,0)).to_matrix()).to_euler())
connector(end,"Remote | ")
path=[(0,0,-23),(0,0,-29)]
path.extend(in_plug(*xyz) for xyz in [
    (-79,0,-134),(-61,4,-138),(-4,21,-136),(46,39,-134),(58,27,-129),
    (45,10,-124),(-13,-2,-124),(-48,-22,-124),(-36,-42,-122),
    (6,-38,-118),(44,-25,-116),(57,-24,-116),(63,-24,-116)])
lead=cords(4,"Braided patch lead",plug,[path],1.63,nylon,True)
lead.data.resolution_u=32
# Two fine counter-wound tracer yarns follow a parallel transported frame.
from mathutils.geometry import interpolate_bezier
bpy.context.view_layer.update()
bp=lead.data.splines[0].bezier_points
line=[]
for a,b in zip(bp,bp[1:]):
    line.extend(interpolate_bezier(a.co,a.handle_right,b.handle_left,b.co,161)[:-1])
line.append(bp[-1].co.copy())
yarns=[[],[]]
normal=Vector((0,1,0))
length=0
for i,p in enumerate(line):
    if i: length+=(p-line[i-1]).length
    tangent=(line[min(len(line)-1,i+1)]-line[max(0,i-1)]).normalized()
    normal=(normal-normal.dot(tangent)*tangent).normalized()
    for j in (0,1):
        theta=length*tau/.0068*(-1 if j else 1)+j*half
        v=p*1000+(normal*cos(theta)+tangent.cross(normal)*sin(theta))*(1.602-.045*j)
        yarns[j].append(tuple(v))
for j,mat in enumerate((slate,ivory)):
    yarn=cords(4,"Braid tracer "+str(j),plug,[yarns[j]],.113 if j==0 else .085,mat)
    yarn.data.bevel_resolution=1

for frame,name in ((1,"Connected"),(20,"Released"),(34,"Full stroke"),(45,"Retracted"),
                   (70,"Swivel 90"),(103,"Left nested"),(111,"Both nested"),(120,"Hold")):
    sc.timeline_markers.new(name,frame=frame)
sc.frame_set(1)
sc.world=bpy.data.worlds.new("Studio fill")
sc.world.color=(.15,.17,.19)
sc.world.use_nodes=True
sc.world.node_tree.nodes.get("Background").inputs[0].default_value=(.34,.39,.48,1)
for i,(p,w,d,col) in enumerate((((-.32,-.34,.42),6.5,.35,(1,.89,.76)),((.36,-.25,.24),5.8,.23,(.81,.91,1)),
                             ((.04,.29,.36),9,.28,(.85,.92,1)),((0,-.1,-.38),2.5,.3,(1,.79,.64)),
                             ((-.33,.14,.02),2.65,.11,(.77,.92,1)),((.38,.16,-.06),2.3,.13,(1,.84,.68)))):
    l=bpy.data.lights.new("Softbox %d"%i,"AREA")
    l.energy=w
    l.color=col
    l.shape="RECTANGLE"
    l.size=d
    l.size_y=d*.63
    o=place(None,l.name,l)
    o.location=p
    o.rotation_euler=(-Vector(p)).to_track_quat('-Z','Y').to_euler()
    o.hide_set(True)
cam=place(None,"Studio camera",bpy.data.cameras.new("Studio camera"))
cam.location=(.457,-.59,.187)
cam.rotation_euler=(-cam.location).to_track_quat('-Z','Y').to_euler()
cam.data.lens=68
cam.data.clip_start=.005
sc.camera=cam
sc.render.resolution_x=sc.render.resolution_y=960
cam.hide_set(True)
for screen in bpy.data.screens:
    for area in screen.areas:
        if area.type=='VIEW_3D':
            space=area.spaces.active
            space.overlay.show_overlays=False
            space.shading.color_type="MATERIAL"
            space.shading.show_cavity=True
            space.shading.cavity_type="BOTH"
            space.shading.curvature_ridge_factor=1.15
            space.shading.background_type="WORLD"
            space.region_3d.view_perspective="PERSP"
            space.clip_start=.001
            space.region_3d.view_distance=.44
            space.region_3d.view_location=(0,0,.012)
            space.region_3d.view_rotation=cam.rotation_euler.to_quaternion()
sc["Motion guide"]="1 connected / 19 unplug / 34 extend / 70 swivel / 103 + 111 fold"
sc["Controls"]="Extension +Z mm, Fold +Y, Swivel +Z in local space. Plug follows travel through frame 19."
guide=bpy.data.texts.new("START HERE | Assembly guide")
guide.write("""FOLDABLE STUDIO HEADPHONES    /    02
Metric    1 BU = 1 m    |    24 fps    |    1 - 120

The object names use L and R as viewed from the front (-Y).
The colour of the metal inlays and the parallel stitches follow
the Champagne bronze and Linen thread materials.

SCRUB THE TIMELINE
01  connected           19  lead withdrawn by 35 mm
34  full extension      45  rails home       70  both cups flat
103 left folded         111 right nested     120 hold

MECHANISM
Each rail has a local Z stroke of 32 mm. The hinge uses local Y
(0-95 degrees) and the swivel uses local Z (0-90 degrees).
The staged fold angles are 84 degrees left and 26 degrees right.
Range limits are individual stops, not a collision solver.
Plug | alignment follows Plug | travel until the release.

INSPECT THE DRIVER
In the Outliner select one side's Driver basket, Suspension,
Diaphragm 40, Coil former, Voice coil, Magnet, Pole piece, Pole plate,
Basket flange and Flux return. Use View > Local View > Toggle Local
View in the 3D Viewport. Toggle it again to return to the assembly.
The Bore tool and Rail tool on each side are live Boolean operands.
""")
guide.use_fake_user=True
bpy.context.preferences.filepaths.save_version=0
bpy.ops.file.pack_all()
print("Parts",[(c.name,sum(o.type in {'MESH','CURVE'} and not o.hide_render for o in c.objects)) for c in groups])
paths=list(bpy.utils.blend_paths(absolute=False,packed=False))
print("External resources",[Path(path).name for path in paths])
assert not paths and not bpy.data.libraries
if (digest(FILE) if FILE.exists() else None)!=before: raise RuntimeError("Output changed since start")
assert 'FINISHED' in bpy.ops.wm.save_as_mainfile(filepath=str(FILE),compress=False,relative_remap=False)
clean_new_build(FILE)
print(FILE.name,FILE.stat().st_size,"bytes")
