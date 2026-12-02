"""Body-shape fit v2: every outfit takes BARBARA'S OWN body shape ("make sure Barbara's body proportions are preserved").

v1 pushed refit outfits from their body-type median toward the Girl median. Two problems: the donor's real body differs
from its type median (Yelan's bust vs the Lady median), and the Girl median is not Barbara (Girl outfits were not fitted).

v2, per outfit and per body region (cylindrical frame on Barbara's bone, NT x NA bins along x around the bone):
  R = Barbara's body: low-percentile radius of her own two outfits (Default + Summertime), min of both. Where both are
      loose (skirt, sleeves), use the Girl median scaled by Barbara's thinness factor for that region.
  D = this donor's body after conform: its own 20th-percentile radius where that is plausible body (within
      [0.8, 1.12] x its type median, scaled by the donor's own thinness factor), else the scaled type median.
  Vertex displacement along its radial direction = (R - D) * min(r / D, 1) * fade(r / D):
      skin (r <= D) is scaled to R exactly; clothing outside keeps its distance from the body; loose cloth far from the
      body (capes, big sleeves, skirts) fades out between 1.6x and 2.3x the body radius.
  Bilinear lookup in (t, angle), so the skin gets no steps. Donor-only bones (skirts, capes, accessories) never move."""
import math
import numpy as np
from mathutils import Vector
from bodyfit import NT, NA, T0, T1, segments, frames, region_of, cyl, outfit_samples, fill_smooth, smooth_circ

LOOSE = 1.12
LOW = 0.80


def profile(samples, pct):
    prof = {}
    for k, (t, ang, r) in samples.items():
        ti = np.clip(((t - T0) / (T1 - T0) * NT).astype(int), 0, NT - 1)
        ai = (((ang + math.pi) / (2 * math.pi)) * NA).astype(int) % NA
        tab = np.full((NT, NA), np.nan)
        key = ti * NA + ai
        order = np.argsort(key)
        ks, rs = key[order], r[order]
        bounds = np.searchsorted(ks, np.arange(NT * NA + 1))
        for b in range(NT * NA):
            seg = rs[bounds[b]:bounds[b + 1]]
            if len(seg) >= 3:
                tab[b // NA, b % NA] = np.percentile(seg, pct)
        prof[k] = tab
    return prof


def barbara_reference(own_profiles, girl):
    """own_profiles: [{region: table}] of Barbara's own outfits (low percentile). girl: {region: Girl median table}."""
    R = {}
    for reg, G in girl.items():
        G = np.asarray(G)
        tabs = [p[reg] for p in own_profiles if reg in p]
        if not tabs:
            R[reg] = G.copy()
            continue
        with np.errstate(all='ignore'):
            m = np.nanmin(np.stack(tabs), 0)
            body = np.nan_to_num(m / G, nan=9) <= LOOSE
        c = float(np.median((m / G)[body])) if body.sum() >= 12 else 1.0
        R[reg] = fill_smooth(np.where(body, m, G * c))
    return R


def donor_body(prof, tp):
    """prof: donor's own {region: table} (20th pct, after conform); tp: its type median {region: table}."""
    D = {}
    for reg, T in tp.items():
        T = np.asarray(T)
        p = prof.get(reg)
        if p is None:
            D[reg] = T.copy()
            continue
        with np.errstate(all='ignore'):
            q = p / T
            ok = np.nan_to_num(q, nan=9) <= LOOSE
            c = float(np.median(q[ok])) if ok.sum() >= 12 else 1.0
            c = min(max(c, 0.8), 1.12)
            good = (np.nan_to_num(q, nan=9) <= LOOSE * c) & (np.nan_to_num(q, nan=0) >= LOW * c)
        D[reg] = smooth_circ(np.where(good, p, T * c), 1)
    return D


def type_body_prior(profs, R, pct=25):
    """profs: unfitted profiles of all outfits of ONE body type. Returns {region: q table} = that type's bare body
    relative to Barbara (low percentile over outfits: some outfit is skin or skin-tight in every bin, while the median
    is inflated by sleeves, gloves and coats)."""
    out = {}
    for reg, Rt in R.items():
        st = [np.asarray(p[reg], dtype=float) / Rt for p in profs if reg in p]
        if len(st) < 3:
            continue
        with np.errstate(all='ignore'):
            q = np.nanpercentile(np.stack(st), pct, axis=0)
        out[reg] = fill_smooth(q)
    return out


def donor_body_q(prof, R, TQ):
    """Donor body D from its own profile where that is plausible body (near its type prior x its own thinness), else
    the prior. prof: donor's unfitted profile; R: Barbara; TQ: type prior {region: q}. Returns {region: D table}."""
    D = {}
    for reg, Rt in R.items():
        qT = TQ.get(reg)
        if qT is None:
            continue
        p = prof.get(reg)
        if p is None:
            D[reg] = Rt * qT
            continue
        with np.errstate(all='ignore'):
            q = np.asarray(p, dtype=float) / Rt
            rel = q / qT
            ok = np.isfinite(rel) & (rel >= 0.7) & (rel <= 1.15)
            c = float(np.median(rel[ok])) if ok.sum() >= 12 else 1.0
            c = min(max(c, 0.85), 1.15)
            good = np.isfinite(rel) & (rel >= 0.75 * c) & (rel <= 1.15 * c)
        D[reg] = Rt * smooth_circ(np.where(good, q, qT * c), 1)
    return D


def _bilinear(tab, t, ang):
    ft = np.clip((t - T0) / (T1 - T0) * NT - 0.5, 0, NT - 1)
    i0 = np.floor(ft).astype(int)
    i1 = np.minimum(i0 + 1, NT - 1)
    wt = ft - i0
    fa = (ang + math.pi) / (2 * math.pi) * NA - 0.5
    j0f = np.floor(fa)
    wa = fa - j0f
    j0 = j0f.astype(int) % NA
    j1 = (j0 + 1) % NA
    return ((1 - wt) * (1 - wa) * tab[i0, j0] + (1 - wt) * wa * tab[i0, j1]
            + wt * (1 - wa) * tab[i1, j0] + wt * wa * tab[i1, j1])


def apply_fit(objs, rig_loc, R, D, SEG, F, parents, tight=1.6, loose=2.3, clamp=(0.6, 1.5)):
    """Move outfit vertices so the donor body D becomes Barbara's body R. Returns stats."""
    regs = [k for k in SEG if k in R and k in D]
    moved, maxd = 0, 0.0
    for o in objs:
        me = o.data
        n = len(me.vertices)
        if n == 0:
            continue
        mw = np.array(o.matrix_world)
        co = np.empty(n * 3)
        me.vertices.foreach_get('co', co)
        co = co.reshape(n, 3)
        P = co @ mw[:3, :3].T + mw[:3, 3] - rig_loc
        vg = {g.index: g.name for g in o.vertex_groups}
        rmap = {gi: region_of(nm, parents, SEG) for gi, nm in vg.items()}
        W = np.zeros((n, len(regs)))
        tot = np.zeros(n)
        ridx = {k: i for i, k in enumerate(regs)}
        for v in me.vertices:
            for g in v.groups:
                if g.weight <= 0:
                    continue
                tot[v.index] += g.weight
                reg = rmap.get(g.group)
                if reg in ridx:
                    W[v.index, ridx[reg]] += g.weight
        disp = np.zeros((n, 3))
        for k, reg in enumerate(regs):
            sel = np.nonzero(W[:, k] > 0)[0]
            if len(sel) == 0:
                continue
            t, ang, r, rad = cyl(P[sel], F[reg])
            Rv = _bilinear(R[reg], t, ang)
            Dv = _bilinear(D[reg], t, ang)
            Rv = np.clip(Rv, Dv * clamp[0], Dv * clamp[1])
            rel = r / np.maximum(Dv, 1e-4)
            fade = np.where(rel <= tight, 1.0, np.clip(1.0 - (rel - tight) / (loose - tight), 0, 1))
            fade = np.where((t < -0.1) | (t > 1.1), fade * 0.5, fade)
            dl = (Rv - Dv) * np.minimum(rel, 1.0) * fade
            unit = rad / np.maximum(r, 1e-6)[:, None]
            w = W[sel, k] / np.maximum(tot[sel], 1e-9)
            disp[sel] += (w * dl)[:, None] * unit
        dlen = np.linalg.norm(disp, axis=1)
        mv = dlen > 1e-6
        if not mv.any():
            continue
        inv = np.linalg.inv(mw[:3, :3])
        co[mv] += disp[mv] @ inv.T
        me.vertices.foreach_set('co', co.ravel())
        if me.shape_keys:
            for kb in me.shape_keys.key_blocks:
                kc = np.empty(n * 3)
                kb.data.foreach_get('co', kc)
                kc = kc.reshape(n, 3)
                kc[mv] += disp[mv] @ inv.T
                kb.data.foreach_set('co', kc.ravel())
        me.update()
        moved += int(mv.sum())
        maxd = max(maxd, float(dlen.max()))
    return {'fitted': moved, 'max_disp_mm': round(maxd * 1000, 1)}


def deviation(prof, R):
    """How far an outfit's body (where it is tight) is from Barbara's: {region: (median ratio, p90 |ratio-1|, bins)}."""
    out = {}
    for reg, p in prof.items():
        if reg not in R:
            continue
        with np.errstate(all='ignore'):
            q = p / R[reg]
        m = np.isfinite(q) & (q <= LOOSE) & (q >= 0.6)
        if m.sum() < 8:
            continue
        out[reg] = (round(float(np.median(q[m])), 3), round(float(np.percentile(np.abs(q[m] - 1), 90)), 3), int(m.sum()))
    return out
