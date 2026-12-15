"""Quick studio look-dev render of Pip from a few angles.
  blender -b --python lookdev_pip.py -- <out_prefix> [spp] [res] [views]
"""
import bpy, sys, os, math
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
prefix = argv[0]
spp = int(argv[1]) if len(argv) > 1 else 48
res = int(argv[2]) if len(argv) > 2 else 480
views = argv[3].split(",") if len(argv) > 3 else ["front", "three", "side"]

HERE = os.path.dirname(os.path.abspath(__file__))
bpy.ops.wm.open_mainfile(filepath=os.path.normpath(os.path.join(HERE, "..", "assets", "pip.blend")))
sc = bpy.context.scene
sc.render.engine = 'CYCLES'
cy = sc.cycles
cy.device = 'CPU'
cy.samples = spp
cy.use_adaptive_sampling = False
cy.use_denoising = True
cy.denoiser = 'OPENIMAGEDENOISE'
cy.max_bounces = 6; cy.diffuse_bounces = 3; cy.glossy_bounces = 3; cy.transmission_bounces = 4
cy.caustics_reflective = False; cy.caustics_refractive = False
sc.render.resolution_x = res; sc.render.resolution_y = res; sc.render.resolution_percentage = 100
sc.view_settings.view_transform = 'AgX'
sc.render.image_settings.file_format = 'PNG'
sc.cycles_curves.shape = 'RIBBONS'

# ground
bpy.ops.mesh.primitive_plane_add(size=6, location=(0, 0, 0))
g = bpy.context.object
m = bpy.data.materials.new("ground"); m.use_nodes = True
m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.16, 0.17, 0.19, 1)
m.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.7
g.data.materials.append(m)

def area(name, loc, target, size, power, color):
    l = bpy.data.lights.new(name, 'AREA')
    l.shape = 'DISK'; l.size = size; l.energy = power; l.color = color
    o = bpy.data.objects.new(name, l)
    sc.collection.objects.link(o)
    o.location = loc
    d = Vector(target) - Vector(loc)
    o.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    return o

area("key", (0.7, -1.1, 1.0), (0, 0, 0.25), 0.8, 110, (1.0, 0.86, 0.72))
area("fill", (-1.0, -0.8, 0.4), (0, 0, 0.25), 1.2, 10, (0.6, 0.75, 1.0))
area("rim", (-0.5, 1.0, 0.9), (0, 0, 0.3), 0.5, 70, (0.65, 0.8, 1.0))
w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (0.03, 0.035, 0.05, 1)
w.node_tree.nodes["Background"].inputs[1].default_value = 1.0

cam_d = bpy.data.cameras.new("cam"); cam_d.lens = 85
cam = bpy.data.objects.new("cam", cam_d); sc.collection.objects.link(cam); sc.camera = cam
cam_d.dof.use_dof = False
V = {"front": (0.0, -1.75, 0.27), "three": (1.05, -1.4, 0.36), "side": (1.75, 0.0, 0.27),
     "back": (-0.6, 1.65, 0.4), "close": (0.22, -0.62, 0.30), "low": (-0.5, -1.2, 0.10)}
for v in views:
    loc = Vector(V[v]); tgt = Vector((0, 0, 0.27 if v != "close" else 0.275))
    cam.location = loc
    cam.rotation_euler = (tgt - loc).to_track_quat('-Z', 'Y').to_euler()
    sc.render.filepath = "%s_%s.png" % (prefix, v)
    bpy.ops.render.render(write_still=True)
    print("rendered", v)
