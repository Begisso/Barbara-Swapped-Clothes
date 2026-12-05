"""Body fit v4: Barbara's whole body on every outfit, gap-free and symmetric.

v3 problems the user saw: hips/buttocks not fitted (Mavuika), gaps between overlapping pieces (collar vs shirt),
left/right asymmetry (Zhongli), kid legs barely changed (Nahida).
  * v3 measured each chain only against triangles weighted to that chain -> the buttocks (pelvis-weighted) were
    invisible to the leg rays and below the torso's range. v4 measures against ALL outfit triangles: every axis sits
    inside the body, so the first hit is the enclosing skin / tightest layer whatever its weights.
    Leg rays pointing medially above the crotch would cross the pelvis -> dropped there; arms start below the
    shoulder (t >= 0.1), the shoulder cap belongs to the torso; the torso stops at the crotch.
  * v3 moved vertices by their bone weights -> overlapping pieces weighted differently tore apart. v4 is a pure
    SPATIAL field: membership torso / leg / arm from position only (crotch band, side of the body, inside the arm
    tube), so coincident points of different pieces move identically. The field fades out at the neckline, ankles
    and wrists, where the outfit meets Barbara's neck, shoes and hands.
  * Hard valid/loose thresholds flipped bins on one side only -> soft weights; Barbara's target and every Delta
    are mirror-averaged (left = right leg/arm, torso symmetric about the midline).
Hands: as v3 (palm region scaled to Barbara's palm, fingers to her finger thickness), membership spatial."""
import math
import re
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from bodyfit3 import (CHAINS, CORE, FINGERS, PALM_R, _frame, _shift, median3, fill, smooth, bilinear,
                      hand_frames, hand_bone_map, hand_measure, hand_factors, tab_json, tab_np, kind)

NT, NA = 64, 72
TR = {'torso': (None, 1.0), 'leg': (-0.05, 1.0), 'arm': (0.1, 1.0)}     # torso t0 = crotch (set in frames)
QMIN = 0.6
QFULL = {'torso': 1.3, 'leg': 1.25, 'arm': 1.25}
QMAX = {'torso': 1.65, 'leg': 1.45, 'arm': 1.5}
# Delta is LOW-PASSED (gaussian, sigma in table bins: t rows, angle bins of 5 deg): the outfit takes Barbara's size and
# large-scale shape (bust volume, waist, hips, thigh/calf shape) but keeps its own small-scale form. Copying her
# Summertime chest exactly (one smooth swimsuit front, no cleavage) flattened every bust into a board ("what happened
# to front").
SIGMA = {'torso': (4.0, 4.0), 'leg': (2.0, 2.5), 'arm': (3.0, 4.0)}
REL_FULL, REL_ZERO = 1.35, 2.0          # (v3 style, no longer used for the fade)
# layers outside the body follow it fully up to GAP_FULL from the body surface, fading out by GAP_ZERO. A relative
# fade (r/D) let rigid pieces a few cm off the chest (Cyno's gold collar) lag behind the skin -> see-through gaps.
GAP_FULL, GAP_ZERO = 0.06, 0.20
END_FADE = {'torso': (0.84, 0.97), 'leg': (0.86, 0.98), 'arm': (0.9, 1.02)}
SKIP_MAT = re.compile(r'eff_|effect|glass', re.I)


def frames(BJ, z_crotch, torso_off=None):
    """torso_off: (NT,) forward shift of the torso centre line per table row. The spine joints run only ~1.6 cm in
    front of the back at the waist (10 cm behind the front), so rays/radii at the back were tiny and a suit edge 1.6 cm
    off the skin already counted as 'loose' -> creases at the small of the back (Mavuika). The shifted centre line
    goes through the middle of Barbara's torso cross-sections."""
    J = {k: np.asarray(v, float) for k, v in BJ.items()}
    hip = (J['Bip001 L Thigh'] + J['Bip001 R Thigh']) / 2
    neck = J['Bip001 Neck']
    t0 = (z_crotch - hip[2]) / (neck[2] - hip[2])
    _T0[0] = t0
    F = {'torso': _frame(hip, neck, t0, TR['torso'][1])}
    if torso_off is not None:
        F['torso']['off'] = np.asarray(torso_off, float)
    for s in 'LR':
        F[f'{s} leg'] = _frame(J[f'Bip001 {s} Thigh'], J[f'Bip001 {s} Foot'], *TR['leg'])
        F[f'{s} arm'] = _frame(J[f'Bip001 {s} UpperArm'], J[f'Bip001 {s} Hand'], *TR['arm'])
    for c, fr in F.items():
        fr['side'] = 1.0 if c.startswith('L') else (-1.0 if c.startswith('R') else 0.0)
    return F


def _off_at(fr, t):
    off = fr.get('off')
    if off is None:
        return np.zeros_like(t)
    tg = fr['t0'] + (np.arange(NT) + 0.5) / NT * (fr['t1'] - fr['t0'])
    return np.interp(t, tg, off)


def cyl(P, fr):
    """(t, angle, r, radial vector) about the (possibly forward-shifted) chain centre line."""
    d = P - fr['a']
    x = d @ fr['u']
    t = x / fr['L']
    rad = d - np.outer(x, fr['u']) - np.outer(_off_at(fr, t), fr['f'])
    r = np.linalg.norm(rad, axis=1)
    ang = np.arctan2(rad @ fr['s'], rad @ fr['f'])
    return t, ang, r, rad


def torso_centre_offset(R_torso, fr):
    """forward offset per row = area centroid of Barbara's torso cross-section (in the unshifted frame), smoothed."""
    th = -math.pi + (np.arange(NA) + 0.5) / NA * 2 * math.pi
    off = np.zeros(NT)
    for i in range(NT):
        r = R_torso[i]
        x, y = r * np.cos(th), r * np.sin(th)
        x2, y2 = np.roll(x, -1), np.roll(y, -1)
        cr = x * y2 - x2 * y
        A = cr.sum() / 2
        off[i] = ((x + x2) * cr).sum() / (6 * A) if abs(A) > 1e-6 else 0.0
    k = np.ones(9) / 9
    off = np.convolve(np.pad(off, 4, mode='edge'), k, mode='valid')
    return np.clip(off, -0.01, 0.06)


def mirror(t):
    return t[:, ::-1]


def _world(o, rig_loc):
    me = o.data
    n = len(me.vertices)
    co = np.empty(n * 3)
    me.vertices.foreach_get('co', co)
    co = co.reshape(n, 3)
    mw = np.array(o.matrix_world)
    return co, co @ mw[:3, :3].T + mw[:3, 3] - rig_loc, mw


def build_bvh(objs, rig_loc):
    V, T, nv = [], [], 0
    for o in objs:
        me = o.data
        if not len(me.vertices):
            continue
        _, P, _ = _world(o, rig_loc)
        me.calc_loop_triangles()
        m = len(me.loop_triangles)
        if not m:
            continue
        tv = np.empty(m * 3, dtype=np.int64)
        me.loop_triangles.foreach_get('vertices', tv)
        tv = tv.reshape(m, 3)
        mi = np.empty(m, dtype=np.int64)
        me.loop_triangles.foreach_get('material_index', mi)
        bad = np.array([bool(s.material and SKIP_MAT.search(s.material.name)) for s in o.material_slots] or [False])
        tv = tv[~bad[np.clip(mi, 0, len(bad) - 1)]]
        V.append(P)
        T.append(tv + nv)
        nv += len(P)
    if not V:
        return None
    V = np.vstack(V)
    T = np.vstack(T)
    return BVHTree.FromPolygons([Vector(v) for v in V], T.tolist(), all_triangles=True)


def measure(objs, rig_loc, F, z_crotch):
    """{chain: (NT, NA) first-hit radius (NaN = no hit / not measurable)} against ALL outfit triangles."""
    bvh = build_bvh(objs, rig_loc)
    out = {}
    for c in CHAINS:
        fr = F[c]
        tab = np.full((NT, NA), np.nan)
        if bvh is None:
            out[c] = tab
            continue
        for i in range(NT):
            t = fr['t0'] + (i + 0.5) / NT * (fr['t1'] - fr['t0'])
            o = fr['a'] + t * fr['L'] * fr['u'] + (fr['off'][i] if 'off' in fr else 0.0) * fr['f']
            org = Vector(o)
            for j in range(NA):
                th = -math.pi + (j + 0.5) / NA * 2 * math.pi
                d = math.cos(th) * fr['f'] + math.sin(th) * fr['s']
                # leg rays toward the body's midline above the crotch would cross the pelvis
                if kind(c) == 'leg' and o[2] > z_crotch - 0.01 and d[0] * fr['side'] < -0.5:
                    continue
                hit = bvh.ray_cast(org, Vector(d), 0.6)
                if hit[0] is not None:
                    tab[i, j] = hit[3]
        out[c] = tab
    return out


TYPE_Q = 1.0      # set per outfit: refitted kid/boy bodies come out thicker than the body/cloth threshold
CMAX = 1.1        # the donor's hidden body is assumed at most 10 % larger than Barbara's


BUST_T = (0.45, 0.88)    # torso rows (hip joints = 0, neck = 1) that hold the bust
BUST_ANG = 75.0          # degrees either side of the front
BUST_Q = (2.0, 2.6)      # QFULL, QMAX there
BUST_SIG = (1.5, 1.5)    # low-pass of the bust correction (rows, 5-degree bins)
_T0 = [None]             # torso table's t at row 0 edge (crotch), set by frames()


def _bust_zone():
    if _T0[0] is None:
        return None
    t = _T0[0] + (np.arange(NT) + 0.5) / NT * (TR['torso'][1] - _T0[0])
    th = np.degrees(-np.pi + (np.arange(NA) + 0.5) / NA * 2 * np.pi)
    return np.outer((t >= BUST_T[0]) & (t <= BUST_T[1]), np.abs(th) <= BUST_ANG)


def _w(q, k):
    qf, qm = QFULL[k] * TYPE_Q, QMAX[k] * TYPE_Q
    if k == 'torso':
        # the innermost surface in front of the chest is her bust, however far out: counted as loose cloth beyond
        # 1.65 x Barbara's radius, the biggest busts were the ones left untouched (Lauma, Nefer: "boob size too big",
        # "inconsistency for big booba characters")
        z = _bust_zone()
        if z is not None:
            qf = np.where(z, BUST_Q[0] * TYPE_Q, qf)
            qm = np.where(z, BUST_Q[1] * TYPE_Q, qm)
    lo = np.clip((q - QMIN) / 0.15, 0, 1)
    hi = np.clip((qm - q) / (qm - qf), 0, 1)
    return np.where(np.isfinite(q), lo * hi, 0.0)


def gauss(t, sig_t, sig_a):
    """separable gaussian: axis 0 clamped (t), axis 1 circular (angle)."""
    def kern(s):
        r = int(np.ceil(3 * s))
        x = np.arange(-r, r + 1)
        k = np.exp(-0.5 * (x / s) ** 2)
        return x, k / k.sum()
    x, k = kern(sig_a)
    out = sum(w * np.roll(t, -int(d), axis=1) for d, w in zip(x, k))
    x, k = kern(sig_t)
    out = sum(w * _shift(out, -int(d), 0) for d, w in zip(x, k))
    return out


def symmetric_ref(R):
    """Barbara's target, mirror-averaged (torso about the midline, left leg/arm = right leg/arm)."""
    S = {'torso': (R['torso'] + mirror(R['torso'])) / 2}
    for k in ('leg', 'arm'):
        a = (R[f'L {k}'] + mirror(R[f'R {k}'])) / 2
        S[f'L {k}'], S[f'R {k}'] = a, mirror(a)
    return S


def _plan_one(Draw, R, k):
    Dm = median3(Draw)
    with np.errstate(all='ignore'):
        q = Dm / R
    w = _w(q, k)
    core = (w > 0.99) & np.isfinite(q)
    c = float(np.median(q[core])) if core.sum() >= 40 else 1.0
    c = min(max(c, 0.9), CMAX)
    Dp = np.where(w > 0, w * np.nan_to_num(Dm, nan=0.0) + (1 - w) * R * c, R * c)
    return Dp, w, c




SYM_TOL = 0.08     # left/right plans are averaged only where they agree within 8 % of Barbara's radius


def _sym(A, B, R):
    """A = own plan, B = the other side's plan mirrored onto this side. Averaged where both describe the same body
    (symmetric result, no measurement noise); kept where they differ - a sleeve, gauntlet or cape on one side only
    otherwise pulled the bare side off Barbara's surface ("body asymmetry")."""
    agree = np.abs(A - B) < SYM_TOL * R
    return np.where(agree, (A + B) / 2, A)


def plans(D, R):
    """D: measured {chain: table}; R: symmetric Barbara {chain: table}. Returns {chain: (Dp, Delta)}, stats."""
    P, st = {}, {}
    sig = lambda k: SIGMA[k]
    Dp, w, c = _plan_one(D['torso'], R['torso'], 'torso')
    Dp = smooth(_sym(Dp, mirror(Dp), R['torso']), 1)
    Dl = gauss(R['torso'] - Dp, *sig('torso'))
    z = _bust_zone()
    if z is not None:
        # a bust is about as big as the low-pass (2.5 cm x 20 deg): it took only half of a big bust's excess away
        # (Yelan, Nefer, Lauma stayed far bigger than Barbara). In the bust zone the finer-filtered correction is used
        # wherever it shrinks more; a soft zone edge, never grows anything
        zw = np.clip(gauss(z.astype(float), 2.0, 2.0) * 1.5, 0.0, 1.0)
        fine = gauss(R['torso'] - Dp, *BUST_SIG)
        Dl = Dl + zw * np.minimum(fine - Dl, 0.0)
        st['bust_extra_mm'] = round(float(-(zw * np.minimum(fine - gauss(R['torso'] - Dp, *sig('torso')), 0.0)).min() * 1000), 1)
    P['torso'] = (Dp, np.clip(Dl, -0.45 * Dp, 0.6 * Dp))
    st['torso'] = dict(body=round(float(w.mean()), 3), c=round(c, 3))
    for k in ('leg', 'arm'):
        DL, wL, cL = _plan_one(D[f'L {k}'], R[f'L {k}'], k)
        DR, wR, cR = _plan_one(D[f'R {k}'], R[f'R {k}'], k)
        for side, own, other in (('L', DL, mirror(DR)), ('R', DR, mirror(DL))):
            Dp = smooth(_sym(own, other, R[f'{side} {k}']), 1)
            Dl = gauss(R[f'{side} {k}'] - Dp, *sig(k))
            P[f'{side} {k}'] = (Dp, np.clip(Dl, -0.45 * Dp, 0.6 * Dp))
        st[k] = dict(body=round(float((wL.mean() + wR.mean()) / 2), 3), c=round((cL + cR) / 2, 3))
    return P, st


def _smoothstep(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


M_OVERRIDE = None      # memberships to use instead of the per-point ones (spatially smoothed, see apply_fit)
RETURN_M = False
LAST_M = {}


def field(P, F, PL, z_crotch, HF=None, K=None, WH=None, hkeys=None):
    """Displacement (n, 3) for rig-relative points P (pure function of position, plus hand weights for fingers)."""
    n = len(P)
    disp = np.zeros((n, 3))
    # membership: legs below the crotch band, L/R by side, arms inside their tube, torso = the rest
    s_leg = 1 - _smoothstep(P[:, 2], z_crotch - 0.04, z_crotch + 0.04)
    side = np.clip(0.5 + P[:, 0] / 0.03, 0, 1)
    geo = {}
    for c in CHAINS:
        fr = F[c]
        t, ang, r, rad = cyl(P, fr)
        Dp, Dl = PL[c]
        Dv = bilinear(Dp, t, ang, fr)
        geo[c] = (t, ang, r, rad, Dv, bilinear(Dl, t, ang, fr))
    m = {}
    for s_, sign in (('L', 1), ('R', 0)):
        t, ang, r, rad, Dv, _ = geo[f'{s_} arm']
        rel = r / np.maximum(Dv, 1e-4)
        m[f'{s_} arm'] = _smoothstep(t, 0.06, 0.16) * (1 - _smoothstep(rel, 1.9, 2.7)) * (1 - s_leg)
        m[f'{s_} leg'] = s_leg * (side if sign else 1 - side)
    m['torso'] = np.clip(1 - s_leg - m['L arm'] - m['R arm'], 0, 1)
    if M_OVERRIDE is not None:
        m = M_OVERRIDE
    for c in CHAINS:
        t, ang, r, rad, Dv, dl = geo[c]
        rel = r / np.maximum(Dv, 1e-4)
        fo = np.clip((GAP_ZERO - (r - Dv)) / (GAP_ZERO - GAP_FULL), 0, 1)
        a, b = END_FADE[kind(c)]
        tf = 1 - _smoothstep(t, a, b)
        d = dl * np.minimum(rel, 1.0) * fo * tf * m[c]
        disp += d[:, None] * (rad / np.maximum(r, 1e-6)[:, None])
    if RETURN_M:
        LAST_M.clear()
        LAST_M.update(m)
    if K:
        hidx = {b: i for i, b in enumerate(hkeys)}
        for hb, k in K.items():
            fr = HF[hb]
            if not fr['palm']:
                continue
            side_ = hb.split()[1]
            d = P - fr['a']
            x = d @ fr['u']
            t = x / fr['L']
            rr = np.linalg.norm(d - np.outer(x, fr['u']), axis=1)
            grp = [hidx[b] for b in hkeys if b.split()[1] == side_]
            wg = WH[:, grp].sum(1)
            near = np.maximum(np.clip(wg / 0.3, 0, 1), 1 - _smoothstep(rr, 0.04, 0.06))
            pf = ((1 - _smoothstep(t, 0.85, 1.05)) * _smoothstep(t, -0.35, -0.1)
                  * (1 - _smoothstep(rr, PALM_R, PALM_R + 0.03)) * near)
            cw, cn = d @ fr['w'] - k['cw'], d @ fr['n'] - k['cn']
            dd = (np.outer((k['kw'] - 1) * cw + (k['bw'] - k['cw']), fr['w'])
                  + np.outer((k['kn'] - 1) * cn + (k['bn'] - k['cn']), fr['n']))
            disp += pf[:, None] * dd
        for b, k in K.items():
            fr = HF[b]
            if fr['palm']:
                continue
            g = WH[:, hidx[b]]
            sel = np.nonzero(g > 0)[0]
            if not len(sel):
                continue
            d = P[sel] - fr['a']
            x = d @ fr['u']
            hb = f"Bip001 {b.split()[1]} Hand"
            gg = g[sel]
            if hb in K and not b.split('Finger')[1].startswith('0'):
                th = (P[sel] - HF[hb]['a']) @ HF[hb]['u'] / HF[hb]['L']
                gg = gg * _smoothstep(th, 0.85, 1.05)
            disp[sel] += gg[:, None] * ((k['k'] - 1) * (d - np.outer(x, fr['u'])))
            if 'kl' in k:          # fingertip reach (finger_lengths in build_lineup): along the segment, from its joint
                disp[sel] += g[sel][:, None] * np.outer((k['kl'] - 1) * np.maximum(x, 0.0), fr['u'])
    return disp


CELL = 0.02          # 3-D smoothing of the body displacement (normalized convolution, ~2.5 cm sigma): layers lying on
BLUR_PASSES = 3      # top of each other (Kaeya's shoulder armour on his deltoid, collars, belts) move together even
                     # where the chain membership changes between them -> no skin poking through clothes


def _blur3(a, passes):
    for _ in range(passes):
        for ax in range(3):
            lo = np.concatenate([a.take([0], axis=ax), a.take(range(a.shape[ax] - 1), axis=ax)], axis=ax)
            hi = np.concatenate([a.take(range(1, a.shape[ax]), axis=ax), a.take([a.shape[ax] - 1], axis=ax)], axis=ax)
            a = (lo + 2 * a + hi) / 4
    return a


def smooth_disp(P, D):
    """normalized-convolution smoothing of per-point displacements D (n,3) at points P (n,3) on a voxel grid."""
    lo = P.min(0) - 3 * CELL
    idx = np.floor((P - lo) / CELL).astype(int)
    shape = tuple(idx.max(0) + 4)
    S = np.zeros(shape + (3,))
    C = np.zeros(shape)
    np.add.at(S, (idx[:, 0], idx[:, 1], idx[:, 2]), D)
    np.add.at(C, (idx[:, 0], idx[:, 1], idx[:, 2]), 1.0)
    S = _blur3(S, BLUR_PASSES)
    C = _blur3(C, BLUR_PASSES)
    f = (P - lo) / CELL - 0.5
    i0 = np.clip(np.floor(f).astype(int), 0, np.array(shape) - 2)
    w = np.clip(f - i0, 0, 1)
    out = np.zeros_like(D)
    cnt = np.zeros(len(P))
    for dx in (0, 1):
        for dy in (0, 1):
            for dz in (0, 1):
                ww = ((w[:, 0] if dx else 1 - w[:, 0]) * (w[:, 1] if dy else 1 - w[:, 1])
                      * (w[:, 2] if dz else 1 - w[:, 2]))
                ii = (i0[:, 0] + dx, i0[:, 1] + dy, i0[:, 2] + dz)
                out += ww[:, None] * S[ii]
                cnt += ww * C[ii]
    return out / np.maximum(cnt, 1e-9)[:, None]


def apply_fit(objs, rig_loc, parents, F, PL, z_crotch, HF=None, K=None):
    """Move every outfit vertex (and shape key) by the spatial field. Returns stats."""
    hmap = hand_bone_map(parents, HF) if HF else {}
    hkeys = sorted(HF) if HF else []
    moved, maxd = 0, 0.0
    global M_OVERRIDE, RETURN_M
    data = []
    for o in objs:
        if len(o.data.vertices) == 0:
            continue
        co, P, mw = _world(o, rig_loc)
        RETURN_M = True
        field(P, F, PL, z_crotch)                          # per-point chain memberships
        RETURN_M = False
        WH = None
        if K:
            from bodyfit3 import _weights
            WH, _ = _weights(o, hmap, hkeys)
        data.append((o, co, P, mw, {c: v.copy() for c, v in LAST_M.items()}, WH))
    if not data:
        return {'fitted': 0, 'max_disp_mm': 0.0}
    # membership is smoothed in 3-D across all outfit pieces (scalar fields: no cancellation on thin limbs), so layers
    # lying on each other (shoulder armour on the deltoid, collars, belts) get the same chain mix and move together
    allP = np.vstack([d[2] for d in data])
    ms = {c: smooth_disp(allP, np.concatenate([d[4][c] for d in data])[:, None].repeat(3, 1))[:, 0] for c in CHAINS}
    k0 = 0
    for o, co, P, mw, _, WH in data:
        me = o.data
        n = len(P)
        M_OVERRIDE = {c: ms[c][k0:k0 + n] for c in CHAINS}
        mloc = M_OVERRIDE
        disp = field(P, F, PL, z_crotch, HF, K, WH, hkeys)
        M_OVERRIDE = None
        k0 += n
        if LOOSE_ITERS:
            # loose layers (coats, capes, tails, skirts off the body) take the displacement smoothed ALONG THE GARMENT:
            # the field pushes every point by its own body cell (5 deg x 1.3 cm), which printed a ripple into
            # everything hanging free ("outfits are still wavey. Like... all of them"). Layers on the body keep the
            # exact field (her shape); the blend follows the gap to the body; hands keep their own fit.
            gapc = np.full(n, np.inf)
            mb = np.zeros(n)
            for c in CHAINS:
                t, ang, r, rad = cyl(P, F[c])
                g = r - bilinear(PL[c][0], t, ang, F[c])
                take = mloc[c] > mb
                mb[take] = mloc[c][take]
                gapc[take] = g[take]
            wl = _smoothstep(gapc, LOOSE_GAP[0], LOOSE_GAP[1])
            if WH is not None:
                wl = wl * (1 - np.clip(WH.sum(1) / 0.3, 0, 1))
            if (wl > 0).any():
                ds = _smooth_field(me, disp, LOOSE_ITERS)
                disp = disp * (1 - wl)[:, None] + ds * wl[:, None]
        # pieces lying ON the body (any chain) -> skinfix may look for skin on the Hair/Dress atlases only there
        # (Ororon's thighs are on the hair atlas; gold cape trims nearby in colour are not on the body)
        onbody = np.zeros(n, bool)
        for c in CHAINS:
            t, ang, r, rad = cyl(P, F[c])
            gap = r - bilinear(PL[c][0], t, ang, F[c])
            onbody |= (mloc[c] > 0.3) & (gap > -0.03) & (gap < 0.012)
        ab = me.attributes.get('bb_onbody') or me.attributes.new('bb_onbody', 'BOOLEAN', 'POINT')
        ab.data.foreach_set('value', onbody.tolist())
        n0 = _vnormals(me)
        cn0 = _cnormals(me)
        dlen = np.linalg.norm(disp, axis=1)
        mv = dlen > 1e-6
        inv = np.linalg.inv(mw[:3, :3])
        total = np.zeros((n, 3))
        if mv.any():
            total[mv] = disp[mv] @ inv.T
        co2 = co + total
        mv = np.linalg.norm(total, axis=1) > 1e-7
        if not mv.any():
            continue
        me.vertices.foreach_set('co', co2.ravel())
        if me.shape_keys:
            for kb in me.shape_keys.key_blocks:
                kc = np.empty(n * 3)
                kb.data.foreach_get('co', kc)
                kc = kc.reshape(n, 3) + total
                kb.data.foreach_set('co', kc.ravel())
        me.update()
        # stored (custom) normals carry the old shape's shading (old bust/abs shadows): rotate each by the change of
        # its vertex's geometric normal; on the relaxed men's layers use the new smooth normal outright
        n1 = _vnormals(me)
        if cn0 is not None:
            vi = np.empty(len(me.loops), dtype=np.int64)
            me.loops.foreach_get('vertex_index', vi)
            # (never replace them by geometric normals: GI meshes have sculpted muscles that the artists' smooth
            # stored normals hide - resetting them made Alhaitham's abs appear)
            # rotation from SMOOTHED normal fields: only the large-scale reshaping rotates them (raw geometric normals
            # carry the sculpted bumps, which would be baked into the stored normals)
            n0s = _smooth_vec(me, n0, 30)
            n1s = _smooth_vec(me, n1, 30)
            new = _rotate(cn0, n0s[vi], n1s[vi])
            new /= np.maximum(np.linalg.norm(new, axis=1, keepdims=True), 1e-9)
            me.normals_split_custom_set(new.tolist())
            me.update()
        moved += int(mv.sum())
        maxd = max(maxd, float(np.linalg.norm(total @ mw[:3, :3].T, axis=1).max()))
    return {'fitted': moved, 'max_disp_mm': round(maxd * 1000, 1)}


def _vnormals(me):
    v = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get('normal', v)
    return v.reshape(-1, 3)


def _cnormals(me):
    if not me.has_custom_normals:
        return None
    c = np.empty(len(me.loops) * 3)
    me.corner_normals.foreach_get('vector', c)
    return c.reshape(-1, 3)


def _smooth_vec(me, v, iters):
    ne = len(me.edges)
    ev = np.empty(ne * 2, dtype=np.int64)
    me.edges.foreach_get('vertices', ev)
    ev = ev.reshape(ne, 2)
    deg = np.zeros(len(v))
    np.add.at(deg, ev[:, 0], 1)
    np.add.at(deg, ev[:, 1], 1)
    v = v.copy()
    for _ in range(iters):
        acc = np.zeros_like(v)
        np.add.at(acc, ev[:, 0], v[ev[:, 1]])
        np.add.at(acc, ev[:, 1], v[ev[:, 0]])
        v = 0.5 * v + 0.5 * acc / np.maximum(deg, 1)[:, None]
    return v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-9)


LOOSE_GAP = (0.008, 0.025)   # gap to the body over which a layer goes from 'on the body' to 'loose'
LOOSE_ITERS = 40             # Jacobi steps of the along-the-garment smoothing of the loose layers' displacement


def _smooth_field(me, v, iters):
    """Jacobi smoothing of a per-vertex vector field along mesh edges (not normalized)."""
    ne = len(me.edges)
    ev = np.empty(ne * 2, dtype=np.int64)
    me.edges.foreach_get('vertices', ev)
    ev = ev.reshape(ne, 2)
    deg = np.zeros(len(v))
    np.add.at(deg, ev[:, 0], 1)
    np.add.at(deg, ev[:, 1], 1)
    v = v.copy()
    has = deg > 0
    for _ in range(iters):
        acc = np.zeros_like(v)
        np.add.at(acc, ev[:, 0], v[ev[:, 1]])
        np.add.at(acc, ev[:, 1], v[ev[:, 0]])
        v[has] = 0.5 * v[has] + 0.5 * acc[has] / deg[has][:, None]
    return v


def _rotate(v, a, b):
    """rotate vectors v by the rotation taking unit a to unit b (row-wise, Rodrigues)."""
    k = np.cross(a, b)
    s = np.linalg.norm(k, axis=1)
    c = np.clip((a * b).sum(1), -1, 1)
    out = v.copy()
    m = s > 1e-6
    kh = k[m] / s[m][:, None]
    vv = v[m]
    out[m] = (vv * c[m][:, None] + np.cross(kh, vv) * s[m][:, None]
              + kh * (kh * vv).sum(1)[:, None] * (1 - c[m])[:, None])
    return out




def _smooth_scalar(me, s, mask, iters=200, lam=0.5):
    """Jacobi smoothing of a per-vertex scalar along mesh edges; only masked, non-open-edge vertices change."""
    ne = len(me.edges)
    ev = np.empty(ne * 2, dtype=np.int64)
    me.edges.foreach_get('vertices', ev)
    ev = ev.reshape(ne, 2)
    use = np.zeros(ne, dtype=np.int64)
    lp = np.empty(len(me.loops), dtype=np.int64)
    me.loops.foreach_get('edge_index', lp)
    np.add.at(use, lp, 1)
    pinned = np.zeros(len(s), bool)
    pinned[ev[use == 1].ravel()] = True
    mov = mask & ~pinned
    s = s.copy()
    if not mov.any():
        return s
    deg = np.zeros(len(s))
    np.add.at(deg, ev[:, 0], 1)
    np.add.at(deg, ev[:, 1], 1)
    for _ in range(iters):
        acc = np.zeros(len(s))
        np.add.at(acc, ev[:, 0], s[ev[:, 1]])
        np.add.at(acc, ev[:, 1], s[ev[:, 0]])
        avg = acc / np.maximum(deg, 1)
        s[mov] += lam * (avg[mov] - s[mov])
    return s


def _relax(me, co, mask, iters=10, lam=0.5):
    """Laplacian smoothing of the masked vertices along mesh edges; open-edge vertices stay pinned."""
    ne = len(me.edges)
    ev = np.empty(ne * 2, dtype=np.int64)
    me.edges.foreach_get('vertices', ev)
    ev = ev.reshape(ne, 2)
    # open edges: used by exactly one face
    use = np.zeros(ne, dtype=np.int64)
    lp = np.empty(len(me.loops), dtype=np.int64)
    me.loops.foreach_get('edge_index', lp)
    np.add.at(use, lp, 1)
    pinned = np.zeros(len(co), bool)
    pinned[ev[use == 1].ravel()] = True
    mov = mask & ~pinned
    if not mov.any():
        return co
    co = co.copy()
    deg = np.zeros(len(co))
    np.add.at(deg, ev[:, 0], 1)
    np.add.at(deg, ev[:, 1], 1)
    # Taubin lambda/mu smoothing: removes bumps without shrinking the surface
    for it in range(2 * iters):
        acc = np.zeros_like(co)
        np.add.at(acc, ev[:, 0], co[ev[:, 1]])
        np.add.at(acc, ev[:, 1], co[ev[:, 0]])
        avg = acc / np.maximum(deg, 1)[:, None]
        f = lam if it % 2 == 0 else -(lam + 0.03)
        co[mov] += f * (avg[mov] - co[mov])
    return co


def deviation(Draw, R, c_name):
    """median / p90 |D/R - 1| over bins that are body (soft weight > 0.5)."""
    Dm = median3(Draw)
    with np.errstate(all='ignore'):
        q = Dm / R
    m = _w(q, kind(c_name)) > 0.5
    if m.sum() < 20:
        return None
    # large-scale deviation (what the low-passed fit targets): compare smoothed D and R
    k = kind(c_name)
    with np.errstate(all='ignore'):
        qs = gauss(np.where(np.isfinite(Dm), Dm, R), *SIGMA[k]) / gauss(R, *SIGMA[k])
    e = np.abs(qs[m] - 1)
    return (round(float(np.median(e)), 3), round(float(np.percentile(e, 90)), 3), int(m.sum()))


def crotch_z(objs, rig_loc, BJ):
    """Height of the crotch: first hit of a ray cast upward between the legs."""
    bvh = build_bvh(objs, rig_loc)
    J = {k: np.asarray(v, float) for k, v in BJ.items()}
    hip = (J['Bip001 L Thigh'] + J['Bip001 R Thigh']) / 2
    hits = []
    for dy in (-0.02, -0.01, 0.0, 0.01, 0.02):
        o = Vector((hip[0], hip[1] + dy, hip[2] - 0.3))
        h = bvh.ray_cast(o, Vector((0, 0, 1)), 0.4)
        if h[0] is not None:
            hits.append(h[0].z)
    return float(np.median(hits)) if hits else float(hip[2] - 0.07)
