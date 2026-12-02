"""Proportion check: orthographic front / side / back of every entry with Barbara Summertime's silhouette outline
(red) on top. Same camera for everyone, so any body-shape difference shows as a gap to the red line.
usage: blender52 -b lineup.blend --python overlay_render.py -- <out.png> [ref=Barbara (Summertime)] [only=a,b] [w=330] [h=560]"""
import bpy, sys, os, tempfile
import numpy as np
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
OUT = argv[0]
opts = dict(a.split('=', 1) for a in argv[1:] if '=' in a)
REF = opts.get('ref', 'Barbara (Summertime)')
ONLY = [s.strip().lower() for s in opts.get('only', '').split(',') if s.strip()]
W, H = int(opts.get('w', 330)), int(opts.get('h', 560))
sc = bpy.context.scene
try:
    sc.eevee.taa_render_samples = 4
except Exception:
    pass
sc.render.film_transparent = True
sc.render.image_settings.file_format = 'PNG'
sc.render.image_settings.color_mode = 'RGBA'
sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = W, H, 100
cd = bpy.data.cameras.new('ovl')
cd.type = 'ORTHO'
cd.ortho_scale = float(opts.get('scale', 1.62))
cam = bpy.data.objects.new('ovl', cd)
sc.collection.objects.link(cam)
sc.camera = cam
labels = [o for o in bpy.data.objects if o.type == 'FONT']
for o in labels:
    o.hide_render = True
rigs = {}
for c in bpy.data.collections:
    if c.name[:3].isdigit():
        r = next((o for o in c.all_objects if o.type == 'ARMATURE'), None)
        if r:
            rigs[c.name[4:]] = (c, r)
VIEWS = [('front', Vector((0, -6, 0)), (np.pi / 2, 0, 0)),
         ('side', Vector((-6, 0, 0)), (np.pi / 2, 0, -np.pi / 2)),
         ('back', Vector((0, 6, 0)), (np.pi / 2, 0, np.pi)),
         ('top', Vector((0, 0, 6)), (0, 0, 0))]
VIEWS = [v for v in VIEWS if v[0] in opts.get('views', 'front,side,back').split(',')]
tmp = tempfile.mkdtemp()


def render(rig_loc, view):
    name, off, rot = view
    cam.location = Vector(rig_loc) + off + Vector((float(opts.get('xc', 0)), 0, float(opts.get('zc', 0.78))))
    cam.rotation_euler = rot
    fp = os.path.join(tmp, 'r.png')
    sc.render.filepath = fp
    bpy.ops.render.render(write_still=True)
    im = bpy.data.images.load(fp)
    a = np.array(im.pixels[:], dtype=np.float32).reshape(H, W, 4)
    bpy.data.images.remove(im)
    return a


def isolate(coll):
    for c in sc.view_layers[0].layer_collection.children:
        c.exclude = not (c.collection is coll or c.collection.name.startswith('Light') or not c.collection.name[:3].isdigit()
                         and 'Label' not in c.collection.name)


def edge(mask):
    m = mask
    er = m.copy()
    er[1:] &= m[:-1]
    er[:-1] &= m[1:]
    er[:, 1:] &= m[:, :-1]
    er[:, :-1] &= m[:, 1:]
    e = m & ~er
    e2 = e.copy()
    e2[1:] |= e[:-1]
    e2[:, 1:] |= e[:, :-1]
    return e2


ref_c, ref_r = rigs[REF]
isolate(ref_c)
ref_edges = [edge(render(ref_r.matrix_world.translation, v)[..., 3] > 0.5) for v in VIEWS]
names = [n for n in sorted(rigs, key=lambda n: rigs[n][0].name) if not ONLY or any(s in n.lower() for s in ONLY)]
tiles = []
for n in names:
    c, r = rigs[n]
    isolate(c)
    row = []
    for v, e in zip(VIEWS, ref_edges):
        a = render(r.matrix_world.translation, v)
        bg = np.array([0.1, 0.1, 0.12])
        rgb = a[..., :3] * a[..., 3:4] + bg * (1 - a[..., 3:4])
        rgb[e] = (1.0, 0.1, 0.1)
        row.append(np.dstack([rgb, np.ones((H, W))]))
    t = np.concatenate(row, axis=1)
    t[:, :2, :3] = 0.5
    tiles.append(t)
    print('RENDERED', n, flush=True)
per_row = int(opts.get('cols', 4))
rows = []
for i in range(0, len(tiles), per_row):
    rr = tiles[i:i + per_row]
    while len(rr) < per_row:
        rr.append(np.zeros_like(tiles[0]))
    rows.append(np.concatenate(rr, axis=1))
sheet = np.concatenate(rows[::-1], axis=0)        # image rows are bottom-up
img = bpy.data.images.new('sheet', sheet.shape[1], sheet.shape[0], alpha=True)
img.pixels = sheet.ravel()
img.filepath_raw = OUT
img.file_format = 'PNG'
img.save()
print('SHEET', OUT, sheet.shape, names, flush=True)


