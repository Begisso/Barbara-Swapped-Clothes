"""Body-shape fit: give refit (Lady / Male / Boy / Loli) outfits Barbara's (Girl) body shape on skin-tight areas.

All outfits are already on Barbara's skeleton (conform.py). For each body region (spine/chest, pelvis, thighs,
calves, upper arms, forearms) a cylindrical frame is put on Barbara's bone axis; the body surface radius r(t, angle)
is estimated per outfit as a low percentile of vertex radii in each (position-along-bone, angle) bin (= skin or the
tightest garment layer), then the median over all outfits of a body type gives that type's body profile.
ratio(t, angle) = Girl profile / type profile. Each vertex weighted to a region is pushed radially by that ratio;
layers keep their order (same ratio), and loose cloth far from the body fades out (capes, skirts, big sleeves).
Donor-specific bones (skirts, capes, accessories) are never fitted."""
import math
import numpy as np
from mathutils import Vector

NT, NA = 10, 24
T0, T1 = -0.15, 1.15
PCT = 20
TYPES = ('Girl', 'Lady', 'Male', 'Boy', 'Loli')


def segments(BJ):
    """region -> (start, end) on Barbara's skeleton (world rest positions, rig at origin)."""
    s = {'Bip001 Spine': ('Bip001 Spine', 'Bip001 Spine1'), 'Bip001 Spine1': ('Bip001 Spine1', 'Bip001 Spine2'),
         'Bip001 Spine2': ('Bip001 Spine2', 'Bip001 Neck')}
    for side in ('L', 'R'):
        p = f'Bip001 {side} '
        s.update({p + 'Thigh': (p + 'Thigh', p + 'Calf'), p + 'Calf': (p + 'Calf', p + 'Foot'),
                  p + 'UpperArm': (p + 'UpperArm', p + 'Forearm'), p + 'Forearm': (p + 'Forearm', p + 'Hand')})
    out = {k: (Vector(BJ[a]), Vector(BJ[b])) for k, (a, b) in s.items() if a in BJ and b in BJ}
    pel = Vector(BJ['Bip001 Pelvis'])
    out['Bip001 Pelvis'] = (Vector(BJ['Bip001 Spine']), pel - Vector((0, 0, 0.16)))
    return out


def frames(SEG):
    F = {}
    for k, (a, b) in SEG.items():
        L = (b - a).length
        u = (b - a) / L
        f = Vector((0, -1, 0))
        f = f - u * f.dot(u)
        if f.length < 1e-4:
            f = Vector((0, 0, 1)) - u * u.z
        f.normalize()
        s = u.cross(f)
        F[k] = (np.array(a), np.array(u), np.array(f), np.array(s), L)
    return F


def region_of(group, rig_bones_parent, SEG):
    """vertex group -> region name (core bone itself, or the core ancestor of a '+...Twist' helper)."""
    if group in SEG:
        return group
    if 'Twist' in group:
        n = rig_bones_parent.get(group)
        while n is not None and n not in SEG:
            n = rig_bones_parent.get(n)
        return n
    return None


def cyl(P, fr):
    a, u, f, s, L = fr
    d = P - a
    t = d @ u / L
    rad = d - np.outer(d @ u, u)
    r = np.linalg.norm(rad, axis=1)
    ang = np.arctan2(rad @ s, rad @ f)
    return t, ang, r, rad


def bins(t, ang):
    ti = np.clip(((t - T0) / (T1 - T0) * NT).astype(int), 0, NT - 1)
    ai = (((ang + math.pi) / (2 * math.pi)) * NA).astype(int) % NA
    return ti, ai


def outfit_samples(objs, rig_loc, groups_fn, SEG, F, parents):
    """{region: [(t, ang, r)]} from vertices whose dominant group maps to a region (weight >= 0.6)."""
    acc = {k: [] for k in SEG}
    for o in objs:
        mw = o.matrix_world
        vg = {g.index: g.name for g in o.vertex_groups}
        for v in o.data.vertices:
            if not v.groups:
                continue
            g = max(v.groups, key=lambda x: x.weight)
            reg = region_of(vg.get(g.group, ''), parents, SEG)
            if reg is None:
                continue
            # hips are shared between Pelvis, Spine and the thighs: a dominant Pelvis weight of 0.4 is enough
            if g.weight < (0.4 if reg == 'Bip001 Pelvis' else 0.6):
                continue
            acc[reg].append(np.array(mw @ v.co) - rig_loc)
    out = {}
    for k, pts in acc.items():
        if len(pts) < 20:
            continue
        P = np.array(pts)
        t, ang, r, _ = cyl(P, F[k])
        out[k] = (t, ang, r)
    return out


def outfit_profile(samples):
    prof = {}
    for k, (t, ang, r) in samples.items():
        ti, ai = bins(t, ang)
        tab = np.full((NT, NA), np.nan)
        for i in range(NT):
            for j in range(NA):
                m = (ti == i) & (ai == j)
                if m.sum() >= 3:
                    tab[i, j] = np.percentile(r[m], PCT)
        prof[k] = tab
    return prof


def fill_smooth(tab):
    t = tab.copy()
    for _ in range(NT + NA):
        if not np.isnan(t).any():
            break
        nb = np.stack([np.roll(t, 1, 1), np.roll(t, -1, 1), np.vstack([t[1:], t[-1:]]), np.vstack([t[:1], t[:-1]])])
        fillv = np.nanmean(nb, 0)
        t = np.where(np.isnan(t), fillv, t)
    t = np.where(np.isnan(t), np.nanmedian(tab) if not np.all(np.isnan(tab)) else 0.05, t)
    k = (np.roll(t, 1, 1) + np.roll(t, -1, 1) + 2 * t) / 4
    k = (np.vstack([k[:1], k[:-1]]) + np.vstack([k[1:], k[-1:]]) + 2 * k) / 4
    return k


def type_profiles(per_outfit):
    """per_outfit: [(type, {region: table})] -> {type: {region: table}} (median over outfits, filled, smoothed)."""
    out = {}
    for T in TYPES:
        tabs = [p for ty, p in per_outfit if ty == T]
        out[T] = {}
        for reg in set(k for p in tabs for k in p):
            stack = np.array([p[reg] for p in tabs if reg in p])
            with np.errstate(all='ignore'):
                med = np.nanmedian(stack, 0)
            out[T][reg] = fill_smooth(med)
    return out


def smooth_circ(t, n=2):
    for _ in range(n):
        k = (np.roll(t, 1, 1) + np.roll(t, -1, 1) + 2 * t) / 4
        t = (np.vstack([k[:1], k[:-1]]) + np.vstack([k[1:], k[-1:]]) + 2 * k) / 4
    return t


def prepare(profiles, clamp=(0.75, 1.45)):
    """{type: {region: (ratio_table, type_radius_table)}}; ratios clamped then smoothed (kills noisy bins)."""
    G = profiles['Girl']
    out = {}
    for T, d in profiles.items():
        if T == 'Girl':
            continue
        out[T] = {}
        for reg, tp in d.items():
            if reg not in G:
                continue
            tp = np.asarray(tp)
            ratio = np.clip(np.asarray(G[reg]) / np.maximum(tp, 1e-4), *clamp)
            out[T][reg] = (smooth_circ(ratio, 2), tp)
    return out


def apply_fit(objs, rig_loc, body_type, prepared, SEG, F, parents, tight=1.6, loose=2.3):
    """Push vertices of the given outfit objects radially toward Barbara's (Girl) profile. Returns stats."""
    if body_type not in prepared:
        return {'fitted': 0}
    PT = prepared[body_type]
    moved, maxd = 0, 0.0
    for o in objs:
        mw = o.matrix_world
        mwi = mw.inverted()
        vg = {g.index: g.name for g in o.vertex_groups}
        me = o.data
        for v in me.vertices:
            tot = sum(g.weight for g in v.groups)
            if tot <= 0:
                continue
            P = np.array(mw @ v.co) - rig_loc
            disp = np.zeros(3)
            for g in v.groups:
                reg = region_of(vg.get(g.group, ''), parents, SEG)
                if reg is None or reg not in PT or g.weight <= 0:
                    continue
                t, ang, r, rad = cyl(P[None, :], F[reg])
                ti, ai = bins(t, ang)
                ratio_tab, tp_tab = PT[reg]
                rt = tp_tab[ti[0], ai[0]]
                if rt <= 1e-4 or r[0] <= 1e-5:
                    continue
                ratio = ratio_tab[ti[0], ai[0]]
                rel = r[0] / rt
                f = 1.0 if rel <= tight else max(0.0, 1.0 - (rel - tight) / (loose - tight))
                if t[0] < -0.1 or t[0] > 1.1:
                    f *= 0.5
                disp += (g.weight / tot) * (ratio - 1.0) * f * rad[0]
            dl = float(np.linalg.norm(disp))
            if dl > 1e-6:
                v.co = mwi @ (mw @ v.co + Vector(disp))
                moved += 1
                maxd = max(maxd, dl)
        me.update()
    return {'fitted': moved, 'max_disp_mm': round(maxd * 1000, 1)}
