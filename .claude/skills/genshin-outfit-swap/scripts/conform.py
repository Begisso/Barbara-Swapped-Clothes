"""Refit a Genshin outfit (any body type) onto Barbara's skeleton.
World-space rest-pose maths only (no bpy operators), shared by build_lineup.py.

Per character:  M(b) = T(hB) . R . A . T(-s*hD) . S(s)
  s : global uniform scale = Barbara head-joint height / donor head-joint height  (tall/kid -> Barbara size)
  A : stretch along the donor segment direction so the segment length matches Barbara's (girth unchanged)
  R : rotation of the donor segment direction onto Barbara's
Bones without a segment (Pelvis, Head, Toe, finger tips) inherit R.A of the nearest ancestor that has one.
Non-core bones (skirts, capes, bags, twist helpers...) use their nearest core ancestor's matrix (rigid follow).
"""
from mathutils import Matrix, Vector

SIDES = ('L', 'R')


def core_segments():
    seg = {'Bip001 Spine': 'Bip001 Spine1', 'Bip001 Spine1': 'Bip001 Spine2', 'Bip001 Spine2': 'Bip001 Neck',
           'Bip001 Neck': 'Bip001 Head'}
    for s in SIDES:
        p = f'Bip001 {s} '
        seg.update({p + 'Clavicle': p + 'UpperArm', p + 'UpperArm': p + 'Forearm', p + 'Forearm': p + 'Hand',
                    p + 'Hand': p + 'Finger2', p + 'Thigh': p + 'Calf', p + 'Calf': p + 'Foot', p + 'Foot': p + 'Toe0'})
        for f in range(5):
            seg[f'{p}Finger{f}'] = f'{p}Finger{f}1'
            seg[f'{p}Finger{f}1'] = f'{p}Finger{f}2'
    return seg


SEG = core_segments()
REQUIRED = ['Bip001 Pelvis', 'Bip001 Spine', 'Bip001 Spine1', 'Bip001 Spine2', 'Bip001 Neck', 'Bip001 Head'] + \
    [f'Bip001 {s} {b}' for s in SIDES for b in ('Clavicle', 'UpperArm', 'Forearm', 'Hand', 'Thigh', 'Calf', 'Foot')]


def stretch(u, k):
    """3x3: scale by k along unit vector u."""
    m = Matrix.Identity(3)
    for i in range(3):
        for j in range(3):
            m[i][j] += (k - 1.0) * u[i] * u[j]
    return m


def build_bone_matrices(D, B, parents_D, kclamp=(0.6, 1.7), seg_dirs=None, hip_align=False):
    """D, B: {bone: world head Vector} rest positions (donor, Barbara). parents_D: {bone: parent or None} (donor).
    Returns {bone: 4x4 Matrix} for every donor bone, plus info."""
    s = B['Bip001 Head'].z / D['Bip001 Head'].z
    S = Matrix.Scale(s, 4)
    Ds = {n: v * s for n, v in D.items()}
    RA = {}
    info = {'scale': round(s, 4), 'k': {}}
    for b, c in SEG.items():
        if b in Ds and c in Ds and b in B and c in B:
            dseg = Ds[c] - Ds[b]
            bseg = B[c] - B[b]
            if dseg.length < 1e-5 or bseg.length < 1e-5:
                continue
            k = max(kclamp[0], min(kclamp[1], bseg.length / dseg.length))
            u = dseg.normalized()
            bdir = bseg.normalized()
            if seg_dirs and b in seg_dirs:
                # (rebuilt rigs) the segment's direction measured on the mesh, not the template bones
                u, bdir = seg_dirs[b][0].normalized(), seg_dirs[b][1].normalized()
            R = u.rotation_difference(bdir).to_matrix()
            if b.endswith(' Foot'):
                # shoes keep their own angle and length: turning the donor's foot onto Barbara's (flat, platform-sandal)
                # foot tipped every heel and even flat sneakers toe-up ("toes bent up for some reason ... heels")
                RA[b] = Matrix.Identity(3)
                info['k'][b] = 1.0
                continue
            RA[b] = R @ stretch(u, k)
            info['k'][b] = round(k, 3)

    def ancestor_RA(n):
        while n is not None:
            if n in RA:
                return RA[n]
            n = parents_D.get(n)
        return Matrix.Identity(3)

    core = set(B) & set(D)
    core = {n for n in core if n.startswith('Bip001')}
    M = {}
    hips = [f'Bip001 {s_} Thigh' for s_ in SIDES]
    # the torso as ONE piece from the hip joints to the neck joint: one rotation, one stretch, anchored at the hips.
    # Per spine segment the rigs' joint spacing (not anatomy) set the stretch: a kid's rig scaled to her height was
    # squashed to 0.66 at the waist but 1.0 at the chest ("Nahida dress and coat weirdly bent on same height"),
    # Eula's to 0.74 just under the bust and 1.08 above it (bust shapes differing from outfit to outfit)
    spine = [n for n in ('Bip001 Spine', 'Bip001 Spine1', 'Bip001 Spine2') if n in core]
    torso_M = None
    if spine and 'Bip001 Neck' in Ds and 'Bip001 Neck' in B and all(h in B and h in Ds for h in hips):
        hb_ = (B[hips[0]] + B[hips[1]]) / 2
        hd_ = (Ds[hips[0]] + Ds[hips[1]]) / 2
        dn, bn = Ds['Bip001 Neck'] - hd_, B['Bip001 Neck'] - hb_
        if dn.length > 1e-4 and bn.length > 1e-4:
            kt = max(kclamp[0], min(kclamp[1], bn.length / dn.length))
            RAt = dn.normalized().rotation_difference(bn.normalized()).to_matrix() @ stretch(dn.normalized(), kt)
            torso_M = Matrix.Translation(hb_) @ RAt.to_4x4() @ Matrix.Translation(-hd_) @ S
            info['torso_k'] = round(kt, 3)
    for n in core:
        ra = RA.get(n) or ancestor_RA(parents_D.get(n))
        M[n] = Matrix.Translation(B[n]) @ ra.to_4x4() @ Matrix.Translation(-Ds[n]) @ S
        # (the root sits at the same point and carries the hip cloth helper '+PelvisTwist CF A01' in most rigs)
        if hip_align and n in ('Bip001', 'Bip001 Pelvis') and all(h in B and h in Ds for h in hips):
            # the pelvis joint is a rig-construction point, not anatomy: Freminet's sits 2.9 cm to the side, 1.8 cm in
            # front and 1.2 cm below the middle of his hip joints, Barbara's 1.2 cm behind hers -> his coat skirt /
            # shorts top (pelvis-weighted) landed 2.7 cm sideways, 3 cm back and 1.5 cm up against his shorts' legs
            # (thigh-weighted): lumps, a dip between the legs, a short coat ("what is that with freminet"). Pelvis-hung
            # cloth is placed from the hip joints instead (zero change for rigs laid out like Barbara's).
            hb = (B[hips[0]] + B[hips[1]]) / 2
            hd = (Ds[hips[0]] + Ds[hips[1]]) / 2
            sh = (hb - hd) - (B[n] - Ds[n])
            if sh.length < 0.06:            # (a larger jump means a broken rig measurement, not a construction offset)
                M[n] = Matrix.Translation(hb) @ ra.to_4x4() @ Matrix.Translation(-hd) @ S
                info['hip_align'] = [round(x, 4) for x in sh]
    if torso_M is not None:
        for n in spine:
            M[n] = torso_M.copy()
    # the shoe is one rigid piece on the foot: toe joints placed on HER toe joints (flat foot, higher ball than a
    # heeled one) bent every heel's front up ("toes bent up for some reason ... heels"; Arlecchino, Beidou, Jean)
    for s_ in SIDES:
        f_ = f'Bip001 {s_} Foot'
        if f_ in M:
            for n in core:
                if n.startswith(f'Bip001 {s_} Toe'):
                    M[n] = M[f_]
    # every other donor bone follows its nearest core ancestor rigidly
    for n in D:
        if n in M:
            continue
        a = parents_D.get(n)
        while a is not None and a not in M:
            a = parents_D.get(a)
        if a is None:
            a = 'Bip001 Pelvis'
        M[n] = M[a]
    info['core'] = len(core)
    return M, info


def low_torso(D, M, hips_M):
    """Spine-following bones and the band where they hand over to the hip anchor (see lbs_positions)."""
    sp = [n for n in ('Bip001 Spine', 'Bip001 Spine1', 'Bip001 Spine2') if n in M]
    if 'Bip001 Spine' not in D or 'Bip001 L Thigh' not in D or 'Bip001 R Thigh' not in D or not sp:
        return None
    ms = [M[n] for n in sp]
    bones = {n for n, m in M.items() if any(m is x for x in ms)}
    zt = D['Bip001 Spine'].z
    zh = (D['Bip001 L Thigh'].z + D['Bip001 R Thigh'].z) / 2
    if zt - zh < 0.02:
        return None
    zu = D['Bip001 Spine1'].z if 'Bip001 Spine1' in D and D['Bip001 Spine1'].z > zt + 0.02 else zt + (zt - zh)
    return dict(bones=bones, z_top=zt, z_hip=zh, z_up=zu, M=hips_M)


def lbs_positions(world_cos, vgroups_per_vert, M, fallback, low=None):
    """world_cos: list of Vector; vgroups_per_vert: list of [(bone_name, w)]. Returns new world positions.
    low (low_torso): below the donor's lowest spine joint, spine-following bones hand over to the hip-anchored pelvis
    matrix (fully at hip height). The spine segment's length ratio (Barbara's lower spine is 18 % shorter than a boy's
    scaled one) otherwise squeezed coat tails hanging far below it upward: Freminet's coat ended 5 cm above where his
    shorts' straps sit ("consistent, straight outfit is good")."""
    out = []
    for co, groups in zip(world_cos, vgroups_per_vert):
        acc = Vector((0.0, 0.0, 0.0))
        tw = 0.0
        t = 0.0
        if low is not None:
            # below the waist (the lowest spine joint) everything hanging from the torso follows the hips; the
            # handover happens above it, between the spine joints, where the cloth lies on the body. A kid's torso
            # scaled to her height is 2-5 cm longer than hers: a skirt hung on Spine1 (compressed 0.69) and a hip
            # cloth bone beside it (not compressed) landed up to 4 cm apart across a handover band below the waist
            # -> one fold right round the dress ("Nahida dress and coat weirdly bent on same height", Qiqi, Dori)
            x_ = (low['z_up'] - co.z) / max(low['z_up'] - low['z_top'], 1e-4)
            x_ = min(1.0, max(0.0, x_))
            t = x_ * x_ * (3.0 - 2.0 * x_)
        for name, w in groups:
            m = M.get(name)
            if m is None or w <= 0.0:
                continue
            if t > 0.0 and name in low['bones']:
                acc += ((m @ co) * (1.0 - t) + (low['M'] @ co) * t) * w
            else:
                acc += (m @ co) * w
            tw += w
        out.append(acc / tw if tw > 1e-8 else fallback @ co)
    return out
