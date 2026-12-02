"""Keep the layer order of an outfit through the body fit.

The fit moves every point by a field of its position, weaker the farther it is from the body, so a loose dress moves less
than the thigh under it (Nicole's thigh came through her skirt) and two shells of one cape can cross (Venti's lining).
snapshot(): which points (vertices, edge midpoints, triangle centres) lie under which other layer, before the fit.
restore():  points that came through that layer after the fit are pushed back under it (hidden points only)."""
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

RANGE = 0.045       # a layer lies at most this far over the covered point
BACK = 0.025        # a point that came through is looked for at most this far outside the layer
MARGIN = 0.0015
MAX_PUSH = 0.025
ALIGN = 0.2
ATTR = 'bb_p0'


def _gather(objs, rig_loc):
    P, T, off = [], [], 0
    for o in objs:
        me = o.data
        n = len(me.vertices)
        if not n:
            continue
        co = np.empty(n * 3)
        me.vertices.foreach_get('co', co)
        mw = np.array(o.matrix_world)
        P.append(co.reshape(n, 3) @ mw[:3, :3].T + mw[:3, 3] - rig_loc)
        me.calc_loop_triangles()
        m = len(me.loop_triangles)
        t = np.empty(m * 3, np.int64)
        me.loop_triangles.foreach_get('vertices', t)
        mi = np.empty(m, np.int64)
        me.loop_triangles.foreach_get('material_index', mi)
        bad = np.array([bool(s.material and 'Outline' in s.material.name) for s in o.material_slots] or [False])
        T.append(t.reshape(m, 3)[~bad[np.clip(mi, 0, len(bad) - 1)]] + off)
        off += n
    return np.vstack(P), np.vstack(T)


def _geo(Pw, Tw):
    e1, e2 = Pw[Tw[:, 1]] - Pw[Tw[:, 0]], Pw[Tw[:, 2]] - Pw[Tw[:, 0]]
    fn = np.cross(e1, e2)
    vn = np.zeros_like(Pw)
    for k in range(3):
        np.add.at(vn, Tw[:, k], fn)
    vn /= np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-12)
    fl = np.linalg.norm(fn, axis=1, keepdims=True)
    return fn / np.maximum(fl, 1e-12), vn


def _bvh(Pw, Tw):
    return BVHTree.FromPolygons([Vector(v) for v in Pw], Tw.tolist(), all_triangles=True)


def _cast(bvh, fn, Tw, org, d, rng, own, ok):
    """first triangle along d facing the same way, not touching the sample's own vertices: (tri, distance) or None"""
    o, done = Vector(org), 0.0
    dv = Vector(d)
    for _ in range(8):
        h = bvh.ray_cast(o, dv, rng - done)
        if h[0] is None:
            return None
        t, dist = h[2], done + h[3]
        if dist > 3e-4 and fn[t] @ d > ALIGN and not (set(Tw[t]) & own) and (ok is None or ok(t)):
            return t, dist
        done = dist + 1e-5
        if done >= rng:
            return None
        o = Vector(org) + dv * done
    return None


def _outward(P, F):
    """unit vector away from the nearest limb / torso axis"""
    from bodyfit4 import cyl, CHAINS
    best, out = np.full(len(P), np.inf), np.zeros_like(P)
    for c in CHAINS:
        t, ang, r, rad = cyl(P, F[c])
        ok = (t > -0.15) & (t < 1.15) & (r < best)
        best[ok] = r[ok]
        out[ok] = (rad / np.maximum(r, 1e-6)[:, None])[ok]
    return out


def remember(o):
    """the donor's own vertex positions (world), before the outfit is moved to Barbara's skeleton"""
    me = o.data
    n = len(me.vertices)
    co = np.empty(n * 3)
    me.vertices.foreach_get('co', co)
    mw = np.array(o.matrix_world)
    at = me.attributes.get(ATTR) or me.attributes.new(ATTR, 'FLOAT_VECTOR', 'POINT')
    at.data.foreach_set('vector', (co.reshape(n, 3) @ mw[:3, :3].T + mw[:3, 3]).ravel())


def _remembered(objs):
    out = []
    for o in objs:
        n = len(o.data.vertices)
        if not n:
            continue
        at = o.data.attributes.get(ATTR)
        if at is None:
            return None
        v = np.empty(n * 3)
        at.data.foreach_get('vector', v)
        out.append(v.reshape(n, 3))
    return np.vstack(out)


def snapshot(objs, rig_loc, F, scale):
    """layer order in the donor's own pose (scaled to Barbara's size); outward directions from the fitted position"""
    Pn, T = _gather(objs, rig_loc)
    P = _remembered(objs)
    if P is None:
        P = Pn
    else:
        P = P * scale
        for o in objs:
            if o.data.attributes.get(ATTR) is not None:
                o.data.attributes.remove(o.data.attributes[ATTR])
    _, W = np.unique(np.round(P / 2e-5).astype(np.int64), axis=0, return_inverse=True)
    W = np.asarray(W).ravel()
    m = int(W.max()) + 1
    Pw = np.zeros((m, 3))
    Pw[W] = P
    Pq = np.zeros((m, 3))
    Pq[W] = Pn
    Tw = W[T]
    Tw = Tw[(Tw[:, 0] != Tw[:, 1]) & (Tw[:, 1] != Tw[:, 2]) & (Tw[:, 0] != Tw[:, 2])]
    par = np.arange(m)

    def find(x):
        while par[x] != x:
            par[x] = par[par[x]]
            x = par[x]
        return x
    for a, b, c in Tw:
        ra, rb, rc = find(a), find(b), find(c)
        par[rb] = ra
        par[find(rc)] = find(ra)
    comp = np.array([find(i) for i in range(m)])
    E = np.unique(np.sort(np.vstack([Tw[:, [0, 1]], Tw[:, [1, 2]], Tw[:, [2, 0]]]), axis=1), axis=0)
    used = np.unique(Tw)
    S = [(int(v),) for v in used] + [tuple(map(int, e)) for e in E] + [tuple(map(int, t)) for t in Tw]
    fn, vn = _geo(Pw, Tw)
    bvh = _bvh(Pw, Tw)
    cons = []
    C = np.array([Pw[list(s)].mean(0) for s in S])
    N = np.array([vn[list(s)].sum(0) for s in S])
    ln = np.linalg.norm(N, axis=1)
    N /= np.maximum(ln, 1e-9)[:, None]
    dot = (N * _outward(np.array([Pq[list(s)].mean(0) for s in S]), F)).sum(1)
    for k in np.nonzero((ln > 1e-6) & (np.abs(dot) > 0.15))[0]:
        s = S[k]
        sg = 1.0 if dot[k] > 0 else -1.0            # inner shells (linings) face the body
        h = _cast(bvh, fn, Tw, C[k], N[k] * sg, RANGE, set(s), None)
        if h is not None:
            cons.append((s, sg, int(comp[Tw[h[0], 0]]), h[0], h[1]))
    hidden = np.zeros(m, bool)
    for c in cons:
        if len(c[0]) == 1:
            hidden[c[0][0]] = True
    return dict(W=W, m=m, Tw=Tw, E=E, comp=comp, cons=cons, hidden=hidden, P0=Pw.copy())


def restore(snap, objs, rig_loc, iters=3):
    W, Tw, E, comp, cons = snap['W'], snap['Tw'], snap['E'], snap['comp'], snap['cons']
    hidden, P0 = snap['hidden'], snap['P0']
    out = dict(constraints=len(cons), violated=[], moved=0, max_mm=0.0)
    P, _ = _gather(objs, rig_loc)
    Pw = np.zeros((snap['m'], 3))
    Pw[W] = P
    start = Pw.copy()
    fcomp = comp[Tw[:, 0]]
    for _ in range(iters):
        fn, vn = _geo(Pw, Tw)
        bvh = _bvh(Pw, Tw)
        push = np.zeros(snap['m'])
        vec = np.zeros((snap['m'], 3))
        bad = 0
        for s, sg, c, f0, d0 in cons:
            idx = list(s)
            p = Pw[idx].mean(0)
            n = vn[idx].sum(0)
            ln = np.linalg.norm(n)
            if ln < 1e-6:
                continue
            d = n / ln * sg
            own = set(s)
            ok = lambda t: fcomp[t] == c
            if _cast(bvh, fn, Tw, p, d, RANGE, own, ok) is not None:
                continue
            q = Pw[Tw[f0]].mean(0)
            # how far the fit moved the point relative to its cover: it cannot have come through by more than that
            rel = np.linalg.norm((p - P0[idx].mean(0)) - (q - P0[Tw[f0]].mean(0)))
            if rel * 1.2 + 0.0005 < d0:
                continue
            # (a layer facing the same way right behind the point = the point came through it)
            h = None
            o_, done = Vector(p), 0.0
            dv = Vector(-d)
            for _k in range(6):
                r = bvh.ray_cast(o_, dv, BACK - done)
                if r[0] is None:
                    break
                dist = done + r[3]
                t = r[2]
                if fn[t] @ d > ALIGN and fcomp[t] == c and not (set(Tw[t]) & own):
                    if dist + d0 <= rel * 1.3 + 0.002 and np.linalg.norm(Pw[Tw[t]].mean(0) - q) < 0.08:
                        h = dist
                    break
                done = dist + 1e-5
                if done >= BACK:
                    break
                o_ = Vector(p) + dv * done
            if h is None:
                continue
            bad += 1
            a = h + MARGIN
            for i in idx:
                if hidden[i] and a > push[i]:
                    push[i] = a
                    vec[i] = -d
        out['violated'].append(bad)
        if not bad:
            break
        # fade the push out over the neighbouring vertices
        D = vec * push[:, None]
        for _k in range(2):
            acc = np.zeros_like(D)
            cnt = np.zeros(len(D))
            for a_, b_ in ((0, 1), (1, 0)):
                np.add.at(acc, E[:, a_], D[E[:, b_]])
                np.add.at(cnt, E[:, a_], 1)
            avg = 0.5 * acc / np.maximum(cnt, 1)[:, None]
            avg[~hidden] = 0
            la, ld = np.linalg.norm(avg, axis=1), np.linalg.norm(D, axis=1)
            D = np.where((la > ld)[:, None], avg, D)
        Pw = Pw + D
        tot = Pw - start
        l = np.linalg.norm(tot, axis=1)
        Pw = start + tot * np.minimum(1.0, MAX_PUSH / np.maximum(l, 1e-9))[:, None]
    tot = (Pw - start)[W]
    l = np.linalg.norm(tot, axis=1)
    out['moved'] = int((l > 1e-5).sum())
    out['max_mm'] = round(float(l.max()) * 1000, 1)
    k = 0
    for o in objs:
        me = o.data
        n = len(me.vertices)
        if not n:
            continue
        dw = tot[k:k + n]
        k += n
        if not (np.linalg.norm(dw, axis=1) > 1e-6).any():
            continue
        inv = np.linalg.inv(np.array(o.matrix_world)[:3, :3])
        dl = dw @ inv.T
        co = np.empty(n * 3)
        me.vertices.foreach_get('co', co)
        me.vertices.foreach_set('co', (co.reshape(n, 3) + dl).ravel())
        if me.shape_keys:
            for kb in me.shape_keys.key_blocks:
                kc = np.empty(n * 3)
                kb.data.foreach_get('co', kc)
                kb.data.foreach_set('co', (kc.reshape(n, 3) + dl).ravel())
        me.update()
    return out
