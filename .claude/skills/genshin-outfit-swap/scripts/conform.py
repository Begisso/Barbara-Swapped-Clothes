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


def _palm_normal(P, s):
    """unit palm normal of side s from the knuckles (hand -> middle finger x index -> little finger), or None"""
    p = f'Bip001 {s} '
    need = [p + 'Hand', p + 'Finger2', p + 'Finger1', p + 'Finger4']
    if not all(n in P for n in need):
        return None
    n = (P[p + 'Finger2'] - P[p + 'Hand']).cross(P[p + 'Finger1'] - P[p + 'Finger4'])
    return n.normalized() if n.length > 1e-8 else None


def _frame_rot(ud, nd, ub, nb):
    """rotation taking the donor frame (segment ud, palm normal nd) onto Barbara's (ub, nb); None if degenerate"""
    def fr(u, n):
        y = n - u * n.dot(u)
        if y.length < 0.2:
            return None
        y.normalize()
        return Matrix((u, y, u.cross(y))).transposed()
    a, b = fr(ud, nd), fr(ub, nb)
    if a is None or b is None:
        return None
    return b @ a.transposed()


def build_bone_matrices(D, B, parents_D, kclamp=(0.6, 1.7), palm=False):
    """palm=True (men's/boys' outfits): forearm, hand and finger bones are matched with their roll too, from the palm
    normal - the shortest-arc rotation kept the donor's palm angle, so palm, fingers and wrist bent against each other
    ("abnormal Barbara hands bending")."""
    """D, B: {bone: world head Vector} rest positions (donor, Barbara). parents_D: {bone: parent or None} (donor).
    Returns {bone: 4x4 Matrix} for every donor bone, plus info."""
    # men's rigs carry the thumb on 'DMZ L/R 01-03' instead of Finger0/01/02: as non-core bones they followed the hand
    # rigidly at the man's thumb angle (the thumb stuck out of Barbara's hand) -> refit them as her thumb bones
    alias = {}
    for sd in SIDES:
        for k, nm in (('01', 'Finger0'), ('02', 'Finger01'), ('03', 'Finger02')):
            dn, bn = f'DMZ {sd} {k}', f'Bip001 {sd} {nm}'
            if dn in D and bn not in D and bn in B:
                alias[bn] = dn
    # rigs rebuilt from dumps name the thumb '+GIMI0 ...' (Flins, Ifa) and may hang it under a finger (Varka): a chain
    # of three single-child bones off the hand / a finger root, starting within a hand length of the wrist
    kids = {}
    for b_, p_ in parents_D.items():
        kids.setdefault(p_, []).append(b_)
    for sd in SIDES:
        p = f'Bip001 {sd} '
        if any(k.startswith(p + 'Finger0') for k in alias) or p + 'Finger0' in D or p + 'Finger0' not in B:
            continue
        if p + 'Hand' not in D or p + 'Finger2' not in D:
            continue
        hl = (D[p + 'Finger2'] - D[p + 'Hand']).length
        roots = {p + 'Hand'} | {p + f'Finger{f}' for f in range(1, 5)}
        cands = []
        for b1 in [b_ for r in roots for b_ in kids.get(r, [])]:
            if b1.startswith('Bip001') or len(kids.get(b1, [])) != 1:
                continue
            b2 = kids[b1][0]
            if len(kids.get(b2, [])) != 1:
                continue
            b3 = kids[b2][0]
            d = (D[b1] - D[p + 'Hand']).length
            if d < 1.2 * hl:
                cands.append((d, b1, b2, b3))
        if cands:
            _, b1, b2, b3 = min(cands)
            alias.update({p + 'Finger0': b1, p + 'Finger01': b2, p + 'Finger02': b3})
    if alias:
        D, parents_D = dict(D), dict(parents_D)
        back = {v: k for k, v in alias.items()}
        for bn, dn in alias.items():
            D[bn] = D[dn]
            p = parents_D.get(dn)
            parents_D[bn] = back.get(p, p)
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
            side = b.split(' ')[1] if b.count(' ') >= 2 else None
            if palm and side in SIDES and b.split(' ', 2)[2].startswith(('Forearm', 'Hand', 'Finger')):
                nd, nb = _palm_normal(Ds, side), _palm_normal(B, side)
                if nd is not None and nb is not None:
                    Rf = _frame_rot(u, nd, bseg.normalized(), nb)
                    if Rf is not None:
                        R = Rf
                        info.setdefault('palm_roll', {})[b] = True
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
    for bn, dn in alias.items():
        M[dn] = M[bn]
    info['thumb_alias'] = sorted(alias.values())
    info['thumb_map'] = {dn: bn for bn, dn in alias.items()}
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
