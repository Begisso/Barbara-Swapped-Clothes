"""Neck close-ups (front, 3/4 front-low, side, back) of ONE single .blend, hair hidden, grey background.
usage: blender -b <single.blend> --python neck_single.py -- <out.png>"""
import bpy, sys
import numpy as np
from mathutils import Vector
OUT = sys.argv[sys.argv.index("--") + 1]
sc = bpy.context.scene
try:
    sc.eevee.taa_render_samples = 8
except Exception:
    pass
sc.render.film_transparent = False
sc.render.image_settings.file_format = 'PNG'
sc.render.image_settings.color_mode = 'RGB'
sc.render.resolution_x = sc.render.resolution_y = 520
w = sc.world or bpy.data.worlds.new('w')
sc.world = w
try:
    w.use_nodes = True
    w.node_tree.nodes['Background'].inputs[0].default_value = (0.35, 0.35, 0.38, 1)
except Exception:
    pass
for o in bpy.data.objects:
    if o.type == 'MESH' and o.name.endswith('Barbara Hair'):
        o.hide_render = True
    if o.type == 'FONT':
        o.hide_render = True
rig = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
x, y = rig.location.x, rig.location.y
cd = bpy.data.cameras.new('c')
cam = bpy.data.objects.new('c', cd)
sc.collection.objects.link(cam)
sc.camera = cam
cd.lens = 60
cd.clip_start = 0.01
tiles = []
for k, (loc, tgt) in {'front': ((x, y - 0.42, 1.02), (x, y, 1.02)),
                      'low': ((x + 0.25, y - 0.32, 1.02), (x, y, 1.02)),
                      'side': ((x + 0.45, y - 0.02, 1.02), (x, y, 1.02)),
                      'back': ((x - 0.1, y + 0.45, 1.02), (x, y, 1.02))}.items():
    cam.location = Vector(loc)
    cam.rotation_euler = (Vector(tgt) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    fp = OUT[:-4] + f'_{k}.png'
    sc.render.filepath = fp
    bpy.ops.render.render(write_still=True)
    im = bpy.data.images.load(fp)
    a = np.array(im.pixels[:], dtype=np.float32).reshape(im.size[1], im.size[0], 4)
    bpy.data.images.remove(im)
    tiles.append(a)
s = np.concatenate(tiles, axis=1)
img = bpy.data.images.new('sheet', s.shape[1], s.shape[0])
img.pixels = s.ravel()
img.filepath_raw = OUT
img.file_format = 'PNG'
img.save()
print("NECKSHEET", OUT, flush=True)


