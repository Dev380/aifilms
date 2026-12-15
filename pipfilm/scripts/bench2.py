import bpy, time, sys, math, os
argv = sys.argv[sys.argv.index("--") + 1:]
spp, resx, resy, threads, vol, sss, bounces = [int(a) for a in argv[:7]]
exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "bench.py")).read().split("sc.render.use_persistent_data = True")[0].replace("spp = int(argv[0]) if len(argv) > 0 else 64", "spp = %d" % spp).replace("resx = int(argv[1]) if len(argv) > 1 else 1920", "resx = %d" % resx).replace("resy = int(argv[2]) if len(argv) > 2 else 804", "resy = %d" % resy).replace("threads = int(argv[3]) if len(argv) > 3 else 0", "threads = %d" % threads).replace("vol = int(argv[4]) if len(argv) > 4 else 1", "vol = %d" % vol))
sc.render.use_persistent_data = True
cy.max_bounces = bounces; cy.diffuse_bounces = min(bounces, 3); cy.glossy_bounces = min(bounces, 3); cy.transmission_bounces = min(bounces, 4); cy.volume_bounces = 0
cy.caustics_reflective = False; cy.caustics_refractive = False
cy.sample_clamp_indirect = 4.0
cy.use_adaptive_sampling = True; cy.adaptive_threshold = 0.02; cy.adaptive_min_samples = 16
bpy.ops.mesh.primitive_plane_add(size=40)
for i in range(6):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.5, location=(i * 1.2 - 3, 0, 0.5), segments=64, ring_count=32)
    o = bpy.context.object; bpy.ops.object.shade_smooth()
    m = bpy.data.materials.new("m%d" % i); m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (0.8, 0.5 + 0.08 * i, 0.3, 1)
    b.inputs["Subsurface Weight"].default_value = float(sss)
    b.inputs["Subsurface Radius"].default_value = (0.3, 0.15, 0.08); b.inputs["Subsurface Scale"].default_value = 0.2
    o.data.materials.append(m)
for i in range(12):
    bpy.ops.mesh.primitive_cylinder_add(radius=0.3, depth=8, location=(i * 2 - 11, 6 + (i % 3), 4))
if vol:
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 4, 3)); c = bpy.context.object; c.scale = (30, 20, 8)
    m = bpy.data.materials.new("vol"); m.use_nodes = True; nt = m.node_tree; nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial"); vs = nt.nodes.new("ShaderNodeVolumeScatter")
    vs.inputs["Density"].default_value = 0.03; vs.inputs["Anisotropy"].default_value = 0.6
    nt.links.new(vs.outputs[0], out.inputs["Volume"]); c.data.materials.append(m)
bpy.ops.object.light_add(type='SUN', location=(0, 0, 10), rotation=(math.radians(60), 0, math.radians(20)))
bpy.context.object.data.energy = 3; bpy.context.object.data.angle = math.radians(2)
bpy.ops.object.light_add(type='POINT', location=(0, -1.5, 1.2)); bpy.context.object.data.energy = 60
bpy.context.object.data.color = (1, 0.7, 0.3); bpy.context.object.data.shadow_soft_size = 0.1
w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (0.01, 0.02, 0.05, 1)
bpy.ops.object.camera_add(location=(0, -9, 1.6), rotation=(math.radians(86), 0, 0)); cam = bpy.context.object
cam.data.lens = 50; cam.data.dof.use_dof = True; cam.data.dof.focus_distance = 9; cam.data.dof.aperture_fstop = 2.0
sc.camera = cam; sc.render.use_motion_blur = True; sc.view_settings.view_transform = 'AgX'
sc.render.image_settings.file_format = 'PNG'; sc.render.filepath = "/var/tmp/pipfilm/test/bench2_%d_%d_%d.png" % (spp, resx, sss)
t = time.time(); bpy.ops.render.render(write_still=True)
print("RENDER_TIME %.1f s  spp=%d res=%dx%d threads=%d vol=%d sss=%d bounces=%d" % (time.time() - t, spp, resx, resy, threads, vol, sss, bounces))
