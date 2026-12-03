"""Close-up of one height band from four sides, same scale on every build.
blender -b file.blend --python render_zone.py -- out_prefix zc_frac scale_frac"""
import bpy, sys
import numpy as np
a = sys.argv[sys.argv.index('--') + 1:]
OUT, ZC, SC = a[0], float(a[1]), float(a[2])
sc = bpy.context.scene
P = []
for o in bpy.data.objects:
    if o.type == 'MESH' and len(o.data.vertices) > 2000 and not o.hide_render and o.visible_get():
        P += [o.matrix_world @ v.co for v in o.data.vertices][::10]
P = np.array([p[:] for p in P]); lo, hi = P.min(0), P.max(0)
H = hi[2] - lo[2]
cx, cy = (P[:, 0].mean(), P[:, 1].mean())
cam = bpy.data.objects.new('zc', bpy.data.cameras.new('zc')); sc.collection.objects.link(cam); sc.camera = cam
cam.data.type = 'ORTHO'; cam.data.ortho_scale = H * SC
z = lo[2] + H * ZC
sc.render.resolution_x = 700; sc.render.resolution_y = 700; sc.render.resolution_percentage = 100
sc.render.image_settings.file_format = 'PNG'
for n, loc, r in (('f', (cx, cy - 4, z), 0), ('l', (cx - 4, cy, z), -np.pi / 2), ('b', (cx, cy + 4, z), np.pi), ('r', (cx + 4, cy, z), np.pi / 2)):
    cam.location = loc; cam.rotation_euler = (np.pi / 2, 0, r)
    sc.render.filepath = OUT + '_' + n + '.png'
    bpy.ops.render.render(write_still=True)
