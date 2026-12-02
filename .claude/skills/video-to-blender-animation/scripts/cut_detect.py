import bpy, sys, os
import numpy as np
argv = sys.argv[sys.argv.index("--") + 1:]
indir = argv[0]
prev = None
res = []
for f in range(1, 315):
    p = os.path.join(indir, "f_%04d.jpg" % f)
    im = bpy.data.images.load(p)
    w, h = im.size
    a = np.array(im.pixels[:], dtype=np.float32).reshape(h, w, 4)[:, :, :3]
    bpy.data.images.remove(im)
    # ignore bottom-left stamp area
    a = a[40:, :, :]
    # coarse 8x8 block averages to be robust to effects
    hh, ww = a.shape[0] // 8 * 8, a.shape[1] // 8 * 8
    a = a[:hh, :ww].reshape(hh // 8, 8, ww // 8, 8, 3).mean(axis=(1, 3))
    if prev is not None:
        d = float(np.abs(a - prev).mean())
        res.append((f, d))
    prev = a
vals = np.array([d for _, d in res])
med = np.median(vals)
for f, d in res:
    flag = " <== CUT?" if d > max(4 * med, 0.04) else ""
    print("DIFF %3d %.4f%s" % (f, d, flag))
print("MEDIAN", med)
