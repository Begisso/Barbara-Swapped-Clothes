"""Jitter / stutter metric: RMS of each trajectory's deviation from its own smooth (Savitzky-Golay 15, cubic)
version, in mm (high-frequency wobble, stop-go). Excludes +-3 frames around cuts.
usage: blender -b X.blend --python jitter_check.py -- [cuts]"""
import bpy, sys
import numpy as np
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
cuts = [int(c) for c in argv[0].split(',')] if argv else [47]
win = int(argv[1]) if len(argv) > 1 else 15
sc = bpy.context.scene
arm = bpy.data.objects['Avatar_Girl_Catalyst_BarbaraCostumeSummertime']
cam = sc.camera
pts = ['Bip001 Head', 'Bip001 L Hand', 'Bip001 R Hand', 'Bip001 L Foot', 'Bip001 R Foot', 'Bip001 Pelvis',
       '+HairS L F03', '+SkirtF L B02', '+WaistBagS L A01']
N = sc.frame_end
T = {p: [] for p in pts}
T['cam_pos'] = []
T['cam_aim'] = []
for f in range(1, N + 1):
    sc.frame_set(f)
    for p in pts:
        T[p].append(np.array(arm.matrix_world @ arm.pose.bones[p].tail))
    m = cam.matrix_world
    T['cam_pos'].append(np.array(m.translation))
    T['cam_aim'].append(np.array(m.translation) - np.array(m.to_3x3().col[2]) * 2.0)
half = win // 2
x = np.arange(-half, half + 1)
c = np.linalg.pinv(np.vander(x, min(4, win - 1), increasing=True))[0]
mask = np.ones(N, bool)
for k in cuts:
    mask[max(0, k - 1 - 3):k - 1 + 3] = False
mask[:half] = mask[-half:] = False
tot = []
for k, arr in T.items():
    a = np.array(arr)
    sm = np.array([c @ a[i - half:i + half + 1] if half <= i < N - half else a[i] for i in range(N)])
    r = np.linalg.norm(a - sm, axis=1)[mask] * 1000.0
    tot.append(np.sqrt((r ** 2).mean()))
    print("JIT %-18s rms %.2f mm  p95 %.2f mm  max %.1f mm @%d" % (k, tot[-1], np.percentile(r, 95), r.max(), int(np.argmax(np.where(mask, np.linalg.norm(a - sm, axis=1), 0))) + 1))
print("JIT MEAN %.2f mm" % np.mean(tot))
