"""List hair-material islands of the outfit in a built single, with height range and dominant bones + their parents.
usage: blender -b <single.blend> --python dbg_hair.py"""
import bpy, bmesh
from collections import Counter
rig = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
hz = (rig.matrix_world @ rig.data.bones['Bip001 Head'].head_local).z
nz = (rig.matrix_world @ rig.data.bones['Bip001 Neck'].head_local).z
print('HEADZ', round(hz, 3), 'NECKZ', round(nz, 3))
for o in bpy.data.objects:
    if o.type != 'MESH' or '| Outfit' not in o.name:
        continue
    me = o.data
    hs = {i for i, s in enumerate(o.material_slots) if s.material and s.material.name.endswith(' Hair')}
    bm = bmesh.new(); bm.from_mesh(me); bm.verts.ensure_lookup_table()
    seen = set()
    vg = {g.index: g.name for g in o.vertex_groups}
    for v0 in bm.verts:
        if v0.index in seen:
            continue
        comp, st = [], [v0]
        seen.add(v0.index)
        while st:
            v = st.pop(); comp.append(v.index)
            for e in v.link_edges:
                w = e.other_vert(v)
                if w.index not in seen:
                    seen.add(w.index); st.append(w)
        mats = Counter(f.material_index for i in comp for f in bm.verts[i].link_faces)
        if not mats or max(mats, key=mats.get) not in hs:
            continue
        zs = sorted((o.matrix_world @ me.vertices[i].co).z for i in comp)
        if zs[-1] < nz:
            continue
        dom = Counter()
        for i in comp:
            gs = me.vertices[i].groups
            if gs:
                g = max(gs, key=lambda g: g.weight)
                dom[vg[g.group]] += 1
        top = dom.most_common(3)
        par = [(b, rig.data.bones[b].parent.name if b in rig.data.bones and rig.data.bones[b].parent else None) for b, _ in top]
        print('ISL', o.name, len(comp), 'z', round(zs[0], 3), round(zs[len(zs)//2], 3), round(zs[-1], 3), par)
