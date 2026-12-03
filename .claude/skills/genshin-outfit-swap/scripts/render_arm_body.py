import bpy, sys, math, json
from mathutils import Vector
a = sys.argv[sys.argv.index('--') + 1:]
out, only_body = a[0], a[2] == '1'
BJ = {k: Vector(v) for k, v in json.load(open(a[1]))['BJ'].items()}
sc = bpy.context.scene
if only_body:
    for o in bpy.data.objects:
        if o.type == 'MESH' and not (o.name.startswith(('Body', 'Face')) or 'Hair' in o.name):
            o.hide_render = True
s = 'L'
c = (BJ[f'Bip001 {s} UpperArm'] + BJ[f'Bip001 {s} Hand']) / 2
cam = bpy.data.objects.new('ac', bpy.data.cameras.new('ac')); sc.collection.objects.link(cam); sc.camera = cam
cam.data.type = 'ORTHO'; cam.data.ortho_scale = 0.62
sc.render.resolution_x = sc.render.resolution_y = 800; sc.render.resolution_percentage = 100
sc.render.film_transparent = True; sc.render.image_settings.file_format = 'PNG'; sc.render.image_settings.color_mode = 'RGBA'
for nm, loc, rot in (('front', (c.x, c.y - 4, c.z), (math.pi / 2, 0, 0)), ('back', (c.x, c.y + 4, c.z), (math.pi / 2, 0, math.pi)), ('top', (c.x, c.y, c.z + 4), (0, 0, 0))):
    cam.location = loc; cam.rotation_euler = rot
    sc.render.filepath = f'{out}_{nm}.png'
    bpy.ops.render.render(write_still=True)
