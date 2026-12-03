import bpy, sys, math
from mathutils import Vector
out = sys.argv[sys.argv.index('--') + 1]
sc = bpy.context.scene
rig = next(o for o in bpy.data.objects if o.type == 'ARMATURE' and 'Bip001 L Hand' in o.data.bones and o.name.endswith('Rig') or (o.type == 'ARMATURE' and 'Bip001 L Hand' in o.data.bones))
h = rig.matrix_world @ rig.data.bones['Bip001 L Hand'].head_local
f = rig.matrix_world @ rig.data.bones['Bip001 L Finger2'].head_local
c = (h + f) / 2 + (f - h) * 0.6
cam = bpy.data.objects.new('hc', bpy.data.cameras.new('hc')); sc.collection.objects.link(cam); sc.camera = cam
cam.data.type = 'ORTHO'; cam.data.ortho_scale = 0.22
sc.render.resolution_x = sc.render.resolution_y = 600; sc.render.resolution_percentage = 100
sc.render.film_transparent = False
sc.render.image_settings.file_format = 'PNG'
for nm, loc, rot in (('front', (c.x, c.y - 2, c.z), (math.pi / 2, 0, 0)), ('side', (c.x + 2, c.y, c.z), (math.pi / 2, 0, math.pi / 2)), ('top', (c.x, c.y, c.z + 2), (0, 0, 0))):
    cam.location = loc; cam.rotation_euler = rot
    sc.render.filepath = out + '_' + nm + '.png'
    bpy.ops.render.render(write_still=True)
