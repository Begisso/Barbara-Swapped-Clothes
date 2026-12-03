"""Colour a built outfit by its distance from Barbara's target surface (R tables): blue = inside, red = outside,
white = on it (+-2 mm), scale +-15 mm. Renders like render_bone.py. Also prints the bulges.
blender -b built.blend --python dev_color.py -- profiles.json out_prefix bone dz ortho views"""
import bpy, sys, os, json
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bodyfit4 as bf4
a = sys.argv[sys.argv.index('--') + 1:]
pj = json.load(open(a[0]))
OUT, BONE, DZ, SC, VIEWS = a[1], a[2], float(a[3]), float(a[4]), a[5]
v4 = pj['v4']
F = bf4.frames(pj['BJ'], v4['zc'], v4.get('off'))
R = {c: np.array(t, float) for c, t in v4['R'].items()}
ZC = v4['zc']
rig = next(o for o in bpy.data.objects if o.type == 'ARMATURE' and o.name.endswith('| Rig'))
loc = np.array(rig.matrix_world.translation)
out = next(o for o in bpy.data.objects if o.type == 'MESH' and o.name.endswith('| Outfit'))
_, P, _ = bf4._world(out, loc)
n = len(P)
best = np.full(n, np.inf)
dev = np.full(n, np.nan)
for c in ('torso', 'L leg', 'R leg'):
    fr = F[c]
    t, ang, r, _ = bf4.cyl(P, fr)
    Rv = bf4.bilinear(R[c], t, ang, fr)
    tn = (t - fr['t0']) / (fr['t1'] - fr['t0'])
    ok = np.isfinite(Rv) & (tn > 0) & (tn < 1)
    if bf4.kind(c) == 'leg':
        ok &= (P[:, 2] < ZC + 0.03) & ((P[:, 0] * fr['side']) > -0.01)
    else:
        ok &= P[:, 2] > ZC - 0.01
    d = np.where(ok, np.abs(r / np.maximum(Rv, 1e-6) - 1), np.inf)
    take = d < best
    best[take] = d[take]
    dev[take] = (r - Rv)[take]
me = out.data
col = np.ones((n, 4))
x = np.clip(np.nan_to_num(dev, nan=0.0) / 0.015, -1, 1)
dead = np.abs(np.nan_to_num(dev, nan=0.0)) < 0.002
col[:, 0] = np.where(x < 0, 1 + x, 1.0)
col[:, 1] = 1 - np.abs(x)
col[:, 2] = np.where(x > 0, 1 - x, 1.0)
col[dead, :3] = 1.0
col[np.isnan(dev), :3] = 0.5
attr = me.color_attributes.new('dev', 'FLOAT_COLOR', 'POINT')
attr.data.foreach_set('color', col.ravel())
me.color_attributes.active_color = attr
for o in bpy.data.objects:
    if o.type == 'MESH' and o is not out:
        o.hide_render = True
# bulges: first-layer points 4-25 mm outside the target in the hip/thigh band
z = P[:, 2]
band = (z > ZC - 0.15) & (z < ZC + 0.12) & np.isfinite(dev)
for lo_, hi_ in ((0.004, 0.008), (0.008, 0.015), (0.015, 0.03)):
    m = band & (dev > lo_) & (dev < hi_)
    print(f'BULGE {lo_*1000:.0f}-{hi_*1000:.0f} mm: {int(m.sum())} verts', 'z', np.round(np.percentile(z[m], [10, 50, 90]), 3) if m.sum() else '')
sc = bpy.context.scene
sc.render.engine = 'BLENDER_WORKBENCH'; sc.display.shading.light = 'STUDIO'; sc.display.shading.color_type = 'VERTEX'
sc.render.resolution_x = 700; sc.render.resolution_y = 700
p = rig.matrix_world @ rig.data.bones[BONE].head_local
cam = bpy.data.objects.new('zc', bpy.data.cameras.new('zc')); sc.collection.objects.link(cam); sc.camera = cam
cam.data.type = 'ORTHO'; cam.data.ortho_scale = SC
ANG = {'f': 0, 'l': -np.pi / 2, 'b': np.pi, 'r': np.pi / 2, 'q': -np.pi / 4, 'w': np.pi / 4}
for v in VIEWS:
    r_ = ANG[v]
    cam.location = (p.x + 4 * np.sin(r_), p.y - 4 * np.cos(r_), p.z + DZ); cam.rotation_euler = (np.pi / 2, 0, r_)
    sc.render.filepath = OUT + '_' + v + '.png'
    bpy.ops.render.render(write_still=True)
