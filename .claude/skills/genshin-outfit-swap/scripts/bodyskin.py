"""Barbara's body under girls', tall women's and kids' outfits: nothing of an outfit may lie inside her body around
the hips (fill_inside). The body fit (bodyfit4) cannot see the groin, so a narrower donor crotch stayed inside her thighs."""
import numpy as np
from mathutils import Vector
import bodyfit4 as bf4

def _ss(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


# hips / groin band where nothing may lie inside her body (metres from the crotch height) and its fade
BAND = (-0.20, 0.12, 0.04)
TOL = 0.002
MAX_IN = 0.025


def _islands(me):
    """connected-component id per vertex (union-find over edges)"""
    n = len(me.vertices)
    par = np.arange(n)
    ne = len(me.edges)
    ev = np.empty(ne * 2, np.int64)
    me.edges.foreach_get('vertices', ev)
    ev = ev.reshape(ne, 2)

    def find(a):
        while par[a] != a:
            par[a] = par[par[a]]
            a = par[a]
        return a
    for a, b in ev:
        ra, rb = find(a), find(b)
        if ra != rb:
            par[ra] = rb
    return np.array([find(i) for i in range(n)])


def fill_inside(outfit, rig_loc, F, R, z_crotch, log):
    """Nothing of a man's/boy's outfit may lie inside Barbara's body around the hips ("is between-legs still bent?").

    The body fit cannot see the groin: leg rays toward the midline above the crotch are skipped (they would cross the
    pelvis) and the torso table starts at the crotch, so the inner thigh tops keep the donor's shape. A boy's narrow
    groin then sits up to 1.5 cm inside her thighs (Freminet's shorts pinched in between the legs, bloomer look).
    Every point inside her surface (torso / leg R tables, the chain whose surface is nearest) is moved out onto it
    along that chain's ray; points outside her surface do not move, so layer order stays. Leg pushes never cross the
    midline. Normals of the moved points turn with their surface."""
    st = dict(moved=0, max_mm=0.0)
    for o in outfit:
        me = o.data
        n = len(me.vertices)
        if not n:
            continue
        co = np.empty(n * 3)
        me.vertices.foreach_get('co', co)
        co = co.reshape(n, 3)
        mw = np.array(o.matrix_world)
        P = co @ mw[:3, :3].T + mw[:3, 3] - rig_loc
        z = P[:, 2]
        lo, hi, fw = z_crotch + BAND[0], z_crotch + BAND[1], BAND[2]
        wb = _ss(z, lo, lo + fw) * (1 - _ss(z, hi - fw, hi))
        if not (wb > 0).any():
            continue
        # arms hanging next to the hips are not body
        near_arm = np.zeros(n, bool)
        for c in bf4.CHAINS:
            if bf4.kind(c) == 'arm':
                t, ang, r, _ = bf4.cyl(P, F[c])
                Rv = bf4.bilinear(R[c], t, ang, F[c])
                tn = (t - F[c]['t0']) / max(F[c]['t1'] - F[c]['t0'], 1e-6)
                near_arm |= np.isfinite(Rv) & (r < 2.0 * Rv) & (tn > 0.05) & (tn < 1.1)
        # per point: the chain whose surface is nearest, its signed distance from her surface and its ray direction
        best = np.full(n, np.inf)
        dev = np.full(n, np.nan)
        unit = np.zeros((n, 3))
        side = np.zeros(n)
        for c in ('torso', 'L leg', 'R leg'):
            fr = F[c]
            t, ang, r, rad = bf4.cyl(P, fr)
            Rv = bf4.bilinear(R[c], t, ang, fr)
            tn = (t - fr['t0']) / max(fr['t1'] - fr['t0'], 1e-6)
            ok = np.isfinite(Rv) & (r > 1e-4) & (tn > 0.0) & (tn < 0.9) & ~near_arm & (wb > 0)
            if bf4.kind(c) == 'leg':
                ok &= (z < z_crotch + 0.03) & ((P[:, 0] * fr['side']) > 0.0)
            else:
                ok &= z > z_crotch - 0.01
            d = np.where(ok, np.abs(r / np.maximum(Rv, 1e-6) - 1), np.inf)
            take = d < best
            best[take] = d[take]
            dev[take] = (r - Rv)[take]
            unit[take] = (rad[take] / r[take][:, None])
            side[take] = fr['side']
        valid = np.isfinite(dev)
        inside = valid & (dev < -TOL) & (dev > -MAX_IN)
        if not inside.any():
            continue
        # target offset: points inside go onto her surface; a point of ANOTHER mesh island (another layer) lying over
        # an inside point within 1.2 cm stays at least min(its old gap, 2 mm) above it -> skin pushed out never comes
        # through the shorts on it, and layers farther out than that do not move
        isl = _islands(me)
        target = np.where(inside, 0.0, np.nan_to_num(dev, nan=0.0))
        from mathutils.kdtree import KDTree
        ids = np.nonzero(inside)[0]
        kd = KDTree(len(ids))
        for k_, i in enumerate(ids):
            kd.insert(Vector(P[i]), k_)
        kd.balance()
        for j in np.nonzero(valid)[0]:
            for _, k_, dist in kd.find_range(Vector(P[j]), 0.012):
                i = ids[k_]
                if isl[i] == isl[j] or dev[i] >= dev[j]:
                    continue
                target[j] = max(target[j], min(dev[j] - dev[i], 0.002))
        amt = np.where(valid, np.maximum(target - np.nan_to_num(dev, nan=0.0), 0.0), 0.0)
        amt = np.minimum(amt, MAX_IN)
        push = unit * amt[:, None]
        # leg pushes stay on that leg's side of the midline
        xs = P[:, 0] * side
        dx = push[:, 0] * side
        lim = np.where((side != 0) & (dx < 0), np.clip((xs - 0.003) / np.maximum(-dx, 1e-9), 0, 1), 1.0)
        push *= (lim * wb)[:, None]
        mvd = np.linalg.norm(push, axis=1) > 1e-6
        if not mvd.any():
            continue
        n0 = bf4._vnormals(me)
        cn0 = bf4._cnormals(me)
        loc = push @ np.linalg.inv(mw[:3, :3]).T
        me.vertices.foreach_set('co', (co + loc).ravel())
        if me.shape_keys:
            for kb in me.shape_keys.key_blocks:
                kc = np.empty(n * 3)
                kb.data.foreach_get('co', kc)
                kb.data.foreach_set('co', (kc.reshape(n, 3) + loc).ravel())
        me.update()
        if cn0 is not None:
            n1 = bf4._vnormals(me)
            vi = np.empty(len(me.loops), np.int64)
            me.loops.foreach_get('vertex_index', vi)
            n0s = bf4._smooth_vec(me, n0, 10)
            n1s = bf4._smooth_vec(me, n1, 10)
            new = bf4._rotate(cn0, n0s[vi], n1s[vi])
            new /= np.maximum(np.linalg.norm(new, axis=1, keepdims=True), 1e-9)
            keep = ~mvd[vi]
            new[keep] = cn0[keep]
            me.normals_split_custom_set(new.tolist())
            me.update()
        st['moved'] += int(mvd.sum())
        st['max_mm'] = max(st['max_mm'], round(float(np.linalg.norm(push, axis=1).max()) * 1000, 1))
    log['fill_inside'] = st
    return st
