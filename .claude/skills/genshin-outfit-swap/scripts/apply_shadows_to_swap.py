"""Apply adapted headwear shadows to the user's CURRENT clothes-swap file (keeps any edits they made) and save it
as a separate file. usage: blender52 -b "<user swap>.blend" --python apply_shadows_to_swap.py -- <out.blend> <tex_dir> <report>"""
import bpy, sys, os, json
argv = sys.argv[sys.argv.index("--") + 1:]
OUT, TEX, REP = argv[0], argv[1], argv[2]
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'lineup'))
from hairshadow import bvh_from, adapt_hair_textures

OB = bpy.data.objects
need = ['Barbara Hair', 'Noelle Hair', 'Barbara Hat (Own Sailor Cap)', 'Barbara Hat (Noelle Maid Headdress)',
        'Barbara Roses (Noelle)', 'Noelle Hat (Own Maid Headdress)', 'Noelle Roses (Own)', 'Noelle Hat (Barbara Sailor Cap)']
missing = [n for n in need if n not in OB]
rep = {'missing': missing}
if missing:
    raise SystemExit(f'objects missing: {missing}')


def walk(lc, out):
    out.append(lc)
    for c in lc.children:
        walk(c, out)
    return out


lcs = walk(bpy.context.view_layer.layer_collection, [])
excluded = [lc for lc in lcs if lc.exclude]
for lc in excluded:                    # evaluate the disabled 'own hat' objects so their matrices are current
    lc.exclude = False
bpy.context.view_layer.update()


def hair_slot(o):
    return [i for i, s in enumerate(o.material_slots) if s.material and s.material.name.endswith(' Hair')][0]


def head_z(o):
    rig = o.parent
    return (rig.matrix_world @ rig.data.bones['Bip001 Head'].head_local).z


bh, nh = OB['Barbara Hair'], OB['Noelle Hair']
_, rep['Barbara'] = adapt_hair_textures(
    bh, hair_slot(bh), bvh_from([(OB['Barbara Hat (Own Sailor Cap)'], None)]),
    bvh_from([(OB['Barbara Hat (Noelle Maid Headdress)'], None), (OB['Barbara Roses (Noelle)'], None)]),
    TEX, 'Barbara Summertime - Noelle Headdress', head_z(bh) + 0.05)
_, rep['Noelle'] = adapt_hair_textures(
    nh, hair_slot(nh), bvh_from([(OB['Noelle Hat (Own Maid Headdress)'], None), (OB['Noelle Roses (Own)'], None)]),
    bvh_from([(OB['Noelle Hat (Barbara Sailor Cap)'], None)]),
    TEX, 'Noelle - Barbara Sailor Cap', head_z(nh) + 0.05)
for lc in excluded:
    lc.exclude = True
bpy.ops.wm.save_as_mainfile(filepath=OUT)
json.dump(rep, open(REP, 'w'), indent=1)
print("SHADOWS", rep, flush=True)
print("SAVED", OUT, flush=True)
