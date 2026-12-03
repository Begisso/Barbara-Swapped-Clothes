"""Close-up around a bone from several sides, size in metres (same framing on donor and result).
blender -b file.blend --python render_bone.py -- out_prefix bone dz ortho_m [views]
views: letters from f l b r and q (front 3/4 left) w (front 3/4 right)"""
import bpy, sys, os
import numpy as np
a = sys.argv[sys.argv.index('--') + 1:]
OUT, BONE, DZ, SC = a[0], a[1], float(a[2]), float(a[3])
VIEWS = a[4] if len(a) > 4 else 'flbr'
sc = bpy.context.scene
arm = max((o for o in bpy.data.objects if o.type == 'ARMATURE' and BONE in o.data.bones), key=lambda o: len(o.data.bones))
p = arm.matrix_world @ arm.data.bones[BONE].head_local
cam = bpy.data.objects.new('zc', bpy.data.cameras.new('zc')); sc.collection.objects.link(cam); sc.camera = cam
cam.data.type = 'ORTHO'; cam.data.ortho_scale = SC
z = p.z + DZ
sc.render.resolution_x = 700; sc.render.resolution_y = 700; sc.render.resolution_percentage = 100
sc.render.image_settings.file_format = 'PNG'
if os.environ.get('WB'):
    sc.render.engine = 'BLENDER_WORKBENCH'; sc.display.shading.light = 'STUDIO'; sc.display.shading.color_type = 'MATERIAL' if os.environ.get('WB') == 'm' else 'SINGLE'; sc.display.shading.show_cavity = True
ANG = {'f': 0, 'l': -np.pi / 2, 'b': np.pi, 'r': np.pi / 2, 'q': -np.pi / 4, 'w': np.pi / 4}
for n in VIEWS:
    r = ANG[n]
    cam.location = (p.x + 4 * np.sin(r), p.y - 4 * np.cos(r), z); cam.rotation_euler = (np.pi / 2, 0, r)
    sc.render.filepath = OUT + '_' + n + '.png'
    bpy.ops.render.render(write_still=True)

