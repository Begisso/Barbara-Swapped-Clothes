"""Island-based hat selection, shared by hats_check.py and build_swap.py.
Coordinates are rig-relative world space at rest (rig x offset removed)."""
from collections import Counter
from mathutils import Vector


def islands(obj):
    me = obj.data
    mw = obj.matrix_world
    off = obj.parent.location.x if obj.parent else 0.0
    vg = {g.index: g.name for g in obj.vertex_groups}
    nv = len(me.vertices)
    par = list(range(nv))

    def find(x):
        while par[x] != x:
            par[x] = par[par[x]]
            x = par[x]
        return x
    for e in me.edges:
        a, b = find(e.vertices[0]), find(e.vertices[1])
        if a != b:
            par[a] = b
    comps = {}
    for i in range(nv):
        comps.setdefault(find(i), []).append(i)
    out = []
    for comp in comps.values():
        cos = [mw @ me.vertices[i].co for i in comp]
        lo = Vector((min(c.x for c in cos) - off, min(c.y for c in cos), min(c.z for c in cos)))
        hi = Vector((max(c.x for c in cos) - off, max(c.y for c in cos), max(c.z for c in cos)))
        dom = Counter()
        for i in comp:
            best, bw = None, -1
            for g in me.vertices[i].groups:
                if g.weight > bw:
                    bw, best = g.weight, vg[g.group]
            dom[best] += 1
        out.append(dict(verts=comp, n=len(comp), lo=lo, hi=hi, dom=dom))
    return out


def _mask(obj, isl, pick):
    m = [False] * len(obj.data.vertices)
    for il in isl:
        if pick(il):
            for i in il['verts']:
                m[i] = True
    return m


def barbara_cap_mask(obj, tol=0.004):
    """Summertime sailor cap + its ornaments: the only head-top pieces with no left/right mirror twin."""
    isl = islands(obj)

    def mirrored(il):
        mlo = Vector((-il['hi'].x, il['lo'].y, il['lo'].z))
        mhi = Vector((-il['lo'].x, il['hi'].y, il['hi'].z))
        for o in isl:
            if o['n'] == il['n'] and (o['lo'] - mlo).length < tol and (o['hi'] - mhi).length < tol:
                return True
        return False

    def pick(il):
        if il['lo'].z < 1.42:
            return False
        if any(k and k.startswith('+EyeBone') for k in il['dom']):
            return False
        return not mirrored(il)
    sel = [il['n'] for il in isl if pick(il)]
    print("CAP islands:", sorted(sel, reverse=True), flush=True)
    return _mask(obj, isl, pick)


def noelle_roses_mask(obj):
    """The two red hair roses: hair-material pieces entirely off to one side (|x| >= 9.5 cm) at temple height.
    Ears (skin, start ~1.35) and side hair strands (reach down to ~1.27) are excluded by the height window."""
    isl = islands(obj)
    me = obj.data
    vmat = {}
    for poly in me.polygons:
        for vi in poly.vertices:
            vmat[vi] = poly.material_index

    def pick(il):
        side = min(abs(il['lo'].x), abs(il['hi'].x)) >= 0.095 and il['lo'].x * il['hi'].x > 0
        hair = sum(1 for i in il['verts'] if vmat.get(i) == 0) == il['n']
        return side and hair and il['lo'].z >= 1.40 and il['hi'].z <= 1.50
    sel = [il['n'] for il in isl if pick(il)]
    print("ROSES islands:", sorted(sel, reverse=True), flush=True)
    return _mask(obj, isl, pick)


def noelle_headdress_mask(obj):
    """Maid headdress band on top of the head, behind the bangs/braid (roses and bang clip excluded)."""
    isl = islands(obj)

    def pick(il):
        return il['lo'].z >= 1.44 and il['lo'].y >= -0.05
    sel = [il['n'] for il in isl if pick(il)]
    print("HEADDRESS islands:", sorted(sel, reverse=True), flush=True)
    return _mask(obj, isl, pick)
