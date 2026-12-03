import bpy, numpy as np
rig = next(o for o in bpy.data.objects if o.type == 'ARMATURE' and 'Bip001 L Hand' in o.data.bones)
J = {b.name: np.array(rig.matrix_world @ b.head_local) for b in rig.data.bones}
par = {b.name: (b.parent.name if b.parent else '-') for b in rig.data.bones}
A, H = J['Bip001 L UpperArm'], J['Bip001 L Hand']; u = (H - A) / np.linalg.norm(H - A); L = np.linalg.norm(H - A)
E = J['Bip001 L Forearm']
print('BONES elbow t=%.2f' % (((E - A) @ u) / L), 'elbow off-line %.1fmm' % (np.linalg.norm((E - A) - ((E - A) @ u) * u) * 1000))
acc = {}
for o in bpy.data.objects:
    if o.type != 'MESH' or o.name.startswith(('Face', 'EyeStar')) or not any(m.type == 'ARMATURE' for m in o.modifiers): continue
    gn = {g.index: g.name for g in o.vertex_groups}
    mw = np.array(o.matrix_world)
    co = np.empty(len(o.data.vertices) * 3); o.data.vertices.foreach_get('co', co); co = co.reshape(-1, 3) @ mw[:3, :3].T + mw[:3, 3]
    for v in o.data.vertices:
        if v.groups:
            g = gn.get(max(v.groups, key=lambda x: x.weight).group)
            p = co[v.index]; t = ((p - A) @ u) / L
            if -0.1 < t < 1.05 and np.linalg.norm((p - A) - ((p - A) @ u) * u) < 0.12 and p[0] > 0.1:
                acc.setdefault(g, []).append(t)
for g, ts in sorted(acc.items(), key=lambda kv: np.median(kv[1])):
    if len(ts) >= 15:
        print('G %-26s parent %-24s n=%4d t %.2f..%.2f med %.2f' % (g, par.get(g, '?'), len(ts), np.percentile(ts, 5), np.percentile(ts, 95), np.median(ts)))
