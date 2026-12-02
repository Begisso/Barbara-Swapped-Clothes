"""Portability check for a shared .blend: run on a COPY in an unrelated folder with --factory-startup.
1) open: no missing/unpacked images, every Light Vectors input set, every armature modifier has its rig
2) append: in a fresh empty file, append the character collection and repeat the checks + render a thumbnail.
usage: blender52 -b --factory-startup --python verify_portable.py -- <copy.blend> <thumb.png>"""
import bpy, sys, os, json
argv = sys.argv[sys.argv.index("--") + 1:]
SRC, THUMB = argv[0], argv[1]


def check(tag):
    res = {}
    res['objects'] = len(bpy.data.objects)
    res['missing_images'] = [im.name for im in bpy.data.images if im.source == 'FILE' and not im.packed_file
                             and not os.path.exists(bpy.path.abspath(im.filepath))]
    res['unpacked_images'] = [im.name for im in bpy.data.images if im.source == 'FILE' and not im.packed_file]
    bad_lv, bad_arm = [], []
    for o in bpy.data.objects:
        for m in o.modifiers:
            if m.type == 'ARMATURE' and m.object is None:
                bad_arm.append(o.name)
            if m.type == 'NODES' and m.node_group and m.node_group.name.startswith('Light Vectors'):
                ins = m.properties.inputs
                if any(getattr(ins, k).value is None for k in ('Input_3', 'Input_4', 'Input_5', 'Input_6')):
                    bad_lv.append(o.name)
            if m.type == 'NODES' and m.node_group is None:
                bad_lv.append(o.name + ' (no node group)')
    res['bad_light_vectors'] = bad_lv
    res['bad_armature_mods'] = bad_arm
    res['materials_without_tree'] = [m.name for m in bpy.data.materials if m.users and m.use_nodes is False]
    print(tag, json.dumps(res), flush=True)
    return res


bpy.ops.wm.open_mainfile(filepath=SRC)
r1 = check('OPEN')
colls = [c.name for c in bpy.data.collections if any(o.type == 'ARMATURE' for o in c.objects)]
bpy.ops.wm.read_homefile(use_empty=True)
for c in colls:
    bpy.ops.wm.append(filepath=os.path.join(SRC, 'Collection', c), directory=os.path.join(SRC, 'Collection'), filename=c)
r2 = check('APPEND')
sc = bpy.context.scene
rigs = [o for o in bpy.data.objects if o.type == 'ARMATURE']
cd = bpy.data.cameras.new('c'); cam = bpy.data.objects.new('c', cd); sc.collection.objects.link(cam); sc.camera = cam
from mathutils import Vector
x = rigs[0].location.x if rigs else 0
cam.location = Vector((x, -3.3, 0.85))
cam.rotation_euler = (Vector((x, 0, 0.78)) - cam.location).to_track_quat('-Z', 'Y').to_euler()
sc.render.engine = 'BLENDER_EEVEE'
sc.view_settings.view_transform = 'Standard'
sc.render.resolution_x, sc.render.resolution_y = 300, 470
sc.render.image_settings.file_format = 'PNG'
sc.render.filepath = THUMB
bpy.ops.render.render(write_still=True)
ok = not (r1['missing_images'] or r1['unpacked_images'] or r1['bad_light_vectors'] or r1['bad_armature_mods']
          or r2['missing_images'] or r2['bad_light_vectors'] or r2['bad_armature_mods'])
print("PORTABLE", "OK" if ok else "PROBLEM", flush=True)
