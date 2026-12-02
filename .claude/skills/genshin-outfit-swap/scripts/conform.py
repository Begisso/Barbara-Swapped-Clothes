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


def build_bone_matrices(D, B, parents_D, kclamp=(0.6, 1.7)):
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
            R = u.rotation_difference(bseg.normalized()).to_matrix()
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
    for n in core:
        ra = RA.get(n) or ancestor_RA(parents_D.get(n))
        M[n] = Matrix.Translation(B[n]) @ ra.to_4x4() @ Matrix.Translation(-Ds[n]) @ S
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


def lbs_positions(world_cos, vgroups_per_vert, M, fallback):
    """world_cos: list of Vector; vgroups_per_vert: list of [(bone_name, w)]. Returns new world positions."""
    out = []
    for co, groups in zip(world_cos, vgroups_per_vert):
        acc = Vector((0.0, 0.0, 0.0))
        tw = 0.0
        for name, w in groups:
            m = M.get(name)
            if m is None or w <= 0.0:
                continue
            acc += (m @ co) * w
            tw += w
        out.append(acc / tw if tw > 1e-8 else fallback @ co)
    return out
