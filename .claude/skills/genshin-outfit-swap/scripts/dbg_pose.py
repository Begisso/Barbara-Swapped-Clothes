"""blender -b single.blend --python dbg_pose.py -- out.blend scale pitch mx my mz : pose the hat cluster(s) of a built single"""
import bpy, sys, os
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import headacc
get = lambda n: next(o for o in bpy.data.objects if n in o.name and o.type == 'MESH')
hats = [o for o in bpy.data.objects if 'Head Accessories' in o.name and o.type == 'MESH']
hair, face = get('Barbara Hair'), get('Barbara Face')
hc, _ = headacc.head_centre(face)
a = sys.argv[sys.argv.index('--') + 1:]
v = [float(x) for x in a[1:]]
rig = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
hz = (rig.matrix_world @ rig.data.bones['Bip001 Head'].head_local).z
for cl, cover in headacc.hat_clusters(hats, hc, hz):
    print('CLUSTER', cover, sum(len(c) for _, c in cl))
    headacc.pose_hat(cl, hc, scale=v[0], pitch=v[1], move=tuple(v[2:5]))
bpy.ops.wm.save_as_mainfile(filepath=a[0])
