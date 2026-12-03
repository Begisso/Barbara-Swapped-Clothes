"""Barbara's v4 target surface (R tables on their frames) as meshes, rendered like render_bone.py.
blender -b --python r_surface.py -- profiles.json out_prefix dz ortho views [sigma_t sigma_a]"""
import bpy, sys, os, json
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bodyfit4 as bf4
a = sys.argv[sys.argv.index('--') + 1:]
pj = json.load(open(a[0]))
OUT, DZ, SC, VIEWS = a[1], float(a[2]), float(a[3]), a[4]
SIG = (float(a[5]), float(a[6])) if len(a) > 6 else None
v4 = pj['v4']
F = bf4.frames(pj['BJ'], v4['zc'], v4.get('off'))
R = {c: np.array(t, float) for c, t in v4['R'].items()}
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o, do_unlink=True)
sc = bpy.context.scene
for c in ('torso', 'L leg', 'R leg'):
    fr = F[c]
    T = R[c]
    if SIG:
        T = bf4.gauss(T, *SIG)
    NT, NA = T.shape
    V, Fc = [], []
    for i in range(NT):
        t = fr['t0'] + (i + 0.5) / NT * (fr['t1'] - fr['t0'])
        off = fr['off'][i] if 'off' in fr else 0.0
        o = fr['a'] + t * fr['L'] * fr['u'] + off * fr['f']
        for j in range(NA):
            th = -np.pi + (j + 0.5) / NA * 2 * np.pi
            d = np.cos(th) * fr['f'] + np.sin(th) * fr['s']
            V.append(o + d * (T[i, j] if np.isfinite(T[i, j]) else 0.0))
    for i in range(NT - 1):
        for j in range(NA):
            j2 = (j + 1) % NA
            Fc.append((i * NA + j, i * NA + j2, (i + 1) * NA + j2, (i + 1) * NA + j))
    me = bpy.data.meshes.new(c)
    me.from_pydata([tuple(v) for v in V], [], Fc)
    me.shade_smooth() if hasattr(me, 'shade_smooth') else None
    ob = bpy.data.objects.new(c, me)
    sc.collection.objects.link(ob)
J = {k: np.array(v) for k, v in pj['BJ'].items()}
p = J['Bip001 Pelvis']
cam = bpy.data.objects.new('zc', bpy.data.cameras.new('zc')); sc.collection.objects.link(cam); sc.camera = cam
cam.data.type = 'ORTHO'; cam.data.ortho_scale = SC
sc.render.resolution_x = 700; sc.render.resolution_y = 700
sc.render.engine = 'BLENDER_WORKBENCH'; sc.display.shading.light = 'STUDIO'; sc.display.shading.color_type = 'OBJECT'
ANG = {'f': 0, 'l': -np.pi / 2, 'b': np.pi, 'r': np.pi / 2, 'q': -np.pi / 4, 'w': np.pi / 4}
for ob, col in zip([o for o in sc.objects if o.type == 'MESH'], [(0.8, 0.8, 0.8, 1), (0.7, 0.8, 0.95, 1), (0.95, 0.8, 0.7, 1)]):
    ob.color = col
for n in VIEWS:
    r = ANG[n]
    cam.location = (p[0] + 4 * np.sin(r), p[1] - 4 * np.cos(r), p[2] + DZ); cam.rotation_euler = (np.pi / 2, 0, r)
    sc.render.filepath = OUT + '_' + n + '.png'
    bpy.ops.render.render(write_still=True)
