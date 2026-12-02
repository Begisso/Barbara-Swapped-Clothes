"""Head close-ups (top / 3-4 front / back) for every rig in the file. usage: ... -- <out_dir> <tag>"""
import bpy, sys, os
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
sc.render.resolution_x = sc.render.resolution_y = 420
w = sc.world or bpy.data.worlds.new('w')
sc.world = w
try:
    w.use_nodes = True
    w.node_tree.nodes['Background'].inputs[0].default_value = (0.18, 0.18, 0.2, 1)
except Exception:
    pass
cd = bpy.data.cameras.new('c'); cam = bpy.data.objects.new('c', cd); sc.collection.objects.link(cam); sc.camera = cam
cd.lens = 55
rigs = sorted([o for o in bpy.data.objects if o.type == 'ARMATURE'], key=lambda o: o.location.x)
for i, r in enumerate(rigs):
    x, y = r.location.x, r.location.y
    for k, (loc, tgt) in {'top': ((x + 0.1, y - 0.3, 1.78), (x, y, 1.45)),
                          'front': ((x - 0.3, y - 0.75, 1.55), (x, y, 1.42)),
                          'back': ((x + 0.25, y + 0.6, 1.65), (x, y, 1.42))}.items():
        cam.location = Vector(loc)
        cam.rotation_euler = (Vector(tgt) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
        sc.render.filepath = os.path.join(OUT, f'{TAG}_r{i}_{k}.png')
        bpy.ops.render.render(write_still=True)
print("DONE", flush=True)
