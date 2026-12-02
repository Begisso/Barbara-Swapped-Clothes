"""Render each entry of a lineup file: full body front + head close-up, tiled into sheets.
usage: blender52 -b file.blend --python render_entries.py -- <out_dir> <tag> [only=a,b]"""
import bpy, sys, os
import numpy as np
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
OUT, TAG = argv[0], argv[1]
opts = dict(a.split('=', 1) for a in argv[2:] if '=' in a)
ONLY = [s.strip().lower() for s in opts.get('only', '').split(',') if s.strip()]
os.makedirs(OUT, exist_ok=True)
sc = bpy.context.scene
try:
    sc.eevee.taa_render_samples = 8
except Exception:
    pass
sc.render.film_transparent = False
sc.render.image_settings.file_format = 'PNG'
sc.render.image_settings.color_mode = 'RGB'
sc.render.resolution_percentage = 100
w = sc.world or bpy.data.worlds.new('w')
sc.world = w
try:
    w.use_nodes = True
    w.node_tree.nodes['Background'].inputs[0].default_value = (0.18, 0.18, 0.2, 1)
except Exception:
    pass
cd = bpy.data.cameras.new('chk')
cam = bpy.data.objects.new('chk', cd)
sc.collection.objects.link(cam)
sc.camera = cam
cd.clip_start = 0.05
rigs = sorted([o for o in bpy.data.objects if o.type == 'ARMATURE'],
              key=lambda o: ([c.name for c in o.users_collection] or [''])[0])
if ONLY:
    rigs = [r for r in rigs if any(s in r.users_collection[0].name.lower() for s in ONLY)]


def shot(fp, loc, tgt, lens, w_, h_):
    cam.location = Vector(loc)
    cam.rotation_euler = (Vector(tgt) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    cd.lens = lens
    sc.render.resolution_x, sc.render.resolution_y = w_, h_
    sc.render.filepath = fp
    bpy.ops.render.render(write_still=True)
    return fp


def load(fp):
    im = bpy.data.images.load(fp)
    a = np.array(im.pixels[:], dtype=np.float32).reshape(im.size[1], im.size[0], 4)[::-1]
    bpy.data.images.remove(im)
    return a


tiles = []
for r in rigs:
    x, y = r.location.x, r.location.y
    nm = r.users_collection[0].name
    safe = ''.join(ch if ch.isalnum() else '_' for ch in nm)
    a = shot(os.path.join(OUT, f'{TAG}_{safe}_full.png'), (x - 0.9, y - 2.6, 0.95), (x, y, 0.78), 50, 300, 560)
    b = shot(os.path.join(OUT, f'{TAG}_{safe}_head.png'), (x - 0.25, y - 0.75, 1.35), (x, y, 1.22), 50, 300, 560)
    tiles.append(np.concatenate([load(a), load(b)], axis=1))
    print("SHOT", nm, flush=True)
per_row = 4
rows = []
for i in range(0, len(tiles), per_row):
    row = tiles[i:i + per_row]
    while len(row) < per_row:
        row.append(np.ones_like(tiles[0]))
    rows.append(np.concatenate(row, axis=1))
for k in range(0, len(rows), 3):
    s = np.concatenate(rows[k:k + 3], axis=0)
    img = bpy.data.images.new('sheet', s.shape[1], s.shape[0])
    img.pixels = s[::-1].ravel()
    img.filepath_raw = os.path.join(OUT, f'{TAG}_sheet_{k // 3:02d}.png')
    img.file_format = 'PNG'
    img.save()
    print("SHEET", img.filepath_raw, flush=True)
