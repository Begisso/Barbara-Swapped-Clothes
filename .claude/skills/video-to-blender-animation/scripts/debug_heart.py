import bpy, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import barbara_lib as L
import anim_data as D
from mathutils import Vector
arm = bpy.data.objects[L.ARM_NAME]
rig = L.Rig(arm)
M = rig.fk(rig.solve(D.P['c102']))
for s in 'LR':
    p = 'Bip001 %s ' % s
    w = M[p + 'Hand'].translation
    e = M[p + 'Forearm'].translation
    tips = {k: M[p + 'Finger%d2' % k] @ Vector((0, rig.length[p + 'Finger%d2' % k], 0)) for k in (0, 1, 2)}
    print(s, "elbow", tuple(round(v, 3) for v in e), "wrist", tuple(round(v, 3) for v in w),
          "thumb", tuple(round(v, 3) for v in tips[0]), "index", tuple(round(v, 3) for v in tips[1]), "middle", tuple(round(v, 3) for v in tips[2]))
