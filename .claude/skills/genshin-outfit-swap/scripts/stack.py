"""Stack PNGs vertically (same width). usage: blender -b --factory-startup --python stack.py -- <out.png> <png> [...]"""
import bpy, sys
import numpy as np
argv = sys.argv[sys.argv.index('--') + 1:]
rows = []
for p in argv[1:]:
    im = bpy.data.images.load(p)
    rows.append(np.array(im.pixels[:], dtype=np.float32).reshape(im.size[1], im.size[0], 4))
    bpy.data.images.remove(im)
w = max(r.shape[1] for r in rows)
rows = [np.pad(r, ((0, 2), (0, w - r.shape[1]), (0, 0)), constant_values=1.0) for r in rows]
s = np.concatenate(rows[::-1], axis=0)
img = bpy.data.images.new('s', s.shape[1], s.shape[0], alpha=True)
img.pixels = s.ravel()
img.filepath_raw = argv[0]
img.file_format = 'PNG'
img.save()
print('STACK', argv[0], s.shape, flush=True)
