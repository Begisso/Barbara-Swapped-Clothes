"""Body fit v3: the WHOLE body of every outfit becomes Barbara's (bust, stomach, hips, legs, arms, hands).

v2 measured low-percentile radii in coarse bins and, where an outfit's body looked "too big" for its type, assumed
loose clothing and used a type prior instead, so big busts / thick thighs were only partly corrected (Varesa, Yelan).

v3 measures the BODY SURFACE itself: per chain (torso, each leg, each arm) a straight axis on Barbara's skeleton and a
fine grid of rays (NT along x NA around) cast outward from the axis against that chain's own triangles. The first hit
is the innermost surface = skin, or the tightest garment where the body under clothes was deleted.
  R = the same measurement on Barbara Summertime (her Default / the Girl body where her sleeves hide her arms).
  D = this outfit's first hits. Where D/R is outside [QMIN, QMAX] it is not body (a ray through a gap, puffy
      sleeves, wide trousers): there D = R x the outfit's own thinness factor (no change).
  Every vertex weighted to a chain moves along its radial direction by (R - D) * min(r/D, 1) * fade(r/D):
  the first layer lands exactly on Barbara's surface, layers outside keep their distance, loose cloth far from the body
  (capes, skirt hems, big sleeves) fades out. Extra bones (skirts, coat tails, sleeve bones) follow their nearest core
  ancestor's chain, so waistbands and skirts move together.
Hands: palm width/thickness (anisotropic) and each finger segment's thickness scaled to Barbara's bare hands."""
import math
import re
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

NT, NA = 64, 72
CORE = {
    'torso': ('Bip001 Pelvis', 'Bip001 Spine', 'Bip001 Spine1', 'Bip001 Spine2', 'Bip001 L Clavicle', 'Bip001 R Clavicle'),
    'L leg': ('Bip001 L Thigh', 'Bip001 L Calf'),
    'R leg': ('Bip001 R Thigh', 'Bip001 R Calf'),
    'L arm': ('Bip001 L UpperArm', 'Bip001 L Forearm'),
    'R arm': ('Bip001 R UpperArm', 'Bip001 R Forearm'),
}
CHAINS = list(CORE)
STOP = {'Bip001 Neck', 'Bip001 Head', 'Bip001 L Hand', 'Bip001 R Hand', 'Bip001 L Foot', 'Bip001 R Foot'}
TRANGE = {'torso': (-0.2, 1.02), 'leg': (-0.1, 1.0), 'arm': (-0.08, 1.0)}
QMIN = 0.6
QMAX = {'torso': 1.5, 'leg': 1.35, 'arm': 1.4}
REL_FULL, REL_ZERO = 1.35, 2.0
SKIP_MAT = re.compile(r'eff_|effect|glass', re.I)     # NOT 'hair': stockings/legs are often on the hair atlas
PALM_R = 0.075
FINGERS = (('0', '01', '02'), ('1', '11', '12'), ('2', '21', '22'), ('3', '31', '32'), ('4', '41', '42'))


def kind(c):
    return c.split()[-1]


# ------------------------------------------------------------------ frames
def _frame(a, b, t0, t1):
    a, b = np.asarray(a, float), np.asarray(b, float)
    L = float(np.linalg.norm(b - a))
    u = (b - a) / L
    f = np.array([0.0, -1.0, 0.0])
    f = f - u * f.dot(u)
    if np.linalg.norm(f) < 1e-4:
        f = np.array([0.0, 0.0, 1.0]) - u * u[2]
    f /= np.linalg.norm(f)
    s = np.cross(u, f)
    return dict(a=a, u=u, f=f, s=s, L=L, t0=t0, t1=t1)


def chain_frames(BJ):
    J = {k: np.asarray(v, float) for k, v in BJ.items()}
    hip = (J['Bip001 L Thigh'] + J['Bip001 R Thigh']) / 2
    F = {'torso': _frame(hip, J['Bip001 Neck'], *TRANGE['torso'])}
    for s in 'LR':
        F[f'{s} leg'] = _frame(J[f'Bip001 {s} Thigh'], J[f'Bip001 {s} Foot'], *TRANGE['leg'])
        F[f'{s} arm'] = _frame(J[f'Bip001 {s} UpperArm'], J[f'Bip001 {s} Hand'], *TRANGE['arm'])
    return F


def cyl(P, fr):
    d = P - fr['a']
    x = d @ fr['u']
    t = x / fr['L']
    rad = d - np.outer(x, fr['u'])
    r = np.linalg.norm(rad, axis=1)
    ang = np.arctan2(rad @ fr['s'], rad @ fr['f'])
    return t, ang, r, rad


def bone_chain_map(parents):
    """bone -> chain (core bone itself, or the core ancestor of twist / skirt / coat / sleeve bones)."""
    core = {b: c for c, bs in CORE.items() for b in bs}
    out = {}
    for b in parents:
        n = b
        while n is not None and n not in core and n not in STOP:
            n = parents.get(n)
        out[b] = core.get(n) if n is not None else None
    return out


# ------------------------------------------------------------------ per-vertex weights
def _weights(o, gmap, keys):
    """(n, len(keys)) weight fractions per key (gmap: group name -> key), and the total weight per vertex."""
    me = o.data
    n = len(me.vertices)
    kidx = {k: i for i, k in enumerate(keys)}
    gi = {g.index: kidx.get(gmap.get(g.name)) for g in o.vertex_groups}
    W = np.zeros((n, len(keys)))
    tot = np.zeros(n)
    for v in me.vertices:
        for g in v.groups:
            w = g.weight
            if w <= 0:
                continue
            tot[v.index] += w
            k = gi.get(g.group)
            if k is not None:
                W[v.index, k] += w
    with np.errstate(all='ignore'):
        W = np.where(tot[:, None] > 0, W / np.maximum(tot, 1e-9)[:, None], 0.0)
    return W, tot


def _world(o, rig_loc):
    me = o.data
    n = len(me.vertices)
    co = np.empty(n * 3)
    me.vertices.foreach_get('co', co)
    co = co.reshape(n, 3)
    mw = np.array(o.matrix_world)
    return co, co @ mw[:3, :3].T + mw[:3, 3] - rig_loc, mw


# ------------------------------------------------------------------ table helpers (axis 0 = t, clamped; axis 1 = angle, circular)
def _shift(t, di, dj):
    out = np.roll(t, dj, axis=1)
    if di > 0:
        out = np.vstack([np.repeat(out[:1], di, 0), out[:-di]])
    elif di < 0:
        out = np.vstack([out[-di:], np.repeat(out[-1:], -di, 0)])
    return out


def median3(t):
    st = np.stack([_shift(t, di, dj) for di in (-1, 0, 1) for dj in (-1, 0, 1)])
    with np.errstate(all='ignore'):
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            m = np.nanmedian(st, 0)
            cnt = np.isfinite(st).sum(0)
    return np.where(cnt >= 4, m, np.nan)


def fill(t):
    t = t.copy()
    import warnings
    for _ in range(NT + NA):
        if not np.isnan(t).any():
            break
        nb = np.stack([_shift(t, 0, 1), _shift(t, 0, -1), _shift(t, 1, 0), _shift(t, -1, 0)])
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            fv = np.nanmean(nb, 0)
        t = np.where(np.isnan(t), fv, t)
    if np.isnan(t).any():
        t = np.where(np.isnan(t), 0.05, t)
    return t


def smooth(t, n=1):
    for _ in range(n):
        k = (_shift(t, 0, 1) + _shift(t, 0, -1) + 2 * t) / 4
        t = (_shift(k, 1, 0) + _shift(k, -1, 0) + 2 * k) / 4
    return t


def bilinear(tab, t, ang, fr):
    nt, na = tab.shape
    ft = np.clip((t - fr['t0']) / (fr['t1'] - fr['t0']) * nt - 0.5, 0, nt - 1)
    i0 = np.floor(ft).astype(int)
    i1 = np.minimum(i0 + 1, nt - 1)
    wt = ft - i0
    fa = (ang + math.pi) / (2 * math.pi) * na - 0.5
    j0f = np.floor(fa)
    wa = fa - j0f
    j0 = j0f.astype(int) % na
    j1 = (j0 + 1) % na
    return ((1 - wt) * (1 - wa) * tab[i0, j0] + (1 - wt) * wa * tab[i0, j1]
            + wt * (1 - wa) * tab[i1, j0] + wt * wa * tab[i1, j1])


# ------------------------------------------------------------------ measurement
def measure(objs, rig_loc, parents, F, dominant=0.5):
    """{chain: (NT, NA) first-hit radius table, NaN where no ray hit} for the given meshes (rest pose)."""
    bmap = bone_chain_map(parents)
    verts = {c: [] for c in CHAINS}
    tris = {c: [] for c in CHAINS}
    nv = {c: 0 for c in CHAINS}
    for o in objs:
        me = o.data
        if not len(me.vertices):
            continue
        _, P, _ = _world(o, rig_loc)
        W, _ = _weights(o, bmap, CHAINS)
        me.calc_loop_triangles()
        m = len(me.loop_triangles)
        if m == 0:
            continue
        tv = np.empty(m * 3, dtype=np.int64)
        me.loop_triangles.foreach_get('vertices', tv)
        tv = tv.reshape(m, 3)
        mi = np.empty(m, dtype=np.int64)
        me.loop_triangles.foreach_get('material_index', mi)
        bad = np.array([bool(s.material and SKIP_MAT.search(s.material.name)) for s in o.material_slots] or [False])
        okm = ~bad[np.clip(mi, 0, len(bad) - 1)]
        tw = W[tv].mean(1)                       # (m, C)
        for ci, c in enumerate(CHAINS):
            sel = okm & (tw[:, ci] >= dominant)
            if not sel.any():
                continue
            T = tv[sel]
            used, inv = np.unique(T.ravel(), return_inverse=True)
            verts[c].append(P[used])
            tris[c].append(inv.reshape(-1, 3) + nv[c])
            nv[c] += len(used)
    out = {}
    for c in CHAINS:
        tab = np.full((NT, NA), np.nan)
        if verts[c]:
            V = np.vstack(verts[c])
            Tr = np.vstack(tris[c])
            bvh = BVHTree.FromPolygons([Vector(v) for v in V], Tr.tolist(), all_triangles=True)
            fr = F[c]
            for i in range(NT):
                t = fr['t0'] + (i + 0.5) / NT * (fr['t1'] - fr['t0'])
                org = Vector(fr['a'] + t * fr['L'] * fr['u'])
                for j in range(NA):
                    th = -math.pi + (j + 0.5) / NA * 2 * math.pi
                    d = Vector(math.cos(th) * fr['f'] + math.sin(th) * fr['s'])
                    hit = bvh.ray_cast(org, d, 0.6)
                    if hit[0] is not None:
                        tab[i, j] = hit[3]
        out[c] = tab
    return out


def clean(tab):
    return smooth(fill(median3(tab)), 1)


# ------------------------------------------------------------------ hands
def hand_frames(J):
    J = {k: np.asarray(v, float) for k, v in J.items()}
    fr = {}
    for s in 'LR':
        p = f'Bip001 {s} '
        if p + 'Hand' not in J or p + 'Finger2' not in J:
            continue
        H = J[p + 'Hand']
        u = J[p + 'Finger2'] - H
        L = float(np.linalg.norm(u))
        u /= L
        w = J[p + 'Finger1'] - J[p + 'Finger4']
        w -= u * w.dot(u)
        w /= np.linalg.norm(w)
        fr[p + 'Hand'] = dict(a=H, u=u, L=L, w=w, n=np.cross(u, w), palm=True)
        for ch in FINGERS:
            names = [p + 'Finger' + x for x in ch]
            if not all(nm in J for nm in names):
                continue
            pts = [J[nm] for nm in names]
            for k, nm in enumerate(names):
                b = pts[k + 1] if k + 1 < len(pts) else pts[k] + (pts[k] - pts[k - 1]) * 0.8
                v = b - pts[k]
                Lk = float(np.linalg.norm(v))
                fr[nm] = dict(a=pts[k], u=v / Lk, L=Lk, palm=False)
    return fr


THUMB_ALIAS = {f'DMZ {s} {k}': f'Bip001 {s} {n}' for s in 'LR' for k, n in (('01', 'Finger0'), ('02', 'Finger01'), ('03', 'Finger02'))}


def hand_bone_map(parents, HF):
    out = {}
    for b in parents:
        if b in THUMB_ALIAS and THUMB_ALIAS[b] in HF:      # men's thumb chain (see conform.py)
            out[b] = THUMB_ALIAS[b]
            continue
        n = b
        while n is not None and n not in HF and not n.endswith(('Forearm', 'UpperArm', 'Clavicle', 'Neck', 'Spine2')):
            n = parents.get(n)
        out[b] = n if n in HF else None
    return out


def hand_measure(objs, rig_loc, parents, HF):
    """{hand bone: stats} from vertices whose dominant (>= 0.5) bone maps to it."""
    hmap = hand_bone_map(parents, HF)
    acc = {b: [] for b in HF}
    for o in objs:
        me = o.data
        if not len(me.vertices):
            continue
        _, P, _ = _world(o, rig_loc)
        vg = {g.index: g.name for g in o.vertex_groups}
        for v in me.vertices:
            if not v.groups:
                continue
            g = max(v.groups, key=lambda x: x.weight)
            if g.weight < 0.5:
                continue
            hb = hmap.get(vg.get(g.group))
            if hb:
                acc[hb].append(P[v.index])
    out = {}
    for b, pts in acc.items():
        if len(pts) < 12:
            continue
        fr = HF[b]
        d = np.array(pts) - fr['a']
        t = d @ fr['u'] / fr['L']
        if fr['palm']:
            rr = np.linalg.norm(d - np.outer(d @ fr['u'], fr['u']), axis=1)
            m = (t > 0.1) & (t < 0.9) & (rr < PALM_R)       # not bracelets / accessories on the hand bone
            if m.sum() < 12:
                continue
            cw, cn = d[m] @ fr['w'], d[m] @ fr['n']
            w5, w95 = np.percentile(cw, [5, 95])
            n5, n95 = np.percentile(cn, [5, 95])
            out[b] = dict(cnt=int(m.sum()), hw=float((w95 - w5) / 2), hn=float((n95 - n5) / 2),
                          cw=float((w95 + w5) / 2), cn=float((n95 + n5) / 2))
        else:
            m = (t > 0.1) & (t < 0.9)
            if m.sum() < 8:
                continue
            rad = d[m] - np.outer(d[m] @ fr['u'], fr['u'])
            out[b] = dict(cnt=int(m.sum()), r=float(np.median(np.linalg.norm(rad, axis=1))))
    return out


def hand_factors(Hd, Hb, lo=0.55, hi=1.25, flo=0.7):
    """per hand bone scale factors (donor -> Barbara). Men's palms are ~1.7x Barbara's after the skeleton refit."""
    K = {}
    for b, sb in Hb.items():
        sd = Hd.get(b)
        if not sd:
            continue
        if 'hw' in sb and 'hw' in sd:
            K[b] = dict(kw=float(np.clip(sb['hw'] / sd['hw'], lo, hi)), kn=float(np.clip(sb['hn'] / sd['hn'], lo, hi)),
                        cw=sd['cw'], cn=sd['cn'], bw=sb['cw'], bn=sb['cn'])
        elif 'r' in sb and 'r' in sd:
            K[b] = dict(k=float(np.clip(sb['r'] / sd['r'], flo, hi)))
    return K


# ------------------------------------------------------------------ fit
def plan(Draw, R, c_name):
    """Donor body table Dp and displacement table Delta (both (NT, NA)) for one chain."""
    Dm = median3(Draw)
    with np.errstate(all='ignore'):
        q = Dm / R
    valid = np.isfinite(q) & (q >= QMIN) & (q <= QMAX[kind(c_name)])
    core = valid & (q > 0.8) & (q < 1.25)
    c = float(np.median(q[core])) if core.sum() >= 40 else 1.0
    c = min(max(c, 0.85), 1.2)
    Dp = smooth(np.where(valid, Dm, R * c), 1)
    Delta = smooth(R - Dp, 2)
    Delta = np.clip(Delta, -0.45 * Dp, 0.6 * Dp)
    return Dp, Delta, dict(valid=round(float(valid.mean()), 3), c=round(c, 3),
                           q_med=round(float(np.median(q[valid])), 3) if valid.any() else None)


def apply_fit(objs, rig_loc, parents, F, plans, HF=None, K=None):
    """Move outfit vertices (and shape keys) so the body becomes Barbara's. plans: {chain: (Dp, Delta)}."""
    bmap = bone_chain_map(parents)
    hmap = hand_bone_map(parents, HF) if HF else {}
    hb_list = sorted(K) if K else []
    moved, maxd = 0, 0.0
    for o in objs:
        me = o.data
        n = len(me.vertices)
        if n == 0:
            continue
        co, P, mw = _world(o, rig_loc)
        W, tot = _weights(o, bmap, CHAINS)
        disp = np.zeros((n, 3))
        for ci, c in enumerate(CHAINS):
            if c not in plans:
                continue
            sel = np.nonzero(W[:, ci] > 0)[0]
            if not len(sel):
                continue
            fr = F[c]
            Dp, Delta = plans[c]
            t, ang, r, rad = cyl(P[sel], fr)
            Dv = bilinear(Dp, t, ang, fr)
            dv = bilinear(Delta, t, ang, fr)
            rel = r / np.maximum(Dv, 1e-4)
            fo = np.clip((REL_ZERO - rel) / (REL_ZERO - REL_FULL), 0, 1)
            tf = np.clip(1 - np.maximum.reduce([fr['t0'] - t, t - fr['t1'], np.zeros_like(t)]) / 0.1, 0, 1)
            d = dv * np.minimum(rel, 1.0) * fo * tf
            unit = rad / np.maximum(r, 1e-6)[:, None]
            disp[sel] += (W[sel, ci] * d)[:, None] * unit
        if hb_list:
            # palm REGION (by position along the hand axis, not by bone weight: the palm's index/pinky edges are
            # weighted to the finger bones) of the Hand + Finger1-4 group -> Barbara's palm width/thickness/centre;
            # each finger segment (thumb included) -> Barbara's finger thickness, radially about its bone.
            hkeys = sorted(HF)
            WH, _ = _weights(o, hmap, hkeys)
            hidx = {b: i for i, b in enumerate(hkeys)}
            for hb in [b for b in hb_list if HF[b]['palm']]:
                fr, k = HF[hb], K[hb]
                side = hb.split()[1]
                grp = [hidx[b] for b in hkeys if b.split()[1] == side and (b == hb or (
                    'Finger' in b and not b.split('Finger')[1].startswith('0')))]
                wg = WH[:, grp].sum(1)
                sel = np.nonzero(wg > 0)[0]
                if not len(sel):
                    continue
                d = P[sel] - fr['a']
                x = d @ fr['u']
                t = x / fr['L']
                rr = np.linalg.norm(d - np.outer(x, fr['u']), axis=1)
                pf = (np.clip((1.05 - t) / 0.2, 0, 1) * np.clip(1 - np.maximum(-0.1 - t, 0) / 0.25, 0, 1)
                      * np.clip((PALM_R + 0.03 - rr) / 0.03, 0, 1))
                cw, cn = d @ fr['w'] - k['cw'], d @ fr['n'] - k['cn']
                dd = (np.outer((k['kw'] - 1) * cw + (k['bw'] - k['cw']), fr['w'])
                      + np.outer((k['kn'] - 1) * cn + (k['bn'] - k['cn']), fr['n']))
                disp[sel] += (wg[sel] * pf)[:, None] * dd
            for b in hb_list:
                fr, k = HF[b], K[b]
                if fr['palm']:
                    continue
                hi = hidx[b]
                sel = np.nonzero(WH[:, hi] > 0)[0]
                if not len(sel):
                    continue
                d = P[sel] - fr['a']
                x = d @ fr['u']
                g = WH[sel, hi]
                hb = f"Bip001 {b.split()[1]} Hand"
                if hb in K and not b.split('Finger')[1].startswith('0'):     # palm region already scaled
                    th = (P[sel] - HF[hb]['a']) @ HF[hb]['u'] / HF[hb]['L']
                    g = g * (1 - np.clip((1.05 - th) / 0.2, 0, 1))
                disp[sel] += g[:, None] * ((k['k'] - 1) * (d - np.outer(x, fr['u'])))
        dlen = np.linalg.norm(disp, axis=1)
        mv = dlen > 1e-6
        if not mv.any():
            continue
        dl = disp[mv] @ np.linalg.inv(mw[:3, :3]).T
        co[mv] += dl
        me.vertices.foreach_set('co', co.ravel())
        if me.shape_keys:
            for kb in me.shape_keys.key_blocks:
                kc = np.empty(n * 3)
                kb.data.foreach_get('co', kc)
                kc = kc.reshape(n, 3)
                kc[mv] += dl
                kb.data.foreach_set('co', kc.ravel())
        me.update()
        moved += int(mv.sum())
        maxd = max(maxd, float(dlen.max()))
    return {'fitted': moved, 'max_disp_mm': round(maxd * 1000, 1)}


def deviation(Draw, R, c_name):
    """after-fit check on measured body bins: (median |D/R - 1|, p90, bins)."""
    Dm = median3(Draw)
    with np.errstate(all='ignore'):
        q = Dm / R
    m = np.isfinite(q) & (q >= QMIN) & (q <= QMAX[kind(c_name)])
    if m.sum() < 20:
        return None
    e = np.abs(q[m] - 1)
    return (round(float(np.median(e)), 3), round(float(np.percentile(e, 90)), 3), int(m.sum()))


def tab_json(t):
    return [[None if not np.isfinite(x) else round(float(x), 5) for x in row] for row in t]


def tab_np(t):
    return np.array([[np.nan if x is None else x for x in row] for row in t], dtype=float)
