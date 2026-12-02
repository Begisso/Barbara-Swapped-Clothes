"""Barbara's silhouette edge (red, from 002 Summertime's turnaround alpha) on other turnaround PNGs (same camera).
Crops one panel and a vertical range. usage: blender -b --factory-startup --python overlay_png.py --
  <out.png> <ref.png> <panel 0-3> <y0> <y1> <png> [<png> ...]   (y from the top)"""
import bpy, sys
import numpy as np
argv = sys.argv[sys.argv.index('--') + 1:]
OUT, REF, PANEL, Y0, Y1, SRCS = argv[0], argv[1], int(argv[2]), int(argv[3]), int(argv[4]), argv[5:]


def load(p):
    im = bpy.data.images.load(p)
    a = np.array(im.pixels[:], dtype=np.float32).reshape(im.size[1], im.size[0], 4)[::-1]
    bpy.data.images.remove(im)
    return a


def panel(a):
    pw = a.shape[1] // 4
    return a[Y0:Y1, PANEL * pw + pw // 6:(PANEL + 1) * pw - pw // 6]


def edge(m):
    er = m.copy()
    er[1:] &= m[:-1]
    er[:-1] &= m[1:]
    er[:, 1:] &= m[:, :-1]
    er[:, :-1] &= m[:, 1:]
    e = m & ~er
    e2 = e.copy()
    e2[1:] |= e[:-1]
    e2[:, 1:] |= e[:, :-1]
    return e2


ref = panel(load(REF))
E = edge(ref[..., 3] > 0.5)
cols = []
for p in [REF] + SRCS:
    a = panel(load(p))
    rgb = a[..., :3] * a[..., 3:4] + 0.12 * (1 - a[..., 3:4])
    rgb[E] = (1.0, 0.1, 0.1)
    c = np.dstack([rgb, np.ones(rgb.shape[:2])])
    c[:, :2, :3] = 0.6
    cols.append(c)
s = np.concatenate(cols, axis=1)[::-1]
img = bpy.data.images.new('o', s.shape[1], s.shape[0], alpha=True)
img.pixels = s.ravel()
img.filepath_raw = OUT
img.file_format = 'PNG'
img.save()
print('OVL', OUT, s.shape, flush=True)
