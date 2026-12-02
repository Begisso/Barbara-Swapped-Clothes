"""Neck seam check per entry with Barbara's hair hidden (green bg shows gaps). usage: ... -- <out> <tag> only=a,b"""
import bpy, sys, os
import numpy as np
from mathutils import Vector
argv = sys.argv[sys.argv.index("--") + 1:]
OUT, TAG = argv[0], argv[1]
opts = dict(a.split('=', 1) for a in argv[2:] if '=' in a)
ONLY = [s.strip().lower() for s in opts.get('only', '').split(',') if s.strip()]
sc = bpy.context.scene
try:
    sc.eevee.taa_render_samples = 8
except Exception:
    pass
sc.render.film_transparent = False
sc.render.image_settings.file_format = 'PNG'
sc.render.image_settings.color_mode = 'RGB'
sc.render.resolution_x = sc.render.resolution_y = 360
w = sc.world or bpy.data.worlds.new('w')
sc.world = w
try:
    w.use_nodes = True
    w.node_tree.nodes['Background'].inputs[0].default_value = (0.05, 0.25, 0.05, 1)
except Exception:
    pass
for o in bpy.data.objects:
    if o.type == 'MESH' and ('Hair' in o.name or (o.parent and o.parent.type == 'ARMATURE' and o.name.startswith('Body'))):
        if 'Hair' in o.name:
            o.hide_render = True
cd = bpy.data.cameras.new('c'); cam = bpy.data.objects.new('c', cd); sc.collection.objects.link(cam); sc.camera = cam
cd.lens = 55
cd.clip_start = 0.01
rigs = sorted([o for o in bpy.data.objects if o.type == 'ARMATURE'], key=lambda o: o.users_collection[0].name)
if ONLY:
    rigs = [r for r in rigs if any(s in r.users_collection[0].name.lower() for s in ONLY)]
tiles = []


def load(fp):
    im = bpy.data.images.load(fp)
    a = np.array(im.pixels[:], dtype=np.float32).reshape(im.size[1], im.size[0], 4)[::-1]
    bpy.data.images.remove(im)
    return a


for r in rigs:
    x, y = r.location.x, r.location.y
    row = []
    for k, (loc, tgt) in {'side': ((x + 0.36, y - 0.25, 1.26), (x, y, 1.32)),
                          'under': ((x + 0.06, y - 0.42, 1.12), (x, y, 1.32)),
                          'back': ((x - 0.2, y + 0.4, 1.32), (x, y, 1.32))}.items():
        cam.location = Vector(loc)
        cam.rotation_euler = (Vector(tgt) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
        fp = os.path.join(OUT, f'{TAG}_{len(tiles)}_{k}.png')
        sc.render.filepath = fp
        bpy.ops.render.render(write_still=True)
        row.append(load(fp))
    tiles.append(np.concatenate(row, axis=1))
    print("NECK", r.users_collection[0].name, flush=True)
s = np.concatenate(tiles, axis=0)
img = bpy.data.images.new('sheet', s.shape[1], s.shape[0])
img.pixels = s[::-1].ravel()
img.filepath_raw = os.path.join(OUT, f'{TAG}_neck_sheet.png')
img.file_format = 'PNG'
img.save()
print("SHEET", img.filepath_raw, flush=True)
