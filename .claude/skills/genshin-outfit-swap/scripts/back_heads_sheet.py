"""Grid of back-view (and side-view) head crops of every turnaround PNG, numbered in reading order.
usage: blender -b --factory-startup --python back_heads_sheet.py -- <dir> <out.png> [cols=16] [panel=3]"""
import bpy, sys, os
import numpy as np
argv = sys.argv[sys.argv.index('--') + 1:]
D, OUT = argv[0], argv[1]
opts = dict(a.split('=', 1) for a in argv[2:] if '=' in a)
COLS, PANEL = int(opts.get('cols', 16)), int(opts.get('panel', 3))
files = sorted(f for f in os.listdir(D) if f.endswith('.png') and f[:3].isdigit())
tiles = []
for f in files:
    im = bpy.data.images.load(os.path.join(D, f))
    W, H = im.size
    a = np.array(im.pixels[:], dtype=np.float32).reshape(H, W, 4)[::-1]
    bpy.data.images.remove(im)
    pw = W // 4
    x0 = PANEL * pw + pw // 2 - 150
    c = a[40:400:2, x0:x0 + 300:2].copy()
    c[:, :1, :3] = 0.5
    c[:1, :, :3] = 0.5
    # tile number as a bar code of dots along the top: hundreds/tens/ones (no font in factory startup)
    n = int(f[:3])
    for k, d in enumerate((n // 100, (n // 10) % 10, n % 10)):
        for j in range(d):
            y, x = 4 + k * 5, 4 + j * 5
            c[y:y + 3, x:x + 3, :3] = (1, 0.8, 0)
            c[y:y + 3, x:x + 3, 3] = 1
    tiles.append(c)
    print('TILE', len(tiles) - 1, f, flush=True)
h, w = tiles[0].shape[:2]
while len(tiles) % COLS:
    tiles.append(np.zeros((h, w, 4), np.float32))
rows = [np.concatenate(tiles[i:i + COLS], axis=1) for i in range(0, len(tiles), COLS)]
out = np.concatenate(rows, axis=0)
bg = np.array([0.12, 0.12, 0.14])
out[..., :3] = out[..., :3] * out[..., 3:4] + bg * (1 - out[..., 3:4])
out[..., 3] = 1
out = out[::-1]
img = bpy.data.images.new('bh', out.shape[1], out.shape[0], alpha=True)
img.pixels = out.ravel()
img.filepath_raw = OUT
img.file_format = 'PNG'
img.save()
print('SHEET', OUT, out.shape)
