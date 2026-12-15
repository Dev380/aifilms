"""Shared definition of the character "Pip" (pure numpy; imported by both the
system-Python mesh generator and Blender's bundled Python).

Units: metres. Z up. Pip faces -Y. All numbers are the rest pose.
"""
import os
import numpy as np

# ----------------------------------------------------------------------------
# helpers
# ----------------------------------------------------------------------------

def rot_x(a):
    c, s = np.cos(a), np.sin(a)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]], dtype=np.float64)


def rot_y(a):
    c, s = np.cos(a), np.sin(a)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]], dtype=np.float64)


def rot_z(a):
    c, s = np.cos(a), np.sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]], dtype=np.float64)


def norm(v):
    v = np.asarray(v, dtype=np.float64)
    return v / np.linalg.norm(v)


def smin(a, b, k):
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0.0, 1.0)
    return b + (a - b) * h - k * h * (1.0 - h)


def smax(a, b, k):
    return -smin(-a, -b, k)


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


# ----------------------------------------------------------------------------
# primitives
# ----------------------------------------------------------------------------

class Prim:
    """kind: 'ell' (ellipsoid), 'rcone' (round cone / capsule, optionally
    flattened along local v), 'sph'."""

    def __init__(self, name, kind, bone, k=0.02, op='add', group='body', **kw):
        self.name = name
        self.kind = kind
        self.bone = bone
        self.k = k
        self.op = op
        self.group = group
        self.__dict__.update(kw)

    def local(self, P):
        """world -> primitive-local coordinates"""
        if self.kind == 'ell':
            return (P - self.c) @ self.R
        if self.kind == 'sph':
            return P - self.c
        if self.kind == 'rcone':
            q = (P - self.a) @ self.R
            q = q.copy()
            q[:, 1] /= self.flat
            return q
        raise ValueError(self.kind)

    def sdf(self, P):
        q = self.local(P)
        if self.kind == 'ell':
            r = self.r
            k0 = np.linalg.norm(q / r, axis=1)
            k1 = np.linalg.norm(q / (r * r), axis=1)
            return np.where(k1 > 1e-9, k0 * (k0 - 1.0) / np.maximum(k1, 1e-9), -np.min(r))
        if self.kind == 'sph':
            return np.linalg.norm(q, axis=1) - self.r
        if self.kind == 'rcone':
            r1, r2 = self.r1, self.r2
            L = np.linalg.norm(self.b - self.a)
            ba = np.array([0.0, 0.0, L])
            rr = r1 - r2
            a2 = L * L - rr * rr
            il2 = 1.0 / (L * L)
            y = q[:, 2] * L                       # dot(pa, ba)
            z = y - L * L
            w = q.copy()
            w[:, 2] = 0.0
            x2 = np.sum(w ** 2, axis=1) * L ** 4     # |pa_perp|^2 * l2^2
            y2 = y * y * L * L
            z2 = z * z * L * L
            kk = np.sign(rr) * rr * rr * x2
            d1 = np.sqrt(x2 + z2) * il2 - r2
            d2 = np.sqrt(x2 + y2) * il2 - r1
            d3 = (np.sqrt(x2 * a2 * il2) + y * rr) * il2 - r1
            d = np.where(np.sign(z) * a2 * z2 > kk, d1, np.where(np.sign(y) * a2 * y2 < kk, d2, d3))
            return d * min(1.0, self.flat)
        raise ValueError(self.kind)

    def aabb(self):
        if self.kind == 'ell':
            e = np.abs(self.R) @ self.r
            return self.c - e, self.c + e
        if self.kind == 'sph':
            return self.c - self.r, self.c + self.r
        if self.kind == 'rcone':
            e = max(self.r1, self.r2)
            lo = np.minimum(self.a, self.b) - e
            hi = np.maximum(self.a, self.b) + e
            return lo, hi
        raise ValueError(self.kind)


def ell(name, bone, c, r, k=0.02, R=None, **kw):
    return Prim(name, 'ell', bone, k=k, c=np.array(c, float), r=np.array(r, float),
                R=np.eye(3) if R is None else R, **kw)


def sph(name, bone, c, r, k=0.02, **kw):
    return Prim(name, 'sph', bone, k=k, c=np.array(c, float), r=float(r), **kw)


def rcone(name, bone, a, b, r1, r2, k=0.02, flat=1.0, v=(0, -1, 0), **kw):
    """round cone from a (radius r1) to b (radius r2).  Local frame: w = a->b,
    v = the axis along which the shape is flattened (default: forward)."""
    a = np.array(a, float)
    b = np.array(b, float)
    w = norm(b - a)
    v = np.array(v, float)
    v = norm(v - w * (v @ w))
    u = np.cross(v, w)
    R = np.stack([u, v, w], axis=1)
    return Prim(name, 'rcone', bone, k=k, a=a, b=b, r1=float(r1), r2=float(r2), flat=float(flat), R=R, **kw)


# ----------------------------------------------------------------------------
# character dimensions
# ----------------------------------------------------------------------------
I3 = np.eye(3)

TORSO_C = np.array([0.0, 0.005, 0.125])
BELLY_C = np.array([0.0, 0.0, 0.095])
HEAD_C = np.array([0.0, -0.005, 0.282])
EYE_R = 0.040
EYE_C = np.array([0.054, -0.0745, 0.268])      # left eye (x > 0); right is mirrored
EYE_YAW = np.radians(15.0)                        # eyes toe-out a little
SOCKET_R = EYE_R * 1.065
NOSE_C = np.array([0.0, -0.1245, 0.2505])
MOUTH_Z = 0.2325
EAR_BASE = np.array([0.064, 0.012, 0.350])
EAR_LEN = 0.128
EAR_TILT = np.radians(27.0)
EAR_BACK = 0.10
SHOULDER = np.array([0.078, -0.005, 0.178])
ELBOW = np.array([0.116, -0.012, 0.150])
HAND = np.array([0.146, -0.024, 0.118])
HIP = np.array([0.042, 0.0, 0.058])
KNEE = np.array([0.045, -0.012, 0.034])
ANKLE = np.array([0.048, -0.010, 0.017])
FOOT_C = np.array([0.050, -0.027, 0.0155])
TAIL_C = np.array([0.0, 0.094, 0.098])


def mirror_x(p):
    p = np.array(p, float)
    p[0] = -p[0]
    return p


def ear_dir(sign=1.0):
    return norm(np.array([sign * np.sin(EAR_TILT), EAR_BACK, np.cos(EAR_TILT)]))


def build_prims():
    """Return the ordered list of primitives describing Pip's body."""
    P = []
    # --- torso ---------------------------------------------------------------
    P.append(ell('torso', 'chest', TORSO_C, (0.088, 0.080, 0.098), k=0.03))
    P.append(ell('belly', 'hips', BELLY_C, (0.094, 0.086, 0.075), k=0.03))
    # --- head ----------------------------------------------------------------
    P.append(ell('head', 'head', HEAD_C, (0.126, 0.106, 0.096), k=0.028))
    for s, n in ((1, 'L'), (-1, 'R')):
        P.append(ell('cheek.' + n, 'head', (s * 0.075, -0.034, 0.246), (0.064, 0.056, 0.050), k=0.03))
    P.append(ell('muzzle', 'head', (0.0, -0.090, 0.244), (0.044, 0.033, 0.030), k=0.022))
    P.append(ell('brow', 'head', (0.0, -0.050, 0.318), (0.098, 0.052, 0.040), k=0.03))
    # --- ears ----------------------------------------------------------------
    for s, n in ((1, 'L'), (-1, 'R')):
        d = ear_dir(s)
        base = EAR_BASE * np.array([s, 1, 1])
        mid = base + d * EAR_LEN * 0.5
        tip = base + d * EAR_LEN
        fwd = np.array([s * 0.25, -1.0, 0.0])
        P.append(rcone('ear1.' + n, 'ear1.' + n, base - d * 0.02, mid, 0.031, 0.028, k=0.022, flat=0.44, v=fwd, group='ear'))
        P.append(rcone('ear2.' + n, 'ear2.' + n, mid, tip, 0.028, 0.023, k=0.006, flat=0.42, v=fwd, group='ear'))
    # --- arms ----------------------------------------------------------------
    for s, n in ((1, 'L'), (-1, 'R')):
        m = np.array([s, 1, 1])
        P.append(rcone('uarm.' + n, 'arm1.' + n, SHOULDER * m, ELBOW * m, 0.028, 0.025, k=0.022, group='arm'))
        P.append(rcone('farm.' + n, 'arm2.' + n, ELBOW * m, HAND * m, 0.025, 0.027, k=0.008, group='arm'))
        P.append(sph('paw.' + n, 'arm2.' + n, HAND * m, 0.0285, k=0.012, group='paw'))
    # --- legs ----------------------------------------------------------------
    for s, n in ((1, 'L'), (-1, 'R')):
        m = np.array([s, 1, 1])
        P.append(rcone('thigh.' + n, 'leg1.' + n, HIP * m, KNEE * m, 0.032, 0.027, k=0.022, group='leg'))
        P.append(rcone('shin.' + n, 'leg2.' + n, KNEE * m, ANKLE * m, 0.027, 0.024, k=0.008, group='leg'))
        P.append(ell('foot.' + n, 'foot.' + n, FOOT_C * m, (0.031, 0.047, 0.0155), k=0.012, group='foot'))
    # --- tail ----------------------------------------------------------------
    P.append(sph('tail', 'tail', TAIL_C, 0.036, k=0.016, group='tail'))
    # --- eye sockets (subtractive) -------------------------------------------
    for s, n in ((1, 'L'), (-1, 'R')):
        c = EYE_C * np.array([s, 1, 1])
        P.append(sph('socket.' + n, 'head', c, SOCKET_R, k=0.003, op='sub'))
    # --- inner ear dish (subtractive) ----------------------------------------
    for s, n in ((1, 'L'), (-1, 'R')):
        d = ear_dir(s)
        base = EAR_BASE * np.array([s, 1, 1])
        fwd = norm(np.array([s * 0.25, -1.0, 0.0]))
        fwd = norm(fwd - d * (fwd @ d))
        u = np.cross(fwd, d)
        R = np.stack([u, fwd, d], axis=1)
        c = base + d * (EAR_LEN * 0.56) + fwd * 0.0135
        P.append(ell('dish.' + n, 'head', c, (0.019, 0.0105, 0.047), k=0.007, op='sub', R=R))
    return P


# ----------------------------------------------------------------------------
# skeleton (rest pose)
# ----------------------------------------------------------------------------
# name: (head, tail, parent, deform)
def build_bones():
    B = []
    B.append(('root', (0, 0, 0), (0, 0, 0.05), None, False))
    B.append(('hips', (0, 0, 0.060), (0, 0, 0.115), 'root', True))
    B.append(('chest', (0, 0, 0.115), (0, 0, 0.190), 'hips', True))
    B.append(('head', (0, 0, 0.190), (0, 0, 0.340), 'chest', True))
    B.append(('tail', (0, 0.062, 0.092), (0, 0.130, 0.102), 'hips', True))
    for s, n in ((1, 'L'), (-1, 'R')):
        m = np.array([s, 1, 1])
        d = ear_dir(s)
        base = EAR_BASE * m
        mid = base + d * EAR_LEN * 0.5
        tip = base + d * EAR_LEN
        B.append(('ear1.' + n, tuple(base - d * 0.015), tuple(mid), 'head', True))
        B.append(('ear2.' + n, tuple(mid), tuple(tip), 'ear1.' + n, True))
        B.append(('arm1.' + n, tuple(SHOULDER * m), tuple(ELBOW * m), 'chest', True))
        B.append(('arm2.' + n, tuple(ELBOW * m), tuple(HAND * m), 'arm1.' + n, True))
        B.append(('leg1.' + n, tuple(HIP * m), tuple(KNEE * m), 'hips', True))
        B.append(('leg2.' + n, tuple(KNEE * m), tuple(ANKLE * m), 'leg1.' + n, True))
        B.append(('foot.' + n, tuple(ANKLE * m), tuple((ANKLE + np.array([0, -0.045, -0.004])) * m), 'leg2.' + n, True))
        # eye rig bones (non deforming): all share the eye's rest frame
        c = EYE_C * m
        fwd = rot_z(s * EYE_YAW) @ np.array([0.0, -1.0, 0.0])
        e = c + fwd * 0.03
        B.append(('eye.' + n, tuple(c), tuple(e), 'head', False))
        B.append(('lid_up.' + n, tuple(c), tuple(e), 'head', False))
        B.append(('lid_lo.' + n, tuple(c), tuple(e), 'head', False))
    B.append(('nose', tuple(NOSE_C + np.array([0, 0.01, 0])), tuple(NOSE_C + np.array([0, -0.01, 0])), 'head', False))
    return B


# ----------------------------------------------------------------------------
# field evaluation
# ----------------------------------------------------------------------------

def eval_field(prims, P):
    """Full smooth-union field at points P (N,3)."""
    d = np.full(len(P), 1.0)
    for p in prims:
        if p.op == 'add':
            d = smin(d, p.sdf(P), p.k)
    for p in prims:
        if p.op == 'sub':
            d = smax(d, -p.sdf(P), p.k)
    return d


def eval_grid(prims, lo, hi, h, dtype=np.float32):
    """Evaluate the field on a regular grid, primitive by primitive inside
    each primitive's bounding box (big saving)."""
    lo = np.array(lo, float)
    hi = np.array(hi, float)
    n = np.ceil((hi - lo) / h).astype(int) + 1
    g = np.full(n, 0.5, dtype=dtype)
    margin = 0.012
    ax = [lo[i] + h * np.arange(n[i]) for i in range(3)]

    def block(p, pad):
        blo, bhi = p.aabb()
        i0 = np.clip(np.floor((blo - pad - lo) / h).astype(int), 0, n - 1)
        i1 = np.clip(np.ceil((bhi + pad - lo) / h).astype(int) + 1, 1, n)
        sl = tuple(slice(i0[i], i1[i]) for i in range(3))
        X, Y, Z = np.meshgrid(ax[0][sl[0]], ax[1][sl[1]], ax[2][sl[2]], indexing='ij')
        pts = np.stack([X.ravel(), Y.ravel(), Z.ravel()], axis=1)
        return sl, pts

    for p in prims:
        if p.op != 'add':
            continue
        sl, pts = block(p, p.k + margin)
        sub = g[sl].ravel()
        d = p.sdf(pts).astype(dtype)
        sub = smin(sub, d, p.k)
        g[sl] = sub.reshape(g[sl].shape)
    for p in prims:
        if p.op != 'sub':
            continue
        sl, pts = block(p, p.k + margin)
        sub = g[sl].ravel()
        d = p.sdf(pts).astype(dtype)
        sub = smax(sub, -d, p.k)
        g[sl] = sub.reshape(g[sl].shape)
    return g, lo


# ----------------------------------------------------------------------------
# per-vertex attributes
# ----------------------------------------------------------------------------
TAU_W = 0.0055      # skin-weight blend width (m)


def skin_weights(prims, P, tau=TAU_W):
    """Soft part-membership weights.  Returns (names, W[N, nparts])."""
    adds = [p for p in prims if p.op == 'add']
    D = np.stack([p.sdf(P) for p in adds], axis=1)
    W = np.exp(-(D - D.min(axis=1, keepdims=True)) / tau)
    W[W < 1e-3] = 0.0
    W /= W.sum(axis=1, keepdims=True)
    return [p.name for p in adds], W


def _d(P, c):
    return np.linalg.norm(P - np.array(c, float), axis=1)


def attributes(prims, P):
    """fur length factor, fur density factor, skin mask, rgb colour."""
    N = len(P)
    adds = {p.name: p for p in prims if p.op == 'add'}
    D = {n: p.sdf(P) for n, p in adds.items()}
    x, y, z = P[:, 0], P[:, 1], P[:, 2]
    # region masks (soft)
    def reg(name, w=0.012):
        return 1.0 - smoothstep(-w, w, D[name])
    m_head = reg('head', 0.02)
    m_muz = reg('muzzle', 0.012)
    m_cheek = np.maximum(reg('cheek.L', 0.012), reg('cheek.R', 0.012))
    m_ear = np.maximum(reg('ear1.L', 0.008), reg('ear1.R', 0.008)) + np.maximum(reg('ear2.L', 0.008), reg('ear2.R', 0.008))
    m_arm = np.maximum(reg('uarm.L', 0.01), reg('uarm.R', 0.01)) + np.maximum(reg('farm.L', 0.008), reg('farm.R', 0.008))
    m_paw = np.maximum(reg('paw.L', 0.008), reg('paw.R', 0.008))
    m_leg = np.maximum(reg('thigh.L', 0.01), reg('thigh.R', 0.01)) + np.maximum(reg('shin.L', 0.008), reg('shin.R', 0.008))
    m_foot = np.maximum(reg('foot.L', 0.008), reg('foot.R', 0.008))
    m_tail = reg('tail', 0.012)
    m_torso = np.maximum(reg('torso', 0.02), reg('belly', 0.02))
    m_eye = np.zeros(N)
    for s in (1, -1):
        c = EYE_C * np.array([s, 1, 1])
        m_eye = np.maximum(m_eye, 1.0 - smoothstep(0.0, 0.004, _d(P, c) - SOCKET_R))
    m_eye_soft = np.zeros(N)
    for s in (1, -1):
        c = EYE_C * np.array([s, 1, 1])
        m_eye_soft = np.maximum(m_eye_soft, 1.0 - smoothstep(0.003, 0.020, _d(P, c) - SOCKET_R))
    # fur length ------------------------------------------------------------
    L = np.ones(N)                                   # body default
    L = np.where(m_torso > 0, 1.0, L)
    L = L * (1 - m_head) + m_head * 0.42             # head
    L = L * (1 - m_cheek) + m_cheek * 0.95           # fluffy cheeks
    L = L * (1 - m_muz) + m_muz * 0.20               # short muzzle
    L = L * (1 - m_ear) + m_ear * 0.36               # ears
    L = L * (1 - m_arm) + m_arm * 0.62
    L = L * (1 - m_paw) + m_paw * 0.40
    L = L * (1 - m_leg) + m_leg * 0.55
    L = L * (1 - m_foot) + m_foot * 0.34
    L = L * (1 - m_tail) + m_tail * 1.55
    # chest ruff (front of upper torso)
    chest = smoothstep(0.0, 0.03, -y - 0.03) * smoothstep(0.10, 0.16, z) * (1 - smoothstep(0.19, 0.23, z)) * (1 - m_head)
    L = L * (1 + 0.5 * chest)
    # face gradient: shorter toward the nose / eyes
    face_front = smoothstep(-0.035, -0.085, y) * m_head
    L = L * (1 - face_front) + face_front * np.minimum(L, 0.34)
    L = L * (1 - m_eye_soft) + m_eye_soft * np.minimum(L, 0.13)
    # inner-ear dish + eye sockets: bare
    dish = np.zeros(N)
    for p in prims:
        if p.name.startswith('dish'):
            dish = np.maximum(dish, 1.0 - smoothstep(-0.002, 0.004, p.sdf(P)))
    L = L * (1 - dish)
    L = L * (1 - m_eye)
    # foot soles + nose pad
    sole = smoothstep(0.006, 0.002, z)
    L = L * (1 - sole)
    nose_pad = 1.0 - smoothstep(0.006, 0.011, _d(P, NOSE_C))
    L = L * (1 - nose_pad)
    # fur density -------------------------------------------------------------
    dens = np.ones(N)
    dens = dens * (1 - m_eye) * (1 - dish) * (1 - sole) * (1 - nose_pad)
    # colour ------------------------------------------------------------------
    cream = np.array([0.90, 0.83, 0.72])
    white = np.array([0.97, 0.95, 0.91])
    peach = np.array([0.93, 0.50, 0.26])
    pink = np.array([0.86, 0.42, 0.40])
    dark = np.array([0.10, 0.055, 0.045])
    col = np.tile(cream, (N, 1))
    # white face / muzzle / belly / chest
    belly = smoothstep(0.02, 0.07, -y) * (1 - m_head * 0.0) * (1 - smoothstep(0.16, 0.24, z))
    col = col * (1 - belly[:, None] * 0.9) + white * belly[:, None] * 0.9
    face = smoothstep(-0.02, -0.075, y) * m_head
    col = col * (1 - face[:, None]) + white * face[:, None]
    # peach ear tips, tail tip, paws, feet
    tip = np.zeros(N)
    for s in (1, -1):
        d = ear_dir(s)
        tip = np.maximum(tip, smoothstep(EAR_LEN * 0.45, EAR_LEN * 1.0, (P - EAR_BASE * np.array([s, 1, 1])) @ d))
    col = col * (1 - tip[:, None] * 0.85) + peach * tip[:, None] * 0.85
    tail_tip = smoothstep(0.095, 0.135, y) * m_tail
    col = col * (1 - tail_tip[:, None] * 0.8) + peach * tail_tip[:, None] * 0.8
    socks = np.maximum(m_paw, m_foot)
    col = col * (1 - socks[:, None] * 0.55) + peach * socks[:, None] * 0.55
    # blush on cheeks
    blush = np.zeros(N)
    for s in (1, -1):
        c = np.array([s * 0.078, -0.090, 0.240])
        blush = np.maximum(blush, 1.0 - smoothstep(0.010, 0.030, _d(P, c)))
    col = col * (1 - blush[:, None] * 0.45) + pink * blush[:, None] * 0.45
    # inner ear pink, eye rim dark
    col = col * (1 - dish[:, None]) + pink * dish[:, None]
    rim = np.zeros(N)
    for s in (1, -1):
        c = EYE_C * np.array([s, 1, 1])
        rim = np.maximum(rim, 1.0 - smoothstep(0.0002, 0.0024, _d(P, c) - SOCKET_R))
    col = col * (1 - rim[:, None]) + dark * rim[:, None]
    col = col * (1 - sole[:, None] * 0.8) + pink * sole[:, None] * 0.8
    # bare-skin mask (1 = no fur, skin shader colour shows)
    skin = np.clip(np.maximum.reduce([dish, m_eye, sole, nose_pad]), 0, 1)
    return dict(fur_len=np.clip(L, 0, 2.0), fur_dens=np.clip(dens, 0, 1), skin=skin, color=col)


if __name__ == '__main__':
    prims = build_prims()
    lo, hi = (-0.19, -0.15, -0.012), (0.19, 0.15, 0.50)
    g, origin = eval_grid(prims, lo, hi, 0.0015)
    print('grid', g.shape, 'min', g.min(), 'max', g.max())
    from skimage import measure
    v, f, n, _ = measure.marching_cubes(g, level=0.0, spacing=(0.0015,) * 3)
    v = v + origin
    print('verts', len(v), 'faces', len(f), 'bbox', v.min(0), v.max(0))
    here = os.path.dirname(os.path.abspath(__file__))
    out = os.path.normpath(os.path.join(here, "..", "assets", "pip_sdf_mesh.npz"))
    np.savez_compressed(out, v=v.astype(np.float32), f=f.astype(np.int32))
