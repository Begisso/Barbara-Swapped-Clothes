"""Name GIMI blend indices by matching them to the core skeleton of a GI body type.

GIMI dumps carry bone INDICES only (each renderer has its own palette order). All GI characters of one body type share
the core skeleton (Bip001 ...) in the same bind pose, so each index's weighted vertex centroid lands near the same
bone's centroid on other models of that type. Reference centroids = median over every staged GI-Assets model of the
type; scale = their spread (+1 cm). Assignment = Hungarian with a 'stay extra' option, so unmatched indices become
the character's own extra (+) bones. Body type = the type with the lowest matching cost.
"""
import json, os, glob
import numpy as np

TYPES = ('Girl', 'Lady', 'Boy', 'Male', 'Loli')


def load_refs(ref_dir, exclude=()):
    by = {t: [] for t in TYPES}
    for p in glob.glob(os.path.join(ref_dir, '*.json')):
        r = json.load(open(p))
        if r.get('type') in by and r['name'] not in exclude:
            by[r['type']].append(r)
    out = {}
    for t, lst in by.items():
        if not lst:
            continue
        names = {}
        for r in lst:
            for n, g in r['groups'].items():
                if n.startswith('Bip001'):
                    names.setdefault(n, []).append((g['w'], g['c']))
        core = {}
        for n, v in names.items():
            if len(v) < 0.5 * len(lst):
                continue
            C = np.array([c for _, c in v])
            med = np.median(C, 0)
            spread = np.median(np.linalg.norm(C - med, axis=1))
            core[n] = dict(c=med, s=float(spread) + 0.01, w=float(np.median([w for w, _ in v])), k=len(v))
        # joint positions (bone heads) per bone name, median over models
        joints = {}
        for r in lst:
            for n, b in r['bones'].items():
                joints.setdefault(n, []).append(b)
        out[t] = dict(core=core, models=lst, joints=joints)
    return out


def hungarian(C):
    """min-cost assignment for a rectangular cost matrix (rows <= cols). Returns col index per row."""
    C = np.asarray(C, float)
    n, m = C.shape
    INF = 1e18
    u = np.zeros(n + 1); v = np.zeros(m + 1)
    p = np.zeros(m + 1, int); way = np.zeros(m + 1, int)
    for i in range(1, n + 1):
        p[0] = i
        j0 = 0
        minv = np.full(m + 1, INF)
        used = np.zeros(m + 1, bool)
        while True:
            used[j0] = True
            i0 = p[j0]
            cur = C[i0 - 1] - u[i0] - v[1:]
            free = ~used[1:]
            upd = free & (cur < minv[1:])
            minv[1:][upd] = cur[upd]
            way[1:][upd] = j0
            cand = np.where(free, minv[1:], INF)
            j1 = int(np.argmin(cand)) + 1
            delta = cand[j1 - 1]
            u[p[used]] += delta
            v[used] -= delta
            minv[1:][free] -= delta
            j0 = j1
            if p[j0] == 0:
                break
        while True:
            j1 = way[j0]
            p[j0] = p[j1]
            j0 = j1
            if j0 == 0:
                break
    res = -np.ones(n, int)
    for j in range(1, m + 1):
        if p[j]:
            res[p[j] - 1] = j - 1
    return res


def match(stats, core, extra_cost=4.0, min_w=0.5):
    """stats: {idx: (w, centroid)}; core: ref core table. Returns ({idx: bone}, mean cost, n missing core)."""
    idx = [g for g, (w, c) in stats.items() if w >= min_w]
    bones = list(core)
    G = np.array([stats[g][1] for g in idx])
    Bc = np.array([core[b]['c'] for b in bones])
    Bs = np.array([core[b]['s'] for b in bones])
    D = np.linalg.norm(G[:, None, :] - Bc[None], axis=2) / Bs[None]
    # side: a left bone (x > 2 cm) must not take an index on the right, and vice versa
    side_b = np.sign(np.where(np.abs(Bc[:, 0]) > 0.02, Bc[:, 0], 0))
    side_g = np.sign(np.where(np.abs(G[:, 0]) > 0.02, G[:, 0], 0))
    D[(side_b[None] * side_g[:, None]) < 0] += 50
    # weight-sum ratio: a big body bone shouldn't go to a tiny accessory index
    Wg = np.array([stats[g][0] for g in idx])
    Wb = np.array([core[b]['w'] for b in bones])
    D += 0.5 * np.abs(np.log((Wg[:, None] + 1) / (Wb[None] + 1)))
    # columns = core bones + one 'extra' slot per index
    C = np.hstack([D, np.full((len(idx), len(idx)), extra_cost)])
    a = hungarian(C)
    out = {}
    costs = []
    for r, col in enumerate(a):
        if col < len(bones):
            out[idx[r]] = bones[col]
            costs.append(D[r, col])
    missing = [b for b in bones if b not in out.values() and core[b]['w'] > 5]
    return out, (float(np.mean(costs)) if costs else 99.0), missing


def refine_axes(stats, core, s0, iters=6):
    """Per-axis scale (x, y, z) between the character and the type's skeleton, re-estimated from the matched core
    bones (least squares through the origin) and re-matched - for rigs broader than their type (Varka)."""
    sc = np.array([s0, s0, s0], float)
    m = cost = missing = None
    for _ in range(iters):
        st = {g: (w, c / sc) for g, (w, c) in stats.items()}
        m, cost, missing = match(st, core)
        if len(m) < 10:
            break
        A = np.array([core[b]['c'] for g, b in m.items()])
        C = np.array([stats[g][1] for g in m])
        new = np.array([(A[:, k] * C[:, k]).sum() / max((A[:, k] ** 2).sum(), 1e-9) for k in range(3)])
        new = np.clip(new, 0.8, 1.4)
        if np.allclose(new, sc, atol=1e-3):
            break
        sc = new
    return sc, m, cost, missing


def choose_type(stats, refs, scales=(1.0,)):
    """scales: uniform size factors to try (character = scale x the type's skeleton, about the origin/feet).
    Varka (~2 m) fits no type at 1.0 - only searched when the plain match is poor."""
    best = None
    rep = {}
    for s in scales:
        st = {g: (w, c / s) for g, (w, c) in stats.items()}
        for t, R in refs.items():
            m, cost, missing = match(st, R['core'])
            score = cost + 0.5 * len(missing)
            key = t if len(scales) == 1 else f'{t}@{s:.3f}'
            if len(scales) == 1 or score < rep.get(t, (1e9,))[0]:
                rep[t if len(scales) > 1 else key] = (round(score, 3), len(m), len(missing)) + (() if len(scales) == 1 else (round(s, 3),))
            if best is None or score < best[0]:
                best = (score, t, m, s)
    return best[1], best[2], rep, best[3]
