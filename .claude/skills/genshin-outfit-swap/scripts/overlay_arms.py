import bpy, sys, numpy as np
a = sys.argv[sys.argv.index('--') + 1:]
D, base, out = a[0], a[1], a[2]
names = a[3:]
def load(p):
    im = bpy.data.images.load(p); w, h = im.size
    px = np.array(im.pixels[:], np.float32).reshape(h, w, 4); return px
tiles = []
for view in ('front', 'top'):
    B = load(f'{D}/af_{base}_{view}.png')
    for n in names:
        O = load(f'{D}/af_{n}_{view}.png')
        img = np.ones_like(B); img[..., :3] = 0.95
        mB = B[..., 3] > 0.5
        img[mB, :3] = 0.25 + 0.5 * B[mB, :3]          # Barbara's own arm, darkened
        m = O[..., 3] > 0.5
        e = m & ~(np.roll(m, 1, 0) & np.roll(m, -1, 0) & np.roll(m, 1, 1) & np.roll(m, -1, 1))
        e = e | np.roll(e, 1, 0) | np.roll(e, 1, 1)
        img[e, :3] = (1.0, 0.1, 0.1)
        tiles.append(img)
rows = [np.concatenate(tiles[i * len(names):(i + 1) * len(names)], 1) for i in range(2)]
T = np.concatenate(rows, 0)
h, w = T.shape[:2]
im = bpy.data.images.new('ov', w, h, alpha=True); im.pixels = T.ravel(); im.filepath_raw = out; im.file_format = 'PNG'; im.save()
print('SAVED', out, w, h)
