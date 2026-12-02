"""Contact sheets of one turnaround panel for many PNGs (grid, downscaled), with the entry number drawn as dots-free label row.
usage: blender -b --factory-startup --python contact.py -- <out_prefix> <panel 0-3> <cols> <per_sheet> <scale> <png> [<png> ...]"""
import bpy, sys
import numpy as np
argv = sys.argv[sys.argv.index('--') + 1:]
OUT, PANEL, COLS, PER, SCALE, SRCS = argv[0], int(argv[1]), int(argv[2]), int(argv[3]), int(argv[4]), argv[5:]
tiles = []
for p in SRCS:
    im = bpy.data.images.load(p)
    W, H = im.size
    a = np.array(im.pixels[:], dtype=np.float32).reshape(H, W, 4)
    bpy.data.images.remove(im)
    pw = W // 4
    c = a[:, PANEL * pw + pw // 6: (PANEL + 1) * pw - pw // 6]
    c = c[::SCALE, ::SCALE].copy()
    c[..., :3] = c[..., :3] * c[..., 3:4] + 0.08 * (1 - c[..., 3:4])
    c[..., 3] = 1
    c[:, :1, :3] = 0.5
    c[:1, :, :3] = 0.5
    tiles.append(c)
h, w = tiles[0].shape[:2]
for s in range(0, len(tiles), PER):
    group = tiles[s:s + PER]
    rows = []
    for i in range(0, len(group), COLS):
        r = group[i:i + COLS]
        while len(r) < COLS:
            r.append(np.zeros((h, w, 4), np.float32))
        rows.append(np.concatenate(r, axis=1))
    sheet = np.concatenate(rows[::-1], axis=0)
    img = bpy.data.images.new('c', sheet.shape[1], sheet.shape[0], alpha=True)
    img.pixels = sheet.ravel()
    fp = f'{OUT}_{s // PER + 1}.png'
    img.filepath_raw = fp
    img.file_format = 'PNG'
    img.save()
    print('SHEET', fp, sheet.shape, flush=True)
