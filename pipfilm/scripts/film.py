"""Assemble and animate the film "Pip" (20 s, 24 fps, 480 frames).

  blender -b --python film.py -- [--out assets/film.blend]

Everything is baked to per-frame keyframes so the saved file can be rendered
by separate processes.
"""
import bpy, bmesh, sys, os, math, json
import numpy as np
from mathutils import Matrix, Vector, noise

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pip_def as pd
from anim_core import Rig, Rx, Ry, Rz, euler, arc, smooth, ramp, pulse, keys, keys_vec, Spring

ASSETS = os.path.normpath(os.path.join(HERE, "..", "assets"))
FPS = 24
NF = 480
SHOTS = [("s1", 1, 96), ("s2", 97, 192), ("s3", 193, 300), ("s4", 301, 396), ("s5", 397, 480)]


def shot_of(f):
    for name, a, b in SHOTS:
        if a <= f <= b:
            return name, a, b
    return SHOTS[-1]


def T(f):
    return (f - 1) / FPS


# ----------------------------------------------------------------------------
# scene assembly
# ----------------------------------------------------------------------------
bpy.ops.wm.open_mainfile(filepath=os.path.join(ASSETS, "env.blend"))
sc = bpy.context.scene
sc.render.fps = FPS
sc.frame_start = 1
sc.frame_end = NF

with bpy.data.libraries.load(os.path.join(ASSETS, "pip.blend"), link=False) as (src, dst):
    dst.objects = [n for n in src.objects if n in ("pip_rig", "pip_body", "eye.L", "eye.R", "lid_up.L", "lid_up.R",
                                                    "lid_lo.L", "lid_lo.R", "nose")]
for o in dst.objects:
    sc.collection.objects.link(o)
rig_ob = bpy.data.objects["pip_rig"]
body = bpy.data.objects["pip_body"]
rig = Rig(rig_ob)
REST = {n: (rig.b[n]['head'].copy(), rig.b[n]['tail'].copy()) for n in rig.b}


def new_mat(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    return m, nt, out


def value_node(nt, name, v):
    n = nt.nodes.new("ShaderNodeValue")
    n.name = name
    n.label = name
    n.outputs[0].default_value = v
    return n


# --- wisp ----------------------------------------------------------------------
WISP_R = 0.023
m_wisp, nt, out = new_mat("wisp")
em = nt.nodes.new("ShaderNodeEmission")
col_n = nt.nodes.new("ShaderNodeRGB")
col_n.name = "wisp_color"
col_n.outputs[0].default_value = (1.0, 0.72, 0.36, 1)
str_n = value_node(nt, "wisp_strength", 20.0)
lw = nt.nodes.new("ShaderNodeLayerWeight")
lw.inputs["Blend"].default_value = 0.42
inv = nt.nodes.new("ShaderNodeMath")
inv.operation = 'SUBTRACT'
inv.inputs[0].default_value = 1.0
nt.links.new(lw.outputs["Facing"], inv.inputs[1])
core = nt.nodes.new("ShaderNodeMath")
core.operation = 'POWER'
core.inputs[1].default_value = 1.6
nt.links.new(inv.outputs[0], core.inputs[0])
mul = nt.nodes.new("ShaderNodeMath")
mul.operation = 'MULTIPLY_ADD'
mul.inputs[1].default_value = 0.9
mul.inputs[2].default_value = 0.1
nt.links.new(core.outputs[0], mul.inputs[0])
smul = nt.nodes.new("ShaderNodeMath")
smul.operation = 'MULTIPLY'
nt.links.new(mul.outputs[0], smul.inputs[0])
nt.links.new(str_n.outputs[0], smul.inputs[1])
nt.links.new(col_n.outputs[0], em.inputs["Color"])
nt.links.new(smul.outputs[0], em.inputs["Strength"])
tr = nt.nodes.new("ShaderNodeBsdfTransparent")
mix = nt.nodes.new("ShaderNodeMixShader")
nt.links.new(mul.outputs[0], mix.inputs["Fac"])
nt.links.new(tr.outputs[0], mix.inputs[1])
nt.links.new(em.outputs[0], mix.inputs[2])
nt.links.new(mix.outputs[0], out.inputs["Surface"])

bm = bmesh.new()
bmesh.ops.create_icosphere(bm, subdivisions=5, radius=WISP_R)
me = bpy.data.meshes.new("wisp")
bm.to_mesh(me)
bm.free()
for p in me.polygons:
    p.use_smooth = True
wisp = bpy.data.objects.new("wisp", me)
sc.collection.objects.link(wisp)
me.materials.append(m_wisp)
wisp.visible_shadow = False

m_weye, nt, out = new_mat("wisp_eye")
b = nt.nodes.new("ShaderNodeBsdfPrincipled")
b.inputs["Base Color"].default_value = (0.035, 0.014, 0.008, 1)
b.inputs["Roughness"].default_value = 0.25
nt.links.new(b.outputs[0], out.inputs["Surface"])
bm = bmesh.new()
for sx in (-1, 1):
    ret = bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=12, radius=1.0)
    for v in ret["verts"]:
        v.co = Vector((sx * 0.0085 + v.co.x * 0.0036, -WISP_R * 0.93 + v.co.y * 0.003, 0.0035 + v.co.z * 0.0056))
me = bpy.data.meshes.new("wisp_eyes")
bm.to_mesh(me)
bm.free()
for p in me.polygons:
    p.use_smooth = True
wisp_eyes = bpy.data.objects.new("wisp_eyes", me)
sc.collection.objects.link(wisp_eyes)
me.materials.append(m_weye)
wisp_eyes.parent = wisp
wisp_eyes.visible_shadow = False

# sparks trailing the wisp
m_spark, nt, out = new_mat("spark")
em = nt.nodes.new("ShaderNodeEmission")
em.inputs["Color"].default_value = (1.0, 0.70, 0.30, 1)
sn = value_node(nt, "spark_strength", 20.0)
nt.links.new(sn.outputs[0], em.inputs["Strength"])
nt.links.new(em.outputs[0], out.inputs["Surface"])
sparks = []
for k in range(5):
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=2, radius=WISP_R * (0.24 - 0.03 * k))
    me = bpy.data.meshes.new("spark%d" % k)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    o = bpy.data.objects.new("spark%d" % k, me)
    sc.collection.objects.link(o)
    me.materials.append(m_spark)
    o.visible_shadow = False
    sparks.append(o)

# --- lights --------------------------------------------------------------------
def light(name, kind, energy, color, **kw):
    l = bpy.data.lights.new(name, kind)
    l.energy = energy
    l.color = color
    for k, v in kw.items():
        setattr(l, k, v)
    o = bpy.data.objects.new(name, l)
    sc.collection.objects.link(o)
    o.visible_camera = False
    return o


MOON_DIR = Vector((-0.45, 0.75, 0.55)).normalized()        # from the scene toward the moon
moon = light("moon", 'SUN', 1.1, (0.50, 0.68, 1.0), angle=math.radians(2.0))
moon.rotation_euler = MOON_DIR.to_track_quat('Z', 'Y').to_euler()
wisp_light = light("wisp_light", 'POINT', 1.0, (1.0, 0.6, 0.25), shadow_soft_size=0.022)
wisp_light.parent = wisp
fill = light("fill", 'AREA', 5.0, (0.50, 0.66, 1.0), shape='DISK', size=1.6)
mush_lights = []
for (p, ms) in json.load(open(os.path.join(ASSETS, "mush_lights.json"))):
    l = light("mush_light", 'POINT', 0.0, (1.0, 0.50, 0.16), shadow_soft_size=0.03)
    l.location = Vector(p) + Vector((0, 0, 0.05))
    mush_lights.append((l, Vector(p), ms))
for nm in ("mush_caps", "mush_stems"):
    bpy.data.objects[nm].visible_shadow = False

# moon gobo: a leaf-canopy sheet (real geometry, so shadow rays stay cheap) that
# breaks the moonlight into shafts
bm = bmesh.new()
grng = np.random.default_rng(5)
for k in range(520):
    c = Vector((grng.uniform(-17, 17), grng.uniform(-17, 17), 0.0))
    r = grng.uniform(0.25, 1.05)
    ring = []
    nseg = 9
    a0 = grng.uniform(0, 6.28)
    for j in range(nseg):
        a = a0 + 2 * math.pi * j / nseg
        rr = r * grng.uniform(0.7, 1.15)
        ring.append(bm.verts.new(c + Vector((rr * math.cos(a), rr * math.sin(a), grng.uniform(-0.3, 0.3)))))
    bm.faces.new(ring)
me_g = bpy.data.meshes.new("gobo")
bm.to_mesh(me_g)
bm.free()
gobo = bpy.data.objects.new("gobo", me_g)
sc.collection.objects.link(gobo)
gobo.matrix_world = Matrix.Translation(MOON_DIR * 11.0) @ MOON_DIR.to_track_quat('Z', 'Y').to_matrix().to_4x4()
gobo.visible_camera = False
gobo.visible_diffuse = False
gobo.visible_glossy = False
gobo.visible_volume_scatter = True        # the canopy must shadow the fog to get shafts
grass = bpy.data.objects["grass"]
grass.cycles.use_deform_motion = False

# world
w = bpy.data.worlds.new("night")
sc.world = w
w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (0.010, 0.020, 0.046, 1)
w.node_tree.nodes["Background"].inputs[1].default_value = 1.0

# --- fireflies -------------------------------------------------------------------
m_ff, nt, out = new_mat("firefly")
em = nt.nodes.new("ShaderNodeEmission")
em.inputs["Color"].default_value = (1.0, 0.86, 0.42, 1)
ffn = value_node(nt, "firefly_strength", 0.0)
nt.links.new(ffn.outputs[0], em.inputs["Strength"])
nt.links.new(em.outputs[0], out.inputs["Surface"])
rng = np.random.default_rng(11)
bm = bmesh.new()
bmesh.ops.create_icosphere(bm, subdivisions=2, radius=0.0075)
me_ff = bpy.data.meshes.new("firefly")
bm.to_mesh(me_ff)
bm.free()
me_ff.materials.append(m_ff)
fireflies = []
for k in range(46):
    r = rng.uniform(0.9, 4.6)
    a = rng.uniform(0, 2 * math.pi)
    o = bpy.data.objects.new("firefly%d" % k, me_ff)
    sc.collection.objects.link(o)
    o.visible_shadow = False
    base = Vector((r * math.cos(a) - 0.2, r * math.sin(a), rng.uniform(0.18, 1.7)))
    fireflies.append((o, base, rng.uniform(0, 6.28, 3), rng.uniform(0.25, 0.6, 3)))

# --- wind-blown leaves (shot 3) ----------------------------------------------------
m_fleaf, nt, out = new_mat("flying_leaf")
b = nt.nodes.new("ShaderNodeBsdfPrincipled")
b.inputs["Base Color"].default_value = (0.20, 0.10, 0.035, 1)
b.inputs["Roughness"].default_value = 0.5
nt.links.new(b.outputs[0], out.inputs["Surface"])
bm = bmesh.new()
pts = [(-1.0, 0.0), (-0.55, 0.36), (0.0, 0.50), (0.6, 0.32), (1.0, 0.0), (0.6, -0.32), (0.0, -0.50), (-0.55, -0.36)]
vs = [bm.verts.new((u * 0.026, v * 0.016, 0.006 * (v * v * 4))) for (u, v) in pts]
for i in range(1, 7):
    bm.faces.new((vs[0], vs[i], vs[i + 1]))
bm.faces.new((vs[0], vs[7], vs[1]))
me_fl = bpy.data.meshes.new("flying_leaf")
bm.to_mesh(me_fl)
bm.free()
me_fl.materials.append(m_fleaf)
fly_leaves = []
for k in range(16):
    o = bpy.data.objects.new("flying_leaf%d" % k, me_fl)
    sc.collection.objects.link(o)
    t0 = rng.uniform(8.55, 10.6)
    p0 = Vector((rng.uniform(0.9, 1.9), rng.uniform(-1.25, 0.9), rng.uniform(0.05, 0.65)))
    vel = Vector((-rng.uniform(1.5, 2.6), rng.uniform(-0.25, 0.25), rng.uniform(0.0, 0.18)))
    fly_leaves.append((o, t0, p0, vel, rng.uniform(0, 6.28, 3), rng.uniform(5.0, 11.0, 3)))

# --- camera ------------------------------------------------------------------------
cam_d = bpy.data.cameras.new("cam")
cam_d.sensor_width = 36.0
cam_d.clip_start = 0.05
cam_d.clip_end = 200.0
cam = bpy.data.objects.new("cam", cam_d)
sc.collection.objects.link(cam)
sc.camera = cam
cam.rotation_mode = 'QUATERNION'
cam_d.dof.use_dof = True
fill.parent = cam
fill.location = (-0.9, 0.8, 0.25)        # up-left of the lens, in camera space
fill.rotation_euler = (0, 0, 0)
fill.data.size = 1.6
rim = light("rim", 'AREA', 14.0, (0.55, 0.72, 1.0), shape='DISK', size=0.5)

# ----------------------------------------------------------------------------
# choreography
# ----------------------------------------------------------------------------
def gust(t):
    return keys(t, [(8.15, 0.0), (8.85, 1.0), (9.4, 0.78), (10.2, 1.0), (11.0, 0.85), (12.2, 0.22), (13.0, 0.0)])


HOPS = [
    dict(t0=0.15, t1=0.62, p0=(1.05, 0.85), p1=(0.66, 0.54), h=0.10),
    dict(t0=0.72, t1=1.20, p0=(0.66, 0.54), p1=(0.31, 0.25), h=0.09),
    dict(t0=1.30, t1=1.82, p0=(0.31, 0.25), p1=(0.0, 0.0), h=0.08),
    dict(t0=7.45, t1=7.78, p0=(0.0, 0.0), p1=(0.0, 0.0), h=0.05),
    dict(t0=9.25, t1=9.85, p0=(0.0, 0.0), p1=(-0.30, -0.20), h=0.12),
    dict(t0=10.15, t1=10.55, p0=(-0.30, -0.20), p1=(-0.30, -0.20), h=0.035),
    dict(t0=17.50, t1=17.85, p0=(-0.30, -0.20), p1=(-0.30, -0.20), h=0.07),
    dict(t0=18.10, t1=18.45, p0=(-0.30, -0.20), p1=(-0.30, -0.20), h=0.08),
]
HOPS.sort(key=lambda h: h['t0'])
YAW = [(0.0, -0.89), (1.30, -0.89), (1.82, 0.066), (9.25, 0.066), (9.85, -0.92), (10.15, -0.92), (10.55, -0.25),
       (17.5, -0.25), (17.85, -0.10), (20.0, -0.10)]


def root_at(t):
    pos = Vector((HOPS[0]['p0'][0], HOPS[0]['p0'][1], 0.0))
    z = 0.0
    air = 0.0
    for h in HOPS:
        if t >= h['t1']:
            pos = Vector((h['p1'][0], h['p1'][1], 0.0))
        elif t > h['t0']:
            u = (t - h['t0']) / (h['t1'] - h['t0'])
            s = smooth(u)
            pos = Vector((h['p0'][0] + (h['p1'][0] - h['p0'][0]) * s, h['p0'][1] + (h['p1'][1] - h['p0'][1]) * s, 0.0))
            z = h['h'] * 4.0 * u * (1.0 - u)
            air = math.sin(math.pi * u)
            break
        else:
            break
    return pos, z, air


def squash_at(t):
    s = 1.0
    for h in HOPS:
        ta = h['t0'] - 0.14
        if t < ta:
            break
        tm = 0.5 * (h['t0'] + h['t1'])
        s = keys(t, [(ta, 1.0), (h['t0'], 0.86), (h['t0'] + 0.09, 1.10), (tm, 1.0), (h['t1'], 1.06),
                     (h['t1'] + 0.07, 0.80), (h['t1'] + 0.18, 1.04), (h['t1'] + 0.32, 1.0)])
    return s


def blink(t):
    b = 0.0
    for t0, w in ((2.15, 0.10), (3.35, 0.13), (5.52, 0.10), (6.62, 0.10), (7.95, 0.10), (8.45, 0.09), (12.9, 0.11), (16.05, 0.10), (19.0, 0.11)):
        d = abs(t - t0)
        if d < w:
            b = max(b, smooth(1.0 - d / w))
    return b


WISP_KEYS = [(0.0, (0.02, -0.30, 0.030)), (4.2, (0.02, -0.30, 0.030)), (4.9, (0.0, -0.31, 0.16)), (5.2, (0.0, -0.31, 0.17)),
             (5.45, (0.0, -0.21, 0.235)), (5.9, (0.0, -0.30, 0.21)), (6.8, (0.0, -0.29, 0.20)), (7.3, (-0.012, -0.275, 0.185)),
             (7.5, (0.0, -0.29, 0.22)), (8.3, (0.0, -0.30, 0.22)), (8.9, (-0.16, -0.29, 0.27)), (9.3, (-0.33, -0.31, 0.25)),
             (9.8, (-0.46, -0.32, 0.15))]
WISP_POWER = [(0.0, 0.22), (1.9, 0.22), (2.1, 0.34), (4.2, 0.30), (4.9, 0.7), (5.45, 1.1), (6.0, 0.9), (7.3, 1.0), (7.5, 2.0),
              (8.3, 1.9), (8.8, 1.3), (9.2, 0.5), (9.8, 0.14), (12.5, 0.10), (13.3, 0.10), (14.2, 0.40), (15.2, 0.9),
              (16.0, 2.2), (16.5, 3.5), (17.6, 12.0), (20.0, 14.0)]
WAVE = [(0.0, -1.0), (16.9, -1.0), (19.3, 5.2), (20.0, 5.6)]


def wisp_power(t):
    p = keys(t, WISP_POWER)
    if 8.4 < t < 10.4:                                  # guttering in the wind
        k = pulse(t, 8.4, 8.7, 9.9, 10.4)
        p *= max(0.15, 1.0 + k * (0.55 * noise.noise(Vector((t * 17.0, 3.1, 0.0))) + 0.35 * noise.noise(Vector((t * 41.0, 9.7, 0.0)))))
    if 0.0 < t < 4.2:                                   # weak, shivering pulse before it is found
        p *= 1.0 + 0.25 * math.sin(t * 9.0) * math.sin(t * 2.3)
    return p


def warmth(t):
    p = wisp_power(t)
    return max(0.0, min(1.0, (math.log10(max(p, 1e-3)) - math.log10(0.15)) / (math.log10(3.0) - math.log10(0.15))))


def controls(t):
    pos, z, air = root_at(t)
    sq = squash_at(t)
    yaw = keys(t, YAW)
    g = gust(t)
    tremble = pulse(t, 10.0, 10.4, 11.6, 12.2)
    c = {}
    c['pos'] = pos + Vector((0, 0, z))
    c['yaw'] = yaw
    c['root_pitch'] = 0.10 * air
    hips_pitch = keys(t, [(0, 0.06), (1.9, 0.0), (2.6, 0.0), (3.4, 0.16), (4.2, 0.20), (5.2, 0.20), (5.5, 0.06), (6.0, 0.12),
                          (8.3, 0.10), (8.9, 0.0), (9.2, 0.15), (9.85, 0.25), (10.6, 0.22), (12.0, 0.20), (13.3, 0.18),
                          (14.2, 0.14), (15.2, 0.05), (16.5, -0.05), (20, -0.08)])
    hips_roll = keys(t, [(0, 0.0), (10.2, 0.0), (10.8, 0.10), (11.6, 0.10), (12.4, 0.02), (20, 0.0)])
    c['hips_rot'] = (hips_pitch + 0.02 * math.sin(t * 1.7), hips_roll + 0.012 * tremble * math.sin(t * 62.0), 0.0)
    c['hips_off'] = Vector((0.0015 * tremble * math.sin(t * 57.0), 0.0, 0.003 * math.sin(t * 5.5) - 0.004 * (1 - sq) / 0.14))
    c['hips_scale'] = (1.0 / math.sqrt(sq), 1.0 / math.sqrt(sq), sq)
    c['chest_rot'] = (0.5 * hips_pitch, 0.5 * hips_roll, 0.0)
    head_pitch = keys(t, [(0, 0.0), (1.9, 0.10), (2.6, 0.25), (4.2, 0.28), (4.9, 0.05), (5.45, -0.10), (6.0, 0.0), (8.3, 0.0),
                          (8.9, -0.05), (9.3, 0.0), (10.1, 0.30), (12.0, 0.30), (12.5, 0.28), (13.3, 0.25), (14.2, 0.32),
                          (15.0, 0.18), (15.6, 0.0), (16.5, -0.30), (17.6, -0.42), (20, -0.40)])
    head_roll = keys(t, [(2.3, 0.0), (2.8, 0.20), (3.6, 0.20), (4.1, 0.0), (5.9, 0.0), (6.3, -0.14), (7.0, -0.14), (7.4, 0.0),
                         (13.4, 0.0), (14.0, 0.16), (15.0, 0.16), (15.5, 0.0)])
    head_yaw = keys(t, [(0, 0.0), (8.6, 0.0), (9.0, -0.30), (9.8, 0.0), (20, 0.0)])
    c['head_rot'] = (head_pitch - 0.5 * hips_pitch - 0.5 * hips_pitch * 0.5, head_roll, head_yaw)
    # eyes
    c['lid_up'] = max(keys(t, [(0, 0.12), (1.9, 0.0), (10.0, 0.0), (10.12, 1.0), (11.9, 1.0), (12.3, 0.45), (13.3, 0.40),
                               (13.8, 1.0), (14.9, 1.0), (15.2, 0.08), (16.5, 0.0)]), blink(t))
    c['lid_lo'] = keys(t, [(5.9, 0.0), (6.3, 0.35), (7.3, 0.30), (7.6, 0.10), (8.4, 0.0), (10.0, 0.0), (10.12, 0.9), (11.9, 0.9),
                           (12.3, 0.2), (13.8, 0.6), (15.2, 0.1), (16.2, 0.30), (20, 0.35)])
    c['lid_tilt'] = keys(t, [(8.5, 0.0), (8.9, 0.30), (10.0, 0.35), (12.5, 0.30), (13.3, 0.28), (14.2, 0.10), (15.2, 0.0)])
    c['pupil'] = keys(t, [(0, 33.0), (8.4, 33.0), (8.8, 25.0), (10.0, 25.0), (12.5, 27.0), (14.9, 27.0), (15.4, 38.0), (20, 38.0)])
    c['mouth_curve'] = keys(t, [(0, 4.0), (1.9, 2.0), (2.6, 5.0), (5.9, 6.0), (6.4, 11.0), (8.3, 10.0), (8.7, -7.0), (10.0, -8.0),
                                (12.5, -6.0), (13.3, -5.0), (14.2, 2.0), (15.2, 8.0), (16.2, 13.0), (20, 14.0)])
    c['mouth_width'] = keys(t, [(0, 0.0155), (8.5, 0.0155), (8.9, 0.013), (14.2, 0.014), (16.2, 0.021), (20, 0.022)])
    # ears
    c['ear_back'] = keys(t, [(0, 0.0), (1.85, 0.10), (2.2, -0.12), (4.2, -0.10), (5.4, 0.25), (5.9, -0.10), (8.4, -0.05),
                             (8.8, 1.05), (11.8, 1.0), (12.5, 0.75), (13.4, 0.70), (14.3, 0.45), (15.2, 0.0), (16.5, -0.15), (20, -0.15)])
    c['ear_spread'] = keys(t, [(0, 0.0), (8.4, 0.0), (8.8, 0.35), (12.5, 0.25), (15.2, 0.0)])
    # arms
    c['arm_raise'] = keys(t, [(0, 0.0), (2.7, 0.0), (3.5, 0.55), (5.2, 0.60), (5.5, 0.30), (6.0, 0.50), (8.4, 0.40), (8.9, 0.20), (9.8, 0.0)])
    c['arm_up'] = keys(t, [(16.3, 0.0), (17.0, 0.8), (17.5, 0.6), (17.85, 0.9), (18.45, 0.9), (19.0, 0.55), (20, 0.5)])
    c['hold'] = keys(t, [(9.7, 0.0), (10.1, 1.0), (15.4, 1.0), (16.0, 0.0)])
    c['reach_R'] = keys(t, [(6.85, 0.0), (7.25, 1.0), (7.75, 1.0), (8.05, 0.0)])
    c['reach_L'] = keys(t, [(18.6, 0.0), (19.3, 1.0), (20, 1.0)])
    # feet (relative to the root, so they are planted whenever the root is still)
    return c


def feet_targets(c):
    Droot = Rz(c['yaw'])
    out = {}
    for sd, sgn in (('L', 1.0), ('R', -1.0)):
        rest = REST['foot.' + sd][0]
        out[sd] = c['pos'] + Droot @ Vector((rest.x, rest.y, 0.0))
    return out


# ----------------------------------------------------------------------------
# camera path (also used while baking: the wisp faces between Pip and the lens,
# and the rim light is placed behind Pip as seen from the lens)
# ----------------------------------------------------------------------------
CAMS = {
    "s1": dict(p0=(-1.05, -2.30, 0.19), p1=(-0.80, -1.95, 0.21), t0=(0.45, 0.25, 0.20), t1=(0.05, -0.08, 0.19), lens=35.0, fstop=2.8, u0=0.0, u1=3.4),
    "s2": dict(p0=(-0.56, -1.16, 0.27), p1=(-0.50, -1.12, 0.275), t0=(0.0, -0.15, 0.235), t1=(0.0, -0.15, 0.24), lens=55.0, fstop=4.0, u0=4.0, u1=8.0),
    "s3": dict(p0=(0.42, -2.05, 0.30), p1=(0.30, -1.90, 0.29), t0=(0.0, -0.12, 0.21), t1=(-0.20, -0.18, 0.20), lens=50.0, fstop=2.8, u0=8.0, u1=12.5),
    "s4": dict(p0=(-0.56, -1.72, 0.26), p1=(-0.58, -1.56, 0.255), t0=(-0.30, -0.20, 0.220), t1=(-0.30, -0.20, 0.230), lens=62.0, fstop=5.0, u0=12.5, u1=16.5),
    "s5": dict(p0=(-0.45, -1.75, 0.30), p1=(-0.30, -2.40, 0.70), t0=(-0.30, -0.20, 0.40), t1=(-0.28, -0.20, 0.48), lens=30.0, fstop=2.8, u0=16.5, u1=20.0),
}


def cam_pose(f, name=None):
    """camera position and aim for a (possibly fractional) frame"""
    if name is None:
        name = shot_of(int(f))[0]
    C = CAMS[name]
    t = (f - 1) / FPS
    u = smooth((t - C['u0']) / (C['u1'] - C['u0']))
    p = Vector(C['p0']).lerp(Vector(C['p1']), u)
    tg = Vector(C['t0']).lerp(Vector(C['t1']), u)
    if name == "s1":
        # drift with Pip as it hops in
        pp, _, _ = root_at(t)
        tg = tg.lerp(Vector((pp.x * 0.55 + 0.02, pp.y * 0.5 - 0.06, 0.20)), 0.55 * (1.0 - ramp(t, 2.2, 3.6)))
    if name == "s3":
        g = gust(t)
        sh = Vector((noise.noise(Vector((t * 2.3, 1.0, 0.0))), noise.noise(Vector((t * 2.3, 7.0, 0.0))), noise.noise(Vector((t * 2.3, 13.0, 0.0))))) * 0.035 * g
        p = p + sh
        tg = tg + sh * 0.6
    return p, tg


# ----------------------------------------------------------------------------
# bake
# ----------------------------------------------------------------------------
def key_val(node, frame, v):
    node.outputs[0].default_value = v
    node.outputs[0].keyframe_insert("default_value", frame=frame)


skin_nt = bpy.data.materials["pip_skin"].node_tree
fur_nt = bpy.data.materials["pip_fur"].node_tree
eye_nt = bpy.data.materials["pip_eye"].node_tree
cap_nt = bpy.data.materials["mushroom_cap"].node_tree
stem_nt = bpy.data.materials["mushroom_stem"].node_tree
grass = bpy.data.objects["grass"]
gust_sock = grass.modifiers["wind"].node_group.interface.items_tree["gust"].identifier

ear_spring = {}
for sd in ('L', 'R'):
    ear_spring[sd] = None
tail_x = Spring(Vector((0, 0, 0)), freq=3.2, zeta=0.4)
wisp_spring = None
wisp_hist = []
prev_pos = None
prev_vz = 0.0
head_world_prev = None

for f in range(1, NF + 1):
    t = T(f)
    dt = 1.0 / FPS
    c = controls(t)
    ft = feet_targets(c)
    c['foot_L'], c['foot_R'] = ft['L'], ft['R']
    c['look'] = None
    # placeholders for the first solve (only the torso/head pose is needed from it)
    Dr0 = Rz(c['yaw'])
    for sd in ('L', 'R'):
        c['hand_' + sd] = Vector(c['pos']) + Dr0 @ REST['arm2.' + sd][1]
        c['ear_tip_' + sd] = Vector(c['pos']) + Dr0 @ REST['ear2.' + sd][1]
    pose, D = rig.solve(c)
    yaw = c['yaw']
    Dr = Rz(yaw)
    pos = Vector(c['pos'])
    fwd = Dr @ Vector((0, -1, 0))
    chest_xf = pose['chest'] @ rig.b['chest']['rest'].inverted()
    head_xf = pose['head'] @ rig.b['head']['rest'].inverted()
    head_pos = head_xf @ Vector((0, -0.05, 0.27))
    cam_p, cam_tg = cam_pose(f)
    # cool rim light: behind Pip and to the lens-left, so the fur edge separates from the dark
    fwdc = (cam_tg - cam_p)
    fwdc.z = 0.0
    fwdc.normalize()
    rightc = fwdc.cross(Vector((0, 0, 1)))
    rim_p = Vector(c['pos']) + fwdc * 1.3 - rightc * 1.0 + Vector((0, 0, 1.15))
    rim.location = rim_p
    rim.rotation_euler = (head_pos - rim_p).to_track_quat('-Z', 'Y').to_euler()
    rim.keyframe_insert("location", frame=f)
    rim.keyframe_insert("rotation_euler", frame=f)
    rim.data.energy = 14.0 * (1.0 - 0.45 * gust(t))
    rim.data.keyframe_insert("energy", frame=f)

    # --- wisp ---------------------------------------------------------------
    anchor = chest_xf @ Vector((0.0, -0.125, 0.165))
    hold = c['hold']
    if t < 9.9:
        wt = keys_vec(t, WISP_KEYS)
        if 5.95 < t < 6.75:                              # happy loop
            u = (t - 5.95) / 0.8
            wt = Vector((0.0, -0.30, 0.215)) + Vector((0.032 * math.sin(2 * math.pi * u), -0.01 * math.sin(2 * math.pi * u), -0.032 * (1 - math.cos(2 * math.pi * u))))
    elif t < 15.3:
        wt = anchor
    else:
        wt = keys_vec(t, [(15.3, tuple(anchor)), (15.9, tuple(anchor + Vector((0.13, -0.03, 0.10)))),
                          (16.5, tuple(anchor + Vector((0.20, -0.02, 0.24)))), (17.6, (-0.28, -0.42, 0.78)), (20.0, (-0.28, -0.42, 0.82))])
        if t > 17.6:
            a = (t - 17.6) * 2.2
            wt = wt + Vector((0.07 * math.sin(a), 0.05 * math.sin(a * 0.7 + 1.0), 0.03 * math.sin(a * 1.3)))
    if wisp_spring is None:
        wisp_spring = Spring(wt, freq=2.6, zeta=0.6)
    g = gust(t)
    wisp_spring.force = Vector((-2.2 * g, 0.0, 0.0)) if t < 9.9 else Vector((0, 0, 0))
    wisp_spring.w = 2 * math.pi * (7.0 if hold > 0.5 else 2.6)
    wisp_spring.z = 0.9 if hold > 0.5 else 0.6
    wp = wisp_spring.step(wt, dt)
    # life: bob, tremble when weak
    weak = 1.0 - warmth(t)
    wp = wp + Vector((0.0012 * weak * math.sin(t * 71.0), 0.0012 * weak * math.sin(t * 83.0 + 1.0), 0.004 * math.sin(t * 4.3) * (1.0 - hold) + 0.0012 * weak * math.sin(t * 67.0)))
    wisp.location = wp
    wisp_hist.append(wp.copy())
    # face Pip (tumble in the wind)
    face = ((head_pos - wp).normalized() * 0.45 + (cam_p - wp).normalized() * 0.55).normalized()
    wy = math.atan2(face.x, -face.y)
    wpitch = math.atan2(face.z, math.hypot(face.x, face.y))
    tumble = pulse(t, 8.6, 9.0, 9.7, 10.1)
    wisp.rotation_euler = (wpitch * 0.8 + tumble * 0.9 * math.sin(t * 13.0), tumble * 0.7 * math.sin(t * 9.0 + 1.0), wy + tumble * 0.8 * math.sin(t * 7.0))
    pul = 1.0 + 0.035 * math.sin(t * 7.0) + 0.05 * tumble * math.sin(t * 30.0)
    wisp.scale = (pul, pul, pul)
    wisp.keyframe_insert("location", frame=f)
    wisp.keyframe_insert("rotation_euler", frame=f)
    wisp.keyframe_insert("scale", frame=f)
    es = keys(t, [(0, 1.0), (4.3, 1.0), (4.6, 1.25), (6.0, 1.0), (6.3, 0.45), (7.3, 0.5), (7.5, 1.25), (8.3, 1.0), (8.6, 1.35), (10.0, 1.35),
                   (10.2, 0.25), (13.3, 0.3), (14.3, 0.25), (15.3, 0.5), (16.2, 1.2), (17.0, 0.45), (20, 0.45)])
    wisp_eyes.scale = (1.0, 1.0, es)
    wisp_eyes.keyframe_insert("scale", frame=f)
    for k, o in enumerate(sparks):
        j = max(0, len(wisp_hist) - 1 - (k + 1))
        lag = wisp_hist[j] if j < len(wisp_hist) - 1 else wisp_hist[0] + Vector((0, 0, -0.004 * (k + 1)))
        if j >= len(wisp_hist) - 1:
            lag = wp + Vector((0.003 * math.sin(t * 5 + k), 0.0, -0.004 * (k + 1)))
        o.location = lag + Vector((0.002 * math.sin(t * 9.0 + k * 1.7), 0.002 * math.cos(t * 7.0 + k), 0.0))
        o.keyframe_insert("location", frame=f)
    pw = wisp_power(t)
    wm = warmth(t)
    wcol = Vector((1.0, 0.30 + 0.34 * wm, 0.08 + 0.16 * wm))
    wisp_light.data.energy = pw
    wisp_light.data.color = wcol
    wisp_light.data.keyframe_insert("energy", frame=f)
    wisp_light.data.keyframe_insert("color", frame=f)
    key_val(m_wisp.node_tree.nodes["wisp_color"], f, (wcol.x, wcol.y, wcol.z, 1.0))
    key_val(m_wisp.node_tree.nodes["wisp_strength"], f, 0.6 + 1.5 * wm)
    key_val(sn, f, 0.4 + 1.8 * wm)
    wave = keys(t, WAVE)
    key_val(cap_nt.nodes["wave_radius"], f, wave)
    key_val(stem_nt.nodes["wave_radius"], f, wave)
    for (l, lp, ms) in mush_lights:
        gl = max(0.0, min(1.0, (wave - lp.length) / 0.30))
        flick = 1.0 + 0.08 * math.sin(t * 6.0 + lp.x * 9.0)
        l.data.energy = 1.5 * ms * gl * flick
        l.data.keyframe_insert("energy", frame=f)

    # --- hands ----------------------------------------------------------------
    for sd, sgn in (('L', 1.0), ('R', -1.0)):
        rest = REST['arm2.' + sd][1]
        tgt = chest_xf @ rest
        chest_pt = chest_xf @ Vector((sgn * 0.050, -0.105, 0.150))
        up_pt = chest_xf @ Vector((sgn * 0.135, -0.035, 0.305))
        tgt = tgt.lerp(chest_pt, c['arm_raise'])
        tgt = tgt.lerp(up_pt, c['arm_up'])
        reach = c['reach_' + sd]
        holdw = c['hold']
        if reach > 0 or holdw > 0:
            # paws cradle the wisp from below and beside it (no intersection with its body)
            side = Dr @ Vector((sgn * 0.050, 0.012, -0.030))
            tgt = tgt.lerp(wp + side, max(reach, holdw))
        if c['arm_up'] > 0 and reach > 0:
            tgt = tgt.lerp(wp + Vector((sgn * 0.03, 0.0, -0.09)), reach * 0.6)
        c['hand_' + sd] = tgt
        c['elbow_' + sd] = D['chest'] @ Vector((sgn * 0.75, 0.45, -0.55))

    # --- ears (spring follow-through) -------------------------------------------
    for sd, sgn in (('L', 1.0), ('R', -1.0)):
        base = REST['ear1.' + sd][0]
        tip = REST['ear2.' + sd][1]
        d = (tip - base).normalized()
        d = Rx(-c['ear_back']) @ Ry(sgn * c['ear_spread']) @ d
        target = head_xf @ (base + d * (tip - base).length)
        if ear_spring[sd] is None:
            ear_spring[sd] = Spring(target, freq=2.7, zeta=0.30)
        ear_spring[sd].force = Vector((-14.0 * g, 0.0, -2.0 * g)) + Vector((0, 0, -0.25))
        c['ear_tip_' + sd] = ear_spring[sd].step(target, dt)
    # --- tail -------------------------------------------------------------------
    vz = (pos.z - prev_pos.z) / dt if prev_pos is not None else 0.0
    acc = (vz - prev_vz) / dt if prev_pos is not None else 0.0
    prev_pos = pos.copy()
    prev_vz = vz
    tail_x.force = Vector((0, 0, -0.9 * max(-30.0, min(30.0, acc)) - 0.4 * g))
    tx = tail_x.step(Vector((0, 0, 0)), dt).z
    c['tail_rot'] = (max(-0.6, min(0.6, 0.12 * tx)) - 0.35 * g, 0.25 * g + 0.06 * math.sin(t * 3.1), 0.10 * math.sin(t * 2.3))

    # --- eyes -------------------------------------------------------------------
    if t < 1.95:
        c['look'] = pos + fwd * 1.2 + Vector((0, 0, 0.24))
    else:
        c['look'] = wp

    rig.apply(c, f)

    # --- material / face controls ------------------------------------------------
    for nt_ in (skin_nt, fur_nt):
        key_val(nt_.nodes["mouth_curve"], f, c['mouth_curve'])
        key_val(nt_.nodes["mouth_width"], f, c['mouth_width'])
    key_val(eye_nt.nodes["pupil_size"], f, c['pupil'])

    # --- environment -------------------------------------------------------------
    gv = 0.10 + 0.05 * math.sin(t * 1.3) + 0.9 * g
    gust_in = getattr(grass.modifiers["wind"].properties.inputs, gust_sock)
    gust_in.value = gv
    gust_in.keyframe_insert("value", frame=f)
    moon_f = keys(t, [(0, 1.0), (8.5, 1.0), (10.0, 0.50), (12.5, 0.55), (15.0, 0.60), (17.0, 0.8), (20, 0.9)])
    moon.data.energy = 1.1 * moon_f
    moon.data.keyframe_insert("energy", frame=f)
    key_val(ffn, f, 70.0 * ramp(t, 17.3, 19.0))
    for (o, base, ph, sp) in fireflies:
        o.location = base + Vector((0.22 * math.sin(t * sp[0] + ph[0]), 0.22 * math.sin(t * sp[1] + ph[1]), 0.10 * math.sin(t * sp[2] * 1.7 + ph[2])))
        o.keyframe_insert("location", frame=f)
    for (o, t0, p0, vel, ph, spin) in fly_leaves:
        tau = t - t0
        if tau < 0 or tau > 2.2:
            o.location = (0, 0, -5.0)
        else:
            o.location = p0 + vel * tau + Vector((0.0, 0.06 * math.sin(tau * 6.0 + ph[0]), 0.05 * math.sin(tau * 8.0 + ph[1]) + 0.05 * tau))
            o.rotation_euler = (ph[0] + spin[0] * tau, ph[1] + spin[1] * tau, ph[2] + spin[2] * tau)
        o.keyframe_insert("location", frame=f)
        o.keyframe_insert("rotation_euler", frame=f)

# ----------------------------------------------------------------------------
# camera (keyed on a quarter-frame grid from a-0.25 to b+0.25, which is exactly
# the interval the centred shutter samples, so motion blur never smears across a cut)
# ----------------------------------------------------------------------------
prev_q = None
for name, a, b in SHOTS:
    C = CAMS[name]
    for f2 in range(4 * a - 1, 4 * b + 2):            # quarter-frame grid
        f = f2 / 4.0
        t = (f - 1) / FPS
        p, tg = cam_pose(f, name)
        q = (tg - p).to_track_quat('-Z', 'Y')
        if prev_q is not None and prev_q.dot(q) < 0:
            q.negate()
        prev_q = q.copy()
        cam.location = p
        cam.rotation_quaternion = q
        cam.keyframe_insert("location", frame=f)
        cam.keyframe_insert("rotation_quaternion", frame=f)
        cam_d.lens = C['lens']
        cam_d.dof.aperture_fstop = C['fstop']
        if name == "s2":
            focus = Vector((0.0, -0.07, 0.27))                    # Pip's eyes
        elif name == "s1":
            pp, _, _ = root_at(t)
            focus = Vector((pp.x, pp.y, 0.25))
        elif name == "s3":
            pp, _, _ = root_at(t)
            focus = Vector((pp.x, pp.y - 0.08, 0.25))
        else:
            focus = Vector((-0.30, -0.26, 0.26))
        cam_d.dof.focus_distance = (focus - p).length
        cam_d.keyframe_insert("lens", frame=f)
        cam_d.dof.keyframe_insert("focus_distance", frame=f)
        cam_d.dof.keyframe_insert("aperture_fstop", frame=f)
    # constant interpolation across the cut
for idb in (cam, cam_d):
    act = idb.animation_data.action
    for layer in act.layers:
        for strip in layer.strips:
            for cb in strip.channelbags:
                for fc in cb.fcurves:
                    for kp in fc.keyframe_points:
                        kp.interpolation = 'LINEAR'

# exposure per shot (a gentle "iris pull" as the light grows)
EXPO = {"s1": 1.6, "s2": 1.2, "s3": 1.6, "s4": 0.9, "s5": -0.2}
sc.view_settings.view_transform = 'AgX'
sc.view_settings.look = 'AgX - Medium High Contrast'
for name, a, b in SHOTS:
    for f, v in ((a, EXPO[name]), (b, EXPO[name])):
        sc.view_settings.exposure = v
        sc.view_settings.keyframe_insert("exposure", frame=f)

# ----------------------------------------------------------------------------
# render settings + compositor
# ----------------------------------------------------------------------------
sc.render.engine = 'CYCLES'
cy = sc.cycles
cy.device = 'CPU'
cy.samples = 28
cy.use_adaptive_sampling = True
cy.adaptive_threshold = 0.03
cy.adaptive_min_samples = 12
cy.use_denoising = True
cy.denoiser = 'OPENIMAGEDENOISE'
cy.denoising_input_passes = 'RGB_ALBEDO_NORMAL'
cy.denoising_prefilter = 'ACCURATE'
try:
    cy.sampling_pattern = 'BLUE_NOISE'
except Exception as e:
    print("sampling pattern:", e)
cy.seed = 0
cy.use_animated_seed = False
cy.max_bounces = 4
cy.diffuse_bounces = 2
cy.glossy_bounces = 2
cy.transmission_bounces = 2
cy.volume_bounces = 0
cy.transparent_max_bounces = 6
cy.caustics_reflective = False
cy.caustics_refractive = False
cy.sample_clamp_indirect = 4.0
cy.sample_clamp_direct = 0.0
cy.blur_glossy = 0.5
cy.use_light_tree = True
sc.cycles_curves.shape = 'RIBBONS'
sc.render.use_motion_blur = True
sc.render.motion_blur_shutter = 0.5
sc.render.use_persistent_data = True
sc.render.resolution_x = 1216
sc.render.resolution_y = 508
sc.render.resolution_percentage = 100
sc.render.film_transparent = False
sc.render.image_settings.file_format = 'PNG'
sc.render.image_settings.color_mode = 'RGB'
sc.render.image_settings.color_depth = '16'
sc.render.image_settings.compression = 15
sc.render.dither_intensity = 1.0

# compositor: soft bloom on the lights
sc.render.use_compositing = True
ng = bpy.data.node_groups.new("film_comp", "CompositorNodeTree")
sc.compositing_node_group = ng
ng.interface.new_socket(name="Image", in_out='OUTPUT', socket_type='NodeSocketColor')
rl = ng.nodes.new("CompositorNodeRLayers")
gl = ng.nodes.new("CompositorNodeGlare")
try:
    gl.inputs["Type"].default_value = 'Bloom'
except Exception as e:
    print("glare type:", e)
gl.inputs["Threshold"].default_value = 1.0
gl.inputs["Strength"].default_value = 0.22
gl.inputs["Size"].default_value = 0.5
go = ng.nodes.new("NodeGroupOutput")
ng.links.new(rl.outputs["Image"], gl.inputs["Image"])
ng.links.new(gl.outputs["Image"], go.inputs["Image"])

out = os.path.join(ASSETS, "film.blend")
for i, a in enumerate(sys.argv):
    if a == "--out":
        out = sys.argv[i + 1]
bpy.ops.wm.save_as_mainfile(filepath=out)
print("saved", out)
