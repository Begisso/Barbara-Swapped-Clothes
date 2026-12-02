"""Import an FBX like the Setup Wizard does and print transforms. usage: blender -b --factory-startup --python probe_fbx.py -- <a.fbx>"""
import bpy, sys
F = sys.argv[sys.argv.index('--') + 1]
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o, do_unlink=True)
bpy.ops.import_scene.fbx(filepath=F, force_connect_children=True, automatic_bone_orientation=True)
for o in bpy.data.objects:
    print('OBJ', o.name, o.type, 'parent', o.parent.name if o.parent else None,
          'rot', tuple(round(v, 3) for v in o.rotation_euler), 'scale', tuple(round(v, 4) for v in o.scale),
          'loc', tuple(round(v, 3) for v in o.location))
    if o.type == 'ARMATURE':
        for n in ('Bip001', 'Bip001 Pelvis', 'Bip001 Head'):
            b = o.data.bones.get(n)
            if b:
                print('   ', n, tuple(round(v, 3) for v in b.head_local), tuple(round(v, 3) for v in b.tail_local))
    if o.type == 'MESH':
        v = o.data.vertices[0].co
        print('   v0', tuple(round(x, 3) for x in v), 'world', tuple(round(x, 3) for x in o.matrix_world @ v))
