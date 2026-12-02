import bpy, sys
import numpy as np
from mathutils import Vector
OUT = sys.argv[sys.argv.index('--') + 1]
sc = bpy.context.scene
P = []
for o in bpy.data.objects:
    if o.type == 'MESH' and len(o.data.vertices) > 2000 and not o.hide_render:
        P += [o.matrix_world @ v.co for v in o.data.vertices][::10]
P = np.array([p[:] for p in P]); lo, hi = P.min(0), P.max(0)
cam = bpy.data.objects.new('c', bpy.data.cameras.new('c')); sc.collection.objects.link(cam); sc.camera = cam
cam.data.type = 'ORTHO'; cam.data.ortho_scale = (hi[2] - lo[2]) * 0.6
z = lo[2] + (hi[2] - lo[2]) * 0.6
sc.render.resolution_x = sc.render.resolution_y = 700; sc.render.resolution_percentage = 100
sc.render.filepath = OUT; sc.render.image_settings.file_format = 'PNG'
cam.location = (0, 4, z); cam.rotation_euler = (np.pi / 2, 0, np.pi)
bpy.ops.render.render(write_still=True)
