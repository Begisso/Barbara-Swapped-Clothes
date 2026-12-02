"""Print the structure of a staged character .blend (objects, materials, UVs, colour attrs, groups, bones)."""
import bpy, sys
for o in bpy.data.objects:
    line = f'{o.name} [{o.type}] parent={o.parent.name if o.parent else None} loc={tuple(round(v, 3) for v in o.location)} ' \
           f'rot={tuple(round(v, 3) for v in o.rotation_euler)} scale={tuple(round(v, 3) for v in o.scale)}'
    print('OBJ', line)
    if o.type == 'MESH':
        me = o.data
        print('   verts', len(me.vertices), 'mats', [s.material.name if s.material else None for s in o.material_slots])
        print('   uvs', [u.name for u in me.uv_layers], 'colors', [(a.name, a.domain, a.data_type) for a in me.color_attributes])
        print('   attrs', [(a.name, a.domain, a.data_type) for a in me.attributes if not a.name.startswith('.')])
        print('   groups', len(o.vertex_groups), [g.name for g in o.vertex_groups][:12], '...')
        print('   mods', [(m.type, m.name) for m in o.modifiers])
        print('   shape keys', [k.name for k in me.shape_keys.key_blocks][:10] if me.shape_keys else None)
    if o.type == 'ARMATURE':
        bs = o.data.bones
        print('   bones', len(bs), [b.name for b in bs][:15])
        b = bs.get('Bip001 Head')
        if b:
            print('   head', tuple(b.head_local), tuple(b.tail_local))
for m in bpy.data.materials:
    print('MAT', m.name, m.users)
for i in bpy.data.images:
    print('IMG', i.name, i.filepath, tuple(i.size))
