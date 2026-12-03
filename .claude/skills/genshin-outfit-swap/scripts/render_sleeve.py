import bpy, sys, math, json
from mathutils import Vector
out = sys.argv[sys.argv.index('--') + 1]
BJ = {k: Vector(v) for k, v in json.load(open(sys.argv[sys.argv.index('--') + 2]))['BJ'].items()}
sc = bpy.context.scene
c = (BJ['Bip001 L UpperArm'] * 0.55 + BJ['Bip001 L Forearm'] * 0.45)
cam = bpy.data.objects.new('sc', bpy.data.cameras.new('sc')); sc.collection.objects.link(cam); sc.camera = cam
cam.data.type = 'ORTHO'; cam.data.ortho_scale = 0.22
sc.render.resolution_x = sc.render.resolution_y = 500; sc.render.resolution_percentage = 100
sc.render.film_transparent = False; sc.render.image_settings.file_format = 'PNG'
for nm, loc, rot in (('front', (c.x, c.y - 3, c.z), (math.pi / 2, 0, 0)), ('back', (c.x, c.y + 3, c.z), (math.pi / 2, 0, math.pi)), ('below', (c.x, c.y, c.z - 3), (math.pi, 0, 0))):
    cam.location = loc; cam.rotation_euler = rot
    sc.render.filepath = f'{out}_{nm}.png'
    bpy.ops.render.render(write_still=True)
