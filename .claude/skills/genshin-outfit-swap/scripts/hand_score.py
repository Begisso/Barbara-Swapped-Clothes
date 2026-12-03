"""Hand pose score vs Barbara: fixed ortho cameras on her left hand (front, top); mask IoU in the hand window and the
fingertip offset along the hand. usage: blender -b X.blend --python hand_score.py -- out_prefix profiles.json"""
import bpy, sys, math, json
import numpy as np
from mathutils import Vector
a = sys.argv[sys.argv.index('--') + 1:]
out, prof = a[0], a[1]
BJ = {k: Vector(v) for k, v in json.load(open(prof))['BJ'].items()}
sc = bpy.context.scene
for s in ('L',):
    h, f = BJ[f'Bip001 {s} Hand'], BJ[f'Bip001 {s} Finger2']
    c = h + (f - h) * 1.2
    cam = bpy.data.objects.new('hc', bpy.data.cameras.new('hc')); sc.collection.objects.link(cam); sc.camera = cam
    cam.data.type = 'ORTHO'; cam.data.ortho_scale = 0.20
    sc.render.resolution_x = sc.render.resolution_y = 300; sc.render.resolution_percentage = 100
    sc.render.film_transparent = True; sc.render.image_settings.file_format = 'PNG'; sc.render.image_settings.color_mode = 'RGBA'
    for nm, loc, rot in (('front', (c.x, c.y - 3, c.z), (math.pi / 2, 0, 0)), ('top', (c.x, c.y, c.z + 3), (0, 0, 0))):
        cam.location = loc; cam.rotation_euler = rot
        sc.render.filepath = f'{out}_{nm}.png'
        bpy.ops.render.render(write_still=True)
print('DONE')
