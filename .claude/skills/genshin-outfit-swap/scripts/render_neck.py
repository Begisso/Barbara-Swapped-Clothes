"""Head close-ups (front, left, back) of a .blend (staged donor or built single) side by side -> one PNG.
usage: blender -b <file.blend> --python render_head.py -- <out.png> [rig name substring]"""
import bpy, sys, os
import numpy as np
from mathutils import Vector
a = sys.argv[sys.argv.index('--') + 1:]
OUT = a[0]
sub = a[1] if len(a) > 1 else ''
sc = bpy.context.scene
sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = 500, 500, 100
sc.render.film_transparent = True
sc.render.image_settings.file_format = 'PNG'
sc.render.image_settings.color_mode = 'RGBA'
arms = [o for o in bpy.data.objects if o.type == 'ARMATURE' and sub in o.name and 'Bip001 Head' in o.data.bones]
arm = arms[-1]
hz = arm.matrix_world @ arm.data.bones['Bip001 Head'].head_local
cd = bpy.data.cameras.new('hc')
cd.type = 'ORTHO'
cd.ortho_scale = 0.22
cam = bpy.data.objects.new('hc', cd)
sc.collection.objects.link(cam)
sc.camera = cam
for o in bpy.data.objects:
    if o.type == 'MESH' and 'EyeStar' in o.name:
        o.hide_render = True
c = hz + Vector((0, 0, -0.035))
tiles = []
for k, d in (('front', Vector((0, -1, 0))), ('left', Vector((1, 0, 0))), ('back', Vector((0, 1, 0)))):
    cam.location = c + d * 2.0
    cam.rotation_euler = (-d).to_track_quat('-Z', 'Y').to_euler()
    fp = OUT[:-4] + f'_{k}_tmp.png'
    sc.render.filepath = fp
    bpy.ops.render.render(write_still=True)
    im = bpy.data.images.load(fp)
    tiles.append(np.array(im.pixels[:], np.float32).reshape(im.size[1], im.size[0], 4))
    bpy.data.images.remove(im)
    os.remove(fp)
s = np.concatenate(tiles, 1)
img = bpy.data.images.new('heads', s.shape[1], s.shape[0], alpha=True)
img.pixels = s.ravel()
img.filepath_raw = OUT
img.file_format = 'PNG'
img.save()
print('HEADPNG', OUT)

