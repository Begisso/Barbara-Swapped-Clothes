"""Export everything the numpy silhouette fitter needs from the built Burst .blend:
skinning (rest verts in armature space, top-4 weights, triangles), bone hierarchy + rest matrices,
per-frame pose (matrix_basis + pose matrix), per-frame camera, and one evaluated mesh for validation.
usage: blender -b "Barbara Duck Bag - Burst.blend" --python export_lbs.py -- out.npz"""
import bpy, sys, os
import numpy as np
out = sys.argv[sys.argv.index("--") + 1:][0]
sc = bpy.context.scene
arm = bpy.data.objects['Avatar_Girl_Catalyst_BarbaraCostumeSummertime']
cam = sc.camera
N = sc.frame_end

# ---- bones in hierarchy order
order = []
def walk(b):
    order.append(b)
    for c in b.children:
        walk(c)
for b in arm.data.bones:
    if b.parent is None:
        walk(b)
names = [b.name for b in order]
idx = {n: i for i, n in enumerate(names)}
parent = np.array([idx[b.parent.name] if b.parent else -1 for b in order], np.int32)
rest = np.array([np.array(b.matrix_local) for b in order], np.float64)
length = np.array([b.length for b in order], np.float64)

# ---- meshes
AW_inv = arm.matrix_world.inverted()
V, Wi, Ww, T, OBJ = [], [], [], [], []
voff = 0
mods_info = {}
for oname in ('Body', 'Face'):
    o = bpy.data.objects[oname]
    me = o.data
    M = np.array(AW_inv @ o.matrix_world)
    co = np.array([v.co for v in me.vertices], np.float64)
    co = co @ M[:3, :3].T + M[:3, 3]
    gname = {g.index: g.name for g in o.vertex_groups}
    wi = np.zeros((len(co), 4), np.int32)
    ww = np.zeros((len(co), 4), np.float64)
    for v in me.vertices:
        gs = [(g.weight, idx[gname[g.group]]) for g in v.groups
              if g.group in gname and gname[g.group] in idx and arm.data.bones[gname[g.group]].use_deform and g.weight > 0]
        gs.sort(reverse=True)
        gs = gs[:4]
        tot = sum(w for w, _ in gs)
        for k, (w, bi) in enumerate(gs):
            wi[v.index, k] = bi
            ww[v.index, k] = w / tot if tot > 0 else 0
    me.calc_loop_triangles()
    tri = np.array([t.vertices[:] for t in me.loop_triangles], np.int32) + voff
    V.append(co); Wi.append(wi); Ww.append(ww); T.append(tri); OBJ.append(np.full(len(co), len(OBJ), np.int32))
    voff += len(co)
    for m in o.modifiers:
        mods_info[oname + ':' + m.name] = (m.type, getattr(m, 'use_deform_preserve_volume', None))
print("MODS", mods_info)
V = np.concatenate(V); Wi = np.concatenate(Wi); Ww = np.concatenate(Ww); T = np.concatenate(T); OBJ = np.concatenate(OBJ)

# ---- per-frame pose + camera
BASIS = np.zeros((N, len(names), 4, 4), np.float32)
POSE = np.zeros((N, len(names), 4, 4), np.float32)
CAMM = np.zeros((N, 4, 4), np.float64)
LENS = np.zeros(N, np.float64)
for f in range(1, N + 1):
    sc.frame_set(f)
    for i, n in enumerate(names):
        pb = arm.pose.bones[n]
        BASIS[f - 1, i] = np.array(pb.matrix_basis)
        POSE[f - 1, i] = np.array(pb.matrix)
    CAMM[f - 1] = np.array(cam.matrix_world)
    LENS[f - 1] = cam.data.lens

# ---- validation: evaluated Body+Face at one frame without the geometry-node modifiers
VF = 100
sc.frame_set(VF)
saved = []
for oname in ('Body', 'Face'):
    o = bpy.data.objects[oname]
    for m in o.modifiers:
        if m.type == 'NODES':
            saved.append((m, m.show_viewport)); m.show_viewport = False
dg = bpy.context.evaluated_depsgraph_get()
EV = []
for oname in ('Body', 'Face'):
    o = bpy.data.objects[oname]
    oe = o.evaluated_get(dg)
    me = oe.to_mesh()
    M = np.array(AW_inv @ o.matrix_world)
    co = np.array([v.co for v in me.vertices], np.float64)
    EV.append(co @ M[:3, :3].T + M[:3, 3])
    oe.to_mesh_clear()
for m, s in saved:
    m.show_viewport = s
EV = np.concatenate(EV)
r = sc.render
np.savez_compressed(out, names=np.array(names), parent=parent, rest=rest, length=length,
                    V=V, Wi=Wi, Ww=Ww, T=T, OBJ=OBJ, BASIS=BASIS, POSE=POSE, CAMM=CAMM, LENS=LENS,
                    sensor=cam.data.sensor_width, shift=np.array([cam.data.shift_x, cam.data.shift_y]),
                    sensor_fit=cam.data.sensor_fit, ARMW=np.array(arm.matrix_world),
                    EV=EV, EV_frame=VF, res=np.array([r.resolution_x, r.resolution_y]))
print("EXPORTED", out, "verts", len(V), "tris", len(T), "bones", len(names), "res", r.resolution_x, r.resolution_y,
      "fit", cam.data.sensor_fit)
