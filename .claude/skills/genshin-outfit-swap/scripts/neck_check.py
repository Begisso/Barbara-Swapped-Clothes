"""Close neck renders for both characters + contact sheet (file not saved).
usage: blender -b swap.blend --python neck_check.py -- <out_dir> <tag>"""
import bpy, sys, os
import numpy as np
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
OUT, TAG = argv[0], argv[1]
os.makedirs(OUT, exist_ok=True)
sc = bpy.context.scene
try:
    sc.eevee.taa_render_samples = 16
except Exception:
    pass
sc.render.film_transparent = False
sc.render.image_settings.file_format = 'PNG'
sc.render.image_settings.color_mode = 'RGB'
sc.render.resolution_percentage = 100
sc.render.resolution_x = sc.render.resolution_y = 520
w = sc.world
if w is None:
    w = bpy.data.worlds.new('chk')
    sc.world = w
w.use_nodes = True
bg = w.node_tree.nodes.get('Background')
if bg:
    bg.inputs[0].default_value = (0.05, 0.25, 0.05, 1)     # green background: gaps show up clearly

rigs = sorted([o for o in bpy.data.objects if o.type == 'ARMATURE'], key=lambda o: o.location.x)
if len(argv) > 2:          # head pose test: "<rx> <ry> <rz>" degrees on Bip001 Head (+ half on Neck)
    import math
    from mathutils import Euler
    e = [math.radians(float(v)) for v in argv[2:5]]
    for r in rigs:
        for bn, f in (('Bip001 Head', 1.0), ('Bip001 Neck', 0.5)):
            pb = r.pose.bones[bn]
            pb.rotation_mode = 'XYZ'
            pb.rotation_euler = Euler([a * f for a in e])
    bpy.context.view_layer.update()
if os.environ.get('NOHAIR'):
    for o in bpy.data.objects:
        if o.type == 'MESH' and ('Hair' in o.name or 'Hat' in o.name):
            o.hide_render = True
cd = bpy.data.cameras.new('chk')
cam = bpy.data.objects.new('chk', cd)
sc.collection.objects.link(cam)
sc.camera = cam
cd.clip_start = 0.01
files = []
for i, r in enumerate(rigs):
    x = r.location.x
    if os.environ.get('NOHAIR'):
        views = {'lowL': ((x + 0.34, -0.22, 1.24), (x, 0.0, 1.33)),
                 'lowR': ((x - 0.34, -0.22, 1.24), (x, 0.0, 1.33)),
                 'sideback': ((x - 0.30, 0.30, 1.30), (x, 0, 1.33)),
                 'back': ((x + 0.10, 0.42, 1.34), (x, 0, 1.33))}
    else:
        views = {'left': ((x + 0.42, -0.30, 1.40), (x, 0, 1.31)),
                 'right': ((x - 0.42, -0.30, 1.40), (x, 0, 1.31)),
                 'under': ((x + 0.08, -0.45, 1.12), (x, 0, 1.32)),
                 'back': ((x + 0.20, 0.45, 1.30), (x, 0, 1.30))}
    for name, (loc, tgt) in views.items():
        cam.location = Vector(loc)
        cam.rotation_euler = (Vector(tgt) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
        cd.lens = 55
        fp = os.path.join(OUT, f"{TAG}_neck{i}_{name}.png")
        sc.render.filepath = fp
        bpy.ops.render.render(write_still=True)
        files.append(fp)


def load(fp):
    im = bpy.data.images.load(fp)
    a = np.array(im.pixels[:], dtype=np.float32).reshape(im.size[1], im.size[0], 4)[::-1]
    bpy.data.images.remove(im)
    return a


rows = [np.concatenate([load(f) for f in files[k:k + 4]], axis=1) for k in (0, 4)]
s = np.concatenate(rows, axis=0)
img = bpy.data.images.new('sheet', s.shape[1], s.shape[0])
img.pixels = s[::-1].ravel()
img.filepath_raw = os.path.join(OUT, f"{TAG}_neck_sheet.png")
img.file_format = 'PNG'
img.save()
print("SHEET", img.filepath_raw, flush=True)
