import bpy, sys, numpy as np
from mathutils.kdtree import KDTree
argv = sys.argv[sys.argv.index('--') + 1:]
Z0, Z1 = float(argv[0]), float(argv[1])
bpy.context.view_layer.update()
rig = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
loc = np.array(rig.matrix_world.translation)
pts = []
for o in bpy.data.objects:
    if o.type != 'MESH' or not any(m.type == 'ARMATURE' for m in o.modifiers): continue
    if any(k in o.name for k in ('Hair', 'Face', 'EyeStar', 'Neck')): continue
    mw = np.array(o.matrix_world)
    n = len(o.data.vertices); co = np.empty(n * 3); o.data.vertices.foreach_get('co', co)
    P = co.reshape(n, 3) @ mw[:3, :3].T + mw[:3, 3] - loc
    pts.append(P)
P = np.vstack(pts)
# rig-space scale: stage files are donor-sized, compare in units of the head-joint height
hz = (rig.matrix_world @ rig.data.bones['Bip001 Head'].head_local).z - loc[2]
P = P / hz
band = P[(P[:, 2] > Z0) & (P[:, 2] < Z1)]
kd = KDTree(len(band))
for i, p in enumerate(band): kd.insert(p, i)
kd.balance()
d = np.array([kd.find((-p[0], p[1], p[2]))[2] for p in band])
print('SYM', bpy.data.filepath.split('\\')[-1], 'n', len(band), 'mirror-dist (x head-height) median %.4f p90 %.4f p99 %.4f' % (np.median(d), np.percentile(d, 90), np.percentile(d, 99)), flush=True)
L_ = band[band[:, 0] > 0.02]; R_ = band[band[:, 0] < -0.02]
print('EXT', 'L max x %.4f  R max |x| %.4f  back L %.4f R %.4f' % (L_[:, 0].max(), -R_[:, 0].min(), L_[:, 1].max(), R_[:, 1].max()), flush=True)
