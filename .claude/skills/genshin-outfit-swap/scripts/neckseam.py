"""Blend Barbara's neck piece into the outfit ("neck issue is seams and abrupt connections").

Refit outfits get Barbara's own neck piece (fits her jaw); the outfit's skin was cut where its own neck was removed.
Three fixes at that join:
  1. geometry: the neck's lower rim is pulled onto the nearest outfit surface (within 3 cm) and the displacement fades
     out over the 3 cm above it, so the neck flows into the chest/collar instead of floating or sinking;
  2. shading: normals on both sides of the join are blended toward each other (neck rim -> outfit surface normal,
     outfit cut edge -> neck normal), so the toon shadow line doesn't jump at the seam;
  3. outlines: the Outlines geometry-nodes modifier scales the inverted-hull thickness by vertex colour alpha ('Col').
     Alpha -> 0 on open edges at the join (neck rim, the neck's centre seam, the outfit's cut edge), so no dashed
     outline runs across the skin."""
import numpy as np
import bmesh
from mathutils import Vector
from mathutils.bvhtree import BVHTree


def _world(o):
    mw = np.array(o.matrix_world)
    n = len(o.data.vertices)
    co = np.empty(n * 3)
    o.data.vertices.foreach_get('co', co)
    co = co.reshape(n, 3)
    return co, co @ mw[:3, :3].T + mw[:3, 3], mw


def _boundary(o):
    bm = bmesh.new()
    bm.from_mesh(o.data)
    b = np.zeros(len(o.data.vertices), bool)
    for e in bm.edges:
        if e.is_boundary:
            b[e.verts[0].index] = b[e.verts[1].index] = True
    bm.free()
    return b


def _bvh(objs):
    V, T, nv = [], [], 0
    for o in objs:
        me = o.data
        if not len(me.vertices):
            continue
        _, P, _ = _world(o)
        me.calc_loop_triangles()
        m = len(me.loop_triangles)
        if not m:
            continue
        tv = np.empty(m * 3, dtype=np.int64)
        me.loop_triangles.foreach_get('vertices', tv)
        V.append(P)
        T.append(tv.reshape(m, 3) + nv)
        nv += len(P)
    if not V:
        return None
    return BVHTree.FromPolygons([Vector(v) for v in np.vstack(V)], np.vstack(T).tolist(), all_triangles=True)


def _corner_normals(me):
    n = len(me.loops)
    cn = np.empty(n * 3)
    me.corner_normals.foreach_get('vector', cn)
    return cn.reshape(n, 3)


def _set_alpha(o, vals):
    """vals: per-vertex multiplier (0..1) for the 'Col' alpha (outline thickness)."""
    ca = o.data.color_attributes.get('Col')
    if ca is None:
        return 0
    if ca.domain == 'POINT':
        idx = np.arange(len(o.data.vertices))
    else:
        idx = np.array([l.vertex_index for l in o.data.loops])
    col = np.empty(len(ca.data) * 4, dtype=np.float32)
    ca.data.foreach_get('color', col)
    col = col.reshape(-1, 4)
    col[:, 3] *= vals[idx]
    ca.data.foreach_set('color', col.ravel())
    return int((vals < 1).sum())


def neck_profile(neck, zc, ns=16, rmax=0.052):
    """Barbara's neck column: (y of its vertical axis, radius per height and sector, NaN where the piece opens or is
    the underside of her jaw). Her neck piece includes the wedge under the chin, so slice bounding boxes are off-centre
    (chokers and collars were scaled up to 3x by that: Gaming, Zhongli, Cyno)."""
    _, P, _ = _world(neck)
    z0, z1 = float(P[:, 2].min()), float(P[:, 2].max())
    m = (P[:, 2] > z0 + 0.1 * (z1 - z0)) & (P[:, 2] < z0 + 0.3 * (z1 - z0))
    ay = float((np.percentile(P[m, 1], 2) + np.percentile(P[m, 1], 90)) / 2) if m.sum() >= 6 else float(np.median(P[:, 1]))
    b = _bvh([neck])
    R = np.full((len(zc), ns), np.nan)
    for i, z in enumerate(zc):
        for k in range(ns):
            a = -np.pi + (k + 0.5) * 2 * np.pi / ns
            h = b.ray_cast(Vector((0.0, ay, float(z))), Vector((np.cos(a), np.sin(a), 0.0)), rmax)
            if h[0] is not None:
                R[i, k] = h[3]
    return ay, R


def push_out(neck, outfit, ay, z0, z1, margin=0.002, reach=0.052, iters=4, max_push=0.012):
    """Non-skin outfit vertices near the neck that still lie inside Barbara's neck (tilted chokers, flat faces across
    the round neck) -> out to its surface + margin; faces are checked through edge midpoints and spread to both ends."""
    b = _bvh([neck])
    out = {}
    for o in outfit:
        me = o.data
        if not len(me.vertices):
            continue
        mats = [(sl.material.name if sl.material else '') for sl in o.material_slots]
        skin = np.zeros(len(me.vertices), bool)
        for p in me.polygons:
            if p.material_index < len(mats) and '(skin ' in mats[p.material_index]:
                skin[list(p.vertices)] = True
        ev = np.empty(len(me.edges) * 2, np.int64)
        me.edges.foreach_get('vertices', ev)
        ev = ev.reshape(-1, 2)

        def deficit(Q):
            d = np.zeros(len(Q))
            r = np.hypot(Q[:, 0], Q[:, 1] - ay)
            for i in np.nonzero((Q[:, 2] > z0 + 0.12 * (z1 - z0)) & (Q[:, 2] < z0 + 0.55 * (z1 - z0)) & (r < reach) & (r > 0.008))[0]:
                u = Vector((Q[i, 0] / r[i], (Q[i, 1] - ay) / r[i], 0.0))
                h = b.ray_cast(Vector((0.0, ay, float(Q[i, 2]))), u, reach)
                if h[0] is not None and h[3] < 0.042 and h[3] + margin > r[i] > 0.6 * h[3]:
                    d[i] = h[3] + margin - r[i]
            return d
        tot = np.zeros(len(me.vertices))
        for _ in range(iters):
            co, Pw, mw = _world(o)
            need = deficit(Pw)
            near = np.nonzero((np.hypot(Pw[ev[:, 0], 0], Pw[ev[:, 0], 1] - ay) < 0.08) & (Pw[ev[:, 0], 2] > z0) &
                              (Pw[ev[:, 0], 2] < z1 + 0.02))[0]
            if len(near):
                dm = deficit((Pw[ev[near, 0]] + Pw[ev[near, 1]]) / 2)
                np.maximum.at(need, ev[near, 0], dm)
                np.maximum.at(need, ev[near, 1], dm)
            need[skin] = 0.0
            need = np.minimum(need, np.maximum(0.0, max_push - tot))
            if need.max() < 2e-4:
                break
            # vertices sharing a position (split normals / uv seams) move together
            key = np.round(Pw, 5)
            _, inv_ = np.unique(key, axis=0, return_inverse=True)
            inv_ = inv_.ravel()
            g = np.zeros(inv_.max() + 1)
            np.maximum.at(g, inv_, need)
            need = np.where(skin, 0.0, g[inv_])
            dv = np.stack([Pw[:, 0], Pw[:, 1] - ay, np.zeros(len(Pw))], 1)
            u = dv / np.maximum(np.linalg.norm(dv, axis=1), 1e-6)[:, None]
            dl = (u * need[:, None]) @ np.linalg.inv(mw[:3, :3]).T
            me.vertices.foreach_set('co', (co + dl).ravel())
            if me.shape_keys:
                for kb in me.shape_keys.key_blocks:
                    kc = np.empty(len(co) * 3)
                    kb.data.foreach_get('co', kc)
                    kb.data.foreach_set('co', (kc.reshape(-1, 3) + dl).ravel())
            me.update()
            tot += need
        if tot.max() > 0:
            out[o.name.split('|')[-1].strip()] = [int((tot > 1e-4).sum()), round(float(tot.max()) * 1000, 1)]
    return out


def fit_neckwear(neck, outfit, nb=10, ns=16, max_ratio=1.6, margin=0.003):
    # margin 3 mm, and tight layers are widened too: Nefer's high collar sat on/inside the neck (flat faces between
    # vertices cut into the round neck) and her skin showed through in patches
    """Chokers / high collars sized for the donor's thicker neck -> Barbara's neck ("neck thickness inconsistency":
    Navia's black lace choker sat 1.3x wider than her neck and read as a thick neck).
    Per height slice of Barbara's neck piece: her radius R around the slice centre, and the outfit's innermost radius
    per angular sector. Where the outfit hugs a neck all round (>= 60 % of sectors) but wider than hers
    (1.03 < r_in/R < max_ratio), the outfit is scaled radially about the neck axis by s = (R + margin) / r_in.
    Wide open collars (r_in/R >= max_ratio) are left alone; the effect fades out over the lowest 15 % of the neck
    (shoulders/neckline = bodyfit's job), 4 cm above it, and for vertices far outside the hugging layer."""
    _, P, _ = _world(neck)
    z0, z1 = float(P[:, 2].min()), float(P[:, 2].max())
    edges = np.linspace(z0, z1, nb + 1)
    zc = (edges[:-1] + edges[1:]) / 2
    ay, R = neck_profile(neck, zc, ns)
    C = np.stack([np.zeros(nb), np.full(nb, ay)], 1)
    Rb = np.array([np.median(r[np.isfinite(r)]) if np.isfinite(r).mean() >= 0.4 else np.nan for r in R])
    ok = ~np.isnan(Rb)
    st = dict(slices=int(ok.sum()), axis_y=round(ay, 4), radius_mm=[None if np.isnan(r) else round(r * 1000, 1) for r in Rb])
    if ok.sum() < 3:
        return st
    idx = np.arange(nb)
    Rb = np.interp(idx, idx[ok], Rb[ok])
    objs = [(o,) + _world(o) for o in outfit if len(o.data.vertices)]
    if not objs:
        return st
    # innermost outfit radius per slice and sector (vertices + triangle centres + edge midpoints: a coarse lace band
    # has few vertices but its triangles go all round)
    rmin = np.full((nb, ns), np.inf)
    for o, co, Pv, mw in objs:
        me = o.data
        me.calc_loop_triangles()
        tv = np.empty(len(me.loop_triangles) * 3, dtype=np.int64)
        me.loop_triangles.foreach_get('vertices', tv)
        tv = tv.reshape(-1, 3)
        A, Bq, Cq = Pv[tv[:, 0]], Pv[tv[:, 1]], Pv[tv[:, 2]]
        Pw = np.vstack([Pv, (A + Bq + Cq) / 3, (A + Bq) / 2, (Bq + Cq) / 2, (A + Cq) / 2])
        zi = np.searchsorted(edges, Pw[:, 2]) - 1
        m = (zi >= 0) & (zi < nb)
        if not m.any():
            continue
        q = Pw[m]
        zq = zi[m]
        dv = q[:, :2] - C[zq]
        d = np.linalg.norm(dv, axis=1)
        near = (d < 0.10) & (d > 0.6 * Rb[zq])
        sec = ((np.arctan2(dv[:, 1], dv[:, 0]) + np.pi) / (2 * np.pi) * ns).astype(int) % ns
        np.minimum.at(rmin, (zq[near], sec[near]), d[near])
    cov = np.isfinite(rmin).mean(1)
    rin = np.array([np.median(r[np.isfinite(r)]) if np.isfinite(r).any() else np.nan for r in rmin])
    s = np.full(nb, np.nan)
    for i in range(nb):
        if cov[i] >= 0.6 and np.isfinite(rin[i]):
            ratio = rin[i] / Rb[i]
            # wider than her neck -> shrink; tighter than neck + margin (cuts into it) -> widen
            s[i] = np.clip((Rb[i] + margin) / rin[i], 0.7, 1.35) if ratio < max_ratio else 1.0
            if abs(s[i] - 1.0) < 0.01:
                s[i] = 1.0
    st['ratio'] = [None if not np.isfinite(r) else round(float(r / b), 3) for r, b in zip(rin, Rb)]
    st['coverage'] = [round(float(c), 2) for c in cov]
    has = ~np.isnan(s)
    if not has.any() or np.allclose(s[has], 1.0):
        st['moved'] = 0
        st['pushed'] = push_out(neck, outfit, ay, z0, z1)
        return st
    s = np.interp(idx, idx[has], s[has])         # slices without neckwear take the nearest data slice
    rin_f = np.interp(idx, idx[np.isfinite(rin)], rin[np.isfinite(rin)])
    st['scale'] = [round(float(x), 3) for x in s]
    moved = 0
    maxd = 0.0
    for o, co, Pw, mw in objs:
        z = Pw[:, 2]
        sz = np.interp(z, zc, s)
        cx = np.interp(z, zc, C[:, 0])
        cy = np.interp(z, zc, C[:, 1])
        rz = np.interp(z, zc, rin_f)
        wz = np.clip((z - z0) / (0.15 * (z1 - z0)), 0, 1) * np.clip(1 - (z - z1) / 0.04, 0, 1)
        dv = np.stack([Pw[:, 0] - cx, Pw[:, 1] - cy], 1)
        d = np.linalg.norm(dv, axis=1)
        wr = np.clip((2.2 * rz - d) / (0.7 * rz), 0, 1)
        f = (sz - 1) * wz * wr
        mv = np.abs(f) > 1e-5
        if not mv.any():
            continue
        disp = np.zeros_like(Pw)
        disp[:, :2] = dv * f[:, None]
        inv = np.linalg.inv(mw[:3, :3])
        dl = disp @ inv.T
        me = o.data
        me.vertices.foreach_set('co', (co + dl).ravel())
        if me.shape_keys:
            for kb in me.shape_keys.key_blocks:
                kc = np.empty(len(co) * 3)
                kb.data.foreach_get('co', kc)
                kb.data.foreach_set('co', (kc.reshape(-1, 3) + dl).ravel())
        me.update()
        moved += int(mv.sum())
        maxd = max(maxd, float(np.linalg.norm(disp, axis=1).max()))
    st['moved'] = moved
    st['max_mm'] = round(maxd * 1000, 1)
    st['pushed'] = push_out(neck, outfit, ay, z0, z1)
    return st


def tuck_neck(neck, outfit, gap=0.0035, max_in=0.012):
    """The part of Barbara's neck that is covered by clothing (collars, chokers) goes a little under it, so the round
    neck and its outline shell don't poke through flat collar faces (Nefer, Zhongli). Uncovered neck stays."""
    me = neck.data
    co, P, mw = _world(neck)
    z0, z1 = float(P[:, 2].min()), float(P[:, 2].max())
    ay, _ = neck_profile(neck, np.array([z0 + 0.2 * (z1 - z0)]))
    V, T, nv = [], [], 0
    for o in outfit:
        m = o.data
        if not len(m.vertices):
            continue
        mats = [(sl.material.name if sl.material else '') for sl in o.material_slots]
        _, Po, _ = _world(o)
        m.calc_loop_triangles()
        tri = [t.vertices[:] for t in m.loop_triangles
               if not (t.material_index < len(mats) and '(skin ' in mats[t.material_index])]
        if not tri:
            continue
        V.append(Po)
        T.append(np.array(tri) + nv)
        nv += len(Po)
    if not V:
        return dict(covered=0)
    b = BVHTree.FromPolygons([Vector(v) for v in np.vstack(V)], np.vstack(T).tolist(), all_triangles=True)
    pull = np.zeros(len(P))
    r = np.hypot(P[:, 0], P[:, 1] - ay)
    for i in np.nonzero((P[:, 2] < z0 + 0.55 * (z1 - z0)) & (r > 0.01))[0]:
        u = Vector((P[i, 0] / r[i], (P[i, 1] - ay) / r[i], 0.0))
        rin = max(0.5 * r[i], r[i] - 0.012)
        h = b.ray_cast(Vector((0.0, ay, float(P[i, 2]))) + u * rin, u, r[i] - rin + 0.006)
        if h[0] is not None:
            pull[i] = min(max_in, max(0.0, r[i] - (rin + h[3] - gap)))
    n = int((pull > 1e-4).sum())
    if n:
        u = np.stack([P[:, 0], P[:, 1] - ay, np.zeros(len(P))], 1) / np.maximum(r, 1e-6)[:, None]
        me.vertices.foreach_set('co', (co - (u * pull[:, None]) @ np.linalg.inv(mw[:3, :3]).T).ravel())
        me.update()
        _set_alpha(neck, np.where(pull > 1e-4, 0.0, 1.0))
    return dict(covered=n, max_mm=round(float(pull.max()) * 1000, 1))


def stitch(neck, outfit, reach=0.03, rim_frac=0.4):
    """neck: Barbara's neck piece object; outfit: list of outfit mesh objects (already fitted)."""
    me = neck.data
    co, P, mw = _world(neck)
    bnd = _boundary(neck)
    z = P[:, 2]
    zlo = z.min() + rim_frac * (z.max() - z.min())
    rim = np.nonzero(bnd & (z < zlo))[0]
    st = dict(rim=int(len(rim)))
    bvh = _bvh(outfit)
    if bvh is None or not len(rim):
        return st
    # 1. rim -> nearest outfit surface
    rim_d = np.zeros((len(rim), 3))
    rim_n = np.zeros((len(rim), 3))
    ok = np.zeros(len(rim), bool)
    for k, vi in enumerate(rim):
        hit = bvh.find_nearest(Vector(P[vi]), reach)
        if hit[0] is not None:
            rim_d[k] = np.array(hit[0]) - P[vi]
            rim_n[k] = np.array(hit[1])
            ok[k] = True
    st['rim_snapped'] = int(ok.sum())
    st['rim_gap_mm'] = round(float(np.linalg.norm(rim_d[ok], axis=1).mean() * 1000), 1) if ok.any() else None
    if ok.any():
        R = P[rim[ok]]
        Dd = rim_d[ok]
        # each neck vertex: displacement of its nearest rim vertex, faded by distance from the rim
        dist = np.linalg.norm(P[:, None, :] - R[None, :, :], axis=2)
        j = dist.argmin(1)
        d = dist[np.arange(len(P)), j]
        f = np.clip(1 - d / reach, 0, 1) ** 2
        disp = Dd[j] * f[:, None]
        inv = np.linalg.inv(mw[:3, :3])
        co += disp @ inv.T
        me.vertices.foreach_set('co', co.ravel())
        if me.shape_keys:
            for kb in me.shape_keys.key_blocks:
                kc = np.empty(len(co) * 3)
                kb.data.foreach_get('co', kc)
                kc = kc.reshape(-1, 3) + disp @ inv.T
                kb.data.foreach_set('co', kc.ravel())
        me.update()
        # 2a. neck normals near the rim -> outfit surface normal
        Nn = rim_n[ok][j]
        wn = np.clip(1 - d / 0.02, 0, 1)
        cn = _corner_normals(me)
        vi_of = np.array([l.vertex_index for l in me.loops])
        nw = (Nn @ mw[:3, :3])                 # world -> local (rotation part; meshes are unscaled)
        nw /= np.maximum(np.linalg.norm(nw, axis=1, keepdims=True), 1e-9)
        blend = cn * (1 - wn[vi_of, None]) + nw[vi_of] * wn[vi_of, None]
        blend /= np.maximum(np.linalg.norm(blend, axis=1, keepdims=True), 1e-9)
        me.normals_split_custom_set(blend.tolist())
        me.update()
    # 3a. outlines off along the neck's open edges near the join (+ one ring at half)
    a = np.ones(len(P), dtype=np.float32)
    seam = bnd & (z < z.min() + 0.75 * (z.max() - z.min()))
    a[seam] = 0.0
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    for vi in np.nonzero(seam)[0]:
        for e in bm.verts[vi].link_edges:
            w_ = e.other_vert(bm.verts[vi]).index
            a[w_] = min(a[w_], 0.5)
    bm.free()
    st['neck_outline_off'] = _set_alpha(neck, a)
    # outfit side: its open edges within 2 cm of the neck -> no outline, normals toward the neck's
    nb = _bvh([neck])
    n_off = 0
    for o in outfit:
        if not len(o.data.vertices):
            continue
        oco, OP, omw = _world(o)
        ob = _boundary(o)
        cand = np.nonzero(ob & (OP[:, 2] > zlo - 0.06) & (OP[:, 2] < z.max()))[0]
        if not len(cand):
            continue
        aa = np.ones(len(OP), dtype=np.float32)
        wv = np.zeros(len(OP))
        nn = np.zeros((len(OP), 3))
        for vi in cand:
            hit = nb.find_nearest(Vector(OP[vi]), 0.02)
            if hit[0] is not None:
                aa[vi] = 0.0
                wv[vi] = 0.6
                nn[vi] = np.array(hit[1])
        if (aa < 1).any():
            n_off += _set_alpha(o, aa)
            ome = o.data
            cn = _corner_normals(ome)
            vi_of = np.array([l.vertex_index for l in ome.loops])
            nl = nn @ omw[:3, :3]
            nl /= np.maximum(np.linalg.norm(nl, axis=1, keepdims=True), 1e-9)
            w_ = wv[vi_of, None]
            blend = cn * (1 - w_) + nl[vi_of] * w_
            blend /= np.maximum(np.linalg.norm(blend, axis=1, keepdims=True), 1e-9)
            ome.normals_split_custom_set(blend.tolist())
            ome.update()
    st['outfit_outline_off'] = n_off
    return st
