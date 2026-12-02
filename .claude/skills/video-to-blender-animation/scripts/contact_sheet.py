import bpy, sys, os
import numpy as np
argv = sys.argv[sys.argv.index("--") + 1:]
indir, outpath, start, end, step, cols = argv[0], argv[1], int(argv[2]), int(argv[3]), int(argv[4]), int(argv[5])
prefix = argv[6] if len(argv) > 6 else "f_"
frames = list(range(start, end + 1, step))
imgs = []
for f in frames:
    p = os.path.join(indir, "%s%04d.jpg" % (prefix, f))
    if not os.path.exists(p):
        continue
    im = bpy.data.images.load(p)
    w, h = im.size
    a = np.array(im.pixels[:], dtype=np.float32).reshape(h, w, 4)
    imgs.append(a)
    bpy.data.images.remove(im)
h, w = imgs[0].shape[:2]
rows = (len(imgs) + cols - 1) // cols
pad = 4
sheet = np.ones(((h + pad) * rows, (w + pad) * cols, 4), dtype=np.float32)
for i, a in enumerate(imgs):
    r, c = divmod(i, cols)
    # images are stored bottom-up; place rows from top visually
    rr = rows - 1 - r
    sheet[rr * (h + pad):rr * (h + pad) + h, c * (w + pad):c * (w + pad) + w] = a
out = bpy.data.images.new("sheet", sheet.shape[1], sheet.shape[0], alpha=True)
out.pixels[:] = sheet.ravel()
out.filepath_raw = outpath
out.file_format = 'JPEG'
out.save()
print("SAVED", outpath, sheet.shape, flush=True)
