"""Give a staged character's raw '..._Mat_Clothes' slot a real HoYoverse toon material (copy of its Body material with
the Clothes textures), incl. outline material + Outlines GN inputs. Run in Blender 5.1 (modifier["Input_x"] access).
usage: blender51 -b <staged.blend> --python fix_clothes_mat.py -- <texture_dir> [inspect]"""
import bpy, sys, os
argv = sys.argv[sys.argv.index("--") + 1:]
TEX = argv[0]
INSPECT = len(argv) > 1 and argv[1] == 'inspect'
raw = next(m for m in bpy.data.materials if m.name.endswith('_Mat_Clothes'))
body = next(m for m in bpy.data.materials if m.name.startswith('HoYoverse - ') and m.name.endswith(' Body'))
body_ol = bpy.data.materials.get(body.name + ' Outlines')
for o in bpy.data.objects:
    for md in o.modifiers:
        if md.type == 'NODES':
            items = [(k, md[k]) for k in md.keys() if isinstance(md[k], bpy.types.Material)]
            print('MOD', o.name, md.name, [(k, v.name) for k, v in items], flush=True)
if INSPECT:
    raise SystemExit
new = body.copy()
new.name = body.name[:-len(' Body')] + ' Clothes'
for n in new.node_tree.nodes:
    if n.type == 'TEX_IMAGE' and n.image and '_Tex_Body_' in n.image.name:
        fn = n.image.name.split('.png')[0].replace('_Tex_Body_', '_Tex_Clothes_') + '.png'
        fp = os.path.join(TEX, fn)
        if os.path.exists(fp):
            im = bpy.data.images.get(fn) or bpy.data.images.load(fp)
            im.colorspace_settings.name = n.image.colorspace_settings.name
            n.image = im
            print('  tex', n.name, '->', fn, flush=True)
new_ol = None
if body_ol:
    new_ol = body_ol.copy()
    new_ol.name = new.name + ' Outlines'
for o in bpy.data.objects:
    if o.type != 'MESH' or not any(s.material == raw for s in o.material_slots):
        continue
    for s in o.material_slots:
        if s.material == raw:
            s.material = new
            print('SLOT', o.name, '->', new.name, flush=True)
    used = {s.material for s in o.material_slots}
    for md in o.modifiers:
        if md.type != 'NODES' or not md.name.startswith('Outlines'):
            continue
        keys = [k for k in md.keys() if isinstance(md[k], bpy.types.Material)]
        # Outlines GN has fixed (material, outline material) pairs: Hair, Body, Face, Dress. Repurpose a pair whose
        # material this object doesn't use (Face on a clothes mesh) for the new Clothes material.
        pairs = [(keys[i], keys[i + 1]) for i in range(0, len(keys) - 1, 2)
                 if 'Outlines' not in md[keys[i]].name and 'Outlines' in md[keys[i + 1]].name]
        free = [pr for pr in pairs if md[pr[0]] not in used]
        if free and new_ol:
            km, ko = free[0]
            print('GN', o.name, md.name, km, md[km].name, '->', new.name, '|', ko, '->', new_ol.name, flush=True)
            md[km], md[ko] = new, new_ol
bpy.ops.wm.save_mainfile()
print('FIXED', bpy.data.filepath, flush=True)
