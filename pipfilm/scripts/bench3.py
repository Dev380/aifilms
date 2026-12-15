import bpy, time, sys, math, random

argv = sys.argv[sys.argv.index("--") + 1:]
mode = argv[0]            # base | sss_rw | sss_burley | fur | volume | fur_volume
spp = int(argv[1]); resx = int(argv[2]); resy = int(argv[3]); threads = int(argv[4])

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.engine = 'CYCLES'
cy = sc.cycles
cy.device = 'CPU'
cy.samples = spp
cy.use_adaptive_sampling = False
cy.use_denoising = True
cy.denoiser = 'OPENIMAGEDENOISE'
cy.denoising_input_passes = 'RGB_ALBEDO_NORMAL'
sc.render.resolution_x = resx; sc.render.resolution_y = resy; sc.render.resolution_percentage = 100
sc.render.threads_mode = 'FIXED'; sc.render.threads = threads
cy.max_bounces = 4; cy.diffuse_bounces = 2; cy.glossy_bounces = 2; cy.transmission_bounces = 2; cy.volume_bounces = 0
cy.caustics_reflective = False; cy.caustics_refractive = False
cy.sample_clamp_indirect = 4.0

bpy.ops.mesh.primitive_plane_add(size=40)
pl = bpy.context.object
m = bpy.data.materials.new("g"); m.use_nodes = True
m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.1, 0.15, 0.08, 1)
pl.data.materials.append(m)

bpy.ops.mesh.primitive_uv_sphere_add(radius=0.5, location=(0, 0, 0.5), segments=96, ring_count=48)
o = bpy.context.object; bpy.ops.object.shade_smooth()
m = bpy.data.materials.new("m"); m.use_nodes = True
b = m.node_tree.nodes["Principled BSDF"]
b.inputs["Base Color"].default_value = (0.8, 0.55, 0.35, 1)
b.inputs["Roughness"].default_value = 0.5
if mode.startswith("sss"):
    b.inputs["Subsurface Weight"].default_value = 1.0
    b.inputs["Subsurface Radius"].default_value = (0.3, 0.15, 0.08)
    b.inputs["Subsurface Scale"].default_value = 0.2
    if mode == "sss_burley":
        b.subsurface_method = 'BURLEY'
o.data.materials.append(m)

if "fur" in mode:
    ps = o.modifiers.new("fur", 'PARTICLE_SYSTEM').particle_system
    s = ps.settings
    s.type = 'HAIR'; s.count = 12000; s.hair_length = 0.06; s.hair_step = 4
    s.child_type = 'INTERPOLATED'; s.rendered_child_count = 12
    s.clump_factor = 0.3; s.roughness_1 = 0.02; s.roughness_endpoint = 0.02
    s.root_radius = 0.6; s.tip_radius = 0.1; s.radius_scale = 0.01
    hm = bpy.data.materials.new("hair"); hm.use_nodes = True
    nt = hm.node_tree; nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    hb = nt.nodes.new("ShaderNodeBsdfHairPrincipled")
    hb.parametrization = 'COLOR'
    hb.inputs["Color"].default_value = (0.85, 0.7, 0.55, 1)
    hb.inputs["Roughness"].default_value = 0.35; hb.inputs["Radial Roughness"].default_value = 0.5
    nt.links.new(hb.outputs[0], out.inputs["Surface"])
    o.data.materials.append(hm)
    s.material = 2

if "volume" in mode:
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 4, 3)); c = bpy.context.object; c.scale = (30, 20, 8)
    m = bpy.data.materials.new("vol"); m.use_nodes = True; nt = m.node_tree; nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial"); vs = nt.nodes.new("ShaderNodeVolumeScatter")
    vs.inputs["Density"].default_value = 0.03; vs.inputs["Anisotropy"].default_value = 0.6
    nt.links.new(vs.outputs[0], out.inputs["Volume"]); c.data.materials.append(m)

for i in range(12):
    bpy.ops.mesh.primitive_cylinder_add(radius=0.3, depth=8, location=(i * 2 - 11, 6 + (i % 3), 4))
bpy.ops.object.light_add(type='SUN', location=(0, 0, 10), rotation=(math.radians(60), 0, math.radians(20)))
bpy.context.object.data.energy = 3; bpy.context.object.data.angle = math.radians(2)
bpy.ops.object.light_add(type='POINT', location=(0.6, -1.2, 1.0)); bpy.context.object.data.energy = 60
bpy.context.object.data.color = (1, 0.7, 0.3); bpy.context.object.data.shadow_soft_size = 0.1
w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (0.01, 0.02, 0.05, 1)
bpy.ops.object.camera_add(location=(0, -3.2, 0.8), rotation=(math.radians(84), 0, 0)); cam = bpy.context.object
cam.data.lens = 50; cam.data.dof.use_dof = True; cam.data.dof.focus_distance = 3.2; cam.data.dof.aperture_fstop = 2.0
sc.camera = cam; sc.render.use_motion_blur = True; sc.view_settings.view_transform = 'AgX'
sc.render.image_settings.file_format = 'PNG'; sc.render.filepath = "/var/tmp/pipfilm/test/b3_%s.png" % mode
t = time.time(); bpy.ops.render.render(write_still=True)
dt = time.time() - t
print("RENDER_TIME %.1f s  mode=%s spp=%d res=%dx%d threads=%d  Msamples/s=%.3f" % (dt, mode, spp, resx, resy, threads, spp * resx * resy / dt / 1e6))
