"""Close-up around a bone: toon render + material mask (Barbara skin = green, donor Body-type = red, others grey).
blender -b file.blend --python render_matmask.py -- out_prefix bone dz ortho views"""
import bpy, sys
import numpy as np
a = sys.argv[sys.argv.index('--') + 1:]
OUT, BONE, DZ, SC, VIEWS = a[0], a[1], float(a[2]), float(a[3]), a[4]
sc = bpy.context.scene
arm = max((o for o in bpy.data.objects if o.type == 'ARMATURE' and BONE in o.data.bones), key=lambda o: len(o.data.bones))
p = arm.matrix_world @ arm.data.bones[BONE].head_local
cam = bpy.data.objects.new('zc', bpy.data.cameras.new('zc')); sc.collection.objects.link(cam); sc.camera = cam
cam.data.type = 'ORTHO'; cam.data.ortho_scale = SC
sc.render.resolution_x = 700; sc.render.resolution_y = 700
sc.render.image_settings.file_format = 'PNG'
ANG = {'f': 0, 'l': -np.pi / 2, 'b': np.pi, 'r': np.pi / 2}


def shoot(tag):
    for v in VIEWS:
        r = ANG[v]
        cam.location = (p.x + 4 * np.sin(r), p.y - 4 * np.cos(r), p.z + DZ); cam.rotation_euler = (np.pi / 2, 0, r)
        sc.render.filepath = f'{OUT}_{tag}_{v}.png'
        bpy.ops.render.render(write_still=True)


shoot('toon')
for m in bpy.data.materials:
    n = m.name
    if 'BarbaraCostumeSummertime Body (skin' in n:
        m.diffuse_color = (0.1, 0.9, 0.1, 1)
    elif '(Barbara skin)' in n:
        m.diffuse_color = (0.95, 0.15, 0.1, 1)
    else:
        m.diffuse_color = (0.6, 0.6, 0.6, 1)
for o in bpy.data.objects:
    for md in getattr(o, 'modifiers', []):
        if md.type == 'NODES':
            md.show_render = False
sc.render.engine = 'BLENDER_WORKBENCH'; sc.display.shading.light = 'FLAT'; sc.display.shading.color_type = 'MATERIAL'
shoot('mask')
