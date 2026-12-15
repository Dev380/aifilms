"""Build the forest-clearing set (static geometry, materials, fog, vegetation with
a wind deformation, glow-wave mushrooms).  Writes assets/env.blend.

  blender -b --python build_env.py
"""
import bpy, bmesh, sys, os, math, random
import numpy as np
from mathutils import Vector, Matrix, noise

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
ASSETS = os.path.normpath(os.path.join(HERE, "..", "assets"))
rng = np.random.default_rng(7)
random.seed(7)

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene


def new_mat(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    return m, nt, out


def link(nt, a, b):
    nt.links.new(a, b)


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


def noise_node(nt, vec, scale, detail=4.0, rough=0.55, dim='3D'):
    n = nt.nodes.new("ShaderNodeTexNoise")
    n.noise_dimensions = dim
    n.inputs["Scale"].default_value = scale
    n.inputs["Detail"].default_value = detail
    n.inputs["Roughness"].default_value = rough
    if vec is not None:
        nt.links.new(vec, n.inputs["Vector"])
    return n


def bump_node(nt, height, strength, dist):
    b = nt.nodes.new("ShaderNodeBump")
    b.inputs["Strength"].default_value = strength
    b.inputs["Distance"].default_value = dist
    nt.links.new(height, b.inputs["Height"])
    return b.outputs["Normal"]


def add_obj(name, me, mat=None, smooth=True):
    o = bpy.data.objects.new(name, me)
    sc.collection.objects.link(o)
    if mat is not None:
        me.materials.append(mat)
    if smooth:
        for p in me.polygons:
            p.use_smooth = True
    return o


def height(x, y):
    """ground height (shared by every scatter so things sit on the ground)"""
    return (0.045 * noise.noise(Vector((x * 0.45, y * 0.45, 0.3))) + 0.022 * noise.noise(Vector((x * 1.7, y * 1.7, 1.9)))
            + 0.008 * noise.noise(Vector((x * 5.0, y * 5.0, 4.1))))


# ----------------------------------------------------------------------------
# materials
# ----------------------------------------------------------------------------
# --- ground -------------------------------------------------------------------
m_ground, nt, out = new_mat("ground")
bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
link(nt, bsdf.outputs[0], out.inputs["Surface"])
tc = nt.nodes.new("ShaderNodeTexCoord")
pos = tc.outputs["Object"]
n1 = noise_node(nt, pos, 2.2, 6.0, 0.6)
n2 = noise_node(nt, pos, 28.0, 5.0, 0.65)
n3 = noise_node(nt, pos, 160.0, 3.0, 0.6)
ramp = nt.nodes.new("ShaderNodeValToRGB")
ramp.color_ramp.elements[0].position = 0.42
ramp.color_ramp.elements[1].position = 0.62
link(nt, n1.outputs["Fac"], ramp.inputs["Fac"])
soil = mix_rgb(nt, n2.outputs["Fac"], (0.020, 0.014, 0.010, 1), (0.060, 0.042, 0.028, 1))
moss = mix_rgb(nt, n2.outputs["Fac"], (0.012, 0.030, 0.010, 1), (0.045, 0.085, 0.022, 1))
c = mix_rgb(nt, ramp.outputs["Color"], soil, moss)
c = mix_rgb(nt, math_node(nt, 'MULTIPLY', n3.outputs["Fac"], 0.5), c, (0.09, 0.075, 0.055, 1))
link(nt, c, bsdf.inputs["Base Color"])
bsdf.inputs["Roughness"].default_value = 0.82
link(nt, math_node(nt, 'MULTIPLY_ADD', n2.outputs["Fac"], 0.25, 0.68), bsdf.inputs["Roughness"])
h = math_node(nt, 'ADD', math_node(nt, 'MULTIPLY', n2.outputs["Fac"], 0.6), math_node(nt, 'MULTIPLY', n3.outputs["Fac"], 0.4))
link(nt, bump_node(nt, h, 0.9, 0.006), bsdf.inputs["Normal"])

# --- bark ---------------------------------------------------------------------
m_bark, nt, out = new_mat("bark")
bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
link(nt, bsdf.outputs[0], out.inputs["Surface"])
tc = nt.nodes.new("ShaderNodeTexCoord")
mp = nt.nodes.new("ShaderNodeMapping")
mp.inputs["Scale"].default_value = (9.0, 9.0, 0.9)
link(nt, tc.outputs["Object"], mp.inputs["Vector"])
n1 = noise_node(nt, mp.outputs["Vector"], 1.6, 6.0, 0.62)
n2 = noise_node(nt, tc.outputs["Object"], 60.0, 3.0, 0.6)
c = mix_rgb(nt, n1.outputs["Fac"], (0.006, 0.005, 0.004, 1), (0.045, 0.033, 0.024, 1))
link(nt, c, bsdf.inputs["Base Color"])
bsdf.inputs["Roughness"].default_value = 0.85
h = math_node(nt, 'ADD', n1.outputs["Fac"], math_node(nt, 'MULTIPLY', n2.outputs["Fac"], 0.3))
link(nt, bump_node(nt, h, 1.0, 0.03), bsdf.inputs["Normal"])

# --- rock ---------------------------------------------------------------------
m_rock, nt, out = new_mat("rock")
bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
link(nt, bsdf.outputs[0], out.inputs["Surface"])
tc = nt.nodes.new("ShaderNodeTexCoord")
n1 = noise_node(nt, tc.outputs["Object"], 5.0, 8.0, 0.62)
n2 = noise_node(nt, tc.outputs["Object"], 45.0, 4.0, 0.6)
geo = nt.nodes.new("ShaderNodeNewGeometry")
sep = nt.nodes.new("ShaderNodeSeparateXYZ")
link(nt, geo.outputs["Normal"], sep.inputs[0])
up = math_node(nt, 'MULTIPLY', math_node(nt, 'SUBTRACT', sep.outputs["Z"], 0.35), 2.5, clamp=True)
up = math_node(nt, 'MULTIPLY', up, math_node(nt, 'MULTIPLY', n1.outputs["Fac"], 1.6, clamp=True))
c = mix_rgb(nt, n1.outputs["Fac"], (0.030, 0.030, 0.032, 1), (0.115, 0.108, 0.100, 1))
c = mix_rgb(nt, up, c, (0.030, 0.065, 0.020, 1))
link(nt, c, bsdf.inputs["Base Color"])
bsdf.inputs["Roughness"].default_value = 0.7
h = math_node(nt, 'ADD', n1.outputs["Fac"], math_node(nt, 'MULTIPLY', n2.outputs["Fac"], 0.35))
link(nt, bump_node(nt, h, 0.8, 0.02), bsdf.inputs["Normal"])

# --- grass --------------------------------------------------------------------
m_grass, nt, out = new_mat("grass")
bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
link(nt, bsdf.outputs[0], out.inputs["Surface"])
ha = nt.nodes.new("ShaderNodeAttribute")
ha.attribute_name = "h"
ca = nt.nodes.new("ShaderNodeAttribute")
ca.attribute_name = "tint"
base = mix_rgb(nt, ha.outputs["Fac"], (0.006, 0.016, 0.006, 1), (0.055, 0.135, 0.030, 1))
c = mix_rgb(nt, 1.0, base, ca.outputs["Color"], blend='MULTIPLY')
link(nt, c, bsdf.inputs["Base Color"])
bsdf.inputs["Roughness"].default_value = 0.42
bsdf.inputs["Specular IOR Level"].default_value = 0.6
bsdf.inputs["Subsurface Weight"].default_value = 0.0
# translucency: light passing through blades
trans = nt.nodes.new("ShaderNodeBsdfTranslucent")
link(nt, mix_rgb(nt, 1.0, c, (1.6, 1.9, 0.9, 1), blend='MULTIPLY'), trans.inputs["Color"])
mixs = nt.nodes.new("ShaderNodeMixShader")
mixs.inputs["Fac"].default_value = 0.45
link(nt, bsdf.outputs[0], mixs.inputs[1])
link(nt, trans.outputs[0], mixs.inputs[2])
link(nt, mixs.outputs[0], out.inputs["Surface"])

# --- dead leaves ---------------------------------------------------------------
m_leaf, nt, out = new_mat("leaf")
bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
link(nt, bsdf.outputs[0], out.inputs["Surface"])
ca = nt.nodes.new("ShaderNodeAttribute")
ca.attribute_name = "tint"
link(nt, ca.outputs["Color"], bsdf.inputs["Base Color"])
bsdf.inputs["Roughness"].default_value = 0.55

# --- mushrooms -----------------------------------------------------------------
# The cap emission is driven by a "glow wave" radius (animated Value node
# "wave_radius"): a mushroom lights up when the wave front passes it.
def glow_factor(nt):
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    ln = nt.nodes.new("ShaderNodeVectorMath")
    ln.operation = 'LENGTH'
    link(nt, geo.outputs["Position"], ln.inputs[0])
    val = nt.nodes.new("ShaderNodeValue")
    val.name = "wave_radius"
    val.label = "wave_radius"
    val.outputs[0].default_value = -1.0
    d = math_node(nt, 'SUBTRACT', val.outputs[0], ln.outputs["Value"])
    return math_node(nt, 'DIVIDE', d, 0.30, clamp=True)


m_cap, nt, out = new_mat("mushroom_cap")
bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
link(nt, bsdf.outputs[0], out.inputs["Surface"])
tc = nt.nodes.new("ShaderNodeTexCoord")
vor = nt.nodes.new("ShaderNodeTexVoronoi")
vor.inputs["Scale"].default_value = 55.0
link(nt, tc.outputs["Object"], vor.inputs["Vector"])
spot = math_node(nt, 'SUBTRACT', 1.0, math_node(nt, 'MULTIPLY', vor.outputs["Distance"], 4.0, clamp=True))
n1 = noise_node(nt, tc.outputs["Object"], 30.0, 4.0, 0.6)
capcol = mix_rgb(nt, n1.outputs["Fac"], (0.36, 0.11, 0.05, 1), (0.60, 0.24, 0.09, 1))
capcol = mix_rgb(nt, spot, capcol, (0.90, 0.80, 0.62, 1))
link(nt, capcol, bsdf.inputs["Base Color"])
bsdf.inputs["Roughness"].default_value = 0.38
bsdf.inputs["Subsurface Weight"].default_value = 1.0
bsdf.inputs["Subsurface Radius"].default_value = (1.0, 0.45, 0.25)
bsdf.inputs["Subsurface Scale"].default_value = 0.012
g = glow_factor(nt)
em = mix_rgb(nt, spot, (1.0, 0.42, 0.10, 1), (1.0, 0.72, 0.30, 1))
link(nt, em, bsdf.inputs["Emission Color"])
link(nt, math_node(nt, 'MULTIPLY', g, 9.0), bsdf.inputs["Emission Strength"])
m_cap["glow_nodes"] = 1

m_stem, nt, out = new_mat("mushroom_stem")
bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
link(nt, bsdf.outputs[0], out.inputs["Surface"])
bsdf.inputs["Base Color"].default_value = (0.72, 0.64, 0.52, 1)
bsdf.inputs["Roughness"].default_value = 0.6
bsdf.inputs["Subsurface Weight"].default_value = 1.0
bsdf.inputs["Subsurface Radius"].default_value = (1.0, 0.5, 0.3)
bsdf.inputs["Subsurface Scale"].default_value = 0.01
g = glow_factor(nt)
bsdf.inputs["Emission Color"].default_value = (1.0, 0.55, 0.22, 1)
link(nt, math_node(nt, 'MULTIPLY', g, 0.8), bsdf.inputs["Emission Strength"])

# --- fog -----------------------------------------------------------------------
m_fog, nt, out = new_mat("fog")
vs = nt.nodes.new("ShaderNodeVolumeScatter")
vs.inputs["Density"].default_value = 0.035
vs.inputs["Anisotropy"].default_value = 0.62
vs.inputs["Color"].default_value = (0.85, 0.92, 1.0, 1)
link(nt, vs.outputs[0], out.inputs["Volume"])

# ----------------------------------------------------------------------------
# geometry
# ----------------------------------------------------------------------------
# --- ground -------------------------------------------------------------------
N = 260
SIZE = 18.0
xs = np.linspace(-SIZE / 2, SIZE / 2, N)
X, Y = np.meshgrid(xs, xs, indexing='ij')
Z = np.array([[height(x, y) for y in xs] for x in xs])
verts = np.stack([X.ravel(), Y.ravel(), Z.ravel()], axis=1)
faces = []
for i in range(N - 1):
    for j in range(N - 1):
        a = i * N + j
        faces.append((a, a + N, a + N + 1, a + 1))
me = bpy.data.meshes.new("ground")
me.from_pydata(verts.tolist(), [], faces)
me.update()
ground = add_obj("ground", me, m_ground)

# --- trees --------------------------------------------------------------------
TREES = [(-3.2, 2.6, 0.45), (2.7, 3.5, 0.50), (-1.0, 5.6, 0.55), (4.7, 1.3, 0.40), (-4.9, 0.4, 0.50),
         (3.7, -3.1, 0.45), (-3.1, -3.7, 0.50), (0.9, -5.4, 0.60), (-6.6, 4.6, 0.60), (6.9, 5.1, 0.65),
         (-7.6, -2.6, 0.55), (7.3, -4.1, 0.60), (1.6, 8.2, 0.70), (-4.2, 8.6, 0.70), (5.2, 9.2, 0.70),
         (-9.5, 1.5, 0.7), (9.8, 1.0, 0.7), (-2.0, -7.5, 0.65), (-8.0, -7.0, 0.7), (8.5, -8.0, 0.7)]
bm = bmesh.new()
for (tx, ty, tr) in TREES:
    segs, rings = 40, 60
    H = 14.0
    ph = rng.uniform(0, 100)
    grid = []
    for i in range(rings + 1):
        t = i / rings
        z = t * H
        # root flare near the ground + slow taper + gentle wander
        flare = 1.0 + 0.9 * math.exp(-z / 0.35) + 0.12 * math.exp(-z / 1.5)
        r0 = tr * (1.0 - 0.35 * t) * flare
        ox = 0.25 * noise.noise(Vector((ph, z * 0.25, 0.0)))
        oy = 0.25 * noise.noise(Vector((ph + 31.7, z * 0.25, 5.0)))
        ring = []
        for j in range(segs):
            a = 2 * math.pi * j / segs
            lobes = 1.0 + 0.16 * math.exp(-z / 0.5) * math.sin(a * 5 + ph) + 0.05 * noise.noise(Vector((math.cos(a) * 2 + ph, math.sin(a) * 2, z * 0.8)))
            r = r0 * lobes
            ring.append(bm.verts.new((tx + ox + r * math.cos(a), ty + oy + r * math.sin(a), height(tx, ty) - 0.15 + z)))
        grid.append(ring)
    for i in range(rings):
        for j in range(segs):
            j2 = (j + 1) % segs
            bm.faces.new((grid[i][j], grid[i][j2], grid[i + 1][j2], grid[i + 1][j]))
bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
me = bpy.data.meshes.new("trees")
bm.to_mesh(me)
bm.free()
trees = add_obj("trees", me, m_bark)

# --- rocks --------------------------------------------------------------------
ROCKS = [(-1.25, 0.95, 0.30), (1.55, 1.45, 0.46), (-2.3, -1.5, 0.36), (2.5, -0.7, 0.28), (-0.75, 2.6, 0.40),
         (1.9, -2.4, 0.33), (-3.6, -0.9, 0.45), (3.3, 2.4, 0.5), (-1.9, -2.9, 0.25)]
bm = bmesh.new()
for k, (rx, ry, rr) in enumerate(ROCKS):
    ret = bmesh.ops.create_icosphere(bm, subdivisions=5, radius=1.0)
    ph = rng.uniform(0, 100)
    sx, sy, sz = rng.uniform(0.9, 1.3), rng.uniform(0.8, 1.1), rng.uniform(0.55, 0.8)
    for v in ret["verts"]:
        p = v.co.copy()
        d = 1.0 + 0.22 * noise.noise(p * 1.3 + Vector((ph, 0, 0))) + 0.07 * noise.noise(p * 4.0 + Vector((0, ph, 0))) + 0.02 * noise.noise(p * 14.0)
        p = Vector((p.x * sx, p.y * sy, p.z * sz)) * (rr * d)
        v.co = Vector((rx + p.x, ry + p.y, height(rx, ry) + rr * 0.22 + p.z))
me = bpy.data.meshes.new("rocks")
bm.to_mesh(me)
bm.free()
rocks = add_obj("rocks", me, m_rock)

# --- mushrooms ----------------------------------------------------------------
MUSH = [(-0.95, 0.52, 1.0), (-1.10, 0.70, 0.65), (1.25, 0.95, 1.15), (1.45, 0.80, 0.7), (1.05, 1.10, 0.55),
        (-0.75, -1.05, 0.9), (-0.95, -0.92, 0.6), (0.85, -1.55, 1.0), (1.05, -1.42, 0.6), (-1.9, -0.75, 1.2),
        (-2.05, -0.55, 0.7), (2.1, -1.35, 1.05), (-1.7, 1.9, 1.25), (-1.5, 2.05, 0.75), (0.45, 2.3, 1.1),
        (0.65, 2.15, 0.7), (-2.9, 1.6, 1.3), (2.8, 1.9, 1.2), (3.0, -1.9, 1.1), (-0.2, -2.6, 1.0), (0.1, -2.75, 0.7)]
bm_cap = bmesh.new()
bm_stem = bmesh.new()
mush_lights = []
for k, (mx, my, ms) in enumerate(MUSH):
    hgt = 0.085 * ms
    capr = 0.040 * ms
    lean = Vector((rng.uniform(-0.12, 0.12), rng.uniform(-0.12, 0.12), 1.0)).normalized()
    base = Vector((mx, my, height(mx, my) - 0.005))
    # stem: tapered tube
    segs, rings = 20, 10
    grid = []
    for i in range(rings + 1):
        t = i / rings
        c = base + lean * (hgt * t) + Vector((0.008 * math.sin(t * 3 + k), 0, 0))
        r = capr * (0.26 - 0.08 * t + 0.10 * (1 - t) ** 3)
        grid.append([bm_stem.verts.new(c + Vector((r * math.cos(2 * math.pi * j / segs), r * math.sin(2 * math.pi * j / segs), 0))) for j in range(segs)])
    for i in range(rings):
        for j in range(segs):
            j2 = (j + 1) % segs
            bm_stem.faces.new((grid[i][j], grid[i][j2], grid[i + 1][j2], grid[i + 1][j]))
    # cap: surface of revolution, dome with a rolled rim and gills underneath
    top = base + lean * hgt
    prof = []
    nr = 22
    for i in range(nr + 1):                    # upper dome: centre -> rim
        t = i / nr
        a = t * math.pi * 0.5
        prof.append((capr * math.sin(a) ** 0.9 * 1.02, capr * 0.62 * math.cos(a) ** 0.85))
    prof.append((capr * 1.0, -capr * 0.10))     # rolled rim
    prof.append((capr * 0.90, -capr * 0.16))
    prof.append((capr * 0.30, -capr * 0.04))    # gills -> stem
    segs = 36
    axis = lean
    e1 = axis.orthogonal().normalized()
    e2 = axis.cross(e1)
    grid = []
    for (pr, pz) in prof:
        if pr < 1e-6:
            grid.append([bm_cap.verts.new(top + axis * pz)])
        else:
            grid.append([bm_cap.verts.new(top + axis * pz + (e1 * math.cos(2 * math.pi * j / segs) + e2 * math.sin(2 * math.pi * j / segs)) * pr) for j in range(segs)])
    for i in range(len(grid) - 1):
        a, b = grid[i], grid[i + 1]
        for j in range(segs):
            j2 = (j + 1) % segs
            if len(a) == 1:
                bm_cap.faces.new((a[0], b[j], b[j2]))
            else:
                bm_cap.faces.new((a[j], b[j], b[j2], a[j2]))
    mush_lights.append((top + axis * capr * 0.9, ms))
bmesh.ops.recalc_face_normals(bm_cap, faces=bm_cap.faces)
bmesh.ops.recalc_face_normals(bm_stem, faces=bm_stem.faces)
me = bpy.data.meshes.new("mush_caps")
bm_cap.to_mesh(me)
bm_cap.free()
caps = add_obj("mush_caps", me, m_cap)
me = bpy.data.meshes.new("mush_stems")
bm_stem.to_mesh(me)
bm_stem.free()
stems = add_obj("mush_stems", me, m_stem)

# --- grass --------------------------------------------------------------------
NB = 85000
SEG = 5
verts, faces, hs, phs, tints = [], [], [], [], []
count = 0
tries = 0
while count < NB and tries < NB * 20:
    tries += 1
    r = 6.5 * math.sqrt(rng.uniform())
    a = rng.uniform(0, 2 * math.pi)
    x, y = r * math.cos(a), r * math.sin(a)
    # keep the central stage clear-ish: sparse short grass where Pip and the wisp are
    clear = 1.0 - math.exp(-(r / 0.75) ** 2)
    if rng.uniform() > 0.16 + 0.84 * clear:
        continue
    gz = height(x, y)
    # clumps: pick a tuft centre and several blades around it
    nb = rng.integers(3, 8)
    tuft_h = (0.035 + 0.075 * rng.uniform() ** 1.5) * (0.35 + 0.65 * clear) * (1.0 + 0.5 * math.exp(-((r - 2.2) / 1.2) ** 2))
    ph = rng.uniform(0, 6.28)
    tint = np.array([rng.uniform(0.55, 1.2), rng.uniform(0.7, 1.25), rng.uniform(0.5, 1.1)])
    if rng.uniform() < 0.12:
        tint = np.array([1.5, 1.15, 0.55])          # a few dry blades
    for b in range(nb):
        bx = x + rng.normal(0, 0.012)
        by = y + rng.normal(0, 0.012)
        hgt = tuft_h * rng.uniform(0.55, 1.2)
        yaw = rng.uniform(0, 2 * math.pi)
        lean = rng.uniform(0.15, 0.75)
        w0 = rng.uniform(0.0035, 0.0065) * (0.6 + 0.4 * clear)
        dx, dy = math.cos(yaw), math.sin(yaw)
        px, py = -dy, dx
        base_i = len(verts)
        for s in range(SEG + 1):
            t = s / SEG
            bend = lean * hgt * t * t
            cx = bx + dx * bend
            cy = by + dy * bend
            cz = gz - 0.004 + hgt * t * (1.0 - 0.25 * lean * t)
            w = w0 * (1.0 - t ** 1.6)
            if s == SEG:
                verts.append((cx, cy, cz))
                hs.append(1.0)
            else:
                verts.append((cx - px * w, cy - py * w, cz))
                verts.append((cx + px * w, cy + py * w, cz))
                hs += [t, t]
        for s in range(SEG - 1):
            a0 = base_i + 2 * s
            faces.append((a0, a0 + 1, a0 + 3, a0 + 2))
        a0 = base_i + 2 * (SEG - 1)
        faces.append((a0, a0 + 1, a0 + 2))
        phs += [ph + rng.uniform(-0.5, 0.5)] * (2 * SEG + 1)
        tints += [tint * rng.uniform(0.8, 1.2)] * (2 * SEG + 1)
        count += 1
me = bpy.data.meshes.new("grass")
me.from_pydata(verts, [], faces)
me.update()
a = me.attributes.new("h", 'FLOAT', 'POINT')
a.data.foreach_set("value", np.array(hs, dtype=np.float32))
a = me.attributes.new("ph", 'FLOAT', 'POINT')
a.data.foreach_set("value", np.array(phs, dtype=np.float32))
a = me.attributes.new("tint", 'FLOAT_COLOR', 'POINT')
a.data.foreach_set("color", np.concatenate([np.array(tints, dtype=np.float32), np.ones((len(tints), 1), dtype=np.float32)], axis=1).ravel())
grass = add_obj("grass", me, m_grass)
print("grass blades", count)

# --- fallen leaves --------------------------------------------------------------
NL = 420
verts, faces, tints = [], [], []
for k in range(NL):
    r = 4.5 * math.sqrt(rng.uniform())
    a = rng.uniform(0, 2 * math.pi)
    x, y = r * math.cos(a), r * math.sin(a)
    gz = height(x, y) + 0.004
    s = rng.uniform(0.018, 0.034)
    yaw = rng.uniform(0, 6.28)
    tilt = rng.uniform(-0.25, 0.25)
    c, sn = math.cos(yaw), math.sin(yaw)
    tint = np.array([rng.uniform(0.10, 0.30), rng.uniform(0.05, 0.14), rng.uniform(0.015, 0.05)])
    pts = [(-1.0, 0.0), (-0.55, 0.36), (0.0, 0.50), (0.6, 0.32), (1.0, 0.0), (0.6, -0.32), (0.0, -0.50), (-0.55, -0.36)]
    b0 = len(verts)
    for (u, v) in pts:
        lx, ly = u * s, v * s * 0.62
        lz = tilt * u * s + 0.25 * s * (v * v * 4) * 0.3
        verts.append((x + lx * c - ly * sn, y + lx * sn + ly * c, gz + lz))
    for i in range(1, 7):
        faces.append((b0, b0 + i, b0 + i + 1))
    faces.append((b0, b0 + 7, b0 + 1))
    tints += [tint] * 8
me = bpy.data.meshes.new("leaves")
me.from_pydata(verts, [], faces)
me.update()
a = me.attributes.new("tint", 'FLOAT_COLOR', 'POINT')
a.data.foreach_set("color", np.concatenate([np.array(tints, dtype=np.float32), np.ones((len(tints), 1), dtype=np.float32)], axis=1).ravel())
leaves = add_obj("leaves", me, m_leaf, smooth=False)

# --- fog volume -----------------------------------------------------------------
bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 6.0))
fog = bpy.context.object
fog.name = "fog"
fog.scale = (44, 44, 14)
fog.data.materials.append(m_fog)
fog.display_type = 'WIRE'

# --- wind deformation on the grass (geometry nodes) ------------------------------
ng = bpy.data.node_groups.new("grass_wind", 'GeometryNodeTree')
ng.interface.new_socket(name="Geometry", in_out='INPUT', socket_type='NodeSocketGeometry')
sock_gust = ng.interface.new_socket(name="gust", in_out='INPUT', socket_type='NodeSocketFloat')
sock_gust.default_value = 0.0
ng.interface.new_socket(name="Geometry", in_out='OUTPUT', socket_type='NodeSocketGeometry')
gi = ng.nodes.new("NodeGroupInput")
go = ng.nodes.new("NodeGroupOutput")
sp = ng.nodes.new("GeometryNodeSetPosition")
na_h = ng.nodes.new("GeometryNodeInputNamedAttribute")
na_h.data_type = 'FLOAT'
na_h.inputs["Name"].default_value = "h"
na_ph = ng.nodes.new("GeometryNodeInputNamedAttribute")
na_ph.data_type = 'FLOAT'
na_ph.inputs["Name"].default_value = "ph"
time_n = ng.nodes.new("GeometryNodeInputSceneTime")
pos_n = ng.nodes.new("GeometryNodeInputPosition")
# travelling gust ripples: phase = ph + t*2.2 + dot(pos, dir)*1.3
dot = ng.nodes.new("ShaderNodeVectorMath")
dot.operation = 'DOT_PRODUCT'
dot.inputs[1].default_value = (1.3, 0.5, 0.0)
ng.links.new(pos_n.outputs["Position"], dot.inputs[0])
t_ph = ng.nodes.new("ShaderNodeMath")
t_ph.operation = 'MULTIPLY_ADD'
t_ph.inputs[1].default_value = 2.2
ng.links.new(time_n.outputs["Seconds"], t_ph.inputs[0])
ng.links.new(dot.outputs["Value"], t_ph.inputs[2])
s_ph = ng.nodes.new("ShaderNodeMath")
s_ph.operation = 'ADD'
ng.links.new(t_ph.outputs[0], s_ph.inputs[0])
ng.links.new(na_ph.outputs["Attribute"], s_ph.inputs[1])
sn = ng.nodes.new("ShaderNodeMath")
sn.operation = 'SINE'
ng.links.new(s_ph.outputs[0], sn.inputs[0])
# second, faster flutter
s2 = ng.nodes.new("ShaderNodeMath")
s2.operation = 'MULTIPLY_ADD'
s2.inputs[1].default_value = 2.7
ng.links.new(s_ph.outputs[0], s2.inputs[0])
ng.links.new(na_ph.outputs["Attribute"], s2.inputs[2])
sn2 = ng.nodes.new("ShaderNodeMath")
sn2.operation = 'SINE'
ng.links.new(s2.outputs[0], sn2.inputs[0])
flut = ng.nodes.new("ShaderNodeMath")
flut.operation = 'MULTIPLY_ADD'
flut.inputs[1].default_value = 0.35
ng.links.new(sn2.outputs[0], flut.inputs[0])
ng.links.new(sn.outputs[0], flut.inputs[2])
# amplitude = h^2 * (0.010 + 0.012*flut + 0.085*gust)
h2 = ng.nodes.new("ShaderNodeMath")
h2.operation = 'MULTIPLY'
ng.links.new(na_h.outputs["Attribute"], h2.inputs[0])
ng.links.new(na_h.outputs["Attribute"], h2.inputs[1])
amp0 = ng.nodes.new("ShaderNodeMath")
amp0.operation = 'MULTIPLY_ADD'
amp0.inputs[1].default_value = 0.012
amp0.inputs[2].default_value = 0.010
ng.links.new(flut.outputs[0], amp0.inputs[0])
amp1 = ng.nodes.new("ShaderNodeMath")
amp1.operation = 'MULTIPLY_ADD'
amp1.inputs[1].default_value = 0.085
ng.links.new(gi.outputs["gust"], amp1.inputs[0])
ng.links.new(amp0.outputs[0], amp1.inputs[2])
amp = ng.nodes.new("ShaderNodeMath")
amp.operation = 'MULTIPLY'
ng.links.new(amp1.outputs[0], amp.inputs[0])
ng.links.new(h2.outputs[0], amp.inputs[1])
scl = ng.nodes.new("ShaderNodeVectorMath")
scl.operation = 'SCALE'
scl.inputs[0].default_value = (-0.96, 0.18, -0.22)     # wind blows toward -X, slightly down
ng.links.new(amp.outputs[0], scl.inputs["Scale"])
ng.links.new(gi.outputs["Geometry"], sp.inputs["Geometry"])
ng.links.new(scl.outputs["Vector"], sp.inputs["Offset"])
ng.links.new(sp.outputs["Geometry"], go.inputs["Geometry"])
gm = grass.modifiers.new("wind", 'NODES')
gm.node_group = ng
print("gust socket id:", sock_gust.identifier)

bpy.ops.wm.save_as_mainfile(filepath=os.path.join(ASSETS, "env.blend"))
print("saved env.blend; mushroom lights:", len(mush_lights))
import json
json.dump([[list(p), s] for p, s in mush_lights], open(os.path.join(ASSETS, "mush_lights.json"), "w"))
