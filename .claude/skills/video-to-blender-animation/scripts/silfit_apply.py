"""Write silhouette-fit poses (silfit.py output, one or more chunk .npz files) as per-frame keys.
Replaces every non-physics bone channel; physics bones are re-baked afterwards by build.py.
blend: optional temporal taps (e.g. (0.25, 0.5, 0.25)) applied inside shots only (no blending across cuts)."""
import numpy as np
from mathutils import Matrix, Quaternion, Vector
import barbara_lib as L


def load(paths):
    out = {}
    names = None
    for p in paths:
        d = np.load(p, allow_pickle=True)
        names = [str(n) for n in d['names']]
        for i, f in enumerate(range(int(d['F0']), int(d['F1']) + 1)):
            out[f] = d['BASIS'][i]
    return names, out


def apply(arm, paths, frame_end, cuts=(47,), blend=None, include_phys=False, log=print):
    import bpy
    names, per = load(paths)
    frames = sorted(per)
    keep = [i for i, n in enumerate(names) if (include_phys or not L.is_phys(n)) and n in arm.pose.bones]
    N = frame_end
    Q = np.zeros((N, len(keep), 4)); LOC = np.zeros((N, 3))
    old = arm.animation_data.action
    fmap = L.fcurve_map(old)
    have = np.zeros(N, bool)
    for f in range(1, N + 1):
        if f not in per:
            continue
        have[f - 1] = True
        Bm = per[f]
        for j, bi in enumerate(keep):
            q = Matrix([list(r) for r in Bm[bi][:3, :3]]).to_quaternion()
            Q[f - 1, j] = tuple(q)
        LOC[f - 1] = Bm[names.index(L.ROOT)][:3, 3]
    if not have.all():
        # frames not in the fit: keep the current action's values
        for f in np.nonzero(~have)[0] + 1:
            for j, bi in enumerate(keep):
                n = names[bi]
                dp = 'pose.bones["%s"].rotation_quaternion' % n
                Q[f - 1, j] = [fmap[(dp, k)].evaluate(f) if (dp, k) in fmap else (1.0 if k == 0 else 0.0) for k in range(4)]
            dp = 'pose.bones["%s"].location' % L.ROOT
            LOC[f - 1] = [fmap[(dp, k)].evaluate(f) if (dp, k) in fmap else 0.0 for k in range(3)]
    # hemisphere continuity
    for f in range(1, N):
        d = (Q[f] * Q[f - 1]).sum(-1)
        Q[f][d < 0] *= -1
    if blend:
        taps = np.array(blend, float); taps /= taps.sum(); h = len(taps) // 2
        segs = L.segments_from_cuts(cuts, N)
        Qs, Ls = Q.copy(), LOC.copy()
        for s, e in segs:
            for f in range(s, e + 1):
                idx = [min(max(f + k, s), e) for k in range(-h, h + 1)]
                Qs[f - 1] = np.tensordot(taps, Q[[i - 1 for i in idx]], 1)
                Ls[f - 1] = np.tensordot(taps, LOC[[i - 1 for i in idx]], 1)
        Q = Qs / np.linalg.norm(Qs, axis=-1, keepdims=True); LOC = Ls
    newact = bpy.data.actions.new('Barbara_Burst_Body')
    arm.animation_data.action = newact
    for f in range(1, N + 1):
        for j, bi in enumerate(keep):
            n = names[bi]
            pb = arm.pose.bones[n]
            pb.rotation_mode = 'QUATERNION'
            pb.rotation_quaternion = Quaternion(Q[f - 1, j])
            pb.keyframe_insert('rotation_quaternion', frame=f, group=n)
        pb = arm.pose.bones[L.ROOT]
        pb.location = Vector(LOC[f - 1])
        pb.keyframe_insert('location', frame=f, group=L.ROOT)
    for fc in L.iter_fcurves(newact):
        for kp in fc.keyframe_points:
            kp.interpolation = 'CONSTANT' if int(round(kp.co[0])) + 1 in cuts else 'LINEAR'
    old_name = old.name
    bpy.data.actions.remove(old)
    newact.name = old_name
    log("SILFIT keys: %d frames fitted of %d, bones %d, blend=%s" % (have.sum(), N, len(keep), blend))
