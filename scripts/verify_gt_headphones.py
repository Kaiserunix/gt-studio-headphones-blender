"""Read-only GT checks. Use --offline-mode --python-exit-code 1 before --python."""
from pathlib import Path
from collections import Counter
from itertools import combinations
import argparse
import math
import sys
import traceback

folder=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(folder/"scripts"))
try:
    import bpy
    import numpy as np
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    from privacy_audit import audit
except Exception:
    traceback.print_exc()
    sys.exit(1)

sides=("L | ","R | ")
names=("01_Headband_Slider","02_Hinge_Yoke","03_Earcup_Acoustics",
       "04_Cushion_Controls","05_Cable_Accessories")
def require(value,msg):
    if not value:
        raise AssertionError(msg)

def close(a,b,tol=1e-6):
    require(abs(a-b)<=tol,f"{a} vs {b}, tolerance {tol}")

def evaluated(o):
    return o.evaluated_get(graph)

def local(o):
    e=evaluated(o)
    return e.parent.matrix_world.inverted() @ e.matrix_world if e.parent else e.matrix_world.copy()

def constraint(o,kind):
    matches=[c for c in o.constraints if c.type==kind and c.is_valid and not c.mute and c.influence>.9999]
    require(len(matches)==1,(o.name,kind))
    return matches[0]

def coordinates(o,relative=None):
    e=evaluated(o)
    mesh=e.to_mesh()
    try:
        v=np.empty(3*len(mesh.vertices),np.float32)
        mesh.vertices.foreach_get("co",v)
        mat=e.matrix_world
        if relative is not None:
            mat=evaluated(relative).matrix_world.inverted()@mat
        mat=np.asarray(mat)
        result=(v.reshape(-1,3)@mat[:3,:3].T+mat[:3,3])*1000
        require(len(result)>0 and np.isfinite(result).all(),o.name)
        return np.ascontiguousarray(result)
    finally:
        e.to_mesh_clear()

def rigid_cloud(pivot,items):
    """Cache evaluated geometry in its rigid parent frame, millimetres."""
    local_points=np.vstack([coordinates(o,pivot) for o in items])
    rel=[(o,evaluated(pivot).matrix_world.inverted()@evaluated(o).matrix_world) for o in items]
    def at_frame():
        m=evaluated(pivot).matrix_world.copy()
        inv=m.inverted()
        for o,pose in rel:
            current=inv@evaluated(o).matrix_world
            require(max(abs(a-b) for p,q in zip(current,pose) for a,b in zip(p,q))<2e-5,
                    (o.name,sc.frame_current,"nonrigid transform"))
        mat=np.array(m)
        return local_points,mat[:3,:3],mat[:3,3]*1000
    return at_frame

def projection(cloud,axis):
    pts,rot,pos=cloud
    return np.einsum('ij,j->i',pts,rot.T@axis)+pos@axis

def clearance_probe():
    # A positive projected separation is a lower bound on the surface gap.
    # Include the fork, switches, plug sleeve and grille. Never use object bounds.
    cups=[obj[s+"Capsule"] for s in sides]
    groups=[rigid_cloud(c,[o for o in c.children_recursive if o in parts]) for c in cups]
    plug=obj["Plug | alignment"]
    lead=rigid_cloud(plug,[o for o in plug.children_recursive if o in parts])
    minima={}
    barrels=[coordinates(obj[s+"Hinge barrel"],obj[s+"Slider carriage"]) for s in sides]
    radii=[np.linalg.norm(b[:,(0,2)],axis=1).max() for b in barrels]
    def sample(t):
        left,right=[fn() for fn in groups]
        vec=right[2]-left[2]
        axis=vec/np.linalg.norm(vec)
        records={"cup_vs_cup":projection(right,axis).min()-projection(left,axis).max()}
        if t>=19:
            z=np.array((0.,0.,1.))
            records["lead_vs_capsules"]=min(projection(left,z).min(),projection(right,z).min())-projection(lead(),z).max()
        for s,cloud,radius in zip(sides,(left,right),radii):
            fold=np.array(evaluated(obj[s+"Fold"]).matrix_world)
            # Project capsule and fork against the hinge barrel's cylindrical envelope.
            axis=fold[:3,2]
            high=projection(cloud,axis).max()
            records[s[0]+"_fork_vs_barrel"]=1000*fold[:3,3]@axis-radius-high
        for n,v in records.items():
            minima[n]=min(minima.get(n,(float("inf"),0)),(float(v),t))
    def finish():
        for k,(distance,t) in minima.items():
            print(k,"projected_lower_bound_mm=%.4f frame=%d"%(distance,t))
        require(all(v>.02 for v,t in minima.values()),minima)
    return sample,finish

def integrity():
    require(sc.get("Revision")=="v002" and sc.camera and sc.camera.type=="CAMERA","version or camera")
    require(not any(c.hide_render or c.hide_viewport for c in sc.collection.children),"hidden collection")
    require(not any(c.exclude for c in bpy.context.view_layer.layer_collection.children),"excluded collection")
    paths=bpy.utils.blend_paths(absolute=True,packed=False)
    missing=[Path(p).name for p in paths if not Path(p).is_file()]
    libs=[x.name for x in bpy.data.libraries]
    print(f"missing_files={missing} external_libraries={libs} unpacked_paths={len(paths)}")
    require(not paths and not libs and not missing,"Resource dependency")
    require(not any(t.use_module or t.filepath for t in bpy.data.texts), "Auto-run or external text")
    print("embedded_notes", [t.name for t in bpy.data.texts],
          "armatures",len(bpy.data.armatures),"geometry_node_modifiers",
          sum(m.type=="NODES" for o in obj for m in o.modifiers))
    for im in bpy.data.images:
        if im.source in {"FILE","TILED","SEQUENCE","MOVIE"}:
            require(im.packed_file and im.has_data,im.name)
    for o in parts:
        require(o.material_slots[:] and all(s.material for s in o.material_slots),o.name)
        require(not o.hide_render and not o.hide_viewport and o.visible_get() and o.visible_camera,o.name)
    for s in sides:
        for suffix in ("Memory foam","Cushion piping","Sewn perimeter","Inner rolled edge",
                       "Trunnion A","Trunnion B","Damping pin 1","Stop boss 1","Bifurcated yoke",
                       "Steel rail","Rail catch","Guide insert",
                       "Channel letter","Mic grille 1","Mic grille -1","Dial core","Outer bezel",
                       "Suspension","Coil former","Flux return","Driver basket"):
            require(obj.get(s+suffix) in parts,s+suffix)
    for name in ("Crown | leather wrap","Crown | resilient lining","R | Volume",
                 "R | Grip ridges","R | USB C tongue","R | USB C contact 1","R | USB C contact -1",
                 "L | ANC switch","L | ANC grip","L | Status","L | 3.5 mm socket","L | Jack collar",
                 "Source | TRS 3.5","Remote | TRS 3.5","Braided patch lead","Braid tracer 0","Braid tracer 1"):
        require(obj.get(name) in parts,name)
    require(obj["L | Status"].active_material.node_tree.nodes["Principled BSDF"].inputs[
        "Emission Strength"].default_value>0,"LED")
    for m in bpy.data.materials:
        if not m.users: continue
        require(m.use_nodes,m.name)
        ns=m.node_tree.nodes
        require(any(n.type=="OUTPUT_MATERIAL" and n.is_active_output and n.inputs[0].is_linked for n in ns),m.name)
        for n in ns:
            require(n.type!="UNDEFINED" and (n.type!="TEX_IMAGE" or n.image is not None) and
                    (n.type!="GROUP" or n.node_tree is not None),n.name)
    require((sc.frame_start,sc.frame_end,sc.render.fps,sc.render.fps_base)==(1,120,24,1),"Timeline")
    animated=[obj[s+n] for s in sides for n in ("Extension","Fold","Swivel")]+[obj["Plug | travel"],obj["Plug | alignment"]]
    for o in animated:
        action=o.animation_data.action
        require(action and len(action.fcurves)>0,o.name)
        for f in action.fcurves:
            prop=o.path_resolve(f.data_path)
            require(not f.mute and f.is_valid and len(f.keyframe_points)>=2 and
                    (not hasattr(prop,"__len__") or f.array_index<len(prop)),f.data_path)
    travel={o.name:[] for o in animated}
    gap=[]
    sample,finish=clearance_probe()
    for t in range(1,121):
        sc.frame_set(t)
        sample(t)
        for o in animated:
            mat=local(o)
            require(all(math.isfinite(x) for row in mat for x in row),o.name)
            travel[o.name].append(mat.copy())
        for s in sides:
            e=local(obj[s+"Extension"]).translation.z
            r=local(obj[s+"Fold"]).to_euler().y
            a=local(obj[s+"Swivel"]).to_euler().z
            require(-1e-6<=e<=.032001 and -.0001<=r<=math.radians(95.01) and -.0001<=a<=math.radians(90.01),t)
        jack=evaluated(obj["Jack | axis"]).matrix_world
        tip=evaluated(obj["Plug | alignment"]).matrix_world
        target=evaluated(obj["Plug | travel"]).matrix_world
        if t<=19:
            close((target.translation-tip.translation).length,0)
            close(abs(target.to_quaternion().dot(tip.to_quaternion())),1)
        if t==1: close((jack.translation-tip.translation).length,0)
        if t==19: close((jack.translation-tip.translation).length,.035)
        if t>=20:
            parked=travel["Plug | alignment"][18]
            close((tip.translation-parked.translation).length,0)
            close(abs(parked.to_quaternion().dot(tip.to_quaternion())),1)
            require(all(c.influence<1e-5 for c in obj["Plug | alignment"].constraints),"handoff")
        points=[evaluated(obj[s+"Capsule"]).matrix_world.translation for s in sides]
        gap.append((points[0]-points[1]).length*1000)
    for n,mats in travel.items():
        delta=max(abs(b-a) for mat in mats for row1,row2 in zip(mats[0],mat) for a,b in zip(row1,row2))
        require(delta>.001,n+" static")
    for s in sides:
        close(min(m.translation.z for m in travel[s+"Extension"]),0)
        close(max(m.translation.z for m in travel[s+"Extension"]),.032)
        close(max(m.to_euler().z for m in travel[s+"Swivel"]),math.pi/2,1e-5)
        close(max(m.to_euler().y for m in travel[s+"Fold"]),math.radians(84 if s==sides[0] else 26),1e-5)
    finish()
    print("frames=1..120 fps=24 moving_controls=8 plug_release_mm=35 min_capsule_center_distance_mm=%.3f"%min(gap))
    sc.frame_set(1)

def editability():
    require(sc.unit_settings.system=='METRIC' and sc.unit_settings.scale_length==1,"units")
    require(len(parts)>=42 and len({o.data for o in parts})>=42,"independent parts")
    require({o.name for o in helpers}=={s+n for s in sides for n in ("Bore tool","Rail tool")},"tool inventory")
    require(all(o.hide_render and o.hide_get() for o in helpers),"tool visibility")
    mods=Counter()
    for o in parts:
        e=evaluated(o)
        require(e.type=="CURVE" and len(e.data.splines)>0 or e.type=="MESH" and len(e.data.polygons)>0,o.name)
        for m in o.modifiers:
            require(m.show_viewport and m.show_render,(o.name,m.name))
            if m.type=='ARRAY': require(m.count>1 and (m.use_constant_offset or m.offset_object),o.name)
            if m.type=='BOOLEAN':
                require(m.operation=='DIFFERENCE' and m.object in helpers and m.solver=='EXACT',o.name)
            if m.type=='MIRROR': require(any(m.use_axis),o.name)
            if m.type=='BEVEL': require(m.width>0,o.name)
            if m.type=='SOLIDIFY': require(abs(m.thickness)>0,o.name)
            if m.type=='SUBSURF': require(m.levels>0 and m.render_levels>0,o.name)
            mods[m.type]+=1
    kinds={"BEVEL","MIRROR","SUBSURF","SOLIDIFY","ARRAY"}
    require(kinds.issubset(mods) and sum(mods[k] for k in kinds)>=26,mods)
    for s in sides:
        for name,ax,stop in (("Fold","y",95),("Swivel","z",90)):
            c=constraint(obj[s+name],"LIMIT_ROTATION")
            require(c.owner_space=="LOCAL" and getattr(c,"use_limit_"+ax),s+name)
            close(getattr(c,"min_"+ax),0)
            close(getattr(c,"max_"+ax),math.radians(stop))
        c=constraint(obj[s+"Extension"],"LIMIT_LOCATION")
        require(c.owner_space=="LOCAL" and c.use_min_z and c.use_max_z,s)
        close(c.min_z,0)
        close(c.max_z,.032)
        for n,par in (("Capsule","Swivel"),("Swivel","Fold"),("Fold","Slider carriage"),("Slider carriage","Extension")):
            require(obj[s+n].parent==obj[s+par],s+n)
    for kind in ("COPY_LOCATION","COPY_ROTATION"):
        require(constraint(obj["Plug | alignment"],kind).target==obj["Plug | travel"],kind)
    print("METRIC scale=1 objects=%d parts=%d unique_data=%d live_modifiers=%d"%(len(obj),len(parts),len({o.data for o in parts}),sum(mods.values())))
    print("five_promised_types=%d hidden_construction_tools=%d"%(sum(mods[k] for k in kinds),len(helpers)))
    print(dict(mods),"functional_groups=4 active_constraints=",sum(len(o.constraints) for o in obj))

def complexity():
    require({c.name for c in sc.collection.children}==set(names),"collection inventory")
    totals=[0,0,0,0]
    require(len(parts)==sum(sum(o in parts for o in bpy.data.collections[n].objects) for n in names),"unassigned parts")
    for n in names:
        items=[o for o in bpy.data.collections[n].objects if o in parts]
        require(items,n)
        print(n,len(items),[o.name for o in items])
        for o in items:
            if o.type=="MESH":
                totals[0]+=len(o.data.vertices)
                totals[1]+=len(o.data.polygons)
            e=evaluated(o)
            m=e.to_mesh()
            try:
                require(len(m.polygons)>0,o.name)
                totals[2]+=len(m.vertices)
                totals[3]+=len(m.polygons)
            finally: e.to_mesh_clear()
    print("base_mesh_V/F=%d/%d evaluated_with_curves_V/F=%d/%d"%tuple(totals))
    materials={o.active_material for o in parts}
    unique=set()
    for m in sorted(materials,key=lambda m:m.name):
        ns=m.node_tree.nodes
        p=ns.get("Principled BSDF")
        require(p and p.inputs["Normal"].is_linked and p.inputs["Roughness"].is_linked and
                p.outputs[0].is_linked and any(n.type in {"TEX_NOISE","TEX_WAVE"} for n in ns),m.name)
        unique.add((tuple(p.inputs["Base Color"].default_value),p.inputs["Metallic"].default_value))
        print(m.name,"nodes",len(ns),"links",len(m.node_tree.links))
    require(len(unique)>=8,"PBR diversity")
    print("used_PBR=%d distinct_finishes=%d"%(len(materials),len(unique)))
    acoustic()
    driver()

def drive(name,axis,upper,linear=False):
    prop="location" if linear else "rotation_euler"
    for s in sides:
        o=obj[s+name]
        x=getattr(o,prop)
        saved=x[axis]
        results=[]
        try:
            for factor in (-.25,.5,1.2):
                x[axis]=upper*factor
                bpy.context.view_layer.update()
                m=local(o)
                value=m.translation[axis] if linear else m.to_euler()[axis]
                close(value,max(0,min(upper,upper*factor)),1e-5)
                results.append(round(value*1000 if linear else math.degrees(value),4))
        finally:
            x[axis]=saved
            bpy.context.view_layer.update()
        print(o.name,"mm" if linear else "deg",results)

def fold():
    for s in sides:
        require(obj[s+"Fold"].parent==obj[s+"Slider carriage"] and
                obj[s+"Swivel"].parent==obj[s+"Fold"] and obj[s+"Capsule"].parent==obj[s+"Swivel"],s+"hinge chain")
        for pivot,shaft,sleeve,axis in (("Fold","Axle","Hinge rotor",1),("Swivel","Turn pin","Thrust washer",2)):
            require(constraint(obj[s+pivot],"LIMIT_ROTATION").owner_space=="LOCAL",s+pivot)
            pin=coordinates(obj[s+shaft],obj[s+pivot])
            bore=coordinates(obj[s+sleeve],obj[s+pivot])
            gap=(np.linalg.norm(np.delete(bore,axis,1),axis=1).min()-
                 np.linalg.norm(np.delete(pin,axis,1),axis=1).max())
            engagement=(min(pin[:,axis].max(),bore[:,axis].max())-
                        max(pin[:,axis].min(),bore[:,axis].min()))
            require(.04<gap<.3 and engagement>.8,(s+pivot,gap,engagement))
            print(s+pivot,"radial_clearance_mm=%.3f engagement_mm=%.3f"%(gap,engagement))
    drive("Fold",1,math.radians(95))
    drive("Swivel",2,math.pi/2)

def array_geometry(o,parent,count):
    """Identify disconnected copies by evaluated edges, independent of vertex order."""
    arrays=[m for m in o.modifiers if m.type=="ARRAY"]
    require(o.parent==parent and len(arrays)==1,(o.name,"array parent or stack"))
    a=arrays[0]
    require(a.show_viewport and a.show_render and a.fit_type=="FIXED_COUNT" and
            a.count==count and a.use_constant_offset and not a.use_relative_offset and
            not a.use_object_offset and not a.use_merge_vertices,(o.name,"array settings"))
    mesh=evaluated(o).data
    xyz=coordinates(o,parent)
    edges=[[] for _ in xyz]
    for edge in mesh.edges:
        i,j=edge.vertices
        edges[i].append(j)
        edges[j].append(i)
    labels=np.full(len(xyz),-1,dtype=np.int32)
    centers=[]
    for start in range(len(xyz)):
        if labels[start]>=0: continue
        label=len(centers)
        labels[start]=label
        queue=[start]
        for i in queue:
            for j in edges[i]:
                if labels[j]<0:
                    labels[j]=label
                    queue.append(j)
        pts=xyz[queue]
        centers.append((pts.min(axis=0)+pts.max(axis=0))*.5)
    require(len(centers)==count,(o.name,"evaluated copies",len(centers)))
    return np.array(a.constant_offset_displace)*1000,np.array(centers),labels

def ray_mm(o,datum,start,delta):
    """Finite segment specified in the datum's millimetres, hit returned in that frame."""
    e=evaluated(o)
    mat=e.matrix_world.inverted()@evaluated(datum).matrix_world
    vec=mat.to_3x3()@(Vector(delta)*.001)
    hit,point,_,_=e.ray_cast(mat@(Vector(start)*.001),vec.normalized(),distance=vec.length)
    return (mat.inverted()@point)*1000 if hit else None

def rail_slot(s):
    datum=obj[s+"Rail datum"]
    tool=obj[s+"Rail tool"]
    require(tool.parent==datum,s+"rail cutter datum")
    # The lining covers only the inboard edge. Probe inside the cut and into
    # the actual sidewall, never through empty space beyond the upholstery.
    for name,z in (("Crown | leather wrap",-38),("Crown | resilient lining",-38),
                   (s+"Ferrule",-28),(s+"Ferrule line",-34),(s+"Guide insert",-18.95)):
        host=obj[name]
        require(any(m.type=="BOOLEAN" and m.object==tool and m.show_render and
                    m.operation=="DIFFERENCE" and m.show_viewport for m in host.modifiers),name)
        for x in (-3.35,0,3.55):
            for y in (-9,0,9):
                require(ray_mm(host,datum,(x,y,-13),(0,0,-39)) is None,
                        (s,name,"blocked rail slot",x,y))
        walls=(-3.615,) if name=="Crown | resilient lining" else (-3.615,3.875)
        for x in walls:
            hit=ray_mm(host,datum,(0,0,z),(2*x,0,0))
            require(hit is not None and abs(hit.x-x)<.025,(s,name,"rail wall",x,hit))
    print(s+"rail hosts=5 open_rays=45 wall_hits=9")

def slider():
    drive("Extension",2,.032,True)
    for s in sides:
        require(constraint(obj[s+"Extension"],"LIMIT_LOCATION").owner_space=="LOCAL",s)
        seat=obj[s+"Slider carriage"]
        require(seat.parent==obj[s+"Extension"],s+"rail attachment")
        for pitch,count,y in ((2,17,-5),(8,5,-1)):
            o=obj[s+f"Index {pitch} mm"]
            step,centers,_=array_geometry(o,seat,count)
            expected=(0,0,pitch)
            require(np.allclose(step,expected,atol=.001,rtol=0),(o.name,"offset_mm",step))
            centers=centers[np.argsort(centers[:,2])]
            delta=np.diff(centers,axis=0)
            require(np.allclose(centers[0],(2.81,y,10),atol=.01,rtol=0) and
                    np.allclose(delta,expected,atol=.005,rtol=0),(o.name,"evaluated centers",centers))
            close(np.ptp(coordinates(o,seat)[:,2]),32.46,.001)
            print(o.name,"copies",len(centers),"evaluated_step_mm",np.round(delta.mean(axis=0),4))
        rail_slot(s)

def gasket_joint(s,cup,front,rear):
    gasket=obj.get(s+"Isolation gasket")
    require(gasket in parts and gasket.parent==cup and not gasket.hide_render and gasket.visible_get(),
            s+"Isolation gasket missing or detached")
    for o in (front,gasket,rear):
        mat=local(o)
        axis=(mat.to_3x3()@Vector((1,0,0))).normalized()
        require(math.hypot(mat.translation.y,mat.translation.z)<.00001 and
                (axis-Vector((1,0,0))).length<.0001,(o.name,"off axis"))
    xyz=coordinates(gasket,cup)
    center=(xyz.min(axis=0)+xyz.max(axis=0))*.5
    require(np.linalg.norm(center[1:])<.01,(gasket.name,"off center",center))
    # Sample the actual mating surfaces on four sides of the elliptical rim.
    joints=[]
    for y,z in ((39.5,0),(-39.5,0),(0,47.75),(0,-47.75)):
        def face(o,d):
            hit=ray_mm(o,cup,(-25*d,y,z),(50*d,0,0))
            require(hit is not None,(gasket.name,"missing mating face",o.name,y,z))
            return hit.x
        f,r=face(front,-1),face(rear,1)
        lo,hi=face(gasket,1),face(gasket,-1)
        require(lo<f<r<hi and .01<f-lo<.8 and .01<hi-r<.8,
                (gasket.name,"chamber joint",y,z,lo,f,r,hi))
        joints.append((f-lo,hi-r))
    print(gasket.name,"center_mm",np.round(center,3),"min_engagement_mm",np.round(np.min(joints,axis=0),3))

def live_sources(socket):
    if socket.enabled and not socket.is_unavailable:
        for link in socket.links:
            if (link.is_valid and not link.is_muted and not link.from_node.mute and
                    link.from_socket.enabled and not link.from_socket.is_unavailable):
                yield link.from_node

def upstream_waves(socket):
    pending=[socket]
    seen=set()
    waves=set()
    while pending:
        for node in live_sources(pending.pop()):
            if node in seen: continue
            seen.add(node)
            if node.type=="TEX_WAVE":
                waves.add(node)
            elif node.type=="BUMP":
                # A texture on strength alone is not a height signal.
                if all(node.inputs[k].is_linked or node.inputs[k].default_value>0
                       for k in ("Strength","Distance")):
                    pending.append(node.inputs["Height"])
            elif node.type=="MATH" and node.operation=="MULTIPLY":
                # A multiply with an unlinked 0.0 factor nullifies any upstream wave.
                factors=node.inputs[:2]
                if any((not inp.is_linked) and abs(float(inp.default_value))<1e-9 for inp in factors):
                    continue
                pending.extend(factors)
            else:
                pending.extend(node.inputs)
    return waves

def backing_weave(backing):
    tree=backing.active_material.node_tree
    output=tree.get_output_node("CYCLES")
    require(output and not output.mute,backing.name+" material output")
    sources=list(live_sources(output.inputs["Surface"]))
    require(len(sources)==1 and sources[0].type=="BSDF_PRINCIPLED",backing.name+" surface")
    bsdf=sources[0]
    rough_waves=upstream_waves(bsdf.inputs["Roughness"])
    require(len(rough_waves)>=2,(backing.name,"Roughness","need >=2 live Wave paths",len(rough_waves)))
    print(backing.name,"Roughness","upstream_waves",len(rough_waves))
    bumps=[n for n in live_sources(bsdf.inputs["Normal"]) if n.type=="BUMP" and
           all(n.inputs[k].is_linked or n.inputs[k].default_value>0 for k in ("Strength","Distance"))]
    require(bumps,(backing.name,"Normal","must route via live Bump Height"))
    norm_waves=set()
    for b in bumps:
        norm_waves.update(upstream_waves(b.inputs["Height"]))
    require(len(norm_waves)>=2,(backing.name,"Normal","need >=2 live Wave paths via Bump Height",len(norm_waves)))
    print(backing.name,"Normal","upstream_waves",len(norm_waves))

def acoustic():
    for s in sides:
        cup=obj[s+"Capsule"]
        front,rear=[obj[s+n] for n in ("Front chamber","Rear chamber")]
        require(front.data!=rear.data and front.parent==rear.parent==cup and
                local(front).translation.x<local(rear).translation.x,s+"chambers")
        gasket_joint(s,cup,front,rear)
        # Ray-cast the evaluated rear wall in its own space, through the port and solid flank.
        center=.007 if s==sides[0] else .008
        def ray(y):
            return evaluated(rear).ray_cast((center,y,-.060),(0,0,1),distance=.022)[0]
        require(not ray(0) and ray(.009),s+"service cutout")
        cells=0
        for j in range(8):
            o=obj[s+"Vent cell %02d"%j]
            a=o.modifiers[0]
            require(o.parent==cup and a.type=="ARRAY" and a.use_object_offset and a.offset_object and
                    a.show_viewport and a.show_render and a.count==36+j*6 and
                    len(evaluated(o).data.polygons)>=16*a.count and
                    any(m.type=="SOLIDIFY" and m.thickness>0 for m in o.modifiers),o.name)
            close((local(o).inverted()@local(a.offset_object)).to_euler().x*a.count,2*math.pi,3e-5)
            require(o.active_material.node_tree.nodes["Principled BSDF"].inputs["Normal"].is_linked,o.name)
            cell=evaluated(o)
            # Sample the centre of every aperture and the metal between it and the next row.
            for k in range(a.count):
                theta=math.tau*k/a.count
                radius=.0136+.00243*j
                def hit(r):
                    return cell.ray_cast((.002,r*math.cos(theta),r*math.sin(theta)),(-1,0,0),distance=.004)[0]
                require(not hit(radius) and hit(radius+.00104),(o.name,k,"blocked vent or missing web"))
            cells+=a.count
        backing=obj[s+"Acoustic backing"]
        require(backing.parent==cup,backing.name)
        backing_weave(backing)
        print(s+"front/rear separate, open service port, vent/web pairs ray-tested",cells)

def driver():
    for s in sides:
        seq=["Dust screen","Diaphragm 40","Voice coil","Magnet","Pole plate","Acoustic backing"]
        xs=[]
        for n in seq:
            o=obj[s+n]
            require(o.parent==obj[s+"Capsule"],o.name)
            e=evaluated(o)
            coords=[local(o)@v.co for v in e.data.vertices]
            xs.append((min(v.x for v in coords)+max(v.x for v in coords))*500)
            for axis in (1,2):
                lo,hi=min(v[axis] for v in coords),max(v[axis] for v in coords)
                close(lo+hi,0,.0001)
                if n=="Diaphragm 40":
                    close(hi-lo,.04,.00025)
                    diameter=(hi-lo)*1000
        require(all(a<b for a,b in zip(xs,xs[1:])),xs)
        poles=[]
        cup=obj[s+"Capsule"]
        for label in ("Pole piece","Voice coil","Magnet"):
            o=obj[s+label]
            require(o.parent==cup,label)
            points=coordinates(o,cup)
            r=np.linalg.norm(points[:,1:],axis=1)
            poles.append((r.min(),r.max(),points[:,0].min(),points[:,0].max()))
        pin,coil,magnet=poles
        gaps=(coil[0]-pin[1],magnet[0]-coil[1])
        require(min(gaps)>.1 and max(gaps)<1 and min(p[3] for p in poles)>max(p[2] for p in poles),poles)
        print(s+"moving coil radial gaps mm",np.round(gaps,3))
        print(s+"diaphragm_mm=%.3f"%diameter,"axial_centers_mm",[round(v,3) for v in xs])

def triangles(o):
    e=evaluated(o)
    mesh=e.to_mesh()
    try:
        mesh.calc_loop_triangles()
        indices=np.empty(len(mesh.loop_triangles)*3,dtype=np.int32)
        mesh.loop_triangles.foreach_get("vertices",indices)
        require(indices.size,o.name+" has no triangles")
        return indices.reshape(-1,3)
    finally:
        e.to_mesh_clear()

def surface(points,faces):
    # Limit the BVH to the referenced vertices, including for long tessellated cords.
    ids,lookup=np.unique(faces.ravel(),return_inverse=True)
    return BVHTree.FromPolygons(points[ids].tolist(),lookup.reshape(-1,3).tolist(),all_triangles=True)

def fin_neighbors(fins):
    """Broad phase on evaluated surfaces, narrow phase on their world-space triangles."""
    hits=[]
    tests=0
    for rings,sleeve in fins:
        xyz=coordinates(rings)
        lo,hi=xyz.min(axis=0),xyz.max(axis=0)
        tree=surface(xyz,triangles(rings))
        for other in parts:
            if other in (rings,sleeve): continue
            tests+=1
            pts=coordinates(other)
            if (pts.max(axis=0)<lo).any() or (pts.min(axis=0)>hi).any(): continue
            faces=triangles(other)
            tri=pts[faces]
            mask=((tri.max(axis=1)>=lo)&(tri.min(axis=1)<=hi)).all(axis=1)
            if mask.any() and tree.overlap(surface(pts,faces[mask])):
                hits.append((rings.name,other.name))
    print("Flex fins frame",sc.frame_current,"other_part_tests",tests,"intersections",hits)
    require(not hits,(sc.frame_current,"fin collisions",hits))

def flex_fins():
    fins=[]
    errors=[]
    for prefix,parent in (("Source | ","Plug | alignment"),("Remote | ","Remote | terminal")):
        rings=obj[prefix+"Flex fins"]
        sleeve=obj[prefix+"Strain relief"]
        pivot=obj[parent]
        require(sleeve.parent==pivot and rings in parts and sleeve in parts,prefix+"strain relief")
        step,centers,labels=array_geometry(rings,pivot,4)
        xyz=coordinates(rings,pivot)
        faces=triangles(rings)
        trees=[surface(xyz,faces[labels[faces[:,0]]==i]) for i in range(4)]
        hits=[(i+1,j+1) for i,j in combinations(range(4),2) if trees[i].overlap(trees[j])]
        centers=centers[np.argsort(-centers[:,2],kind="stable")]
        print(rings.name,"parent_centers_mm",np.round(centers,3).tolist(),
              "intersecting_pairs",len(hits),"of 6",hits)
        expected=np.array([(0,0,-17-1.66*i) for i in range(4)])
        if (hits or not np.allclose(step,(-1.66,0,0),atol=.001,rtol=0) or
                not np.allclose(centers,expected,atol=.005,rtol=0) or
                not np.allclose(np.diff(centers,axis=0),(0,0,-1.66),atol=.005,rtol=0)):
            errors.append((rings.name,step,hits))
        fins.append((rings,sleeve))
    require(not errors,("Flex fins axis, pitch or overlap",errors))
    for frame in (1,12,19,34):
        sc.frame_set(frame)
        fin_neighbors(fins)
    sc.frame_set(1)

def kinematics():
    fold()
    slider()
    flex_fins()
    lead=obj["Braided patch lead"]
    spline=lead.data.splines[0]
    points=spline.bezier_points
    require(spline.type=="BEZIER" and lead.parent==obj["Plug | alignment"],lead.name)
    for pt,name in ((points[0],"Plug | alignment"),(points[-1],"Remote | terminal")):
        world=lead.matrix_world@pt.co
        crimp=obj[name].matrix_world@Vector((0,0,-.023))
        close((world-crimp).length,0)
    print("lead endpoints coincide with both crimps at -23 mm")
    target=obj["Plug | travel"]
    plug=obj["Plug | alignment"]
    require(target.parent==obj["Jack | axis"] and obj["Source | TRS 3.5"].parent==plug,"socket hierarchy")
    saved=target.matrix_basis.copy()
    try:
        for dist,angle in ((0,0),(-.019,.18),(-.035,-.09)):
            target.location.z=dist
            target.rotation_euler.y=angle
            bpy.context.view_layer.update()
            rel=evaluated(target).matrix_world.inverted()@evaluated(plug).matrix_world
            close(rel.translation.length,0)
            close(rel.to_quaternion().angle,0,1e-4)
            close(local(target).translation.z,dist)
        print("plug translation and rotation tracking PASS; travel 0/19/35 mm")
    finally:
        target.matrix_basis=saved
        bpy.context.view_layer.update()

def privacy():
    audit(folder,bpy.data.filepath,bpy.data.screens)

def main():
    global sc, obj, graph, helpers, parts
    require(bpy.app.version==(4,5,18),bpy.app.version_string)
    if not bpy.data.filepath:
        result=bpy.ops.wm.open_mainfile(filepath=str(folder/"gt_studio_headphones.blend"),use_scripts=False)
        require("FINISHED" in result and bpy.data.filepath,"Scene load failed")
    sc=bpy.context.scene
    obj=sc.objects
    graph=bpy.context.evaluated_depsgraph_get()
    helpers=[o for o in obj if o.get("construction_only")]
    parts=[o for o in obj if o.type in {'MESH','CURVE'} and o not in helpers]
    checks={"integrity":integrity,"editability":editability,"complexity":complexity,
            "kinematics":kinematics,"privacy":privacy}
    tasks={"T01":fold,"T02":slider,"T03":acoustic,"T04":driver}
    parser=argparse.ArgumentParser()
    for name in checks:
        parser.add_argument("--check-"+name,action="store_true")
    parser.add_argument("--check-task",choices=tasks)
    args=parser.parse_args(sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else [])
    chosen={k:f for k,f in checks.items() if getattr(args,"check_"+k)}
    if args.check_task: chosen[args.check_task]=tasks[args.check_task]
    frame=sc.frame_current
    try:
        print("Blender",bpy.app.version_string,"Python",sys.version.split()[0],"NumPy",np.__version__,
              "revision",sc.get("Revision"),"offline",not bpy.app.online_access)
        for k,f in (chosen or checks).items():
            sc.frame_set(1)
            f()
            print("PASS",k)
    finally:
        sc.frame_set(frame)
    print("Local checks complete. Human review pending.")

try:
    main()
except Exception:
    traceback.print_exc()
    sys.exit(1)
