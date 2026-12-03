"""All surfaces crossed by rays from the left leg axis (distance mm, material) at a few heights below the thigh joint.
blender -b file.blend --python ray_layers.py -- name_filter dz1,dz2,... [chain]"""
import bpy, sys
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
a = sys.argv[sys.argv.index('--') + 1:]
FILT = '' if a[0] == 'ALL' else a[0]
DZS = [float(x) for x in a[1].split(',')]
CH = a[2] if len(a) > 2 else 'L'
arm = max((o for o in bpy.data.objects if o.type == 'ARMATURE' and 'Bip001 Pelvis' in o.data.bones), key=lambda o: len(o.data.bones))
J = {b.name: np.array(arm.matrix_world @ b.head_local) for b in arm.data.bones}
V, T, M = [], [], []
nv = 0
for o in bpy.data.objects:
    if o.type != 'MESH' or not o.visible_get() or FILT not in o.name:
        continue
    me = o.data
    me.calc_loop_triangles()
    mw = np.array(o.matrix_world)
    co = np.array([v.co[:] for v in me.vertices])
    if not len(co):
        continue
    P = co @ mw[:3, :3].T + mw[:3, 3]
    for lt in me.loop_triangles:
        T.append([nv + i for i in lt.vertices])
        s = o.material_slots[lt.material_index].material if lt.material_index < len(o.material_slots) else None
        M.append((s.name if s else '-').replace('HoYoverse - ', '')[:34])
    V += [Vector(p) for p in P]
    nv += len(P)
bvh = BVHTree.FromPolygons(V, T, all_triangles=True)
print('BVH', len(V), len(T), arm.name)
A, B_ = J[f'Bip001 {CH} Thigh'], J[f'Bip001 {CH} Calf']
u = (B_ - A) / np.linalg.norm(B_ - A)
fwd = np.array([0, -1.0, 0]); fwd -= u * (fwd @ u); fwd /= np.linalg.norm(fwd)
side = np.cross(u, fwd)
for dz in DZS:
    o = A + u * (dz / max(-u[2], 1e-3))
    print(f'--- {dz*100:.0f} cm below thigh joint (z {o[2]:.3f})', 'nearest', bvh.find_nearest(Vector(o))[3])
    for nm, d in (('front', fwd), ('out', side if CH == 'L' and side[0] > 0 else -side), ('back', -fwd), ('in', -side if CH == 'L' and side[0] > 0 else side), ('front-out', (fwd + (side if side[0] > 0 else -side)) / 1.414)):
        org = Vector(o)
        hits = []
        dist = 0.0
        for _ in range(8):
            h = bvh.ray_cast(org, Vector(d), 0.25 - dist)
            if h[0] is None:
                break
            dist += h[3]
            hits.append(f'{dist*1000:.0f}:{M[h[2]]}')
            org = h[0] + Vector(d) * 0.0005
            dist += 0.0005
        print(f'  {nm:9s}', ' | '.join(hits))



