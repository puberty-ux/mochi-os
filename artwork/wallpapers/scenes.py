import bpy, sys, math, random, numpy as np
a=sys.argv[sys.argv.index("--")+1:]; name,W,H,spp,out=a[0],int(a[1]),int(a[2]),int(a[3]),a[4]
bpy.ops.wm.read_factory_settings(use_empty=True); sc=bpy.context.scene; ops=bpy.ops
def lin(h): return tuple((int(h[i:i+2],16)/255)**2.2 for i in (0,2,4))+(1,)
def mat(col,metal=0,rough=.3,coat=0,trans=0,ior=1.45,film=0,sss=0):
    m=bpy.data.materials.new("m"); m.use_nodes=True; b=m.node_tree.nodes["Principled BSDF"]; I=b.inputs
    I["Base Color"].default_value=lin(col); I["Metallic"].default_value=metal; I["Roughness"].default_value=rough; I["Coat Weight"].default_value=coat
    I["Transmission Weight"].default_value=trans; I["IOR"].default_value=ior
    if film: I["Thin Film Thickness"].default_value=film; I["Thin Film IOR"].default_value=1.45
    if sss: I["Subsurface Weight"].default_value=sss
    return m
def obj(m,smooth=True):
    o=bpy.context.object; o.data.materials.append(m)
    if smooth: ops.object.shade_smooth()
    return o
def area(loc,rot,size,e,col="ffffff"):
    l=bpy.data.lights.new("a","AREA"); l.shape="RECTANGLE"; l.size,l.size_y=size; l.energy=e; l.color=lin(col)[:3]
    o=bpy.data.objects.new("a",l); o.location=loc; o.rotation_euler=[math.radians(r) for r in rot]; sc.collection.objects.link(o)
def world(c,s):
    w=bpy.data.worlds.new("w"); sc.world=w; w.use_nodes=True; w.node_tree.nodes["Background"].inputs[0].default_value=lin(c); w.node_tree.nodes["Background"].inputs[1].default_value=s
def camera(loc,look,lens,dof=None,f=2.8):
    from mathutils import Vector
    c=bpy.data.cameras.new("c"); o=bpy.data.objects.new("c",c); sc.collection.objects.link(o); sc.camera=o; o.location=loc
    o.rotation_euler=(Vector(look)-Vector(loc)).to_track_quat("-Z","Y").to_euler(); c.lens=lens
    if dof: c.dof.use_dof=True; c.dof.focus_distance=dof; c.dof.aperture_fstop=f
sc.view_settings.view_transform="AgX"
if name in("silver","colour"):
    s=name=="silver"
    M=[mat("e8e9ec",1,.10),mat("b9bcc2",1,.28),mat("2a2b2e",1,.22),mat("f4f5f7",0,.35,.6),mat("8e9197",1,.05)] if s else \
      [mat("ff7a59",0,.18,1),mat("4f6bff",0,.22,1),mat("ffd36b",0,.25,1),mat("f7f2ff",0,.3,.8),mat("9a6bff",.7,.18,1)]
    # arch-like torus, balanced spheres, pebble (a mochi), slab, ring
    ops.mesh.primitive_torus_add(location=(2.1,1.2,1.55),rotation=(math.radians(82),0,math.radians(28)),major_radius=1.55,minor_radius=.36,major_segments=160,minor_segments=64); obj(M[0])
    ops.mesh.primitive_uv_sphere_add(location=(.1,-.2,.62),radius=.62,segments=96,ring_count=64); o=obj(M[3]); o.scale=(1.35,1.2,.86); o.location.z=.62*.86
    ops.mesh.primitive_uv_sphere_add(location=(.18,-.2,1.42),radius=.36,segments=96,ring_count=64); obj(M[4])
    ops.mesh.primitive_uv_sphere_add(location=(4.3,-.5,.45),radius=.45,segments=96,ring_count=64); obj(M[1])
    ops.mesh.primitive_cylinder_add(location=(3.35,-1.15,.11),radius=.75,depth=.22,vertices=128); o=obj(M[2]); b=o.modifiers.new("b","BEVEL"); b.width=.07; b.segments=6
    ops.mesh.primitive_uv_sphere_add(location=(3.35,-1.15,.22+.3),radius=.3,segments=96,ring_count=64); obj(M[0])
    ops.mesh.primitive_torus_add(location=(-1.75,.9,.85),rotation=(math.radians(74),math.radians(10),math.radians(-32)),major_radius=.72,minor_radius=.13,major_segments=128,minor_segments=48); obj(M[2 if s else 4])
    ops.mesh.primitive_uv_sphere_add(location=(-3.2,-.3,.3),radius=.3,segments=96,ring_count=64); obj(M[4 if s else 2])
    ops.mesh.primitive_cube_add(location=(5.6,1.6,1.2),size=1); o=obj(M[1]); o.scale=(.9,.9,2.4); o.rotation_euler=(0,0,math.radians(20)); b=o.modifiers.new("b","BEVEL"); b.width=.3; b.segments=10
    # backdrop: floor sweeping into the wall
    bpy.ops.mesh.primitive_plane_add(size=1); bpy.ops.object.delete()
    n=60; prof=[(-9+i*.6,0) for i in range(20)]+[(3+4*math.sin(t),4-4*math.cos(t)) for t in np.linspace(0,math.pi/2,24)]+[(7,6+i) for i in range(12)]
    v=[(x,y,z) for y,z in prof for x in (-24,24)]; f=[(2*i,2*i+1,2*i+3,2*i+2) for i in range(len(prof)-1)]
    me=bpy.data.meshes.new("b"); me.from_pydata(v,[],f); me.materials.append(mat("3a3b3f" if s else "ffb7a1",0,.45)); me.polygons.foreach_set("use_smooth",[True]*len(f)); o=bpy.data.objects.new("b",me); sc.collection.objects.link(o)
    world("8a8d94" if s else "b7a2ff",.18 if s else .5)
    area((-4,-3,6.5),(38,0,-48),(5,3),650 if s else 520,"ffffff" if s else "fff1dc"); area((7,-3,4),(62,0,62),(1.2,5),330,"ffffff" if s else "ffc3d8"); area((1,5,7),(-28,0,0),(9,1.5),420 if s else 260,"ffffff" if s else "c7b6ff")
    camera((-1.0,-9.6,2.5),(1.35,0,1.42),44,9.6,2.2)
elif name in("waves","waves-mono"):
    mono=name=="waves-mono"; N=900
    y,x=np.mgrid[0:N,0:N]/N; X=(x-.5)*16; Y=(y-.5)*12
    z=.70*np.sin(X*.75+Y*.55+1.5*np.sin(Y*.55)+.4)+.40*np.sin(Y*1.15-X*.35+1.7*np.sin(X*.5+1))+.12*np.sin(X*1.9+Y*1.4+1.2*np.sin(Y*.9))
    z=np.sign(z)*np.abs(z)**1.12
    co=np.stack([X,Y,z],-1).reshape(-1,3); i=np.arange(N*N).reshape(N,N); f=np.stack([i[:-1,:-1],i[:-1,1:],i[1:,1:],i[1:,:-1]],-1).reshape(-1,4)
    me=bpy.data.meshes.new("w"); me.vertices.add(N*N); me.vertices.foreach_set("co",co.ravel().astype(np.float32)); me.loops.add(f.size); me.loops.foreach_set("vertex_index",f.ravel().astype(np.int32)); me.polygons.add(len(f)); me.polygons.foreach_set("loop_start",np.arange(0,f.size,4,dtype=np.int32)); me.update(calc_edges=True); me.polygons.foreach_set("use_smooth",np.ones(len(f),bool))
    m=bpy.data.materials.new("m"); m.use_nodes=True; nt=m.node_tree; b=nt.nodes["Principled BSDF"]; b.inputs["Roughness"].default_value=.28; b.inputs["Coat Weight"].default_value=.6; b.inputs["Metallic"].default_value=.35 if not mono else .85
    g=nt.nodes.new("ShaderNodeNewGeometry"); sp=nt.nodes.new("ShaderNodeSeparateXYZ"); nt.links.new(g.outputs["Position"],sp.inputs[0])
    mp=nt.nodes.new("ShaderNodeMath"); mp.operation="MULTIPLY_ADD"; mp.inputs[1].default_value=.075; mp.inputs[2].default_value=.5; nt.links.new(sp.outputs[0],mp.inputs[0])
    ad=nt.nodes.new("ShaderNodeMath"); ad.operation="MULTIPLY_ADD"; ad.inputs[1].default_value=.12; nt.links.new(sp.outputs[2],ad.inputs[0]); nt.links.new(mp.outputs[0],ad.inputs[2])
    r=nt.nodes.new("ShaderNodeValToRGB"); e=r.color_ramp.elements; cols=[(0,"2436c9"),(.28,"7a4dff"),(.5,"ff5f8f"),(.72,"ff9a4d"),(1,"ffe08a")] if not mono else [(0,"1a1b1d"),(.4,"55585e"),(.6,"8f9299"),(1,"e6e7ea")]
    e[0].position,e[0].color=cols[0][0],lin(cols[0][1]); e[1].position,e[1].color=cols[-1][0],lin(cols[-1][1])
    for p,c in cols[1:-1]: q=e.new(p); q.color=lin(c)
    nt.links.new(ad.outputs[0],r.inputs[0]); nt.links.new(r.outputs[0],b.inputs["Base Color"]); me.materials.append(m); o=bpy.data.objects.new("w",me); sc.collection.objects.link(o)
    world("ffffff" if mono else "dcd2ff",.22 if mono else .55); area((-6,4,6),(-25,-48,0),(10,2),900); area((6,-5,5),(40,40,0),(8,1),420,"ffffff" if mono else "ffd9c4")
    camera((-.4,-3.6,8.2),(.1,-.35,0),38,8.6,4)
elif name=="stairs":
    w=mat("d9dadd",0,.75); d=mat("88898d",0,.8)
    n=47
    for k in range(n):
        an=k*math.radians(9.5)-1.2; r=3.4
        ops.mesh.primitive_cube_add(size=1,location=(r*math.cos(an)*.5,r*math.sin(an)*.5,-k*.21)); o=obj(w,False); o.scale=(r,.62,6); o.rotation_euler=(0,0,an); o.location.z=-3-k*.21
        b=o.modifiers.new("b","BEVEL"); b.width=.012; b.segments=2
    ops.mesh.primitive_cylinder_add(radius=.55,depth=14,location=(0,0,-6),vertices=128); obj(w)
    ops.mesh.primitive_cylinder_add(radius=3.46,depth=16,location=(0,0,-8),vertices=256); o=obj(d); 
    ops.object.mode_set(mode="EDIT"); ops.mesh.normals_make_consistent(inside=True); ops.object.mode_set(mode="OBJECT")
    o.data.polygons
    import bmesh; bm=bmesh.new(); bm.from_mesh(o.data); bmesh.ops.delete(bm,geom=[f for f in bm.faces if abs(f.normal.z)>.9 and f.calc_center_median().z>0],context="FACES"); bm.to_mesh(o.data); bm.free()
    world("ffffff",.12); l=bpy.data.lights.new("s","SUN"); l.energy=4.5; l.angle=.03; s=bpy.data.objects.new("s",l); s.rotation_euler=(math.radians(38),math.radians(20),0); sc.collection.objects.link(s)
    camera((.25,-.35,7.2),(0.05,.05,-6),40)
sc.render.engine="CYCLES"; c=sc.cycles; c.samples=spp; c.use_denoising=True; c.max_bounces=6; c.use_adaptive_sampling=True
sc.render.resolution_x=W; sc.render.resolution_y=H; sc.render.image_settings.file_format="PNG"; sc.render.filepath=out; ops.render.render(write_still=True)
