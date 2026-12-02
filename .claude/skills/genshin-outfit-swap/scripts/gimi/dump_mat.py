"""Dump group-node input values of the HoYoverse materials (to compare a GIMI-staged character with a GI-Assets one).
usage: blender -b <stage.blend> --python dump_mat.py -- <out.json>"""
import bpy, sys, json
OUT = sys.argv[sys.argv.index('--') + 1]
res = {}
for m in bpy.data.materials:
    if not m.name.startswith('HoYoverse') or not m.node_tree:
        continue
    key = m.name.split(' - ', 1)[1].split(' ', 1)[1] if ' ' in m.name.split(' - ', 1)[1] else m.name
    d = {}
    for n in m.node_tree.nodes:
        if n.type == 'GROUP' and n.node_tree:
            for i in n.inputs:
                if hasattr(i, 'default_value') and not i.is_linked:
                    v = i.default_value
                    try:
                        v = [round(x, 4) for x in v]
                    except TypeError:
                        v = round(v, 4) if isinstance(v, float) else v
                    d[f'{n.node_tree.name}/{i.name}'] = v
        if n.type == 'TEX_IMAGE' and n.image:
            d[f'IMG {n.name}'] = [n.image.name, n.image.colorspace_settings.name, n.image.alpha_mode]
    res[key] = d
json.dump(res, open(OUT, 'w'), indent=1)
print('DUMPED', list(res))
