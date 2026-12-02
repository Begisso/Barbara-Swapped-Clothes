"""Barbara's own body surface (bodyfit3 first-hit tables + hand stats) from her Summertime and Default outfits.
usage: blender52 -b Barbara.blend --python compute_ref3.py -- <profiles3.json> <ref3.json out>"""
import bpy, sys, os, json
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bodyfit3 as bf3

argv = sys.argv[sys.argv.index("--") + 1:]
pj = json.load(open(argv[0]))
bpy.context.view_layer.update()
F = bf3.chain_frames(pj['BJ'])
HF = bf3.hand_frames(pj['BJ'])
out = {}
for key, rn in (('Sum', 'Avatar_Girl_Catalyst_BarbaraCostumeSummertime'), ('Def', 'Avatar_Girl_Catalyst_Barbara')):
    rig = bpy.data.objects[rn]
    loc = np.array(rig.matrix_world.translation)
    meshes = [o for o in bpy.data.objects if o.type == 'MESH' and
              any(m.type == 'ARMATURE' and m.object == rig for m in o.modifiers) and not o.name.startswith(('Face', 'EyeStar'))]
    parents = {b.name: (b.parent.name if b.parent else None) for b in rig.data.bones}
    tabs = bf3.measure(meshes, loc, parents, F)
    hands = bf3.hand_measure(meshes, loc, parents, HF)
    out[key] = dict(fh={c: bf3.tab_json(t) for c, t in tabs.items()}, hands=hands)
    print('OWN', key, [m.name for m in meshes], {c: round(float(np.isfinite(t).mean()), 2) for c, t in tabs.items()},
          {b: v for b, v in hands.items() if 'Hand' in b or b.endswith('Finger21')}, flush=True)
json.dump(out, open(argv[1], 'w'))
print('SAVED', argv[1], flush=True)
