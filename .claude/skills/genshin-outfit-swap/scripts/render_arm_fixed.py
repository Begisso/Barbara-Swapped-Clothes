import bpy, sys, math, json
from mathutils import Vector
out = sys.argv[sys.argv.index('--') + 1]
BJ = {k: Vector(v) for k, v in json.load(open(sys.argv[sys.argv.index('--') + 2]))['BJ'].items()}
sc = bpy.context.scene
rig = next(o for o in bpy.data.objects if o.type == 'ARMATURE' and 'Bip001 L Hand' in o.data.bones)
off = rig.matrix_world.translation.copy()
c = (BJ['Bip001 L Forearm'] + BJ['Bip001 L Finger2']) / 2 + off
cam = bpy.data.objects.new('hc', bpy.data.cameras.new('hc')); sc.collection.objects.link(cam); sc.camera = cam
cam.data.type = 'ORTHO'; cam.data.ortho_scale = 0.42
sc.render.resolution_x = sc.render.resolution_y = 700; sc.render.resolution_percentage = 100
sc.render.film_transparent = True
sc.render.image_settings.file_format = 'PNG'; sc.render.image_settings.color_mode = 'RGBA'
for nm, loc, rot in (('front', (c.x, c.y - 3, c.z), (math.pi / 2, 0, 0)), ('top', (c.x, c.y, c.z + 3), (0, 0, 0))):
    cam.location = loc; cam.rotation_euler = rot
    sc.render.filepath = out + '_' + nm + '.png'
    bpy.ops.render.render(write_still=True)
print('RIGLOC', tuple(round(x, 4) for x in off))
