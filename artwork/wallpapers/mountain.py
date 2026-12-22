import bpy, numpy as np, sys, math
W,H=(int(a) for a in sys.argv[sys.argv.index("--")+1:sys.argv.index("--")+3]); spp=int(sys.argv[sys.argv.index("--")+3]); out=sys.argv[sys.argv.index("--")+4]
bpy.ops.wm.read_factory_settings(use_empty=True); sc=bpy.context.scene
h=np.load("terrain.npy"); N=h.shape[0]; S=24.0
yy,xx=np.mgrid[0:N,0:N]/N*S; co=np.stack([xx-S/2,yy,h],-1).reshape(-1,3).astype(np.float32)
me=bpy.data.meshes.new("t"); i=np.arange(N*N).reshape(N,N)
f=np.stack([i[:-1,:-1],i[:-1,1:],i[1:,1:],i[1:,:-1]],-1).reshape(-1,4)
me.vertices.add(N*N); me.vertices.foreach_set("co",co.ravel()); me.loops.add(f.size); me.loops.foreach_set("vertex_index",f.ravel().astype(np.int32))
me.polygons.add(len(f)); me.polygons.foreach_set("loop_start",np.arange(0,f.size,4,dtype=np.int32)); me.update(calc_edges=True)
me.polygons.foreach_set("use_smooth",np.ones(len(f),bool))
ob=bpy.data.objects.new("t",me); sc.collection.objects.link(ob)
m=bpy.data.materials.new("m"); m.use_nodes=True; nt=m.node_tree; nt.nodes.clear(); A=nt.nodes.new; L=nt.links.new
out_=A("ShaderNodeOutputMaterial"); b=A("ShaderNodeBsdfPrincipled"); b.inputs["Roughness"].default_value=.85; L(b.outputs[0],out_.inputs[0])
geo=A("ShaderNodeNewGeometry"); sep=A("ShaderNodeSeparateXYZ"); L(geo.outputs["Normal"],sep.inputs[0]); pos=A("ShaderNodeSeparateXYZ"); L(geo.outputs["Position"],pos.inputs[0])
n=A("ShaderNodeTexNoise"); n.inputs["Scale"].default_value=5; n.inputs["Detail"].default_value=12; L(geo.outputs["Position"],n.inputs["Vector"])
def math_(op,a,bv,c=None):
    k=A("ShaderNodeMath"); k.operation=op
    for q,v in enumerate((a,bv,c)):
        if v is None: continue
        if isinstance(v,(int,float)): k.inputs[q].default_value=v
        else: L(v,k.inputs[q])
    return k.outputs[0]
# snow: flat enough + high enough, broken up by noise
s=math_("ADD",math_("MULTIPLY",sep.outputs[2],1.7),math_("MULTIPLY",pos.outputs[2],.34)); s=math_("ADD",s,math_("MULTIPLY",n.outputs[0],.75))
ramp=A("ShaderNodeValToRGB"); ramp.color_ramp.elements[0].position=.52; ramp.color_ramp.elements[1].position=.60; L(math_("DIVIDE",s,4.1),ramp.inputs[0])
n2=A("ShaderNodeTexNoise"); n2.inputs["Scale"].default_value=22; n2.inputs["Detail"].default_value=10; L(geo.outputs["Position"],n2.inputs["Vector"])
rock=A("ShaderNodeValToRGB"); rock.color_ramp.elements[0].color=(.012,.012,.013,1); rock.color_ramp.elements[1].color=(.11,.11,.115,1); rock.color_ramp.elements[0].position=.3; L(n2.outputs[0],rock.inputs[0])
mix=A("ShaderNodeMix"); mix.data_type="RGBA"; L(ramp.outputs[0],mix.inputs["Factor"]); L(rock.outputs[0],mix.inputs[6]); mix.inputs[7].default_value=(.86,.87,.9,1); L(mix.outputs[2],b.inputs["Base Color"])
bump=A("ShaderNodeBump"); bump.inputs["Strength"].default_value=.45; bump.inputs["Distance"].default_value=.05; L(n2.outputs[0],bump.inputs["Height"]); L(bump.outputs[0],b.inputs["Normal"])
me.materials.append(m)
sun=bpy.data.objects.new("s",bpy.data.lights.new("s","SUN")); sun.data.energy=5.2; sun.data.angle=math.radians(1.2); sun.rotation_euler=(math.radians(66),0,math.radians(62)); sc.collection.objects.link(sun)
w=bpy.data.worlds.new("w"); sc.world=w; w.use_nodes=True; w.node_tree.nodes["Background"].inputs[0].default_value=(.75,.8,.9,1); w.node_tree.nodes["Background"].inputs[1].default_value=.42
cam=bpy.data.objects.new("c",bpy.data.cameras.new("c")); sc.collection.objects.link(cam); sc.camera=cam
cam.location=(0,-3.2,.42); cam.rotation_euler=(math.radians(90),0,0); cam.data.lens=33; cam.data.shift_y=.10; cam.data.clip_end=200
sc.render.engine="CYCLES"; c=sc.cycles; c.samples=spp; c.use_denoising=True; c.max_bounces=3; c.use_adaptive_sampling=True
sc.render.resolution_x=W; sc.render.resolution_y=H; sc.render.film_transparent=True; sc.view_settings.view_transform="Standard"
vl=sc.view_layers[0]; vl.use_pass_position=True
sc.render.image_settings.media_type="MULTI_LAYER_IMAGE" if hasattr(sc.render.image_settings,"media_type") else "IMAGE"
sc.render.image_settings.file_format="OPEN_EXR_MULTILAYER"; sc.render.image_settings.color_depth="32"
sc.render.filepath=out+"_c.exr"; bpy.ops.render.render(write_still=True)
pm=bpy.data.materials.new("p"); pm.use_nodes=True; q=pm.node_tree; q.nodes.clear(); o=q.nodes.new("ShaderNodeOutputMaterial"); e=q.nodes.new("ShaderNodeEmission"); g=q.nodes.new("ShaderNodeNewGeometry")
q.links.new(g.outputs["Position"],e.inputs[0]); q.links.new(e.outputs[0],o.inputs[0]); vl.material_override=pm; c.samples=1; c.use_denoising=False; c.filter_width=.01; sc.render.film_transparent=True
sc.render.filepath=out+"_p.exr"; bpy.ops.render.render(write_still=True); print("done")
