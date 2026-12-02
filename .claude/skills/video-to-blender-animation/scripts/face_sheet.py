import bpy, sys, os, math
import numpy as np
sys.path.insert(0, os.path.dirname(__file__))
from mathutils import Vector
import barbara_lib as L

argv = sys.argv[sys.argv.index("--") + 1:]
outdir = argv[0]
sc = bpy.context.scene
sc.render.engine = 'BLENDER_EEVEE'
try:
    sc.eevee.taa_render_samples = 8
except Exception:
    pass
cam_data = bpy.data.cameras.new("FaceCam")
cam = bpy.data.objects.new("FaceCam", cam_data)
sc.collection.objects.link(cam)
cam.location = (0, -0.75, 1.385)
cam.rotation_mode = 'QUATERNION'
cam.rotation_quaternion = L.look_at_quat(cam.location, (0, 0, 1.385))
cam_data.lens = 120
sc.camera = cam
sc.render.resolution_x = 240
sc.render.resolution_y = 240
sc.render.image_settings.file_format = 'PNG'
face = bpy.data.objects['Face']
kb = face.data.shape_keys.key_blocks
names = [k.name for k in kb][1:]
tiles = []
for i, n in enumerate(['__basis__'] + names):
    for k in kb[1:]:
        k.value = 0.0
    if n != '__basis__':
        kb[n].value = 1.0
    p = os.path.join(outdir, "face_%02d.png" % i)
    sc.render.filepath = p
    bpy.ops.render.render(write_still=True)
    im = bpy.data.images.load(p)
    a = np.array(im.pixels[:], dtype=np.float32).reshape(240, 240, 4)
    bpy.data.images.remove(im)
    tiles.append(a)
    print("TILE", i, n, flush=True)
cols = 7
rows = (len(tiles) + cols - 1) // cols
sheet = np.ones((rows * 244, cols * 244, 4), dtype=np.float32)
for i, a in enumerate(tiles):
    r, c = divmod(i, cols)
    rr = rows - 1 - r
    sheet[rr * 244:rr * 244 + 240, c * 244:c * 244 + 240] = a
out = bpy.data.images.new("sheet", sheet.shape[1], sheet.shape[0], alpha=True)
out.pixels[:] = sheet.ravel()
out.filepath_raw = os.path.join(outdir, "face_sheet.jpg")
out.file_format = 'JPEG'
out.save()
print("SAVED")
