"""Staged characters whose raw '..._Mat_Leather' slot (FBX import material, not converted by the wizard) uses the Body
texture atlas: put those faces on the character's HoYoverse Body toon material (Mavuika's leather rendered as dithered
dots). usage: blender52 -b <stage.blend> --python fix_leather_mat.py"""
import bpy
body = next(m for m in bpy.data.materials if m.name.startswith('HoYoverse - ') and m.name.endswith(' Body'))
raw = [m for m in bpy.data.materials if m.name.endswith('_Mat_Leather')]
for o in bpy.data.objects:
    if o.type != 'MESH':
        continue
    slots = [i for i, s in enumerate(o.material_slots) if s.material in raw]
    if not slots:
        continue
    bi = next((i for i, s in enumerate(o.material_slots) if s.material == body), None)
    n = 0
    for p in o.data.polygons:
        if p.material_index in slots:
            if bi is not None:
                p.material_index = bi
            n += 1
    for i in slots:
        o.material_slots[i].material = body
    print('FIXED', o.name, 'faces', n, '->', body.name, 'slot', bi, flush=True)
bpy.ops.wm.save_mainfile()
print('SAVED', bpy.data.filepath, flush=True)
