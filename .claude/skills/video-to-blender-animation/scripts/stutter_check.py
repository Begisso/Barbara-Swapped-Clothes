"""Measure stop-go stutter: per-frame speed of key points; flag frames where speed dips
sharply between moving neighbours, and acceleration spikes.  usage: blender -b X.blend --python stutter_check.py -- [cuts]"""
import bpy, sys
import numpy as np
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
cuts = set(int(c) for c in argv[0].split(',')) if argv else {47}
sc = bpy.context.scene
arm = bpy.data.objects['Avatar_Girl_Catalyst_BarbaraCostumeSummertime']
cam = sc.camera
pts = ['Bip001 Head', 'Bip001 L Hand', 'Bip001 R Hand', 'Bip001 L Foot', 'Bip001 R Foot', 'Bip001 Pelvis', '+HairS L F03', '+SkirtF L B02']
N = sc.frame_end
P = {p: [] for p in pts}
C = []
for f in range(1, N + 1):
    sc.frame_set(f)
    for p in pts:
        P[p].append(np.array(arm.matrix_world @ arm.pose.bones[p].tail))
    m = cam.matrix_world
    C.append(np.concatenate([np.array(m.translation), np.array(m.to_3x3().col[2]) * 2.0]))
def analyse(name, arr):
    arr = np.array(arr)
    v = np.linalg.norm(np.diff(arr, axis=0), axis=1)          # v[i] = speed between frame i+1 and i+2
    a = np.linalg.norm(np.diff(arr, 2, axis=0), axis=1)
    dips, spikes = [], []
    for i in range(3, len(v) - 3):
        f = i + 2
        if any(abs(f - c) <= 2 for c in cuts):
            continue
        nb = 0.5 * (v[i - 3] + v[i + 3])
        if nb > 0.004 and v[i] < 0.35 * nb:
            dips.append(f)
    med = np.median(a) + 1e-6
    for i in range(len(a)):
        f = i + 2
        if any(abs(f - c) <= 2 for c in cuts):
            continue
        if a[i] > 8 * med and a[i] > 0.004:
            spikes.append(f)
    return dips, spikes, float(np.mean(a))
tot_d = tot_s = 0
for p in pts:
    d, s, ma = analyse(p, P[p])
    tot_d += len(d); tot_s += len(s)
    print("STUT %-16s dips %3d spikes %3d meanAcc %.5f  dips@%s" % (p, len(d), len(s), ma, d[:14]))
d, s, ma = analyse('camera', C)
tot_d += len(d); tot_s += len(s)
print("STUT %-16s dips %3d spikes %3d meanAcc %.5f  dips@%s" % ('camera', len(d), len(s), ma, d[:20]))
print("STUT TOTAL dips %d spikes %d" % (tot_d, tot_s))
