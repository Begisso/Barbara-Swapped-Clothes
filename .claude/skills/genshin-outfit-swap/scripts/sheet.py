"""blender -b --factory-startup --python sheet.py -- <out.png> <cols> <height> img1 img2 ..."""
import bpy, sys
import numpy as np
argv = sys.argv[sys.argv.index("--") + 1:]
out, cols, H = argv[0], int(argv[1]), int(argv[2])
files = argv[3:]


def load(fp):
    im = bpy.data.images.load(fp)
    a = np.array(im.pixels[:], dtype=np.float32).reshape(im.size[1], im.size[0], 4)[::-1]
    bpy.data.images.remove(im)
    h, w = a.shape[:2]
    W = int(w * H / h)
    return a[(np.arange(H) * h / H).astype(int)][:, (np.arange(W) * w / W).astype(int)]


ims = [load(f) for f in files]
rows = [np.concatenate(ims[i:i + cols], axis=1) for i in range(0, len(ims), cols)]
W = max(r.shape[1] for r in rows)
rows = [np.pad(r, ((0, 0), (0, W - r.shape[1]), (0, 0)), constant_values=1.0) for r in rows]
s = np.concatenate(rows, axis=0)
img = bpy.data.images.new('sheet', s.shape[1], s.shape[0])
img.pixels = s[::-1].ravel()
img.filepath_raw = out
img.file_format = 'PNG'
img.save()
print("SHEET", out, flush=True)
