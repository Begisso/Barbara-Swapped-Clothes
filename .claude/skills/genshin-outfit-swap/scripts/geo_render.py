import bpy, sys, numpy as np
from mathutils import Vector
out = sys.argv[sys.argv.index('--') + 1]
sc = bpy.context.scene
sc.render.engine = 'BLENDER_WORKBENCH'
sc.display.shading.light = 'STUDIO'
sc.display.shading.color_type = 'SINGLE'
sc.display.shading.single_color = (0.8, 0.8, 0.8)
sc.render.resolution_x = sc.render.resolution_y = 420
sc.render.film_transparent = False
for o in bpy.data.objects:
    for m in o.modifiers:
        if m.type == 'NODES' and m.name.startswith('Outlines'):
            m.show_render = False
rig = next(o for o in bpy.data.objects if o.type == 'ARMATURE'); x, y = rig.location.x, rig.location.y
cd = bpy.data.cameras.new('c'); cam = bpy.data.objects.new('c', cd); sc.collection.objects.link(cam); sc.camera = cam; cd.lens = 55
tiles = []
for loc, tgt in (((x + 0.12, y - 0.45, 1.05), (x, y, 1.02)), ((x + 0.45, y - 0.1, 1.02), (x, y, 1.02))):
    cam.location = Vector(loc); cam.rotation_euler = (Vector(tgt) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    sc.render.filepath = out[:-4] + f'_{len(tiles)}.png'; bpy.ops.render.render(write_still=True)
    im = bpy.data.images.load(sc.render.filepath); tiles.append(np.array(im.pixels[:], dtype=np.float32).reshape(420, 420, 4)); bpy.data.images.remove(im)
s = np.concatenate(tiles, 1); img = bpy.data.images.new('s', s.shape[1], s.shape[0]); img.pixels = s.ravel(); img.filepath_raw = out; img.file_format = 'PNG'; img.save(); print('GEO', out, flush=True)
