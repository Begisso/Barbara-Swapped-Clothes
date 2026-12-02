"""Front + side + back renders of a staged character (rest pose and a posed test: arms rotated, head turned)
to check mesh, textures and skinning. usage: blender -b <stage.blend> --python render_stage.py -- <out_prefix>"""
import bpy, sys, math
from mathutils import Vector, Euler
OUT = sys.argv[sys.argv.index('--') + 1]
sc = bpy.context.scene
sc.render.engine = 'BLENDER_EEVEE' if 'BLENDER_EEVEE' in [e.identifier for e in
                                                        bpy.types.RenderSettings.bl_rna.properties['engine'].enum_items] else sc.render.engine
sc.render.resolution_x, sc.render.resolution_y = 600, 900
sc.render.film_transparent = False
sc.render.image_settings.file_format = 'PNG'
w = sc.world or bpy.data.worlds.new('w')
sc.world = w
try:
    w.use_nodes = True
    w.node_tree.nodes['Background'].inputs[0].default_value = (0.4, 0.4, 0.42, 1)
except Exception:
    pass
arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
cd = bpy.data.cameras.new('c')
cd.type = 'ORTHO'
cd.ortho_scale = 1.9
cam = bpy.data.objects.new('c', cd)
sc.collection.objects.link(cam)
sc.camera = cam
for pose in ('rest', 'posed'):
    if pose == 'posed':
        pb = arm.pose.bones
        for n, e in (('Bip001 L UpperArm', (0, 0, -0.6)), ('Bip001 R UpperArm', (0, 0, 0.6)),
                     ('Bip001 L Forearm', (0, 0, -0.5)), ('Bip001 Head', (0.2, 0.4, 0)),
                     ('Bip001 L Thigh', (0, 0, 0.3)), ('Bip001 R Calf', (0, 0, -0.5))):
            if n in pb:
                pb[n].rotation_mode = 'XYZ'
                pb[n].rotation_euler = Euler(e)
        bpy.context.view_layer.update()
    for lab, ang in (('front', 0), ('side', 90), ('back', 180)):
        a = math.radians(ang)
        cam.location = Vector((3 * math.sin(a), -3 * math.cos(a), 0.85)) + Vector((arm.location.x, arm.location.y, 0))
        cam.rotation_euler = Euler((math.radians(90), 0, a))
        sc.render.filepath = f'{OUT}_{pose}_{lab}.png'
        bpy.ops.render.render(write_still=True)
