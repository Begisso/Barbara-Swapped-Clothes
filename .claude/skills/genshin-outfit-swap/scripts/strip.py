"""Side-by-side strip of one turnaround panel from several PNGs, with horizontal guide lines.
usage: blender -b --factory-startup --python strip.py -- <out.png> <panel 0-3> <guide_step_px> <png> [<png> ...]"""
import bpy, sys
import numpy as np
argv = sys.argv[sys.argv.index('--') + 1:]
OUT, PANEL, STEP, SRCS = argv[0], int(argv[1]), int(argv[2]), argv[3:]
cols = []
for p in SRCS:
    im = bpy.data.images.load(p)
    W, H = im.size
    a = np.array(im.pixels[:], dtype=np.float32).reshape(H, W, 4)
    pw = W // 4
    c = a[:, PANEL * pw + pw // 6: (PANEL + 1) * pw - pw // 6].copy()
    if STEP:
        for y in range(0, H, STEP):
            m = c[y, :, :3].sum(-1) < 0.05
            c[y, m, :3] = (0.35, 0.35, 0.35)
    c[:, :2, :3] = 0.6
    cols.append(c)
strip = np.concatenate(cols, axis=1)
H, W = strip.shape[:2]
img = bpy.data.images.new('strip', W, H, alpha=True)
img.pixels = strip.ravel()
img.filepath_raw = OUT
img.file_format = 'PNG'
img.save()
print('STRIP', OUT, W, H)
