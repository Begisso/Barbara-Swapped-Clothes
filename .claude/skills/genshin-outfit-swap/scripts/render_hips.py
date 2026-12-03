"""Render around the hip centre (mid of the thigh joints) at a fixed size in Barbara-scale metres, so a donor (scaled by
s = Barbara head height / donor head height) and its build line up for overlays.
blender -b file.blend --python render_hips.py -- out_prefix dz ortho views [barbara_head_z]
(with barbara_head_z the file is treated as a donor: camera scaled by 1/s about its own hip centre)"""
import bpy, sys, os
import numpy as np
a = sys.argv[sys.argv.index('--') + 1:]
OUT, DZ, SC, VIEWS = a[0], float(a[1]), float(a[2]), a[3]
arm = max((o for o in bpy.data.objects if o.type == 'ARMATURE' and 'Bip001 Pelvis' in o.data.bones), key=lambda o: len(o.data.bones))
mw = arm.matrix_world
J = {n: np.array(mw @ arm.data.bones[n].head_local) for n in ('Bip001 L Thigh', 'Bip001 R Thigh', 'Bip001 Head')}
loc = np.array(mw.translation)
hip = (J['Bip001 L Thigh'] + J['Bip001 R Thigh']) / 2
k = 1.0
if len(a) > 4:
    k = (J['Bip001 Head'][2] - loc[2]) / float(a[4])      # donor size / Barbara size
sc = bpy.context.scene
cam = bpy.data.objects.new('zc', bpy.data.cameras.new('zc')); sc.collection.objects.link(cam); sc.camera = cam
cam.data.type = 'ORTHO'; cam.data.ortho_scale = SC * k
sc.render.resolution_x = 700; sc.render.resolution_y = 700
sc.render.film_transparent = True
if os.environ.get('WB'):
    sc.render.engine = 'BLENDER_WORKBENCH'; sc.display.shading.light = 'STUDIO'; sc.display.shading.color_type = 'SINGLE'; sc.display.shading.show_cavity = True
sc.render.image_settings.file_format = 'PNG'; sc.render.image_settings.color_mode = 'RGBA'
ANG = {'f': 0, 'l': -np.pi / 2, 'b': np.pi, 'r': np.pi / 2, 'q': -np.pi / 4, 'w': np.pi / 4}
for v in VIEWS:
    r = ANG[v]
    cam.location = (hip[0] + 4 * np.sin(r), hip[1] - 4 * np.cos(r), hip[2] + DZ * k); cam.rotation_euler = (np.pi / 2, 0, r)
    sc.render.filepath = OUT + '_' + v + '.png'
    bpy.ops.render.render(write_still=True)
print('HIPS k', round(k, 4))
