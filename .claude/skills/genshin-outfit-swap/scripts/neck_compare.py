"""Old vs new head/neck crops from turnaround PNGs (front + back panel), one row per character.
usage: blender -b --factory-startup --python neck_compare.py -- <out.png> <old_dir> <new_dir> <NNN> [<NNN> ...]"""
import bpy, sys, os
import numpy as np
argv = sys.argv[sys.argv.index('--') + 1:]
OUT, OLD, NEW, NUMS = argv[0], argv[1], argv[2], argv[3:]


def load(d, num):
    f = next(x for x in os.listdir(d) if x.startswith(num + ' ') and x.endswith('.png'))
    im = bpy.data.images.load(os.path.join(d, f))
    W, H = im.size
    a = np.array(im.pixels[:], dtype=np.float32).reshape(H, W, 4)[::-1]
    bpy.data.images.remove(im)
    pw = W // 4
    crops = []
    for panel in (0, 3, 1):
        x0 = panel * pw + pw // 2 - 140
        crops.append(a[60:400, x0:x0 + 280])
    return np.concatenate(crops, axis=1)


rows = []
for n in NUMS:
    o, w = load(OLD, n), load(NEW, n)
    sep = np.full((o.shape[0], 8, 4), 0.8, dtype=np.float32)
    rows.append(np.concatenate([o, sep, w], axis=1))
    rows.append(np.full((6, rows[-1].shape[1], 4), 0.5, dtype=np.float32))
out = np.concatenate(rows, axis=0)[::-1]
img = bpy.data.images.new('nc', out.shape[1], out.shape[0], alpha=True)
img.pixels = out.ravel()
img.filepath_raw = OUT
img.file_format = 'PNG'
img.save()
print('NECKCMP', OUT, out.shape)
