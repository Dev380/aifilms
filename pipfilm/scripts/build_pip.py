"""Stage 2: turn the QuadriFlow base mesh into the finished, rigged character.

  blender -b --python build_pip.py -- [--fur N]

Writes assets/pip.blend containing: armature "pip_rig", body mesh "pip_body"
(skinned, vertex attributes, skin + fur materials, optional fur particles),
eyeballs, eyelids and nose parented to the rig.
"""
import bpy, bmesh, sys, os, math, time
import numpy as np
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pip_def as pd

ASSETS = os.path.normpath(os.path.join(HERE, "..", "assets"))
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
FUR_STRANDS = 0
if "--fur" in argv:
    FUR_STRANDS = int(argv[argv.index("--fur") + 1])
SUBD = 1

bpy.ops.wm.open_mainfile(filepath=os.path.join(ASSETS, "pip_base.blend"))
ob = bpy.data.objects["pip_body"]
me = ob.data
print("base mesh:", len(me.vertices), "verts", len(me.polygons), "faces")
bpy.context.view_layer.objects.active = ob
ob.select_set(True)

# --- subdivide once, then smooth-shade ---------------------------------------
if SUBD:
    m = ob.modifiers.new("Subd", 'SUBSURF')
    m.levels = SUBD
    m.subdivision_type = 'CATMULL_CLARK'
    with bpy.context.temp_override(object=ob, active_object=ob, selected_objects=[ob]):
        bpy.ops.object.modifier_apply(modifier=m.name)
    me = ob.data
for p in me.polygons:
    p.use_smooth = True
print("final mesh:", len(me.vertices), "verts", len(me.polygons), "faces")

# ----------------------------------------------------------------------------
# per-vertex data from the SDF description
# ----------------------------------------------------------------------------
n = len(me.vertices)
P = np.zeros(n * 3, dtype=np.float32)
me.vertices.foreach_get("co", P)
P = P.reshape(n, 3).astype(np.float64)
prims = pd.build_prims()
names, W = pd.skin_weights(prims, P)
att = pd.attributes(prims, P)

# --- vertex groups -----------------------------------------------------------
bone_of = {p.name: p.bone for p in prims if p.op == 'add'}
groups = {}
for i, nm in enumerate(names):
    groups.setdefault(bone_of[nm], []).append(i)
for bone, idxs in groups.items():
    w = W[:, idxs].sum(axis=1)
    nz = np.nonzero(w > 0)[0]
    vg = ob.vertex_groups.new(name=bone)
    # quantise to 1/64 to cut the number of add() calls
    q = np.round(w[nz] * 64).astype(int)
    for lvl in np.unique(q):
        if lvl == 0:
            continue
        vg.add(nz[q == lvl].tolist(), lvl / 64.0, 'REPLACE')
MAXLEN = 1.55
vg = ob.vertex_groups.new(name="fur_len")
fl = att["fur_len"] / MAXLEN
for lvl in range(0, 65, 4):
    idx = np.nonzero((fl * 64 >= lvl) & (fl * 64 < lvl + 4))[0]
    if len(idx):
        vg.add(idx.tolist(), (lvl + 2) / 64.0, 'REPLACE')
vg = ob.vertex_groups.new(name="fur_dens")
fd = att["fur_dens"]
for lvl in range(0, 17):
    idx = np.nonzero((fd * 16 >= lvl) & (fd * 16 < lvl + 1))[0]
    if len(idx):
        vg.add(idx.tolist(), (lvl + 0.5) / 16.0, 'REPLACE')

# --- colour attribute (CORNER domain: this is what Cycles hands to hair) -----
li = np.zeros(len(me.loops), dtype=np.int32)
me.loops.foreach_get("vertex_index", li)
ca = me.color_attributes.new(name="Col", type='FLOAT_COLOR', domain='CORNER')
rgba = np.concatenate([att["color"], att["skin"][:, None]], axis=1).astype(np.float32)
ca.data.foreach_set("color", rgba[li].ravel())
me.color_attributes.active_color = ca
me.color_attributes.render_color_index = me.color_attributes.find("Col")

# --- rest-position UV map (crisp procedural markings in the shaders) ----------
# u = x (+1 on faces behind the character so markings stay on the front), v = z
uvl = me.uv_layers.new(name="rest_xz")
fc = np.zeros(len(me.polygons) * 3, dtype=np.float32)
me.polygons.foreach_get("center", fc)
fc = fc.reshape(-1, 3)
ls = np.zeros(len(me.polygons), dtype=np.int32)
lt = np.zeros(len(me.polygons), dtype=np.int32)
me.polygons.foreach_get("loop_start", ls)
me.polygons.foreach_get("loop_total", lt)
loop_face = np.repeat(np.arange(len(me.polygons)), lt)
back = (fc[:, 1] > 0.0)[loop_face]
uv = np.stack([P[li, 0] + back * 1.0, P[li, 2]], axis=1).astype(np.float32)
uvl.uv.foreach_set("vector", uv.ravel())

print("final mesh:", len(me.vertices), "verts", len(me.polygons), "faces")

# ----------------------------------------------------------------------------
# armature
# ----------------------------------------------------------------------------
arm = bpy.data.armatures.new("pip_rig")
rig = bpy.data.objects.new("pip_rig", arm)
bpy.context.scene.collection.objects.link(rig)
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode='EDIT')
for name, head, tail, parent, deform in pd.build_bones():
    b = arm.edit_bones.new(name)
    b.head = Vector(head)
    b.tail = Vector(tail)
    if parent:
        b.parent = arm.edit_bones[parent]
    b.use_deform = deform
    # local Z up (roll 0 for vertical bones pointing up; align others to world Z)
    b.align_roll(Vector((0, 0, 1)))
bpy.ops.object.mode_set(mode='OBJECT')
for pb in rig.pose.bones:
    pb.rotation_mode = 'QUATERNION'
arm.display_type = 'STICK'

ob.parent = rig
am = ob.modifiers.new("Armature", 'ARMATURE')
am.object = rig
am.use_deform_preserve_volume = True      # dual quaternion: no candy-wrapper collapse

# ----------------------------------------------------------------------------
# node helpers
# ----------------------------------------------------------------------------
def new_mat(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    return m, nt, out


def math_node(nt, op, a, b=None, c=None, clamp=False):
    n = nt.nodes.new("ShaderNodeMath")
    n.operation = op
    n.use_clamp = clamp
    for i, v in enumerate((a, b, c)):
        if v is None:
            continue
        if isinstance(v, (int, float)):
            n.inputs[i].default_value = float(v)
        else:
            nt.links.new(v, n.inputs[i])
    return n.outputs[0]


def value_node(nt, name, v):
    n = nt.nodes.new("ShaderNodeValue")
    n.name = name
    n.label = name
    n.outputs[0].default_value = v
    return n.outputs[0]


def attr_node(nt, name, out="Color"):
    n = nt.nodes.new("ShaderNodeAttribute")
    n.attribute_name = name
    return n.outputs[out]


def mix_rgb(nt, fac, a, b, blend='MIX'):
    n = nt.nodes.new("ShaderNodeMix")
    n.data_type = 'RGBA'
    n.blend_type = blend
    n.clamp_factor = True
    for sock, v in ((n.inputs["Factor"], fac), (n.inputs["A"], a), (n.inputs["B"], b)):
        if isinstance(v, (int, float)):
            sock.default_value = v
        elif isinstance(v, tuple):
            sock.default_value = v
        else:
            nt.links.new(v, sock)
    return n.outputs["Result"]


def mouth_mask(nt):
    """Crisp procedural mouth line in rest space.  Returns a 0..1 mask socket.
    Animated controls: mouth_curve (smile curvature), mouth_width."""
    uv = nt.nodes.new("ShaderNodeUVMap")
    uv.uv_map = "rest_xz"
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(uv.outputs["UV"], sep.inputs[0])
    x, z = sep.outputs["X"], sep.outputs["Y"]
    curve = value_node(nt, "mouth_curve", 9.0)
    width = value_node(nt, "mouth_width", 0.0165)
    x2 = math_node(nt, 'MULTIPLY', x, x)
    xn = math_node(nt, 'DIVIDE', x, width)
    xn2 = math_node(nt, 'MULTIPLY', xn, xn)
    t = math_node(nt, 'SUBTRACT', 1.0, xn2, clamp=True)
    th = math_node(nt, 'POWER', t, 0.6)                       # taper to the corners
    zc = math_node(nt, 'MULTIPLY_ADD', x2, curve, pd.MOUTH_Z)  # z0 + c*x^2
    dz = math_node(nt, 'SUBTRACT', z, zc)
    adz = math_node(nt, 'ABSOLUTE', dz)
    # line half-width 1.5 mm
    d = math_node(nt, 'DIVIDE', adz, 0.0017)
    inside = math_node(nt, 'SUBTRACT', 1.0, d, clamp=True)
    soft = math_node(nt, 'MULTIPLY', inside, th)
    return soft


# ----------------------------------------------------------------------------
# skin material
# ----------------------------------------------------------------------------
skin, nt, out = new_mat("pip_skin")
bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
nt.links.new(bsdf.outputs[0], out.inputs["Surface"])
col = attr_node(nt, "Col")
skinmask = attr_node(nt, "Col", "Alpha")
mm = mouth_mask(nt)
fur_under = mix_rgb(nt, 0.35, col, (0.16, 0.10, 0.075, 1))         # darker under the fur
bare = mix_rgb(nt, 0.35, col, (0.90, 0.62, 0.58, 1))                # pinkish bare skin
c1 = mix_rgb(nt, skinmask, fur_under, bare)
c2 = mix_rgb(nt, mm, c1, (0.045, 0.022, 0.02, 1))
nt.links.new(c2, bsdf.inputs["Base Color"])
nt.links.new(skinmask, bsdf.inputs["Subsurface Weight"])
bsdf.inputs["Subsurface Radius"].default_value = (1.0, 0.38, 0.22)
bsdf.inputs["Subsurface Scale"].default_value = 0.0045
bsdf.subsurface_method = 'BURLEY'
bsdf.inputs["Roughness"].default_value = 0.62
bsdf.inputs["Sheen Weight"].default_value = 0.35
bsdf.inputs["Sheen Roughness"].default_value = 0.5
tc = nt.nodes.new("ShaderNodeTexCoord")
noise = nt.nodes.new("ShaderNodeTexNoise")
noise.inputs["Scale"].default_value = 900.0
noise.inputs["Detail"].default_value = 3.0
nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])
bump = nt.nodes.new("ShaderNodeBump")
bump.inputs["Strength"].default_value = 0.12
bump.inputs["Distance"].default_value = 0.0004
nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
me.materials.clear()
me.materials.append(skin)

# ----------------------------------------------------------------------------
# fur material
# ----------------------------------------------------------------------------
fur, nt, out = new_mat("pip_fur")
hb = nt.nodes.new("ShaderNodeBsdfHairPrincipled")
hb.parametrization = 'COLOR'
hb.model = 'CHIANG'
nt.links.new(hb.outputs[0], out.inputs["Surface"])
col = attr_node(nt, "Col")
hi = nt.nodes.new("ShaderNodeHairInfo")
mm = mouth_mask(nt)
# per-strand brightness variation + darker roots
rnd = math_node(nt, 'MULTIPLY_ADD', hi.outputs["Random"], 0.22, 0.89)
root = math_node(nt, 'MULTIPLY_ADD', hi.outputs["Intercept"], 0.38, 0.66)
k = math_node(nt, 'MULTIPLY', rnd, root)
c1 = mix_rgb(nt, 1.0, col, k, blend='MULTIPLY')
c1 = mix_rgb(nt, mm, c1, (0.035, 0.018, 0.016, 1))
nt.links.new(c1, hb.inputs["Color"])
hb.inputs["Roughness"].default_value = 0.55
hb.inputs["Radial Roughness"].default_value = 0.80
hb.inputs["Coat"].default_value = 0.0
hb.inputs["IOR"].default_value = 1.55
hb.inputs["Random Roughness"].default_value = 0.15
me.materials.append(fur)

# ----------------------------------------------------------------------------
# fur particle system
# ----------------------------------------------------------------------------
if FUR_STRANDS > 0:
    t0 = time.time()
    pm = ob.modifiers.new("Fur", 'PARTICLE_SYSTEM')
    ps = ob.particle_systems[-1]
    ps.name = "fur"
    s = ps.settings
    s.name = "pip_fur"
    s.type = 'HAIR'
    s.count = FUR_STRANDS
    s.hair_step = 3
    s.display_step = 3
    s.render_step = 3
    s.emit_from = 'FACE'
    s.distribution = 'RAND'
    s.use_even_distribution = True
    s.use_modifier_stack = True
    # NB: Blender stores "hair length" as normal_factor * 4, so every velocity
    # component has to be scaled by L/4 to get strands of length L.
    kv = 0.013 * MAXLEN / 4.0
    s.normal_factor = kv
    s.object_align_factor = (0.0, 0.12 * kv, -0.14 * kv)
    s.factor_random = 0.05 * kv
    s.hair_length = 0.013 * MAXLEN
    s.child_type = 'INTERPOLATED'
    s.rendered_child_count = 12
    s.child_length = 1.0
    s.child_radius = 0.0030
    s.clump_factor = 0.20
    s.clump_shape = -0.25
    s.roughness_1 = 0.0016
    s.roughness_1_size = 0.5
    s.roughness_endpoint = 0.0030
    s.roughness_2 = 0.0016
    s.roughness_2_size = 1.0
    s.length_random = 0.22
    s.root_radius = 0.55
    s.tip_radius = 0.10
    s.radius_scale = 0.00036
    s.shape = 0.25
    s.use_close_tip = True
    s.material = 2
    ps.vertex_group_length = "fur_len"
    ps.vertex_group_density = "fur_dens"
    print("hair_length", s.hair_length, "children", s.rendered_child_count)
    print("fur system created in %.1fs" % (time.time() - t0))

# ----------------------------------------------------------------------------
# eyes, lids, nose
# ----------------------------------------------------------------------------
def parent_to_bone(o, bone_name):
    b = arm.bones[bone_name]
    mw = o.matrix_world.copy()
    o.parent = rig
    o.parent_type = 'BONE'
    o.parent_bone = bone_name
    o.matrix_parent_inverse = (rig.matrix_world @ b.matrix_local @ Matrix.Translation((0, b.length, 0))).inverted()
    o.matrix_world = mw


def bone_matrix(bone_name):
    b = arm.bones[bone_name]
    return b.matrix_local.copy()


def make_eye(side):
    s = 1 if side == 'L' else -1
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=96, v_segments=48, radius=pd.EYE_R)
    # rotate so the poles lie on local +/-Y (bone axis = forward)
    bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(math.radians(90), 3, 'X'))
    me_ = bpy.data.meshes.new("eye." + side)
    bm.to_mesh(me_)
    bm.free()
    for p in me_.polygons:
        p.use_smooth = True
    o = bpy.data.objects.new("eye." + side, me_)
    bpy.context.scene.collection.objects.link(o)
    o.matrix_world = bone_matrix("eye." + side)
    parent_to_bone(o, "eye." + side)
    me_.materials.append(eye_mat)
    return o


def make_lid(side, which):
    """Spherical-shell cap, built in the bone frame (X right, Y forward, Z up).
    The mesh is modelled in the OPEN pose; closing = rotating the lid bone
    about its local X axis."""
    R = pd.EYE_R
    r_in, r_out = R * 1.012, R * 1.040
    if which == 'up':
        elev, alpha = math.radians(130.0), math.radians(80.0)
    else:
        elev, alpha = math.radians(-134.0), math.radians(70.0)
    tr = (r_out - r_in) / 2.0
    rc = (r_in + r_out) / 2.0
    phic = alpha - tr / rc
    prof = []
    nseg = 28
    for i in range(nseg + 1):                     # inner surface: pole -> rim
        prof.append((phic * i / nseg, r_in, 1.0 if i >= nseg - 2 else 0.0))
    nr = 8
    for i in range(1, nr):                         # rounded rim
        a = math.pi * i / nr
        prof.append((phic + (tr / rc) * math.sin(a), rc + tr * math.cos(a), 1.0))
    for i in range(nseg, -1, -1):                  # outer surface: rim -> pole
        prof.append((phic * i / nseg, r_out, 1.0 if i >= nseg - 2 else 0.0))
    nseg_az = 72
    bm = bmesh.new()
    pole = Vector((0.0, math.cos(elev), math.sin(elev)))
    # orthonormal basis around the pole
    e1 = Vector((1.0, 0.0, 0.0))
    e2 = pole.cross(e1)
    rings = []
    for (phi, r, rimflag) in prof:
        if phi < 1e-9:
            rings.append([bm.verts.new(pole * r)])
        else:
            ring = []
            for j in range(nseg_az):
                a = 2 * math.pi * j / nseg_az
                d = pole * math.cos(phi) + (e1 * math.cos(a) + e2 * math.sin(a)) * math.sin(phi)
                ring.append(bm.verts.new(d * r))
            rings.append(ring)
    rim_layer = bm.loops.layers.float.new("rim")
    for i in range(len(rings) - 1):
        a, b = rings[i], rings[i + 1]
        fa = prof[i][2]
        fb = prof[i + 1][2]
        for j in range(nseg_az):
            j2 = (j + 1) % nseg_az
            if len(a) == 1:
                f = bm.faces.new((a[0], b[j2], b[j]))
            elif len(b) == 1:
                f = bm.faces.new((a[j], a[j2], b[0]))
            else:
                f = bm.faces.new((a[j], a[j2], b[j2], b[j]))
            for lp, flag in zip(f.loops, (fa, fa, fb, fb)[:len(f.loops)]):
                lp[rim_layer] = flag
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me_ = bpy.data.meshes.new("lid_%s.%s" % (which, side))
    bm.to_mesh(me_)
    bm.free()
    for p in me_.polygons:
        p.use_smooth = True
    o = bpy.data.objects.new("lid_%s.%s" % (which, side), me_)
    bpy.context.scene.collection.objects.link(o)
    o.matrix_world = bone_matrix("lid_%s.%s" % (which, side))
    parent_to_bone(o, "lid_%s.%s" % (which, side))
    me_.materials.append(lid_mat)
    return o


# --- eye material -------------------------------------------------------------
eye_mat, nt, out = new_mat("pip_eye")
bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
nt.links.new(bsdf.outputs[0], out.inputs["Surface"])
tc = nt.nodes.new("ShaderNodeTexCoord")
nrm = nt.nodes.new("ShaderNodeVectorMath")
nrm.operation = 'NORMALIZE'
nt.links.new(tc.outputs["Object"], nrm.inputs[0])
sep = nt.nodes.new("ShaderNodeSeparateXYZ")
nt.links.new(nrm.outputs["Vector"], sep.inputs[0])
nx, ny, nz = sep.outputs["X"], sep.outputs["Y"], sep.outputs["Z"]
# polar angle from the +Y axis, in degrees
ang = math_node(nt, 'ARCCOSINE', math_node(nt, 'MINIMUM', ny, 1.0))
ang = math_node(nt, 'MULTIPLY', ang, 180.0 / math.pi)
pupil = value_node(nt, "pupil_size", 34.0)          # animated: degrees
iris = value_node(nt, "iris_size", 58.0)
# azimuth for radial fibres
az = math_node(nt, 'ARCTAN2', nx, nz)
fib = nt.nodes.new("ShaderNodeTexNoise")
fib.noise_dimensions = '2D'
fvec = nt.nodes.new("ShaderNodeCombineXYZ")
nt.links.new(math_node(nt, 'MULTIPLY', az, 14.0), fvec.inputs["X"])
nt.links.new(math_node(nt, 'MULTIPLY', ang, 0.12), fvec.inputs["Y"])
nt.links.new(fvec.outputs[0], fib.inputs["Vector"])
fib.inputs["Scale"].default_value = 1.0
fib.inputs["Detail"].default_value = 4.0
fib.inputs["Roughness"].default_value = 0.65
# iris gradient: dark limbal ring -> warm amber -> darker collarette
t_iris = math_node(nt, 'DIVIDE', math_node(nt, 'SUBTRACT', ang, pupil), math_node(nt, 'SUBTRACT', iris, pupil), clamp=True)
ramp = nt.nodes.new("ShaderNodeValToRGB")
cr = ramp.color_ramp
cr.elements[0].position = 0.0
cr.elements[0].color = (0.20, 0.075, 0.018, 1)
cr.elements[1].position = 1.0
cr.elements[1].color = (0.018, 0.007, 0.004, 1)
e = cr.elements.new(0.45)
e.color = (0.30, 0.125, 0.030, 1)
e = cr.elements.new(0.82)
e.color = (0.10, 0.038, 0.010, 1)
nt.links.new(t_iris, ramp.inputs["Fac"])
iris_col = mix_rgb(nt, math_node(nt, 'MULTIPLY', fib.outputs["Fac"], 0.55), ramp.outputs["Color"], (0.05, 0.02, 0.008, 1))
sclera = (0.80, 0.76, 0.72, 1)
in_iris = math_node(nt, 'SUBTRACT', 1.0, math_node(nt, 'MULTIPLY', math_node(nt, 'SUBTRACT', ang, iris), 1.2, clamp=True))
c1 = mix_rgb(nt, in_iris, sclera, iris_col)
in_pupil = math_node(nt, 'SUBTRACT', 1.0, math_node(nt, 'MULTIPLY', math_node(nt, 'SUBTRACT', ang, pupil), 1.6, clamp=True))
c2 = mix_rgb(nt, in_pupil, c1, (0.004, 0.003, 0.003, 1))
nt.links.new(c2, bsdf.inputs["Base Color"])
bsdf.inputs["Roughness"].default_value = 0.32
bsdf.inputs["IOR"].default_value = 1.40
bsdf.inputs["Coat Weight"].default_value = 1.0
bsdf.inputs["Coat Roughness"].default_value = 0.035
bsdf.inputs["Coat IOR"].default_value = 1.376
bsdf.inputs["Subsurface Weight"].default_value = 0.25
bsdf.inputs["Subsurface Radius"].default_value = (0.6, 0.3, 0.2)
bsdf.inputs["Subsurface Scale"].default_value = 0.003

# --- lid material -------------------------------------------------------------
lid_mat, nt, out = new_mat("pip_lid")
bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
nt.links.new(bsdf.outputs[0], out.inputs["Surface"])
rim = attr_node(nt, "rim", "Fac")
base = (0.82, 0.70, 0.60, 1)
c = mix_rgb(nt, rim, base, (0.050, 0.026, 0.022, 1))
nt.links.new(c, bsdf.inputs["Base Color"])
bsdf.inputs["Subsurface Weight"].default_value = 1.0
bsdf.inputs["Subsurface Radius"].default_value = (1.0, 0.4, 0.25)
bsdf.inputs["Subsurface Scale"].default_value = 0.003
bsdf.inputs["Roughness"].default_value = 0.55
bsdf.inputs["Sheen Weight"].default_value = 0.3

# --- nose material ------------------------------------------------------------
nose_mat, nt, out = new_mat("pip_nose")
bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
nt.links.new(bsdf.outputs[0], out.inputs["Surface"])
tc = nt.nodes.new("ShaderNodeTexCoord")
noise = nt.nodes.new("ShaderNodeTexNoise")
noise.inputs["Scale"].default_value = 1400.0
nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])
c = mix_rgb(nt, math_node(nt, 'MULTIPLY', noise.outputs["Fac"], 0.5), (0.62, 0.20, 0.20, 1), (0.80, 0.36, 0.33, 1))
nt.links.new(c, bsdf.inputs["Base Color"])
bsdf.inputs["Subsurface Weight"].default_value = 1.0
bsdf.inputs["Subsurface Radius"].default_value = (1.0, 0.35, 0.25)
bsdf.inputs["Subsurface Scale"].default_value = 0.004
bsdf.inputs["Roughness"].default_value = 0.34
bsdf.inputs["Coat Weight"].default_value = 0.35
bsdf.inputs["Coat Roughness"].default_value = 0.12
bump = nt.nodes.new("ShaderNodeBump")
bump.inputs["Strength"].default_value = 0.25
bump.inputs["Distance"].default_value = 0.0003
nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

bm = bmesh.new()
bmesh.ops.create_uvsphere(bm, u_segments=48, v_segments=24, radius=1.0)
for v in bm.verts:                           # rounded-triangle nose: narrower at the bottom
    z = v.co.z
    v.co.x *= 0.0125 * (1.0 + 0.22 * z)
    v.co.y *= 0.0078
    v.co.z *= 0.0086
me_ = bpy.data.meshes.new("nose")
bm.to_mesh(me_)
bm.free()
for p in me_.polygons:
    p.use_smooth = True
nose = bpy.data.objects.new("nose", me_)
bpy.context.scene.collection.objects.link(nose)
nose.matrix_world = Matrix.Translation(Vector(pd.NOSE_C))
parent_to_bone(nose, "nose")
me_.materials.append(nose_mat)

for side in ('L', 'R'):
    make_eye(side)
    make_lid(side, 'up')
    make_lid(side, 'lo')

bpy.ops.wm.save_as_mainfile(filepath=os.path.join(ASSETS, "pip.blend"))
print("saved pip.blend")
