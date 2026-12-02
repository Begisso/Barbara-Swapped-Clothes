"""Helper library: posing, camera, face, spring-bone physics bake for Barbara rig.

Conventions (armature space == world, armature object at origin):
  +X = Barbara's LEFT, -Y = Barbara's FRONT, +Z = up.
Directions given in specs are in CHARACTER space (root rotation applied).

Pose spec per bone (dict):
  'r'    : (rx, ry, rz) deg, rotation about armature axes relative to parent (as if parent at rest)
  'aim'  : (x, y, z) direction the bone's +Y should point (character space)
  'palm' : (x, y, z) hint for palm normal (hands; forearms inherit from hand)
  'flat' : True  -> keep rest orientation (character space) e.g. feet level on ground
  'lc'/'ls' : finger curl / spread degrees (curl + = close, spread + = toward pinky side)
Root 'Bip001': 'r' (whole-body rotation about hips) and 'loc' (meters)
Special keys in spec: '_ground': 'L'|'R'|'both'  -> shift root Z so planted foot touches floor
"""
import bpy, math
from mathutils import Vector, Matrix, Quaternion, Euler

ARM_NAME = 'Avatar_Girl_Catalyst_BarbaraCostumeSummertime'
ROOT = 'Bip001'
PHYS_PREFIXES = ('+HairS', '+SkirtB', '+SkirtF', '+SkirtS', '+AmiceB', '+WaistBagS')
LIMBS = {  # upper -> lower
    'Bip001 L UpperArm': 'Bip001 L Forearm', 'Bip001 R UpperArm': 'Bip001 R Forearm',
    'Bip001 L Thigh': 'Bip001 L Calf', 'Bip001 R Thigh': 'Bip001 R Calf',
}
LOWER_TO_HAND = {'Bip001 L Forearm': 'Bip001 L Hand', 'Bip001 R Forearm': 'Bip001 R Hand'}


def is_phys(name):
    return name.startswith(PHYS_PREFIXES)


def deg_euler(r):
    return Euler((math.radians(r[0]), math.radians(r[1]), math.radians(r[2])), 'XYZ')


def bone_order(arm):
    out = []
    def rec(b):
        out.append(b)
        for c in b.children:
            rec(c)
    for b in arm.data.bones:
        if b.parent is None:
            rec(b)
    return out


def orient(y_dir, v_local_world_rest, hint):
    """Return a rotation (3x3) R such that R maps current frame so that
    its Y axis -> y_dir and the vector v (given already in world for current frame) -> towards hint.
    Implemented as: minimal arc for Y then twist about y_dir."""
    raise NotImplementedError


def frame_from(y_target, v_axis_local, v_target, B_abs_guess):
    """Build absolute orientation (3x3) whose local Y -> y_target and local v_axis_local
    points as close as possible to v_target. B_abs_guess gives the starting orientation
    (used for minimal arc when v_target is degenerate)."""
    y = y_target.normalized()
    y_cur = B_abs_guess.col[1].normalized()
    q = y_cur.rotation_difference(y)
    M = q.to_matrix() @ B_abs_guess
    if v_target is None:
        return M
    vt = v_target - y * v_target.dot(y)
    if vt.length < 1e-4:
        return M
    vt.normalize()
    vc = M @ v_axis_local
    vc = vc - y * vc.dot(y)
    if vc.length < 1e-6:
        return M
    vc.normalize()
    ang = math.atan2(vc.cross(vt).dot(y), vc.dot(vt))
    return Quaternion(y, ang).to_matrix() @ M


# ---------------------------------------------------------------- hand presets
def finger_bones(side, idx):
    base = 'Bip001 %s Finger%d' % (side, idx)
    return [base, base + '1', base + '2']


def hand_curl(side, curls, spread=None):
    spec = {}
    for idx, angs in curls.items():
        for bn, a in zip(finger_bones(side, idx), angs):
            spec[bn] = {'lc': a}
    if spread:
        for idx, a in spread.items():
            spec.setdefault(finger_bones(side, idx)[0], {})['ls'] = a
    return spec


HAND_SHAPES = {
    'relaxed': ({0: (5, 10, 10), 1: (12, 18, 12), 2: (16, 22, 12), 3: (20, 24, 14), 4: (22, 26, 16)}, None),
    'open':    ({0: (0, 0, 0), 1: (0, 2, 2), 2: (0, 2, 2), 3: (2, 3, 3), 4: (3, 4, 4)}, {1: -6, 3: 5, 4: 11}),
    'flat':    ({0: (0, 0, 0), 1: (0, 0, 0), 2: (0, 0, 0), 3: (0, 0, 0), 4: (0, 0, 0)}, {1: -2, 3: 2, 4: 4}),
    'point':   ({0: (25, 35, 30), 1: (0, 2, 0), 2: (75, 95, 60), 3: (80, 95, 60), 4: (85, 95, 60)}, None),
    'fist':    ({0: (30, 35, 35), 1: (80, 95, 60), 2: (85, 95, 60), 3: (85, 95, 60), 4: (85, 95, 60)}, None),
    'soft':    ({0: (10, 15, 15), 1: (25, 30, 20), 2: (30, 35, 25), 3: (35, 40, 25), 4: (40, 40, 30)}, None),
    'cup':     ({0: (0, 5, 5), 1: (8, 10, 8), 2: (10, 12, 8), 3: (12, 14, 10), 4: (14, 16, 10)}, {1: -4, 3: 4, 4: 8}),
    'grace':   ({0: (5, 8, 8), 1: (5, 8, 5), 2: (12, 15, 8), 3: (20, 22, 12), 4: (28, 28, 15)}, {1: -4, 3: 4, 4: 9}),
    # two-hand heart: fingers together and curved into the top lobe, thumb straight down to meet the other thumb
    'heart':   ({0: (-10, 0, 5), 1: (45, 60, 35), 2: (50, 62, 35), 3: (55, 65, 35), 4: (60, 65, 35)}, {1: 2, 3: -2, 4: -4}),
}


def hand_preset(side, name, mix=None, t=0.0):
    c, s = HAND_SHAPES[name]
    if mix:
        c2, s2 = HAND_SHAPES[mix]
        c = {k: tuple(a + (b - a) * t for a, b in zip(c[k], c2[k])) for k in c}
        s = {k: (s or {}).get(k, 0) + ((s2 or {}).get(k, 0) - (s or {}).get(k, 0)) * t for k in set((s or {})) | set((s2 or {}))}
    return hand_curl(side, c, s)


# ---------------------------------------------------------------- FK solver
class Rig:
    def __init__(self, arm):
        self.arm = arm
        self.order = bone_order(arm)
        self.B = {b.name: b.matrix_local.copy() for b in self.order}
        self.B3 = {k: v.to_3x3() for k, v in self.B.items()}
        self.parent = {b.name: (b.parent.name if b.parent else None) for b in self.order}
        self.length = {b.name: b.length for b in self.order}
        # hinge axis of lower segment (its local Z) expressed in upper segment local frame
        self.hinge_in_upper = {}
        for up, lo in LIMBS.items():
            self.hinge_in_upper[up] = (self.B3[up].inverted() @ self.B3[lo].col[2]).normalized()
        self.palm_in_fore = {}
        for fo, ha in LOWER_TO_HAND.items():
            self.palm_in_fore[fo] = (self.B3[fo].inverted() @ self.B3[ha].col[0]).normalized()

    def solve(self, spec):
        """spec -> dict bone -> (loc Vector, quat Quaternion)"""
        out = {}
        absrot = {}  # bone -> absolute armature-space 3x3 orientation (posed)
        delta = {}
        root_delta = Matrix.Identity(3)
        I3 = Matrix.Identity(3)
        for b in self.order:
            n = b.name
            s = spec.get(n, {})
            p = self.parent[n]
            pd = delta[p] if p else I3
            B3 = self.B3[n]
            rest_abs = pd @ B3            # orientation if basis = identity
            M = rest_abs
            if 'q' in s and 'aim' not in s and 'flat' not in s:
                # raw local basis quaternion (e.g. copied from the keyed prior)
                q = Quaternion(s['q']).normalized()
                M = pd @ B3 @ q.to_matrix()
                absrot[n] = M
                delta[n] = M @ B3.inverted()
                loc = B3.inverted() @ Vector(s['loc']) if 'loc' in s else Vector((0, 0, 0))
                out[n] = (loc, q)
                if n == ROOT:
                    root_delta = delta[n]
                continue
            if 'r' in s:
                M = pd @ deg_euler(s['r']).to_matrix() @ B3
            if 'flat' in s:
                M = root_delta @ B3
                if s.get('r2'):
                    M = root_delta @ deg_euler(s['r2']).to_matrix() @ B3
            if 'aim' in s:
                d = (root_delta @ Vector(s['aim'])).normalized()
                hint, vloc = None, None
                if n in LIMBS and 'aim' in spec.get(LIMBS[n], {}):
                    dl = (root_delta @ Vector(spec[LIMBS[n]]['aim'])).normalized()
                    h = d.cross(dl)
                    if h.length > 0.12:
                        hint, vloc = h.normalized(), self.hinge_in_upper[n]
                    elif 'hinge' in s:
                        hint, vloc = (root_delta @ Vector(s['hinge'])).normalized(), self.hinge_in_upper[n]
                elif n in LOWER_TO_HAND:
                    hs = spec.get(LOWER_TO_HAND[n], {})
                    palm = s.get('palm', hs.get('palm'))
                    if palm is not None:
                        hint, vloc = (root_delta @ Vector(palm)).normalized(), self.palm_in_fore[n]
                    else:
                        # keep hinge aligned with parent hinge
                        up = p
                        if up in self.hinge_in_upper:
                            hint = absrot[up] @ self.hinge_in_upper[up]
                            vloc = Vector((0, 0, 1))
                elif n in ('Bip001 L Calf', 'Bip001 R Calf'):
                    hint = absrot[p] @ self.hinge_in_upper[p]
                    vloc = Vector((0, 0, 1))
                elif 'palm' in s:
                    hint, vloc = (root_delta @ Vector(s['palm'])).normalized(), Vector((1, 0, 0))
                M = frame_from(d, vloc, hint, rest_abs)
                if 'tw' in s:
                    M = Quaternion(d, math.radians(s['tw'])).to_matrix() @ M
            if 'r2' in s and 'flat' not in s:
                M = deg_euler(s['r2']).to_matrix() @ M
            basis = (pd @ B3).inverted() @ M
            q = basis.to_quaternion()
            if 'lc' in s or 'ls' in s:
                side = 'L' if ' L ' in n else 'R'
                spread = s.get('ls', 0) * (-1 if side == 'L' else 1)
                lq = Quaternion((1, 0, 0), math.radians(spread)) @ Quaternion((0, 0, 1), math.radians(-s.get('lc', 0)))
                q = q @ lq
            if 'lr' in s:
                q = q @ deg_euler(s['lr']).to_quaternion()
            q.normalize()
            M = pd @ B3 @ q.to_matrix()
            absrot[n] = M
            delta[n] = M @ B3.inverted()
            loc = Vector((0, 0, 0))
            if 'loc' in s:
                loc = B3.inverted() @ Vector(s['loc'])
            out[n] = (loc, q)
            if n == ROOT:
                root_delta = delta[n]
        g = spec.get('_ground')
        if g:
            Mw = self.fk(out)
            pts = []
            sides = ['L', 'R'] if g == 'both' else [g]
            for sd in sides:
                toe = Mw['Bip001 %s Toe0' % sd].translation
                ank = Mw['Bip001 %s Foot' % sd].translation
                pts += [toe.z, ank.z - 0.068]
            dz = -min(pts) if g != 'both' else -sum(sorted(pts)[:2]) / 2.0
            loc, q = out[ROOT]
            world = self.B3[ROOT] @ loc + Vector((0, 0, dz))
            out[ROOT] = (self.B3[ROOT].inverted() @ world, q)
        return out

    def fk(self, bases):
        M = {}
        for b in self.order:
            n = b.name
            p = self.parent[n]
            loc, q = bases.get(n, (Vector(), Quaternion()))
            basis = Matrix.Translation(loc) @ q.to_matrix().to_4x4()
            if p:
                M[n] = M[p] @ (self.B[p].inverted() @ self.B[n]) @ basis
            else:
                M[n] = self.B[n] @ basis
        return M


def merge(*specs):
    out = {}
    for s in specs:
        if not s:
            continue
        for k, v in s.items():
            if k.startswith('_'):
                out[k] = v
            else:
                out.setdefault(k, {}).update(v)
    return out


# ---------------------------------------------------------------- keying helpers
def iter_fcurves(action):
    if hasattr(action, 'layers') and len(action.layers):
        for layer in action.layers:
            for strip in layer.strips:
                for cb in strip.channelbags:
                    for fc in cb.fcurves:
                        yield fc
    else:
        for fc in action.fcurves:
            yield fc


def fcurve_map(action):
    return {(fc.data_path, fc.array_index): fc for fc in iter_fcurves(action)}


def look_at_quat(pos, target, roll_deg=0.0):
    d = (Vector(target) - Vector(pos)).normalized()
    q = d.to_track_quat('-Z', 'Y')
    if roll_deg:
        q = q @ Quaternion((0, 0, 1), math.radians(roll_deg))
    return q


# ---------------------------------------------------------------- smooth per-frame splines (no stutter)
def catmull_rom(ts, ys, tq):
    """time-aware Catmull-Rom (C1, velocity continuous through keys; no forced stops).
    ts: (n,) key times, ys: (n, d) values, tq: query times -> (len(tq), d)"""
    import numpy as np
    ts = np.asarray(ts, float)
    ys = np.asarray(ys, float)
    if ys.ndim == 1:
        ys = ys[:, None]
    n = len(ts)
    if n == 1:
        return np.repeat(ys[:1], len(tq), 0)
    m = np.zeros_like(ys)
    m[0] = (ys[1] - ys[0]) / (ts[1] - ts[0])
    m[-1] = (ys[-1] - ys[-2]) / (ts[-1] - ts[-2])
    for i in range(1, n - 1):
        m[i] = (ys[i + 1] - ys[i - 1]) / (ts[i + 1] - ts[i - 1])
    out = np.zeros((len(tq), ys.shape[1]))
    for qi, t in enumerate(tq):
        if t <= ts[0]:
            out[qi] = ys[0]
            continue
        if t >= ts[-1]:
            out[qi] = ys[-1]
            continue
        k = int(np.searchsorted(ts, t, side='right') - 1)
        h = ts[k + 1] - ts[k]
        s = (t - ts[k]) / h
        h00, h10, h01, h11 = 2 * s ** 3 - 3 * s ** 2 + 1, s ** 3 - 2 * s ** 2 + s, -2 * s ** 3 + 3 * s ** 2, s ** 3 - s ** 2
        out[qi] = h00 * ys[k] + h10 * h * m[k] + h01 * ys[k + 1] + h11 * h * m[k + 1]
    return out


def segments_from_cuts(cuts, frame_end):
    edges = [1] + sorted(c for c in cuts if 1 < c <= frame_end) + [frame_end + 1]
    return [(a, b - 1) for a, b in zip(edges[:-1], edges[1:])]


# ---------------------------------------------------------------- spring bones
CHAIN_PARAMS = {
    # k = pull toward animated pose per substep, drag = velocity damping, maxang = max swing (deg) from animated pose
    '+HairS L F': dict(k=0.10, drag=0.20, grav=0.8, rad=0.025, maxang=55),
    '+HairS R F': dict(k=0.10, drag=0.20, grav=0.8, rad=0.025, maxang=55),
    '+HairS L A': dict(k=0.18, drag=0.22, grav=0.3, rad=0.008, maxang=20),
    '+HairS R A': dict(k=0.18, drag=0.22, grav=0.3, rad=0.008, maxang=20),
    '+SkirtF': dict(k=0.13, drag=0.18, grav=0.5, rad=0.02, maxang=40),
    '+SkirtS': dict(k=0.13, drag=0.18, grav=0.5, rad=0.02, maxang=40),
    '+SkirtB': dict(k=0.13, drag=0.18, grav=0.5, rad=0.02, maxang=40),
    '+AmiceB': dict(k=0.09, drag=0.18, grav=0.7, rad=0.02, maxang=45),
    '+WaistBagS': dict(k=0.10, drag=0.22, grav=1.0, rad=0.035, maxang=35),
}

COLLIDERS = [
    ('Bip001 L Thigh', 0.10, 0.060), ('Bip001 L Thigh', 0.35, 0.064), ('Bip001 L Thigh', 0.65, 0.056), ('Bip001 L Thigh', 0.95, 0.046),
    ('Bip001 R Thigh', 0.10, 0.060), ('Bip001 R Thigh', 0.35, 0.064), ('Bip001 R Thigh', 0.65, 0.056), ('Bip001 R Thigh', 0.95, 0.046),
    ('Bip001 L Calf', 0.2, 0.045), ('Bip001 R Calf', 0.2, 0.045),
    ('Bip001 Spine', 0.3, 0.08), ('Bip001 Spine1', 0.5, 0.08), ('Bip001 Spine2', 0.4, 0.085),
    ('Bip001 Head', 0.6, 0.075), ('Bip001 Neck', 0.5, 0.045),
    ('Bip001 L UpperArm', 0.2, 0.03), ('Bip001 L UpperArm', 0.7, 0.03),
    ('Bip001 R UpperArm', 0.2, 0.03), ('Bip001 R UpperArm', 0.7, 0.03),
]


def chain_params(name):
    for pre, p in CHAIN_PARAMS.items():
        if name.startswith(pre):
            return p
    return dict(k=0.1, drag=0.12, grav=0.5, rad=0.02)


def eval_bases(rig, fmap, t):
    bases = {}
    for b in rig.order:
        n = b.name
        dp = 'pose.bones["%s"].rotation_quaternion' % n
        fcs = [fmap.get((dp, i)) for i in range(4)]
        if fcs[0] is not None:
            q = Quaternion([fc.evaluate(t) if fc else (1.0 if i == 0 else 0.0) for i, fc in enumerate(fcs)]).normalized()
        else:
            q = Quaternion()
        dpl = 'pose.bones["%s"].location' % n
        l = Vector([fmap[(dpl, i)].evaluate(t) if (dpl, i) in fmap else 0.0 for i in range(3)])
        bases[n] = (l, q)
    return bases


def spring_chains(arm, rig):
    roots = [b.name for b in rig.order if is_phys(b.name) and not is_phys(rig.parent[b.name])]
    chains = []
    for r in roots:
        chain = [r]
        while True:
            kids = [c.name for c in arm.data.bones[chain[-1]].children if is_phys(c.name)]
            if not kids:
                break
            chain.append(kids[0])
        chains.append(chain)
    return chains


def check_rest_collisions(arm, rig, log=print):
    bases = {b.name: (Vector(), Quaternion()) for b in rig.order}
    M = rig.fk(bases)
    for chain in spring_chains(arm, rig):
        for n in chain:
            tail = M[n] @ Vector((0, rig.length[n], 0))
            for bn, frac, rad in COLLIDERS:
                c = M[bn] @ Vector((0, rig.length[bn] * frac, 0))
                rr = rad + chain_params(n)['rad']
                if (tail - c).length < rr:
                    log("REST COLLISION", n, "vs", bn, frac, round((tail - c).length, 3), "<", rr)


def bake_springs(arm, rig, frame_start, frame_end, substeps=4, fps=59.94, prewarm=150, log=print, reset_frames=()):
    action = arm.animation_data.action
    fmap = fcurve_map(action)
    chains = spring_chains(arm, rig)
    dt = 1.0 / (fps * substeps)
    state = {}
    results = {f: {} for f in range(frame_start, frame_end + 1)}

    def step(t, record=None):
        bases = eval_bases(rig, fmap, t)
        M = rig.fk(bases)
        cols = [(M[bn] @ Vector((0, rig.length[bn] * frac, 0)), rad) for bn, frac, rad in COLLIDERS]
        for chain in chains:
            parent_M = M[rig.parent[chain[0]]]
            for n in chain:
                p = rig.parent[n]
                prm = rig.B[p].inverted() @ rig.B[n]
                loc, q = bases[n]
                M_anim = parent_M @ prm @ (Matrix.Translation(loc) @ q.to_matrix().to_4x4())
                head = M_anim.translation.copy()
                L = rig.length[n]
                target = M_anim @ Vector((0, L, 0))
                cp = chain_params(n)
                if n not in state:
                    state[n] = [target.copy(), target.copy()]
                cur, prev = state[n]
                vel = (cur - prev) * (1.0 - cp['drag'])
                g = Vector((0, 0, -9.81 * cp['grav'])) * dt * dt
                nxt = cur + vel + (target - cur) * cp['k'] + g
                v = nxt - head
                if v.length < 1e-9:
                    v = target - head
                nxt = head + v.normalized() * L
                for c, rad in cols:
                    dv = nxt - c
                    rr = rad + cp['rad']
                    if dv.length < rr:
                        nxt = c + dv.normalized() * rr
                        nxt = head + (nxt - head).normalized() * L
                # limit swing away from the animated direction (keeps hair/skirt believable in fast spins)
                ma = math.radians(cp.get('maxang', 180))
                dt_ = (target - head).normalized()
                dn_ = (nxt - head).normalized()
                ang = dt_.angle(dn_, 0.0)
                if ang > ma:
                    ax = dt_.cross(dn_)
                    if ax.length > 1e-8:
                        nxt = head + (Quaternion(ax.normalized(), ma) @ dt_) * L
                state[n] = [nxt, cur]
                d0 = (target - head).normalized()
                d1 = (nxt - head).normalized()
                rq = d0.rotation_difference(d1)
                M_new = Matrix.Translation(head) @ (rq.to_matrix() @ M_anim.to_3x3()).to_4x4()
                if record is not None:
                    record[n] = ((parent_M @ prm).inverted() @ M_new).to_quaternion()
                parent_M = M_new

    for _ in range(prewarm):
        step(frame_start)
    for f in range(frame_start, frame_end + 1):
        if f == frame_start:
            step(f, results[f])
            continue
        if f in reset_frames:
            # hard cut / pose snap: settle the chains at the new pose (no whip)
            state.clear()
            for _ in range(40):
                step(f)
            step(f, results[f])
            continue
        for s in range(substeps):
            t = f - 1 + (s + 1) / substeps
            step(t, results[f] if s == substeps - 1 else None)
    prev = {}
    for f in range(frame_start, frame_end + 1):
        for n, q in results[f].items():
            pb = arm.pose.bones[n]
            pb.rotation_mode = 'QUATERNION'
            if n in prev and prev[n].dot(q) < 0:
                q = -q
            prev[n] = q
            pb.rotation_quaternion = q
            pb.keyframe_insert('rotation_quaternion', frame=f, group='Physics')
    log("baked springs", len(results), "frames,", len(chains), "chains")
