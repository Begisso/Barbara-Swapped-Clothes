import bpy, sys, json, os
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bodyfit4 as bf4
pj = json.load(open(sys.argv[sys.argv.index('--') + 1]))
v4 = pj['v4']
F = bf4.frames(pj['BJ'], v4['zc'], v4.get('off'))
R = {c: np.array(t) for c, t in v4['R'].items()}
rig = next(o for o in bpy.data.objects if o.type == 'ARMATURE' and o.name.endswith('Rig'))
outfit = [o for o in bpy.data.objects if o.type == 'MESH' and '| Outfit' in o.name]
loc = np.array(rig.matrix_world.translation)
D = bf4.measure(outfit, loc, F, v4['zc'])
for c in ('L arm', 'R arm'):
    q = D[c] / R[c]
    rows = []
    for i in range(0, bf4.NT, 4):
        qi = q[i][np.isfinite(q[i])]
        rows.append('%d:%s' % (i, ('%.2f/%.2f' % (np.median(qi), np.percentile(qi, 90))) if len(qi) else '-'))
    print('Q', c, ' '.join(rows))
