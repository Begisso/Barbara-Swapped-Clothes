"""Export the keyed (prior) animation per frame: rig landmarks matching COCO-WholeBody indices,
bone local quats, root loc, main-camera projection.  usage: blender -b prior.blend --python export_prior.py -- out.npz"""
import bpy, sys, os, math
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import barbara_lib as L
from mathutils import Vector, Matrix
out = sys.argv[sys.argv.index("--") + 1:][0]
sc = bpy.context.scene
arm = bpy.data.objects[L.ARM_NAME]
rig = L.Rig(arm)
fmap = L.fcurve_map(arm.animation_data.action)
cam = sc.camera
N = sc.frame_end
# landmark definitions: (bone, point) where point is 'head', 'tail' or a rest-space world offset relative to bone head
def rest_local(bone, world_pt):
    B = rig.B[bone]
    return (B.inverted() @ Vector(world_pt))
LM = {}
LM[0] = ('Bip001 Head', rest_local('Bip001 Head', (0.0, -0.112, 1.352)))      # nose
LM[1] = ('Bip001 Head', rest_local('Bip001 Head', (0.040, -0.090, 1.381)))     # L eye
LM[2] = ('Bip001 Head', rest_local('Bip001 Head', (-0.040, -0.090, 1.381)))    # R eye
LM[3] = ('Bip001 Head', rest_local('Bip001 Head', (0.075, -0.025, 1.365)))     # L ear
LM[4] = ('Bip001 Head', rest_local('Bip001 Head', (-0.075, -0.025, 1.365)))    # R ear
for s, o in (('L', 0), ('R', 1)):
    LM[5 + o] = ('Bip001 %s UpperArm' % s, 'head')
    LM[7 + o] = ('Bip001 %s Forearm' % s, 'head')
    LM[9 + o] = ('Bip001 %s Hand' % s, 'head')
    LM[11 + o] = ('Bip001 %s Thigh' % s, 'head')
    LM[13 + o] = ('Bip001 %s Calf' % s, 'head')
    LM[15 + o] = ('Bip001 %s Foot' % s, 'head')
sx = {'L': 1, 'R': -1}
for s, base in (('L', 17), ('R', 20)):
    toe = rig.B['Bip001 %s Toe0' % s].translation
    ank = rig.B['Bip001 %s Foot' % s].translation
    LM[base] = ('Bip001 %s Foot' % s, rest_local('Bip001 %s Foot' % s, (toe.x - 0.01 * sx[s], toe.y - 0.07, 0.01)))   # big toe
    LM[base + 1] = ('Bip001 %s Foot' % s, rest_local('Bip001 %s Foot' % s, (toe.x + 0.03 * sx[s], toe.y - 0.04, 0.01)))  # small toe
    LM[base + 2] = ('Bip001 %s Foot' % s, rest_local('Bip001 %s Foot' % s, (ank.x, ank.y + 0.04, 0.01)))   # heel
for s, base in (('L', 91), ('R', 112)):
    LM[base] = ('Bip001 %s Hand' % s, 'head')
    LM[base + 5] = ('Bip001 %s Finger1' % s, 'head')
    LM[base + 8] = ('Bip001 %s Finger12' % s, 'tail')
    LM[base + 9] = ('Bip001 %s Finger2' % s, 'head')
    LM[base + 12] = ('Bip001 %s Finger22' % s, 'tail')
    LM[base + 17] = ('Bip001 %s Finger4' % s, 'head')
    LM[base + 4] = ('Bip001 %s Finger02' % s, 'tail')
idx = sorted(LM)
J = np.zeros((N, 133, 3), np.float32)
Jmask = np.zeros(133, bool)
Jmask[idx] = True
names = [b.name for b in rig.order]
Q = np.zeros((N, len(names), 4), np.float32)
LOC = np.zeros((N, 3), np.float32)
CAMM = np.zeros((N, 4, 4), np.float32)
LENS = np.zeros(N, np.float32)
for f in range(1, N + 1):
    bases = L.eval_bases(rig, fmap, f)
    M = rig.fk(bases)
    for i in idx:
        bn, pt = LM[i]
        if pt == 'head':
            p = M[bn].translation
        elif pt == 'tail':
            p = M[bn] @ Vector((0, rig.length[bn], 0))
        else:
            p = M[bn] @ pt
        J[f - 1, i] = p
    for k, n in enumerate(names):
        Q[f - 1, k] = tuple(bases[n][1])
    LOC[f - 1] = tuple(bases[L.ROOT][0])
    sc.frame_set(f)
    CAMM[f - 1] = np.array(cam.matrix_world)
    LENS[f - 1] = cam.data.lens
np.savez_compressed(out, J=J, Jmask=Jmask, Q=Q, names=np.array(names), LOC=LOC, CAMM=CAMM, LENS=LENS,
                    sensor=cam.data.sensor_width)
print("EXPORTED", out, J.shape)
