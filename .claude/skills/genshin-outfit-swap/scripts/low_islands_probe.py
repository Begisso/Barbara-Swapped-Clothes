"""Outfit islands near the floor (z < knee) and lying outside the legs: dominant groups + bone parent chain."""
import bpy, bmesh
import numpy as np
from mathutils import Vector
bpy.context.view_layer.update()
rig = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
loc = np.array(rig.matrix_world.translation)
B = rig.data.bones


def chain(n):
    out = []
    b = B.get(n)
    while b is not None and len(out) < 6:
        out.append(b.name)
        b = b.parent
    return out


for o in bpy.data.objects:
    if o.type != 'MESH' or 'Outfit' not in o.name:
        continue
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bm.verts.ensure_lookup_table()
    vg = {g.index: g.name for g in o.vertex_groups}
    seen = set()
    for v0 in bm.verts:
        if v0.index in seen:
            continue
        st, isl = [v0], []
        seen.add(v0.index)
        while st:
            v = st.pop()
            isl.append(v.index)
            for e in v.link_edges:
                w = e.other_vert(v)
                if w.index not in seen:
                    seen.add(w.index)
                    st.append(w)
        P = np.array([tuple(o.matrix_world @ o.data.vertices[i].co) for i in isl]) - loc
        if P[:, 2].max() > 0.35 or len(isl) < 30:
            continue
        g = {}
        for i in isl:
            gs = o.data.vertices[i].groups
            if gs:
                n = vg.get(max(gs, key=lambda x: x.weight).group)
                g[n] = g.get(n, 0) + 1
        top = sorted(g.items(), key=lambda t: -t[1])[:2]
        print(f'LOW verts {len(isl)} z {P[:,2].min():.2f}..{P[:,2].max():.2f} x {P[:,0].min():.2f}..{P[:,0].max():.2f} '
              f'groups {top} chain {chain(top[0][0]) if top else None}', flush=True)
    bm.free()
