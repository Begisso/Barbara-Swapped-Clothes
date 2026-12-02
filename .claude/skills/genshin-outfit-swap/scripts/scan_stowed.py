"""Islands that the stowed rule would remove with distance threshold LO but not with 0.70 (all staged characters)."""
import bpy, bmesh, os, sys, glob, collections
from mathutils import Vector
D = sys.argv[sys.argv.index('--') + 1]; LO = float(sys.argv[sys.argv.index('--') + 2])
ARM_CORE = {f'Bip001 {s} {b}' for s in ('L', 'R') for b in ('UpperArm', 'Forearm', 'Hand')}
for f in sorted(glob.glob(os.path.join(D, '*.blend'))):
    bpy.ops.wm.open_mainfile(filepath=f)
    bpy.context.view_layer.update()
    rigs = [o for o in bpy.data.objects if o.type == 'ARMATURE']
    if len(rigs) != 1 or 'Bip001 Neck' not in rigs[0].data.bones: continue
    rig = rigs[0]; rmw = rig.matrix_world
    neck_z = (rmw @ rig.data.bones['Bip001 Neck'].head_local).z
    res = collections.Counter()
    for o in bpy.data.objects:
        if o.type != 'MESH' or not any(m.type == 'ARMATURE' and m.object == rig for m in o.modifiers): continue
        me = o.data; mw = o.matrix_world
        vg = {g.index: g.name for g in o.vertex_groups}
        dom = [vg.get(max(v.groups, key=lambda g: g.weight).group) if v.groups else None for v in me.vertices]
        bm = bmesh.new(); bm.from_mesh(me); bm.verts.ensure_lookup_table(); seen = set()
        for v0 in bm.verts:
            if v0.index in seen: continue
            st = [v0]; seen.add(v0.index); comp = []
            while st:
                v = st.pop(); comp.append(v.index)
                for e in v.link_edges:
                    w = e.other_vert(v)
                    if w.index not in seen: seen.add(w.index); st.append(w)
            cnt = collections.Counter(dom[i] for i in comp)
            b = rig.data.bones.get(cnt.most_common(1)[0][0] or '')
            while b is not None and b.name not in ARM_CORE: b = b.parent
            if b is None: continue
            zmax = max((mw @ me.vertices[i].co).z for i in comp)
            if zmax >= neck_z - 1.0: continue
            a_, t_ = rmw @ b.head_local, rmw @ b.tail_local
            c_ = sum((mw @ me.vertices[i].co for i in comp), Vector()) / len(comp)
            ab = t_ - a_
            u_ = max(0.0, min(1.0, (c_ - a_).dot(ab) / max(ab.length_squared, 1e-9)))
            dist = (c_ - (a_ + ab * u_)).length
            if LO < dist <= 0.70:
                res[(o.name[:40], b.name)] += len(comp)
        bm.free()
    if res:
        print('NEW', os.path.basename(f), 'neck', round(neck_z, 2), dict(res), flush=True)
print('SCAN DONE', flush=True)
