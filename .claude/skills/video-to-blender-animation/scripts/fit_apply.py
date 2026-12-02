"""Turn fitted per-frame 3D joints (track_fit.py -> fit.npz) into per-frame rig keys.
Tracked: root yaw + height, trunk, upper/lower arms, thighs/calves, hands (when hand keypoints are confident).
Kept from the keyed prior: fingers, neck/head, clavicles, pelvis, feet (flat when planted), forearm twist."""
import math
import numpy as np
from mathutils import Vector, Matrix, Quaternion
import barbara_lib as L


def _frame(up, lat):
    up = Vector(up).normalized()
    lat = (Vector(lat) - up * Vector(lat).dot(up)).normalized()
    fwd = up.cross(lat)
    return Matrix((lat, up, fwd)).transposed()


def _wrap(a):
    return (a + math.pi) % (2 * math.pi) - math.pi


def apply(arm, rig, path, frame_end, log=print, max_yaw_dev=35.0, cuts=(47,), hand_overrides=(), track_lock=()):
    dzs = []
    data = np.load(path)
    J = data['J'].astype(float)
    NOBS = data['NOBS']
    act = arm.animation_data.action
    fmap = L.fcurve_map(act)
    names = [b.name for b in rig.order if not L.is_phys(b.name)]
    B = rig.B
    pivot = B[L.ROOT].translation.copy()
    hipL0, hipR0 = B['Bip001 L Thigh'].translation, B['Bip001 R Thigh'].translation
    shL0, shR0 = B['Bip001 L UpperArm'].translation, B['Bip001 R UpperArm'].translation
    hip0 = (hipL0 + hipR0) / 2
    sh0 = (shL0 + shR0) / 2
    F0 = _frame(sh0 - hip0, shL0 - shR0)
    per_frame = []
    tracked_hands = 0
    tracked_heads = [0]
    # rest landmarks of the head (same definitions as export_prior.py), rest head axes
    HEAD_REST = [Vector((0.0, -0.112, 1.352)), Vector((0.040, -0.090, 1.381)), Vector((-0.040, -0.090, 1.381))]
    HEAD_Y = rig.B3['Bip001 Head'].col[1].copy()
    HEAD_X = rig.B3['Bip001 Head'].col[0].copy()
    for f in range(1, frame_end + 1):
        prior = L.eval_bases(rig, fmap, f)
        Mp = rig.fk(prior)
        Jw = J[f - 1]
        nob = NOBS[f - 1]
        # ---- root yaw
        rd = rig.B3[L.ROOT] @ prior[L.ROOT][1].to_matrix() @ rig.B3[L.ROOT].inverted()
        xp = rd @ Vector((1, 0, 0))
        th_p = math.atan2(xp.y, xp.x)
        lat = 0.6 * (Jw[5] - Jw[6]) + 0.4 * (Jw[11] - Jw[12])
        th_f = math.atan2(lat[1], lat[0])
        d = _wrap(th_f - th_p)
        lim = math.radians(max_yaw_dev)
        d = max(-lim, min(lim, d))
        th = th_p + d
        Rz = Matrix.Rotation(th, 3, 'Z')
        Rzi = Rz.inverted()

        def C(v):
            return Rzi @ Vector(v)
        spec = {n: {'q': tuple(prior[n][1])} for n in names}
        # ---- root location: XY from prior, height from fit
        prior_loc_w = rig.B3[L.ROOT] @ prior[L.ROOT][0]
        hip_fit = (Vector(Jw[11]) + Vector(Jw[12])) / 2
        loc_w = hip_fit - pivot - Rz @ (hip0 - pivot)
        spec[L.ROOT] = {'r': (0.0, 0.0, math.degrees(th)), 'loc': (prior_loc_w.x, prior_loc_w.y, loc_w.z)}
        # ---- trunk (split equally over Spine, Spine1, Spine2), clamped near the prior trunk
        sh_fit = (Vector(Jw[5]) + Vector(Jw[6])) / 2
        F1 = _frame(C(sh_fit - hip_fit), C(Vector(Jw[5]) - Vector(Jw[6])))
        Q = (F1 @ F0.inverted()).to_quaternion()
        JPp = data['Jprior'][f - 1]
        hip_p = (Vector(JPp[11]) + Vector(JPp[12])) / 2
        sh_p = (Vector(JPp[5]) + Vector(JPp[6])) / 2
        Rzp_i = Matrix.Rotation(th_p, 3, 'Z').inverted()
        Qp = (_frame(Rzp_i @ (sh_p - hip_p), Rzp_i @ (Vector(JPp[5]) - Vector(JPp[6]))) @ F0.inverted()).to_quaternion()
        dq = Qp.rotation_difference(Q)
        max_tr = math.radians(25.0)
        if dq.angle > max_tr:
            Q = Qp @ Quaternion(dq.axis, max_tr)
        q3 = Quaternion().slerp(Q, 1.0 / 3.0)
        e = q3.to_euler('XYZ')
        r3 = (math.degrees(e.x), math.degrees(e.y), math.degrees(e.z))
        for n in ('Bip001 Spine', 'Bip001 Spine1', 'Bip001 Spine2'):
            spec[n] = {'r': r3}
        # ---- arms
        for s, (sh, el, wr, hb) in (('L', (5, 7, 9, 91)), ('R', (6, 8, 10, 112))):
            pre = 'Bip001 %s ' % s
            palm_p = C(Mp[pre + 'Hand'].to_3x3().col[0])
            if nob[el] >= 1 and (nob[sh] >= 1 or nob[wr] >= 1):
                spec[pre + 'UpperArm'] = {'aim': tuple(C(Jw[el] - Jw[sh]))}
            if nob[el] >= 1 and nob[wr] >= 1:
                spec[pre + 'Forearm'] = {'aim': tuple(C(Jw[wr] - Jw[el])), 'palm': tuple(palm_p)}
            elif 'aim' in spec[pre + 'UpperArm']:
                # keep the prior forearm direction (absolute) so only the observed segment changes
                Fd = Mp[pre + 'Hand'].translation - Mp[pre + 'Forearm'].translation
                spec[pre + 'Forearm'] = {'aim': tuple(C(Fd)), 'palm': tuple(palm_p)}
            if 'aim' in spec[pre + 'Forearm'] and nob[hb + 9] >= 1 and nob[hb + 5] >= 1 and nob[hb + 17] >= 1 and nob[hb] >= 1:
                aim = C(Jw[hb + 9] - Jw[hb])
                across = C(Jw[hb + 5] - Jw[hb + 17])
                n_fit = aim.cross(across)
                # sign convention taken from the prior's landmarks
                JPp = data['Jprior'][f - 1]
                n_pri = C(JPp[hb + 9] - JPp[hb]).cross(C(JPp[hb + 5] - JPp[hb + 17]))
                sgn = 1.0 if n_pri.dot(palm_p) > 0 else -1.0
                if aim.length > 1e-4 and n_fit.length > 1e-6:
                    spec[pre + 'Hand'] = {'aim': tuple(aim), 'palm': tuple(n_fit * sgn)}
                    spec[pre + 'Forearm']['palm'] = tuple(n_fit * sgn)
                    tracked_hands += 1
        # ---- explicit two-hand gestures (heart): aim both hands at a shared point so the fingertips meet
        for a, b, kind in hand_overrides:
            if a <= f <= b and kind == 'heart':
                w = min(1.0, (f - a + 1) / 2.0, (b - f + 1) / 2.0)
                wl, wr = C(Jw[9]), C(Jw[10])
                Hc = (wl + wr) / 2 + Vector((0.0, -0.02, 0.07))
                for s, wv in (('L', wl), ('R', wr)):
                    pre = 'Bip001 %s ' % s
                    cur = spec[pre + 'Hand']
                    aim0 = Vector(cur['aim']) if 'aim' in cur else C(Mp[pre + 'Hand'].to_3x3().col[1])
                    palm0 = Vector(cur['palm']) if 'palm' in cur else C(Mp[pre + 'Hand'].to_3x3().col[0])
                    aim_h = (Hc - wv).normalized()
                    palm_h = Vector((0.0, 1.0, 0.0))
                    aim = aim0.normalized().lerp(aim_h, w).normalized()
                    palm = palm0.normalized().lerp(palm_h, w).normalized()
                    spec[pre + 'Hand'] = {'aim': tuple(aim), 'palm': tuple(palm)}
                    if 'aim' in spec[pre + 'Forearm']:
                        spec[pre + 'Forearm']['palm'] = tuple(palm)
        # ---- head orientation from eyes + nose (when seen), clamped near the prior head
        if nob[0] >= 1 and nob[1] >= 1 and nob[2] >= 1:
            def hframe(P):
                lat = Vector(P[1]) - Vector(P[2])
                v = Vector(P[0]) - (Vector(P[1]) + Vector(P[2])) / 2
                return _frame(v.cross(lat), lat)
            Fr = hframe(HEAD_REST)
            Ff = hframe([C(Jw[i]) for i in (0, 1, 2)])
            Fp = hframe([Rzp_i @ Vector(JPp[i]) for i in (0, 1, 2)])
            Rf = (Ff @ Fr.inverted()).to_quaternion()
            Rp = (Fp @ Fr.inverted()).to_quaternion()
            dq = Rp.rotation_difference(Rf)
            if dq.angle > math.radians(30.0):
                Rf = Rp @ Quaternion(dq.axis, math.radians(30.0))
            # express the prior-relative change in the current character frame (yaw may differ slightly)
            Rm = Rf.to_matrix()
            spec['Bip001 Head'] = {'aim': tuple(Rm @ HEAD_Y), 'palm': tuple(Rm @ HEAD_X)}
            tracked_heads[0] += 1
        # ---- legs
        planted = {}
        for s, (hp, kn, an) in (('L', (11, 13, 15)), ('R', (12, 14, 16))):
            pre = 'Bip001 %s ' % s
            if nob[kn] >= 1:
                spec[pre + 'Thigh'] = {'aim': tuple(C(Jw[kn] - Jw[hp]))}
                if nob[an] >= 1:
                    spec[pre + 'Calf'] = {'aim': tuple(C(Jw[an] - Jw[kn]))}
                else:
                    spec[pre + 'Calf'] = {'aim': tuple(C(Mp[pre + 'Foot'].translation - Mp[pre + 'Calf'].translation))}
            toe = Mp[pre + 'Toe0'].translation
            ank = Mp[pre + 'Foot'].translation
            planted[s] = min(toe.z, ank.z - 0.068) < 0.025
            if planted[s]:
                spec[pre + 'Foot'] = {'flat': True}
        bases = rig.solve(spec)
        # ---- ground contact
        Mw = rig.fk(bases)
        lows = {}
        for s in 'LR':
            toe = Mw['Bip001 %s Toe0' % s].translation
            ank = Mw['Bip001 %s Foot' % s].translation
            lows[s] = min(toe.z, ank.z - 0.068)
        if planted['L'] or planted['R']:
            dz = -min(lows[s] for s in 'LR' if planted[s])
        else:
            dz = max(0.0, -min(lows.values()))
        per_frame.append(bases)
        dzs.append(dz)
    # ---- smooth the ground-contact offset (a per-frame snap toggling between feet causes pelvis pops)
    dzs = np.array(dzs)
    segs = L.segments_from_cuts(cuts, frame_end)

    def sg(y, win, order=2):
        half = win // 2
        x = np.arange(-half, half + 1)
        c = np.linalg.pinv(np.vander(x, order + 1, increasing=True))[0]
        yp = np.concatenate([y[:1].repeat(half, 0), y, y[-1:].repeat(half, 0)], 0)
        return np.array([np.tensordot(c, yp[i:i + win], axes=(0, 0)) for i in range(len(y))])
    for s, e in segs:
        if e - s + 1 >= 15:
            dzs[s - 1:e] = sg(dzs[s - 1:e], 15)
    for i, bases in enumerate(per_frame):
        loc, q = bases[L.ROOT]
        bases[L.ROOT] = (loc + rig.B3[L.ROOT].inverted() @ Vector((0, 0, float(dzs[i]))), q)
    # ---- final per-bone temporal smoothing (removes residual frame-to-frame jitter)
    for n in names:
        Qa = np.array([list(b[n][1]) for b in per_frame])
        for i in range(1, len(Qa)):
            if np.dot(Qa[i], Qa[i - 1]) < 0:
                Qa[i] = -Qa[i]
        La = np.array([list(b[n][0]) for b in per_frame])
        for s, e in segs:
            if e - s + 1 >= 9:
                Qa[s - 1:e] = sg(Qa[s - 1:e], 9)
                La[s - 1:e] = sg(La[s - 1:e], 9)
        for i, b in enumerate(per_frame):
            b[n] = (Vector(La[i]), Quaternion(Qa[i]).normalized())
    # ---- lock windows (after smoothing, so fast keyed gestures stay crisp):
    #      blend arm bones back to the keyed prior where detections are unreliable (overlapping hands)
    arm_bones = [n for n in names if (' L ' in n or ' R ' in n)
                 and any(k in n for k in ('Clavicle', 'UpperArm', 'Forearm', 'Hand', 'Finger'))]
    for a, b, grp in track_lock:
        ramp = 3
        for f in range(max(1, a - ramp), min(frame_end, b + ramp) + 1):
            w = 1.0 if a <= f <= b else 1.0 - (min(abs(f - a), abs(f - b)) / float(ramp + 1))
            prior = L.eval_bases(rig, fmap, f)
            bases = per_frame[f - 1]
            for n in arm_bones:
                q0 = bases[n][1]
                q1 = prior[n][1]
                if q0.dot(q1) < 0:
                    q1 = -q1
                bases[n] = (bases[n][0], q0.slerp(q1, w))
    # ---- write keys (every frame, linear)
    newact = __import__('bpy').data.actions.new('Barbara_Burst_Body')
    old = arm.animation_data.action
    arm.animation_data.action = newact
    prevq = {}
    for i, bases in enumerate(per_frame):
        f = i + 1
        for n in names:
            loc, q = bases[n]
            pq = prevq.get(n)
            if pq is not None and pq.dot(q) < 0:
                q = -q
            prevq[n] = q.copy()
            pb = arm.pose.bones[n]
            pb.rotation_mode = 'QUATERNION'
            pb.rotation_quaternion = q
            pb.keyframe_insert('rotation_quaternion', frame=f, group=n)
            if n == L.ROOT:
                pb.location = loc
                pb.keyframe_insert('location', frame=f, group=n)
    for fc in L.iter_fcurves(newact):
        for kp in fc.keyframe_points:
            kp.interpolation = 'LINEAR'
    import bpy
    old_name = old.name
    bpy.data.actions.remove(old)
    newact.name = old_name
    log("TRACKED per-frame keys:", len(per_frame), "frames; tracked hand-frames:", tracked_hands, "head-frames:", tracked_heads[0])
