"""Barbara's body for bodyfit4: crotch height + all-triangle first-hit tables of Summertime and Default + hand stats.
usage: blender52 -b Barbara.blend --python compute_ref4.py -- <profiles4.json in> <ref4.json out> <profiles5.json out>"""
import bpy, sys, os, json
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bodyfit3 as bf3
import bodyfit4 as bf4

argv = sys.argv[sys.argv.index("--") + 1:]
pj = json.load(open(argv[0]))
bpy.context.view_layer.update()
HF = bf3.hand_frames(pj['BJ'])
out = {}
v4 = pj.get('v4', {})
zc = v4.get('zc')
off = v4.get('off')
for key, rn in (('Sum', 'Avatar_Girl_Catalyst_BarbaraCostumeSummertime'), ('Def', 'Avatar_Girl_Catalyst_Barbara')):
    rig = bpy.data.objects[rn]
    loc = np.array(rig.matrix_world.translation)
    meshes = [o for o in bpy.data.objects if o.type == 'MESH' and
              any(m.type == 'ARMATURE' and m.object == rig for m in o.modifiers)
              and not o.name.startswith(('Face', 'EyeStar')) and 'Hair' not in o.name]
    if zc is None:
        zc = bf4.crotch_z(meshes, loc, pj['BJ'])
        print('CROTCH z', round(zc, 4), flush=True)
    F = bf4.frames(pj['BJ'], zc, off)
    parents = {b.name: (b.parent.name if b.parent else None) for b in rig.data.bones}
    tabs = bf4.measure(meshes, loc, F, zc)
    hands = bf3.hand_measure(meshes, loc, parents, HF)
    out[key] = dict(fh={c: bf3.tab_json(t) for c, t in tabs.items()}, hands=hands)
    print('OWN', key, [m.name for m in meshes], {c: round(float(np.isfinite(t).mean()), 2) for c, t in tabs.items()},
          flush=True)
out['zc'] = zc
out['off'] = off
json.dump(out, open(argv[1], 'w'))
pj['v4'] = dict(zc=zc, off=off)
json.dump(pj, open(argv[2], 'w'))
print('SAVED', argv[1], argv[2], flush=True)
