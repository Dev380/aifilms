"""Stage 1: import the SDF mesh, QuadriFlow it to clean quads, save pip_base.blend
Usage: blender -b --python build_pip_base.py
"""
import bpy, sys, time, os
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pip_def as pd

ASSETS = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets"))
TARGET_FACES = int(os.environ.get("PIP_FACES", "9000"))

bpy.ops.wm.read_factory_settings(use_empty=True)
d = np.load(os.path.join(ASSETS, "pip_sdf_mesh.npz"))
v, f = d["v"], d["f"]
me = bpy.data.meshes.new("pip_sdf")
me.vertices.add(len(v))
me.vertices.foreach_set("co", v.ravel())
me.loops.add(len(f) * 3)
me.loops.foreach_set("vertex_index", f.ravel())
me.polygons.add(len(f))
me.polygons.foreach_set("loop_start", np.arange(0, len(f) * 3, 3, dtype=np.int32))
me.polygons.foreach_set("loop_total", np.full(len(f), 3, dtype=np.int32))
me.update()
me.validate()
ob = bpy.data.objects.new("pip_sdf", me)
bpy.context.scene.collection.objects.link(ob)
bpy.context.view_layer.objects.active = ob
ob.select_set(True)
print("imported", len(me.vertices), len(me.polygons))
import bmesh
bm = bmesh.new()
bm.from_mesh(me)
bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=3e-4)
bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=3e-4)
bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
lo = min(e.calc_length() for e in bm.edges)
print("shortest edge %.6f" % lo)
nm = [e for e in bm.edges if not e.is_manifold]
print("after cleanup: verts", len(bm.verts), "faces", len(bm.faces), "non-manifold edges", len(nm))
if nm:
    bmesh.ops.delete(bm, geom=nm, context='EDGES')
    bmesh.ops.holes_fill(bm, edges=[e for e in bm.edges if e.is_boundary], sides=0)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    print("after repair: non-manifold", sum(1 for e in bm.edges if not e.is_manifold))
bm.to_mesh(me)
bm.free()
me.update()
t = time.time()
bpy.ops.object.quadriflow_remesh(use_mesh_symmetry=False, use_preserve_sharp=False,
                                 use_preserve_boundary=False, smooth_normals=True,
                                 mode='FACES', target_faces=TARGET_FACES, seed=3)
print("quadriflow %.1fs" % (time.time() - t))
me = ob.data
print("quads", len(me.polygons), "verts", len(me.vertices),
      "nonquad", sum(1 for p in me.polygons if len(p.vertices) != 4))
ob.name = "pip_body"
me.name = "pip_body"
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(ASSETS, "pip_base.blend"))
