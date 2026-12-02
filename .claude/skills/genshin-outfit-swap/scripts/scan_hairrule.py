import bpy, bmesh, os, sys, glob, re, collections
D = sys.argv[sys.argv.index('--') + 1]
MISSING = re.compile(r'^\+(Hair|Ear|Eardrop|Hat|Horn|Eye|Tooth|Face|Head)', re.I)
for f in sorted(glob.glob(os.path.join(D, '*.blend'))):
    bpy.ops.wm.open_mainfile(filepath=f)
    bpy.context.view_layer.update()
    rigs = [o for o in bpy.data.objects if o.type == 'ARMATURE']
    if len(rigs) != 1 or 'Bip001 Head' not in rigs[0].data.bones or 'Bip001 Neck' not in rigs[0].data.bones: continue
    rig = rigs[0]; rmw = rig.matrix_world; B = rig.data.bones; bones = {b.name for b in B}
    head_bones = {'Bip001 Head'} | {b.name for b in B['Bip001 Head'].children_recursive}
    head_z = (rmw @ B['Bip001 Head'].head_local).z; neck_z = (rmw @ B['Bip001 Neck'].head_local).z
    hl = lambda n: n in head_bones or (n is not None and (n not in bones or n.lower().startswith('+hair')) and bool(MISSING.match(n)))
    res = []
    for o in bpy.data.objects:
        if o.type != 'MESH' or o.name.startswith(('Face', 'EyeStar')) or not any(m.type == 'ARMATURE' and m.object == rig for m in o.modifiers): continue
        me = o.data; mw = o.matrix_world; vg = {g.index: g.name for g in o.vertex_groups}
        dom = [vg.get(max(v.groups, key=lambda g: g.weight).group) if v.groups else None for v in me.vertices]
        mat = [0] * len(me.vertices)
        for p in me.polygons:
            for vi in p.vertices: mat[vi] = p.material_index
        hs = {i for i, s in enumerate(o.material_slots) if s.material and s.material.name.endswith(' Hair')}
        bm = bmesh.new(); bm.from_mesh(me); bm.verts.ensure_lookup_table(); seen = set()
        for v0 in bm.verts:
            if v0.index in seen: continue
            st = [v0]; seen.add(v0.index); comp = []
            while st:
                v = st.pop(); comp.append(v.index)
                for e in v.link_edges:
                    w = e.other_vert(v)
                    if w.index not in seen: seen.add(w.index); st.append(w)
            frac = sum(1 for i in comp if hl(dom[i])) / len(comp)
            hair = sum(1 for i in comp if mat[i] in hs) > len(comp) / 2
            zs = sorted((mw @ me.vertices[i].co).z for i in comp); zmed = zs[len(zs) // 2]
            old = frac >= 0.98 or (frac >= 0.5 and not any(dom[i] == 'Bip001 Neck' for i in comp)) or (frac >= 0.5 and (hair or zmed >= head_z)) \
                or (hair and zmed >= neck_z + 0.03 and all(dom[i] == 'Bip001 Neck' or hl(dom[i]) for i in comp))
            new = hair and zs[-1] >= head_z and zmed >= neck_z - 0.05 and frac >= 0.05
            if new and not old:
                top = collections.Counter(dom[i] for i in comp).most_common(2)
                res.append(f'{o.name[:18]} n{len(comp)} z{zs[0]:.2f}..{zs[-1]:.2f} med{zmed:.2f} hf{frac:.2f} {top}')
        bm.free()
    if res:
        print('NEW', os.path.basename(f), f'head_z {head_z:.2f} neck_z {neck_z:.2f}', flush=True)
        for r in res: print('   ', r, flush=True)
print('SCAN DONE', flush=True)
