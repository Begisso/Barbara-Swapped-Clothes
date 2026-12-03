"""Cloth thickness over the left leg per height: first hit from the leg axis (innermost surface) and outermost cloth,
in 4 sectors. Works on donors and built files (frames from the file's own skeleton).
blender -b file.blend --python measure_layers.py -- profiles.json out.json [outfit_name_filter]"""
import bpy, sys, os, json
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bodyfit4 as bf4
a = sys.argv[sys.argv.index('--') + 1:]
PJ, OUT = a[0], a[1]
FILT = a[2] if len(a) > 2 else ''
arm = max((o for o in bpy.data.objects if o.type == 'ARMATURE' and 'Bip001 Pelvis' in o.data.bones), key=lambda o: len(o.data.bones))
loc = np.array(arm.matrix_world.translation)
BJ = {b.name: list(np.array(arm.matrix_world @ b.head_local) - loc) for b in arm.data.bones if b.name.startswith('Bip001')}
objs = [o for o in bpy.data.objects if o.type == 'MESH' and o.visible_get() and len(o.data.vertices) > 50 and FILT in o.name]
zc = bf4.crotch_z(objs, loc, BJ)
F = bf4.frames(BJ, zc)
fr = F['L leg']
D = bf4.measure(objs, loc, {'L leg': fr} | {c: F[c] for c in F}, zc)['L leg']
P = []
for o in objs:
    _, p, _ = bf4._world(o, loc)
    P.append(p)
P = np.vstack(P)
t, ang, r, _ = bf4.cyl(P, fr)
NT, NA = bf4.NT, bf4.NA
ti = np.floor((t - fr['t0']) / (fr['t1'] - fr['t0']) * NT).astype(int)
ai = np.floor((ang + np.pi) / (2 * np.pi) * NA).astype(int) % NA
ok = (ti >= 0) & (ti < NT) & (r < 0.2)
OUTR = np.full((NT, NA), np.nan)
for i, j, rr in zip(ti[ok], ai[ok], r[ok]):
    if not (OUTR[i, j] >= rr):
        OUTR[i, j] = rr
res = dict(zc=float(zc), t0=fr['t0'], t1=fr['t1'], L=float(fr['L']), D=np.where(np.isnan(D), -1, D).tolist(),
           OUT=np.where(np.isnan(OUTR), -1, OUTR).tolist(), thigh_z=float(BJ['Bip001 L Thigh'][2]))
pj = json.load(open(PJ))
res['R'] = pj['v4']['R']['L leg']
json.dump(res, open(OUT, 'w'))
print('MEASURED', OUT, 'zc', round(zc, 3))
