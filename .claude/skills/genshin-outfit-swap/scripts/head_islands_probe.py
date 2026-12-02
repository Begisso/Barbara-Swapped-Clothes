"""List outfit mesh islands that reach above Barbara's neck joint (rest pose), with material / dominant group."""
import bpy, bmesh, sys
import numpy as np
from mathutils import Vector
bpy.context.view_layer.update()
rig = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
loc = Vector(rig.matrix_world.translation)
neck = (rig.matrix_world @ rig.data.bones['Bip001 Neck'].head_local).z
head = (rig.matrix_world @ rig.data.bones['Bip001 Head'].head_local).z
print('NECK z', round(neck - loc.z, 3), 'HEAD z', round(head - loc.z, 3), flush=True)
for o in bpy.data.objects:
    if o.type != 'MESH' or 'Outfit' not in o.name:
        continue
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bm.verts.ensure_lookup_table()
    vg = {g.index: g.name for g in o.vertex_groups}
    seen = set()
    mw = o.matrix_world
    for v0 in bm.verts:
        if v0.index in seen:
            continue
        stack, isl = [v0], []
        seen.add(v0.index)
        while stack:
            v = stack.pop()
            isl.append(v.index)
            for e in v.link_edges:
                w = e.other_vert(v)
                if w.index not in seen:
                    seen.add(w.index)
                    stack.append(w)
        P = np.array([tuple(mw @ o.data.vertices[i].co) for i in isl]) - np.array(loc)
        if P[:, 2].max() < neck - loc.z + 0.02:
            continue
        groups = {}
        for i in isl:
            gs = o.data.vertices[i].groups
            if gs:
                g = max(gs, key=lambda x: x.weight)
                groups[vg.get(g.group)] = groups.get(vg.get(g.group), 0) + 1
        mats = {}
        for f in bm.faces:
            if f.verts[0].index in set(isl[:1]) or (f.verts[0].index in seen and False):
                pass
        isl_set = set(isl)
        for f in bm.faces:
            if f.verts[0].index in isl_set:
                mn = o.material_slots[f.material_index].material.name if f.material_index < len(o.material_slots) else '?'
                mats[mn] = mats.get(mn, 0) + 1
        top = sorted(groups.items(), key=lambda t: -t[1])[:3]
        print(f'{o.name[:40]:40s} verts {len(isl):5d} z {P[:,2].min():.3f}..{P[:,2].max():.3f} '
              f'y {P[:,1].min():.3f}..{P[:,1].max():.3f} x {P[:,0].min():.3f}..{P[:,0].max():.3f} groups {top} mats {mats}',
              flush=True)
    bm.free()
