"""donor | build | build with the donor's silhouette outline (cyan), per view; one row per outfit.
blender -b --python ovl_compose.py -- dir out.png views prefix name1 name2 ..."""
import bpy, sys, os
import numpy as np
a = sys.argv[sys.argv.index('--') + 1:]
D, OUT, VIEWS, PRE, NAMES = a[0], a[1], a[2], a[3], a[4:]


def load(p):
    im = bpy.data.images.load(p)
    w, h = im.size
    px = np.empty(w * h * 4, np.float32)
    im.pixels.foreach_get(px)
    bpy.data.images.remove(im)
    return px.reshape(h, w, 4)


rows = []
for n in NAMES:
    row = []
    for v in VIEWS:
        dp, bp = os.path.join(D, f'don_{n}_{v}.png'), os.path.join(D, f'{PRE}_{n}_{v}.png')
        if not (os.path.exists(dp) and os.path.exists(bp)):
            row += [np.zeros((700, 700, 4), np.float32)] * 3
            continue
        d, b = load(dp), load(bp)
        bg = np.array([0.24, 0.24, 0.24, 1.0], np.float32)
        def flat(x):
            al = x[..., 3:4]
            return x * al + bg * (1 - al)
        m = d[..., 3] > 0.4
        edge = m & ~(np.roll(m, 1, 0) & np.roll(m, -1, 0) & np.roll(m, 1, 1) & np.roll(m, -1, 1))
        edge |= np.roll(edge, 1, 1)
        o = flat(b).copy()
        o[edge] = [0.0, 1.0, 1.0, 1.0]
        row += [flat(d), flat(b), o]
    rows.append(np.concatenate(row, axis=1))
img = np.concatenate(rows[::-1], axis=0)       # blender images start at the bottom row
h, w = img.shape[:2]
out = bpy.data.images.new('ovl', w, h, alpha=True)
out.pixels.foreach_set(img.ravel())
out.filepath_raw = OUT
out.file_format = 'PNG'
out.save()
print('SAVED', OUT, w, h)
