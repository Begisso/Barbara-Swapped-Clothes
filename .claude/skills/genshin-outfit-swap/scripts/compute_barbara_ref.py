"""Barbara's own body profile (target of bodyfit v2) from her Default + Summertime outfits in Barbara.blend.
usage: blender52 -b Barbara.blend --python compute_barbara_ref.py -- <profiles.json in> <profiles2.json out>"""
import bpy, sys, os, json
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bodyfit as bf
import bodyfit2 as bf2

argv = sys.argv[sys.argv.index("--") + 1:]
PIN, POUT = argv[0], argv[1]
pj = json.load(open(PIN))
bpy.context.view_layer.update()
SEG = bf.segments(pj['BJ'])
F = bf.frames(SEG)
own = []
for rn in ('Avatar_Girl_Catalyst_BarbaraCostumeSummertime', 'Avatar_Girl_Catalyst_Barbara'):
    rig = bpy.data.objects[rn]
    loc = np.array(rig.matrix_world.translation)
    J = {b.name: np.array(rig.matrix_world @ b.head_local) - loc for b in rig.data.bones}
    dev = max(float(np.linalg.norm(J[k] - np.array(v))) for k, v in pj['BJ'].items() if k in J)
    meshes = [o for o in bpy.data.objects if o.type == 'MESH' and
              any(m.type == 'ARMATURE' and m.object == rig for m in o.modifiers) and not o.name.startswith(('Face', 'EyeStar'))]
    parents = {b.name: (b.parent.name if b.parent else None) for b in rig.data.bones}
    smp = bf.outfit_samples(meshes, loc, None, SEG, F, parents)
    own.append(bf2.profile(smp, 10))
    print('OWN', rn, 'meshes', [m.name for m in meshes], 'joint dev vs BJ mm', round(dev * 1000, 2),
          'regions', sorted(smp), flush=True)
girl = {k: np.array(v) for k, v in pj['profiles']['Girl'].items()}
R = bf2.barbara_reference(own, girl)
for reg in sorted(R):
    print(f'REF {reg:20s} Barbara/Girl median {np.median(R[reg] / girl[reg]):.3f}  '
          f'min {np.min(R[reg] / girl[reg]):.2f} max {np.max(R[reg] / girl[reg]):.2f}', flush=True)
pj['barbara_ref'] = {k: v.tolist() for k, v in R.items()}
json.dump(pj, open(POUT, 'w'))
print('SAVED', POUT, flush=True)
