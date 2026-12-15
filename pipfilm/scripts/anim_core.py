"""Tiny FK/IK animation core for Pip's rig (pure mathutils, no Blender animation
system needed until we bake keyframes).

Convention: every bone has a "world delta" D (3x3): posed orientation =
D * rest_orientation.  A bone's pose matrix (armature space) is
    pose(B) = pose(P) * rest(P)^-1 * rest(B) * basis(B)
so for a rotation-only FK bone   basis_rot = Rrest^T * L * Rrest,  L = D(P)^T D(B).
"""
import math
from mathutils import Matrix, Vector, Quaternion


def Rx(a):
    return Matrix.Rotation(a, 3, 'X')


def Ry(a):
    return Matrix.Rotation(a, 3, 'Y')


def Rz(a):
    return Matrix.Rotation(a, 3, 'Z')


def euler(x=0.0, y=0.0, z=0.0):
    """rotation = Rz(z) * Rx(x) * Ry(y)  (yaw, then pitch, then roll)"""
    return Rz(z) @ Rx(x) @ Ry(y)


def arc(a, b):
    """shortest rotation taking unit vector a to unit vector b"""
    a = a.normalized()
    b = b.normalized()
    return a.rotation_difference(b).to_matrix()


def smooth(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


def smoother(t):
    t = max(0.0, min(1.0, t))
    return t * t * t * (t * (6.0 * t - 15.0) + 10.0)


def ramp(t, t0, t1):
    """0 before t0, 1 after t1, smoothstep in between"""
    if t1 <= t0:
        return 1.0 if t >= t1 else 0.0
    return smooth((t - t0) / (t1 - t0))


def pulse(t, t0, t1, t2, t3):
    """0 -> 1 between t0..t1, hold, 1 -> 0 between t2..t3"""
    return ramp(t, t0, t1) * (1.0 - ramp(t, t2, t3))


def keys(t, pts):
    """piecewise smooth interpolation through [(time, value), ...]"""
    if t <= pts[0][0]:
        return pts[0][1]
    for (t0, v0), (t1, v1) in zip(pts, pts[1:]):
        if t <= t1:
            return v0 + (v1 - v0) * smooth((t - t0) / max(t1 - t0, 1e-9))
    return pts[-1][1]


def keys_vec(t, pts):
    if t <= pts[0][0]:
        return Vector(pts[0][1])
    for (t0, v0), (t1, v1) in zip(pts, pts[1:]):
        if t <= t1:
            return Vector(v0).lerp(Vector(v1), smooth((t - t0) / max(t1 - t0, 1e-9)))
    return Vector(pts[-1][1])


def ik2(head, target, l1, l2, pole):
    d = target - head
    dist = max(abs(l1 - l2) + 1e-4, min(d.length, l1 + l2 - 1e-4))
    dn = d.normalized()
    a = (l1 * l1 - l2 * l2 + dist * dist) / (2.0 * dist)
    h = math.sqrt(max(l1 * l1 - a * a, 0.0))
    p = pole - dn * pole.dot(dn)
    if p.length < 1e-6:
        p = dn.orthogonal()
    p.normalize()
    return head + dn * a + p * h, head + dn * dist


class Spring:
    """damped spring chasing a moving target (semi-implicit Euler, substepped)"""

    def __init__(self, x, freq=3.0, zeta=0.35):
        self.x = Vector(x)
        self.v = Vector((0, 0, 0))
        self.w = 2.0 * math.pi * freq
        self.z = zeta
        self.force = Vector((0, 0, 0))

    def step(self, target, dt, sub=4):
        h = dt / sub
        target = Vector(target)
        for _ in range(sub):
            acc = (target - self.x) * (self.w * self.w) - self.v * (2.0 * self.z * self.w) + self.force
            self.v += acc * h
            self.x += self.v * h
        return self.x


class Rig:
    def __init__(self, arm_obj):
        self.ob = arm_obj
        self.b = {}
        for b in arm_obj.data.bones:
            self.b[b.name] = dict(rest=b.matrix_local.copy(), head=b.head_local.copy(),
                                  tail=b.tail_local.copy(), parent=b.parent.name if b.parent else None,
                                  R=b.matrix_local.to_3x3(), length=b.length)
        self.order = [b.name for b in arm_obj.data.bones]
        self._prevq = {}

    # -- low level -----------------------------------------------------------
    def fk(self, pose, D, name, L, loc=None, scale=None):
        """FK bone with local delta L (rest/world axes, relative to parent)."""
        B = self.b[name]
        R = B['R']
        basis = (R.transposed() @ L @ R).to_4x4()
        if scale is not None:
            # scale given in rest/world axes -> bone local axes
            S = Matrix.Diagonal((scale[0], scale[2], scale[1], 1.0))
            basis = basis @ S
        if loc is not None:
            basis = Matrix.Translation(R.transposed() @ Vector(loc)) @ basis
        pose[name] = self.parent_xf(pose, name) @ B['rest'] @ basis
        D[name] = D[B['parent']] @ L
        return pose[name]

    def parent_xf(self, pose, name):
        B = self.b[name]
        return pose[B['parent']] @ self.b[B['parent']]['rest'].inverted()

    def limb(self, pose, D, b1, b2, target, pole):
        """2-bone IK.  b2's tail goes to `target` (world).  Returns reached end."""
        B1, B2 = self.b[b1], self.b[b2]
        A = self.parent_xf(pose, b1)
        head = A @ B1['head']
        r1 = (B1['tail'] - B1['head']).normalized()
        r2 = (B2['tail'] - B2['head']).normalized()
        l1 = (B1['tail'] - B1['head']).length
        l2 = (B2['tail'] - B2['head']).length
        Dp = D[B1['parent']]
        knee, end = ik2(head, Vector(target), l1, l2, Vector(pole))
        D1 = arc(Dp @ r1, knee - head) @ Dp
        D2 = arc(D1 @ r2, end - knee) @ D1
        self._set(pose, D, b1, D1, None)
        self._set(pose, D, b2, D2, None)
        return end, knee

    def _set(self, pose, D, name, Dw, loc):
        B = self.b[name]
        R = B['R']
        Dp = D[B['parent']]
        basis = (R.transposed() @ Dp.transposed() @ Dw @ R).to_4x4()
        if loc is not None:
            basis = Matrix.Translation(R.transposed() @ Vector(loc)) @ basis
        pose[name] = self.parent_xf(pose, name) @ B['rest'] @ basis
        D[name] = Dw

    def joint_pos(self, pose, name):
        """posed position of a bone's head"""
        return (self.parent_xf(pose, name) @ self.b[name]['head'])

    def tip_pos(self, pose, name):
        return pose[name] @ Vector((0, self.b[name]['length'], 0))

    # -- the full-body solve ---------------------------------------------------
    def solve(self, s):
        """s: dict of controls (see film.py).  Returns (pose, D, basis) dicts."""
        pose, D = {}, {}
        # root ----------------------------------------------------------------
        Rr = self.b['root']['R']
        Droot = euler(s.get('root_pitch', 0.0), s.get('root_roll', 0.0), s.get('yaw', 0.0))
        p = Vector(s.get('pos', (0, 0, 0)))
        basis = (Rr.transposed() @ Droot @ Rr).to_4x4()
        basis = Matrix.Translation(Rr.transposed() @ p) @ basis
        pose['root'] = self.b['root']['rest'] @ basis
        D['root'] = Droot
        # hips ----------------------------------------------------------------
        L = euler(*s.get('hips_rot', (0, 0, 0)))
        t = Vector(s.get('hips_off', (0, 0, 0)))
        sc = s.get('hips_scale', (1, 1, 1))
        Rh = self.b['hips']['R'].to_4x4()
        M = Matrix.Translation(t) @ (L @ Matrix.Diagonal((sc[0], sc[1], sc[2]))).to_4x4()
        basis = Rh.transposed() @ M @ Rh
        pose['hips'] = self.parent_xf(pose, 'hips') @ self.b['hips']['rest'] @ basis
        D['hips'] = Droot @ L
        # chest / head ----------------------------------------------------------
        self.fk(pose, D, 'chest', euler(*s.get('chest_rot', (0, 0, 0))))
        self.fk(pose, D, 'head', euler(*s.get('head_rot', (0, 0, 0))), scale=s.get('head_scale'))
        # tail ------------------------------------------------------------------
        self.fk(pose, D, 'tail', euler(*s.get('tail_rot', (0, 0, 0))))
        # legs ------------------------------------------------------------------
        fwd = Droot @ Vector((0, -1, 0))
        pelvis = pose['hips'] @ self.b['hips']['rest'].inverted()
        for sd, sgn in (('L', 1.0), ('R', -1.0)):
            # the hip joint rides on the (offset / scaled / rotated) pelvis
            hip = pelvis @ self.b['leg1.' + sd]['head']
            tgt = s['foot_' + sd]
            pole = (fwd + (Droot @ Vector((sgn * 0.35, 0, 0)))).normalized()
            # temporarily move the chain so its head sits on the hip joint
            A = self.parent_xf(pose, 'leg1.' + sd)
            B1 = self.b['leg1.' + sd]
            r1 = (B1['tail'] - B1['head']).normalized()
            r2 = (self.b['leg2.' + sd]['tail'] - self.b['leg2.' + sd]['head']).normalized()
            l1 = (B1['tail'] - B1['head']).length
            l2 = (self.b['leg2.' + sd]['tail'] - self.b['leg2.' + sd]['head']).length
            knee, end = ik2(hip, Vector(tgt), l1, l2, pole)
            D1 = arc(Droot @ r1, knee - hip) @ Droot
            D2 = arc(D1 @ r2, end - knee) @ D1
            loc = A.inverted() @ hip - B1['head']
            self._set(pose, D, 'leg1.' + sd, D1, loc)
            self._set(pose, D, 'leg2.' + sd, D2, None)
            Dfoot = Rz(s.get('yaw', 0.0)) @ Rx(s.get('foot_pitch_' + sd, 0.0))
            self._set(pose, D, 'foot.' + sd, Dfoot, None)
        # arms ------------------------------------------------------------------
        for sd, sgn in (('L', 1.0), ('R', -1.0)):
            tgt = s['hand_' + sd]
            pole = s.get('elbow_' + sd)
            if pole is None:
                pole = D['chest'] @ Vector((sgn * 0.6, 0.5, -0.6))
            self.limb(pose, D, 'arm1.' + sd, 'arm2.' + sd, tgt, pole)
        # ears ------------------------------------------------------------------
        for sd, sgn in (('L', 1.0), ('R', -1.0)):
            tip = Vector(s['ear_tip_' + sd])
            b1, b2 = 'ear1.' + sd, 'ear2.' + sd
            A = self.parent_xf(pose, b1)
            base = A @ self.b[b1]['head']
            r1 = (self.b[b1]['tail'] - self.b[b1]['head']).normalized()
            r2 = (self.b[b2]['tail'] - self.b[b2]['head']).normalized()
            d_new = (tip - base).normalized()
            Dh = D['head']
            d_rest = Dh @ r1
            mid = d_rest.slerp(d_new, 0.55)
            D1 = arc(d_rest, mid) @ Dh
            D2 = arc(D1 @ r2, d_new) @ D1
            self._set(pose, D, b1, D1, None)
            self._set(pose, D, b2, D2, None)
        # eyes ------------------------------------------------------------------
        for sd, sgn in (('L', 1.0), ('R', -1.0)):
            en = 'eye.' + sd
            A = self.parent_xf(pose, en)
            c = A @ self.b[en]['head']
            fwd_rest = (self.b[en]['tail'] - self.b[en]['head']).normalized()
            Dh = D['head']
            f0 = Dh @ fwd_rest
            tgt = s.get('look')
            if tgt is None:
                d = f0.copy()
            else:
                d = (Vector(tgt) - c).normalized()
                ang = f0.angle(d)
                lim = math.radians(s.get('eye_limit', 30.0))
                if ang > lim:
                    d = f0.slerp(d, lim / ang)
            De = arc(f0, d) @ Dh
            self._set(pose, D, en, De, None)
            # lids: rotate about the eye's own horizontal axis
            yaw_e = sgn * math.radians(15.0)
            tilt = s.get('lid_tilt', 0.0) * sgn
            up = math.radians(58.0) * s.get('lid_up_' + sd, s.get('lid_up', 0.0))
            lo = -math.radians(56.0) * s.get('lid_lo_' + sd, s.get('lid_lo', 0.0))
            E = Rz(yaw_e)
            self._set(pose, D, 'lid_up.' + sd, Dh @ E @ Rx(up) @ Ry(tilt) @ E.transposed(), None)
            self._set(pose, D, 'lid_lo.' + sd, Dh @ E @ Rx(lo) @ Ry(tilt * 0.5) @ E.transposed(), None)
        return pose, D

    # -- baking -----------------------------------------------------------------
    def apply(self, s, frame):
        pose, D = self.solve(s)
        for name in self.order:
            B = self.b[name]
            if name not in pose:
                continue
            pb = self.ob.pose.bones[name]
            if B['parent']:
                basis = (self.parent_xf(pose, name) @ B['rest']).inverted() @ pose[name]
            else:
                basis = B['rest'].inverted() @ pose[name]
            loc, rot, scl = basis.decompose()
            prev = self._prevq.get(name)
            if prev is not None and prev.dot(rot) < 0.0:
                rot.negate()
            self._prevq[name] = rot.copy()
            pb.location = loc
            pb.rotation_quaternion = rot
            pb.scale = scl
            pb.keyframe_insert("location", frame=frame)
            pb.keyframe_insert("rotation_quaternion", frame=frame)
            pb.keyframe_insert("scale", frame=frame)
        return pose, D
