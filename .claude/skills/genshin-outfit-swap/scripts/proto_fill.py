"""Prototype: bodyskin.fill_inside on a built single, saved as a copy.
blender -b built.blend --python proto_fill.py -- profiles.json out.blend"""
import bpy, sys, os, json
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bodyfit4 as bf4
import bodyskin
a = sys.argv[sys.argv.index('--') + 1:]
pj = json.load(open(a[0]))
v4 = pj['v4']
F = bf4.frames(pj['BJ'], v4['zc'], v4.get('off'))
R = {c: np.array(t, float) for c, t in v4['R'].items()}
rig = next(o for o in bpy.data.objects if o.type == 'ARMATURE' and o.name.endswith('| Rig'))
outfit = [o for o in bpy.data.objects if o.type == 'MESH' and '| Outfit' in o.name]
log = {}
bodyskin.fill_inside(outfit, np.array(rig.matrix_world.translation), F, R, v4['zc'], log)
print('FILL', log)
bpy.ops.wm.save_as_mainfile(filepath=a[1], copy=True)
