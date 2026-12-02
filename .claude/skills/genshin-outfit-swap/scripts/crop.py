"""Crop rectangles (top-left origin, pixels) out of a PNG and put them side by side.
usage: blender -b --factory-startup --python crop.py -- <in.png> <out.png> x0,y0,x1,y1 [x0,y0,x1,y1 ...]"""
import bpy, sys
import numpy as np
argv = sys.argv[sys.argv.index('--') + 1:]
im = bpy.data.images.load(argv[0])
W, H = im.size
a = np.array(im.pixels[:], dtype=np.float32).reshape(H, W, 4)[::-1]      # top-down
parts = []
for r in argv[2:]:
    x0, y0, x1, y1 = (int(v) for v in r.split(','))
    parts.append(a[y0:y1, x0:x1])
h = max(p.shape[0] for p in parts)
parts = [np.pad(p, ((0, h - p.shape[0]), (0, 4), (0, 0)), constant_values=0.4) for p in parts]
out = np.concatenate(parts, axis=1)[::-1]
img = bpy.data.images.new('crop', out.shape[1], out.shape[0], alpha=True)
img.pixels = out.ravel()
img.filepath_raw = argv[1]
img.file_format = 'PNG'
img.save()
print('CROP', argv[1], out.shape)
