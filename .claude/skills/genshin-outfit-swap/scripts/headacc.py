"""Donor head accessories (hats, headdresses, hairpins, flowers, earrings) -> Barbara's head ("head accessories are
missing too?" - Emilie). The head split removes everything on the head; this picks the accessory islands out of the
head side, and fits them onto Barbara's hair.

An accessory = a head-side island (not on the Face material / face objects) that is
  - not a hair chain ('+Hair...' bones dominate) and not an animal ear / horn ('+Ear...', '+Horn...' bones - body),
  - not hair-coloured (median texel colour far from the donor's hair colour),
  - not skin-coloured (ears, scalp).
"""
import re
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

BODY_BONE = re.compile(r'^\+(Ear(?!ring|drop)|Horn|Eye|Tooth|Teeth|Tongue|Brow|Lash)', re.I)
EAR_BONE_ONLY = re.compile(r'^\+Ear(?!ring|drop)', re.I)
# donor BODY parts that look like accessories (own colour + material ID): horns, inner ears. Median island colour
# within 0.07 of one of these -> stays removed ("nothing of the donor's body may remain")
BODY_ACC = {
    'Arataki Itto': [(0.58, 0.15, 0.10)],                 # red horns
    'Ganyu': [(0.20, 0.15, 0.22)],                        # horns
    'Ganyu (Yu)': [(0.21, 0.15, 0.22)],
    'Tighnari': [(0.63, 0.76, 0.20)],                     # inner ears
    'Kirara': [(0.15, 0.10, 0.10), (0.66, 0.69, 0.71)],   # cat ears (outer, inner fur)
    'Kirara (Errantry)': [(0.15, 0.10, 0.10), (0.66, 0.69, 0.71)],
    'Kaedehara Kazuha': [(0.65, 0.19, 0.10), (0.77, 0.39, 0.26)],          # red hair streak
    'Arlecchino': [(0.22, 0.21, 0.21), (0.0, 0.0, 0.0)],                   # black hair streaks, X pupils
    'Escoffier': [(0.02, 0.25, 0.38)],                                      # eyes
    'Xinyan': [(0.93, 0.59, 0.27)],                                         # orange hair streak
    'Chevreuse': [(0.7, 0.6, 0.6), (0.6, 0.6, 0.6)],                        # pale hair streak
    'Diona': [(0.76, 0.36, 0.37), (0.82, 0.82, 0.80)],                      # cat ears (inside, fur)
    'Gorou': [(0.9, 0.9, 0.9), (0.84, 0.81, 0.77)],                         # white hair streak
    'Varesa': [(0.59, 0.50, 0.36), (0.22, 0.20, 0.20)],                     # horn rings (the horns go)
    'Durin': [(0.15, 0.14, 0.25), (0.28, 0.28, 0.49), (0.10, 0.09, 0.15),  # dragon horns
              (0.22, 0.20, 0.27), (0.14, 0.13, 0.16), (0.24, 0.22, 0.29)],
}
HAIR_BONE = re.compile(r'^\+Hair', re.I)


# per-character review (flat-colour sheets): (material kind, lightmap ID rounded to 0.1) groups always kept / dropped
# keep/drop: groups; max_z / high: drop / keep islands whose top is above this height over the head joint
FORCE = {
    'Kirara': dict(drop=[('Hair', 0.0)], max_z=0.2),                 # fringe and bells of her cat ears
    'Lauma': dict(keep=[('Body', 1.0)]),                             # antler headdress
    'Xilonen': dict(drop=[('Body', 0.5), ('Body', 0.3)]),            # leopard ears
    'Noelle': dict(high=0.232, tiny_any=True),                                      # maid headdress (painted with the hair's ID)
    'Nicole': dict(drop=[('Body', 0.7), ('Body', 0.0)]),             # cuffs of her elf ears
    'Nilou (Fairy)': dict(keep=[('Hair', 1.0)]),                     # golden laurels
    'Kamisato Ayaka (Fruhling)': dict(keep=[('Dress', 1.0)]),        # white flowers
    'IlCapitano': dict(none=True),                                   # helmet with a full face mask
    'IlDotorre': dict(none=True),                                    # skin-tight face masks don't fit another face
    'Dainsleif': dict(none=True),
    'Freminet': dict(none=True),                                     # diving helmet (not his everyday look)
    'Hu Tao': dict(same_id_hl=0.3),                                  # hats painted with the hair's own ID
    'Kachina': dict(same_id_hl=0.3, drop_col=[(0.3, (0.5, 0.5, 0.2))]),                 # (gem of her weapon)
    'Beidou': dict(keep_col=[(1.0, (0.6, 0.4, 0.3)), (1.0, (0.8, 0.7, 0.6)), (1.0, (0.6, 0.5, 0.3))]),  # gold hairpins
    'Baizhu2': dict(keep_col=[(0.0, (0.7, 0.6, 0.5)), (0.0, (0.7, 0.7, 0.5)), (0.0, (0.8, 0.7, 0.6)), (0.0, (0.6, 0.5, 0.4))]),
    'Kaeya (Alternate)': dict(keep_col=[(0.0, (0.3, 0.2, 0.2)), (0.0, (0.1, 0.1, 0.2))]),       # eye patch
    'Fischl': dict(keep_col=[(1.0, (0.1, 0.1, 0.1)), (1.0, (0.2, 0.2, 0.2))]),                  # eye patch
    'Fischl (Highness)': dict(keep=[('Hair', 0.3)]),
    'Varesa': dict(drop=[('Hair', 0.5), ('Hair', 0.7), ('Avatar_Girl_Catalyst_Varesa_Mat_Mask', None)],  # horns, ears, mask
                   drop_col=[(0.0, (0.38, 0.72, 0.7))]),
    'Thoma': dict(keep_col=[(1.0, (0.2, 0.2, 0.1))]),                                            # headband
    'Sucrose': dict(keep=[('Hair', 1.0)], drop_col=[(0.0, (0.7, 0.8, 0.7)), (0.0, (0.6, 0.7, 0.6))]),                                                       # bridge of her glasses
    'Zibai': dict(keep=[('Body', 1.0)]),                                                         # crescent, long pin
    'Clorinde': dict(keep_bone=r'^\+HairS R D0'),                                               # feather of her hat
    'YaoYao': dict(keep_bone=r'^\+HairS [LR] B01'),                                             # bells
    'Diona': dict(drop_col=[(0.0, (0.75, 0.49, 0.25)), (0.0, (0.15, 0.13, 0.15))]),   # ears outside, tie of her hair tuft
    'Dori': dict(keep=[('Hair', 0.7)], hat_hair=True),                              # gold: brooch, glasses frame
}
# donors whose own-ID-but-odd-coloured pieces are hair (streaks, ends, dark undersides), not ornaments
STRICT_ID = {'Alhatham', 'Columbina', 'Dehya', 'Diluc', 'Durin', 'Furina', 'Furina (Funingna)', 'Illuga', 'Layla',
             'Lohen', 'Ororon', 'Xianyun', 'Xiao'}


def _islands(me):
    parent = list(range(len(me.vertices)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for e in me.edges:
        a, b = find(e.vertices[0]), find(e.vertices[1])
        if a != b:
            parent[a] = b
    comps = {}
    for i in range(len(me.vertices)):
        comps.setdefault(find(i), []).append(i)
    return list(comps.values())


def _img(mat, key='Diffuse'):
    if mat is None or not mat.node_tree:
        return None
    for n in mat.node_tree.nodes:
        if n.type == 'TEX_IMAGE' and n.image and key in n.name and n.name.endswith('UV0'):
            return n.image
    for n in mat.node_tree.nodes:
        if n.type == 'TEX_IMAGE' and n.image and key in (n.image.name or ''):
            return n.image
    return None


_PX = {}


def _pixels(img):
    if img.name not in _PX:
        W, H = img.size
        _PX[img.name] = (np.array(img.pixels[:], np.float32).reshape(H, W, 4), W, H)
    return _PX[img.name]


def _vertex_colours(obj, key='Diffuse', ch=(0, 1, 2)):
    """per vertex: texture value (diffuse RGB / lightmap alpha ...) at its UV0 (material of one of its faces); NaN
    where unknown."""
    me = obj.data
    out = np.full((len(me.vertices), len(ch)), np.nan)
    if 'UV0' not in me.uv_layers:
        return out
    uv = me.uv_layers['UV0'].data
    ch = list(ch)
    imgs = {}
    for p in me.polygons:
        if p.material_index not in imgs:
            mat = obj.material_slots[p.material_index].material if p.material_index < len(obj.material_slots) else None
            imgs[p.material_index] = _img(mat, key)
        img = imgs[p.material_index]
        if img is None:
            continue
        px, W, H = _pixels(img)
        if not W or not H:                      # image without pixels (IlCapitano's missing textures)
            continue
        for li in p.loop_indices:
            vi = me.loops[li].vertex_index
            if np.isnan(out[vi, 0]):
                u, v = uv[li].uv
                out[vi] = px[int((v % 1) * H) % H, int((u % 1) * W) % W, ch]
    return out


def _mode_id(a):
    a = a[np.isfinite(a)]
    if not len(a):
        return None
    vals, cnt = np.unique(np.round(a, 2), return_counts=True)
    return float(vals[np.argmax(cnt)])


ACC_BONE = re.compile(r'^\+(Hat|Cap|Crown|Veil|Head ?wear|Headdress|Hairpin|Hair ?pin|Ornament|Flower|Tiara|Hood)',
                      re.I)
FACE_NAMES = ('Face', 'EyeStar', 'Brow', 'Face_Eye')


def _prep(obj, head_mask):
    me = obj.data
    n = len(me.vertices)
    vmat = np.zeros(n, np.int64)
    for p in me.polygons:
        for vi in p.vertices:
            vmat[vi] = p.material_index
    vg = {g.index: g.name for g in obj.vertex_groups}
    dom = []
    for v in me.vertices:
        g = max(v.groups, key=lambda g: g.weight) if v.groups else None
        dom.append((vg.get(g.group) if g else None) or '')
    hm = np.array(head_mask, bool)
    comps = [np.array(c) for c in _islands(me) if hm[c].mean() > 0.5]
    slots = lambda suf: {i for i, s in enumerate(obj.material_slots) if s.material and s.material.name.endswith(suf)}
    return dict(vmat=vmat, dom=dom, comps=comps, face=slots(' Face'), hair=slots(' Hair'))


def hair_colour(objs_masks, head_z=None, face_bvh=None):
    """the donor's hair: median diffuse colour, most common lightmap ID and its material(s). Taken from the head-side
    islands hanging on '+Hair' bones when there are enough of them (Keqing (Feather)'s hair is on the Body texture,
    her 'Hair' material holds something black), else from the Hair-material islands."""
    # the hair = the biggest group of head-side islands sharing one material + lightmap ID (hats on hat bones, eyes,
    # ears left out). Not "islands on +Hair bones": those also carry ribbons, ties and hat parts (Shenhe's hair came
    # out brown from her red ribbons, Scaramouche's magenta from his hat -> their real hair was kept as accessory)
    groups_ = {}
    for obj, hm in objs_masks:
        if not any(hm) or obj.name.split('.')[0] in FACE_NAMES:
            continue
        pr = _prep(obj, hm)
        col = _vertex_colours(obj)
        lid = _vertex_colours(obj, 'Lightmap', (3,))[:, 0]
        PW = world_points(obj)
        Pz = PW[:, 2]
        for c in pr['comps']:
            if np.isin(pr['vmat'][c], list(pr['face'])).mean() > 0.5:
                continue
            doms = [pr['dom'][i] for i in c]
            if np.mean([bool(ACC_BONE.match(d) or BODY_BONE.match(d)) for d in doms]) > 0.5:
                continue
            m = int(np.bincount(pr['vmat'][c]).argmax())
            mname = obj.material_slots[m].material.name if m < len(obj.material_slots) and \
                obj.material_slots[m].material else ''
            key = (mname, _mode_id(lid[c]))
            g = groups_.setdefault(key, [0, [], 0])
            # counted: islands framing the face (bangs, side locks touch it; hats sit above, ribbons/ties/two-tone
            # ends hang elsewhere). By total vertices Shenhe's ribbons and Wriothesley's stowed gauntlets won, by
            # vertices on top of the head the hats did (Charlotte, Mona, Chevreuse)
            if face_bvh is not None:
                near = any(face_bvh.find_nearest(Vector(q), 0.015)[0] is not None
                           for q in PW[c][::max(1, len(c) // 30)])
                g[0] += len(c) if near else 0
            g[2] += len(c) if head_z is None or Pz[c].max() >= head_z - 0.05 else 0
            g[1].append(col[c])
    if not groups_:
        return None, None, set()
    # face-framing vertices first, total (head-reaching) vertices as the tie-breaker / fallback
    (mname, hid), (n, cl, _) = max(groups_.items(), key=lambda kv: (kv[1][0], kv[1][2]))
    cols = np.concatenate(cl)
    cols = cols[~np.isnan(cols[:, 0])]
    return (np.median(cols, 0) if len(cols) > 50 else None), hid, {mname}


def _hsv(rgb):
    rgb = np.atleast_2d(rgb)
    mx, mn = rgb.max(1), rgb.min(1)
    d = mx - mn
    h = np.zeros(len(rgb))
    r, g, b = rgb[:, 0], rgb[:, 1], rgb[:, 2]
    m = d > 1e-6
    i = m & (mx == r)
    h[i] = ((g[i] - b[i]) / d[i]) % 6
    i = m & (mx == g) & (mx != r)
    h[i] = (b[i] - r[i]) / d[i] + 2
    i = m & (mx == b) & (mx != r) & (mx != g)
    h[i] = (r[i] - g[i]) / d[i] + 4
    return h * 60, np.where(mx > 1e-6, d / np.maximum(mx, 1e-6), 0), mx


def hair_like(cc, hair_col):
    """per texel: could this be the donor's hair (its base colour, painted shadow or highlight)? Shading changes
    brightness (and a little saturation), not the hue: Varka's light/dark strands are hair, Emilie's green hat isn't."""
    h, s, v = _hsv(cc)
    hh, hs, hv = (x[0] for x in _hsv(hair_col))
    near = np.linalg.norm(cc - hair_col, axis=1) < 0.12
    if hs >= 0.15:
        dh = np.abs((h - hh + 180) % 360 - 180)
        ok = (dh < 15) & (s > hs * 0.45) & (s < hs * 1.7 + 0.05) & (v > hv * 0.45)
    else:                                              # white / grey / black hair
        ok = (s < 0.2) & (np.abs(v - hv) < 0.3)
    return near | ok


def hair_continuations(hms, hair_id, tol=0.004, iters=8, max_n=None, hair_col=None, zmin=None, skip=None):
    """Hair-atlas islands left on the outfit side that continue removed hair: same lightmap ID as the hair and
    touching (tol) head-side hair or an island already added, chained (Columbina's maroon lock ends hang on chest
    bones of the rebuilt rig). hms: {obj: head mask list} -> updated in place; returns the number of islands added."""
    from mathutils.kdtree import KDTree
    if hair_id is None:
        return 0
    pts, cands = [], []
    for o, hm in hms.items():
        if o.name.split('.')[0] in FACE_NAMES:
            continue
        pr = _prep(o, [True] * len(o.data.vertices))
        if not pr['hair']:
            continue
        hm_ = np.asarray(hm, bool)
        P = world_points(o)
        onh = np.isin(pr['vmat'], list(pr['hair']))
        pts.append(P[hm_ & onh])
        lid = _vertex_colours(o, 'Lightmap', (3,))[:, 0]
        vcol = _vertex_colours(o) if max_n is not None else None
        for c in _islands(o.data):
            c = np.array(c)
            if hm_[c].mean() > 0.5 or onh[c].mean() <= 0.5:
                continue
            if skip is not None and o in skip and np.asarray(skip[o], bool)[c].any():
                continue                                      # kept head accessories
            iid = _mode_id(lid[c])
            if max_n is not None:
                cc = vcol[c]
                cc = cc[~np.isnan(cc[:, 0])]
                if len(c) > max_n or P[c, 2].min() < zmin or not len(cc) or hair_like(cc, hair_col).mean() < 0.6:
                    continue
                if max_n > 100 and hair_like(cc, hair_col).mean() >= 0.85:
                    cands.append((o, c, P[c]))                # whole locks, whatever their material ID
                    continue
            if iid is not None and abs(iid - hair_id) <= 0.02:
                cands.append((o, c, P[c]))
    if not pts or not cands:
        return 0
    added = 0
    head_pts = np.vstack(pts)
    for _ in range(iters):
        if not len(head_pts):
            break
        kd = KDTree(len(head_pts))
        for i, p in enumerate(head_pts):
            kd.insert(Vector(p), i)
        kd.balance()
        new_pts, rest = [], []
        for o, c, Q in cands:
            if any(kd.find(Vector(q))[2] < tol for q in Q[::2]):
                hm = hms[o]
                for i in c:
                    hm[i] = True
                new_pts.append(Q)
                added += 1
            else:
                rest.append((o, c, Q))
        cands = rest
        if not new_pts:
            break
        head_pts = np.vstack([head_pts] + new_pts)
    return added


def drop_locks(hms, cols, skip=None, tol=0.04):
    """Donor hair locks lying on the chest that no bone / contact rule reaches (Lisa Studentin's braids): hair-material
    islands whose median colour is one of cols -> head side."""
    n = 0
    for o, hm in hms.items():
        col = _vertex_colours(o)
        pr = _prep(o, [True] * len(o.data.vertices))
        onh = np.isin(pr['vmat'], list(pr['hair']))
        for c in _islands(o.data):
            c = np.array(c)
            if len(c) < 12 or onh[c].mean() <= 0.5 or np.asarray(hm, bool)[c].mean() > 0.5:
                continue
            if skip is not None and o in skip and np.asarray(skip[o], bool)[c].any():
                continue
            med = np.nanmedian(col[c], 0)
            if any(np.linalg.norm(med - np.array(k)) < tol for k in cols):
                for i in c:
                    hm[i] = True
                n += 1
    return n


def skin_like(cc, skin_ref):
    """per texel: the donor's skin (ears, scalp)? Close colour, or the skin's hue at a similar saturation. (Not the
    neutral 'any whitish' test used for white hair: near-white skin made Columbina's wings and Dahlia's beret skin.)"""
    ref = np.asarray(skin_ref, float)
    near = np.linalg.norm(cc - ref, axis=1) < 0.06
    h, s, v = _hsv(cc)
    hh, hs, hv = (x[0] for x in _hsv(ref))
    dh = np.abs((h - hh + 180) % 360 - 180)
    ok = (dh < 12) & (s > hs * 0.6) & (s < hs * 1.5 + 0.03) & (v > hv * 0.6) & (hs > 0.04)
    return near | ok


def accessory_mask(obj, head_mask, skin_ref, hair_col, log=None, head_z=None, hair_id=None, hair_mats=None,
                   display=None, face_bvh=None, face_top=None, face_box=None):
    """bool per vertex: head-side accessory islands of a donor mesh object. On the hair's texture an accessory must
    also use another lightmap material ID than the hair (two-tone hair - Columbina's maroon ends - shares the hair's
    ID, hats and ornaments get their own shading ramp). Not: eyes/teeth/ears/horns (bones, BODY_ACC), skin-coloured
    pieces (ears), pieces that don't reach the head (stowed gear on the floor - Wriothesley's gauntlets)."""
    me = obj.data
    n = len(me.vertices)
    acc = np.zeros(n, bool)
    if not any(head_mask) or obj.name.split('.')[0] in FACE_NAMES or FORCE.get(display, {}).get('none'):
        return acc
    pr = _prep(obj, head_mask)
    if not pr['comps']:
        return acc
    vmat, dom = pr['vmat'], pr['dom']
    col = _vertex_colours(obj)
    lid = _vertex_colours(obj, 'Lightmap', (3,))[:, 0]
    mw = np.array(obj.matrix_world)
    P = np.array([v.co for v in me.vertices]) @ mw[:3, :3].T + mw[:3, 3]
    force = FORCE.get(display, {})
    cands = []
    for c in pr['comps']:
        if np.isin(vmat[c], list(pr['face'])).mean() > 0.5:
            continue
        if len(c) < 6:
            cc = col[c]
            cc = cc[~np.isnan(cc[:, 0])]
            ti_ = _mode_id(lid[c])
            # (three-vertex facets sample the texture at its dark corners - Mona's star: another material ID counts too)
            if len(cc) and (hair_col is None or hair_like(cc, hair_col).mean() < 0.3 or
                            force.get('tiny_any') or
                            (ti_ is not None and hair_id is not None and abs(ti_ - hair_id) > 0.02)) and \
                    (head_z is None or P[c][:, 2].min() > head_z + 0.12) and display not in STRICT_ID:
                cands.append((c, None))
            continue
        doms = [dom[i] for i in c]
        f_hairbone = np.mean([bool(HAIR_BONE.match(d)) for d in doms])
        f_body = np.mean([bool(BODY_BONE.match(d)) for d in doms])
        f_acc = np.mean([bool(ACC_BONE.match(d)) for d in doms])
        cc = col[c]
        cc = cc[~np.isnan(cc[:, 0])]
        if len(cc) < 3:
            continue
        med = np.median(cc, 0)
        d_hair = float(np.linalg.norm(med - hair_col)) if hair_col is not None else 1.0
        d_skin = float(np.linalg.norm(med - skin_ref)) if skin_ref is not None else 1.0
        # share of the island's texels that look like hair (shaded strands, two-tone accessories on hair-coloured
        # bases stay out)
        hl_ = float(hair_like(cc, hair_col).mean()) if hair_col is not None else 0.0
        sl_ = float(skin_like(cc, skin_ref).mean()) if skin_ref is not None else 0.0
        if hair_mats:
            mnames = [obj.material_slots[int(m)].material.name if int(m) < len(obj.material_slots) and
                      obj.material_slots[int(m)].material else '' for m in vmat[c]]
            on_hair = np.mean([m in hair_mats for m in mnames]) > 0.5
        else:
            on_hair = np.isin(vmat[c], list(pr['hair'])).mean() > 0.5
        iid = _mode_id(lid[c])
        reach = head_z is None or P[c][:, 2].max() >= head_z - 0.05
        body_acc = any(np.linalg.norm(med - np.array(b)) < 0.07 for b in BODY_ACC.get(display, []))
        sat = float(_hsv(med)[1][0])
        # pupils / eye parts on the body or hair texture (Arlecchino's X pupils): lying on or behind the face surface
        on_face = False
        if face_bvh is not None:
            dd = []
            for q in P[c][::max(1, len(c) // 40)]:
                hit = face_bvh.find_nearest(Vector(q), 0.02)
                if hit[0] is None:
                    dd.append(1.0)
                else:
                    dd.append(float(np.dot(q - np.array(hit[0]), np.array(hit[1]))))
            dd = np.array(dd)
            on_face = float((dd < 0.003).mean()) > 0.8
            # eyes / pupils a few mm in front of the face (Dori's diamond pupils, Escoffier's, Ifa's): small, inside the
            # face's width, in its eye band, never more than 7 mm off it (glasses reach 8 mm+)
            if not on_face and face_box is not None and len(c) < 200 and dd.max() < 0.007:
                lo, hi = face_box
                Q = P[c]
                h = hi[2] - lo[2]
                on_face = bool((Q[:, 0].min() > lo[0]) and (Q[:, 0].max() < hi[0]) and
                               (Q[:, 2].min() > lo[2] + 0.3 * h) and (Q[:, 2].max() < lo[2] + 0.8 * h))
        # a strongly coloured piece with no hair-like texel at all (Beidou's gold hairpin shares the hair's ID)
        clearly_not_hair = hl_ < 0.05 and d_hair > 0.3 and sl_ < 0.3 and display not in STRICT_ID
        # flesh: light, skin-hued pieces at ear / neck height (ears, neck skin on any texture) - never an accessory
        mh, ms, mv = (float(x[0]) for x in _hsv(med))
        zlo, zhi = float(P[c][:, 2].min() - (head_z or 0)), float(P[c][:, 2].max() - (head_z or 0))
        flesh = 3 <= mh <= 42 and 0.06 <= ms <= 0.4 and mv >= 0.78 and zlo < 0.045 and zhi < 0.17
        # hair-coloured hat: own material ID and rising far above the face (Clorinde's navy tricorn on navy hair)
        hat_high = (face_top is not None and iid is not None and hair_id is not None and abs(iid - hair_id) > 0.02
                    and P[c][:, 2].max() > face_top + 0.12 and len(c) >= 60)
        mat_kind = obj.material_slots[int(np.bincount(vmat[c]).argmax())].material.name.split(' ')[-1] \
            if obj.material_slots else ''
        fkey = (mat_kind, None if iid is None else round(iid, 1))
        if not reach:
            ok, why = False, 'far'
        elif fkey in force.get('drop', ()):
            ok, why = False, 'forced'
        elif zhi > force.get('max_z', 9.0):
            ok, why = False, 'forced'
        elif iid is not None and any(abs(iid - i_) < 0.05 and np.linalg.norm(med - np.array(c_)) < 0.06
                                     for i_, c_ in force.get('drop_col', ())):
            ok, why = False, 'forced'
        elif iid is not None and any(abs(iid - i_) < 0.05 and np.linalg.norm(med - np.array(c_)) < 0.09
                                     for i_, c_ in force.get('keep_col', ())) and hl_ < 0.5:
            ok, why = True, 'forced'
        elif force.get('keep_bone') and np.mean([bool(re.match(force['keep_bone'], d)) for d in doms]) > 0.5:
            ok, why = True, 'forced'
        elif (fkey in force.get('keep', ()) or zhi > force.get('high', 9.0)) and f_hairbone <= 0.5 and f_body <= 0.5:
            ok, why = True, 'forced'
        elif flesh:
            ok, why = False, 'flesh'
        elif on_face:
            ok, why = False, 'face'
        elif body_acc:
            ok, why = False, 'bodyacc'
        elif f_body > 0.5 and not (EAR_BONE_ONLY.match(max(set(doms), key=doms.count)) and sat >= 0.45 and
                                   hl_ < 0.3 and sl_ < 0.3 and d_hair > 0.25):
            # (Amber's bow loops hang on '+EarS' bones: saturated, neither hair- nor skin-coloured -> accessory;
            # animal ears are hair-coloured, inner ears skin-pink/white)
            ok, why = False, 'earhorn'
        elif f_acc > 0.5 and not (force.get('hat_hair') and hl_ > 0.6):
            # (hair strands hanging on hat bones - Dori's nape hair - are hair)
            ok, why = True, 'bone'
        elif f_hairbone > 0.5:
            ok, why = False, 'hairbone'
        elif hair_col is None:
            ok, why = False, 'nohair'
        elif on_hair and hair_id is not None and iid is not None and abs(iid - hair_id) <= 0.02 \
                and not clearly_not_hair:
            ok = hl_ <= force.get('same_id_hl', -1)
            why = 'forced' if ok else 'hairid'
        elif sl_ >= 0.5:
            ok, why = False, 'skincol'
        elif hat_high:
            ok, why = True, 'hat'
        else:
            # (fewer than 20 % hair-like texels: Arlecchino's dark streaks are hair with their own ID)
            ok = d_hair > 0.16 and hl_ < 0.2
            why = 'colour' if ok else 'haircol'
        if ok:
            acc[c] = True
        rec = None
        if log is not None:
            top = max(set(doms), key=doms.count)
            z = P[c][:, 2]
            rec = dict(obj=obj.name, n=int(len(c)), ok=ok, why=why, bone=top, mat=mat_kind,
                            col=[round(float(x), 2) for x in med], dh=round(d_hair, 2), hl=round(hl_, 2), id=iid, hid=hair_id,
                            ds=round(d_skin, 2),
                            z=[round(float(z.min() - (head_z or 0)), 3), round(float(z.max() - (head_z or 0)), 3)])
            log.append(rec)
        other_id = iid is None or hair_id is None or abs(iid - hair_id) > 0.02
        if not ok and ((why == 'haircol' and (other_id or not on_hair)) or
                       (why == 'skincol' and on_hair and other_id and zlo > 0.05) or
                       (why == 'hairid' and hl_ <= 0.12 and display not in STRICT_ID) or
                       (why == 'hairbone' and not on_hair and other_id and hl_ < 0.7)):
            cands.append((c, rec))
    if force.get('split_dark'):
        vm_, sm_ = force['split_dark']
        hh_, ss_, vv_ = _hsv(np.nan_to_num(col))
        for c in pr['comps']:
            if len(c) >= 6 and not acc[c].any() and hair_col is not None and P[c][:, 2].max() > (head_z or 0):
                d_ = c[(vv_[c] < vm_) & (ss_[c] > sm_) & (np.linalg.norm(np.nan_to_num(col[c]) - hair_col, axis=1) > 0.25)]
                if len(d_) >= 0.04 * len(c):
                    acc[d_] = True
    # a colour-rejected piece with another ID than the hair, TOUCHING a kept accessory, belongs to it (a hat's crown
    # in the hair's colour on a kept brim - Hu Tao, Yun Jin): half a hat is worse than none. Not for skin on the body
    # texture (ears touch earrings).
    if cands and acc.any() and not force.get('no_contact'):
        from mathutils.kdtree import KDTree
        for _ in range(6):
            idx = np.nonzero(acc)[0]
            kd = KDTree(len(idx))
            for k, i in enumerate(idx):
                kd.insert(Vector(P[i]), k)
            kd.balance()
            surf = bvh_of([(obj, acc)])
            rest = []
            for c, rec in cands:
                # small ornaments high on the head may hover a little over what they decorate (brooch on a hat)
                tol_ = 0.012 if len(c) < 40 and float(P[c][:, 2].min()) - (head_z or 0) > 0.12 else 0.004
                # (small ones against the kept SURFACE: a gem in the middle of a big flat hat face is far from its vertices)
                near_ = (lambda q: surf.find_nearest(Vector(q), tol_)[0] is not None) if len(c) < 40 and surf is not None \
                    else (lambda q: kd.find(Vector(q))[2] < tol_)
                if sum(bool(near_(q)) for q in P[c]) >= max(1 if len(c) < 6 else 3, 0.05 * len(c)):
                    acc[c] = True
                    if rec is not None:
                        rec['ok'], rec['why'] = True, 'contact'
                else:
                    rest.append((c, rec))
            if len(rest) == len(cands):
                break
            cands = rest
    return acc


def world_points(obj, mask=None):
    me = obj.data
    mw = np.array(obj.matrix_world)
    co = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get('co', co)
    P = co.reshape(-1, 3) @ mw[:3, :3].T + mw[:3, 3]
    return P if mask is None else P[np.asarray(mask, bool)]


def bvh_of(objs_masks):
    """BVH (world) of the faces whose vertices are all in the mask (mask None = whole object)."""
    V, T, nv = [], [], 0
    for o, m in objs_masks:
        me = o.data
        P = world_points(o)
        me.calc_loop_triangles()
        tv = np.array([t.vertices[:] for t in me.loop_triangles], dtype=np.int64).reshape(-1, 3)
        if m is not None:
            mm = np.asarray(m, bool)
            tv = tv[mm[tv].all(1)]
        if not len(tv):
            continue
        V.append(P)
        T.append(tv + nv)
        nv += len(P)
    if not V:
        return None
    return BVHTree.FromPolygons([Vector(v) for v in np.vstack(V)], np.vstack(T).tolist(), all_triangles=True)


def envelope_gap(bvh, hc, P, far=0.6):
    """radial distance of each point outside (+) / inside (-) the OUTER surface of the head geometry, seen from the
    head centre (ray from outside towards the centre, first hit). NaN where the ray misses."""
    out = np.full(len(P), np.nan)
    for i, p in enumerate(P):
        d = p - hc
        r = float(np.linalg.norm(d))
        if r < 1e-6:
            continue
        u = d / r
        hit = bvh.ray_cast(Vector(hc + u * far), Vector(-u), far)
        if hit[0] is not None:
            out[i] = r - float(np.linalg.norm(np.array(hit[0]) - hc))
    return out


def head_centre(face_obj):
    P = world_points(face_obj)
    return (P.min(0) + P.max(0)) / 2, P.max(0) - P.min(0)


def groups(obj, link=0.004):
    """islands of an accessory object merged when closer than `link` (a hat + its flowers/ribbons move together)."""
    from mathutils.kdtree import KDTree
    me = obj.data
    isl = _islands(me)
    lab = np.zeros(len(me.vertices), np.int64)
    for k, c in enumerate(isl):
        lab[c] = k
    P = world_points(obj)
    kd = KDTree(len(P))
    for i, p in enumerate(P):
        kd.insert(Vector(p), i)
    kd.balance()
    par = list(range(len(isl)))

    def find(x):
        while par[x] != x:
            par[x] = par[par[x]]
            x = par[x]
        return x
    for i in range(0, len(P), 2):
        for _, j, _ in kd.find_range(Vector(P[i]), link):
            a, b = find(lab[i]), find(lab[j])
            if a != b:
                par[a] = b
    out = {}
    for k, c in enumerate(isl):
        out.setdefault(find(k), []).extend(c)
    return [np.array(v) for v in out.values()]


def donor_gaps(acc_objs_masks, head_objs_masks, hc):
    """per accessory island (donor space): min envelope gap to the donor's own hair/head (rest of the head side).
    Returned as a per-vertex array per object (island value on each of its verts)."""
    bvh = bvh_of(head_objs_masks)
    res = {}
    for o, am in acc_objs_masks:
        g = np.full(len(o.data.vertices), np.nan)
        if bvh is None:
            res[o] = g
            continue
        P = world_points(o)
        idx = np.nonzero(np.asarray(am, bool))[0]
        g[idx] = envelope_gap(bvh, hc, P[idx])          # per vertex (a hat's rim touches, its crown doesn't)
        res[o] = g
    return res


def _move(obj, idx, mv):
    me = obj.data
    inv = np.linalg.inv(np.array(obj.matrix_world)[:3, :3])
    co = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get('co', co)
    co = co.reshape(-1, 3)
    d = np.asarray(mv) @ inv.T
    co[idx] += d
    me.vertices.foreach_set('co', co.ravel())
    if me.shape_keys:
        for kb in me.shape_keys.key_blocks:
            kc = np.empty(len(me.vertices) * 3)
            kb.data.foreach_get('co', kc)
            kc = kc.reshape(-1, 3)
            kc[idx] += d
            kb.data.foreach_set('co', kc.ravel())
    me.update()


def scale_about(obj, c, k):
    me = obj.data
    mw = np.array(obj.matrix_world)
    P = world_points(obj)
    Pn = c + (P - c) * k
    inv = np.linalg.inv(mw[:3, :3])
    co = (Pn - mw[:3, 3]) @ inv.T
    me.vertices.foreach_set('co', co.ravel())
    if me.shape_keys:
        for kb in me.shape_keys.key_blocks:
            kb.data.foreach_set('co', co.ravel())
    me.update()


def fit_groups(acc_objs, hair_bvh, hc, scale, head_z, clearance=0.002, max_move=0.06, contact=0.02, eyes=None,
               skip=None, rigid=False, eyes_rigid=False):
    """Rigid radial move of every accessory group so it sits on Barbara's hair the way it sat on the donor's.
    Gap = radial distance to the outer hair surface seen from the head centre, per vertex. The group's vertices that
    were within 2 cm of the donor's hair keep their gap on average (median); groups that never touched it only leave
    her hair (their lowest 10 % of vertices end up outside)."""
    st = []
    for o in acc_objs:
        ga = o.data.attributes.get('bb_accgap')
        dg = np.full(len(o.data.vertices), np.nan)
        if ga is not None:
            ga.data.foreach_get('value', dg)
        dg[dg > 8.0] = np.nan
        for g in groups(o):
            if skip is not None and o in skip and skip[o][g].any():
                continue                                  # part of a hat seated as a whole
            P = world_points(o)[g]
            if P[:, 2].max() < head_z + 0.02:             # earrings / chin pieces: stay with the head as they are
                st.append((o.name, int(len(g)), 'low', 0.0))
                continue
            d0 = dg[g] * scale
            if eyes_rigid and eyes is not None and P[:, 1].mean() < hc[1] - 0.01 and len(g) >= 20:
                # masks, headbands across the face: rigid, following her eyes (Dottore's mask was torn over her face)
                align_to_eyes(o, g, *eyes)
                t = rigid_front(o, g, hair_bvh, hc, d0)
                st.append((o.name, int(len(g)), 'mask', 0, round(t * 1000, 1)))
                continue
            if face_group(P, hc, head_z):
                # glasses, eye patches, masks follow Barbara's eyes, not her head size (Xianyun's glasses sat low)
                if eyes is not None:
                    align_to_eyes(o, g, *eyes)
                    P = world_points(o)[g]
                if P[:, 0].min() < -0.035 and P[:, 0].max() > 0.035 and P[:, 2].max() - P[:, 2].min() < 0.06:
                    t = rigid_front(o, g, hair_bvh, hc, d0)
                    st.append((o.name, int(len(g)), 'glasses', 0, round(t * 1000, 1)))
                    continue
            u = P.mean(0) - hc
            u /= max(np.linalg.norm(u), 1e-9)
            e = envelope_gap(hair_bvh, hc, P)
            ok = np.isfinite(e) & np.isfinite(d0)
            touch = ok & (np.abs(d0) < contact)
            if touch.sum() >= max(3, 0.02 * len(g)) and (rigid or len(g) < 40):
                # small clips and stiff ornaments (crowns, fins, headdresses) keep their shape: one translation
                U_ = P - hc
                U_ /= np.maximum(np.linalg.norm(U_, axis=1, keepdims=True), 1e-9)
                T_ = (U_[touch] * np.clip(d0[touch] - e[touch], -max_move, max_move)[:, None]).mean(0)
                _move(o, g, T_)
                e2 = envelope_gap(hair_bvh, hc, world_points(o)[g])
                p5 = float(np.nanpercentile(e2, 5)) if np.isfinite(e2).any() else 0.0
                if p5 < -0.006:
                    _move(o, g, u * min(0.02, -0.004 - p5))
                how, t = 'rigid', float(np.linalg.norm(T_))
            elif touch.sum() >= max(3, 0.02 * len(g)):
                D = contact_field(o, g, P, hc, d0, e, touch, max_move)
                _move_each(o, g, D)
                how, t = 'conform', float(np.median(np.linalg.norm(D, axis=1)))
            elif np.isfinite(e).any():
                p10 = float(np.nanpercentile(e, 10))
                t, how = (clearance - p10 if p10 < clearance else 0.0), 'free'
                t = float(np.clip(t, -max_move, max_move))
                if abs(t) > 1e-4:
                    _move(o, g, u * t)
            else:
                t, how = 0.0, 'nohair'
            st.append((o.name, int(len(g)), how, int(touch.sum()), round(t * 1000, 1)))
    return st


def contact_field(obj, g, P, hc, d0, e, touch, max_move, sigma=0.012):
    """Displacement per vertex of an accessory group: vertices that touched the donor's hair/face move radially so
    they keep their gap to Barbara's (straps, headbands and veils bend round her head - "a gap between accessory and
    head?"); every other vertex follows the nearby contacts (Gaussian, 1.2 cm), far ones the nearest contacts (a
    hanging ribbon follows its knot). Islands that mostly did NOT touch (hat crowns, flowers, feathers) move rigidly
    (their mean displacement), so they keep their shape."""
    from mathutils.kdtree import KDTree
    U = P - hc
    U /= np.maximum(np.linalg.norm(U, axis=1, keepdims=True), 1e-9)
    ti = np.nonzero(touch)[0]
    dt = np.clip(d0[ti] - e[ti], -max_move, max_move)
    Dt = U[ti] * dt[:, None]
    kd = KDTree(len(ti))
    for k, i in enumerate(ti):
        kd.insert(Vector(P[i]), k)
    kd.balance()
    D = np.zeros_like(P)
    for i in range(len(P)):
        nb = kd.find_range(Vector(P[i]), 3 * sigma)
        if nb:
            k = np.array([n[1] for n in nb])
            w = np.exp(-0.5 * (np.array([n[2] for n in nb]) / sigma) ** 2)
        else:
            nb = kd.find_n(Vector(P[i]), 8)
            k = np.array([n[1] for n in nb])
            w = 1.0 / np.maximum(np.array([n[2] for n in nb]), 1e-4)
        D[i] = (Dt[k] * w[:, None]).sum(0) / w.sum()
    # rigid islands
    loc = {int(v): j for j, v in enumerate(g)}
    for c in _islands(obj.data):
        js = [loc[v] for v in c if v in loc]
        if len(js) and touch[js].mean() < 0.5:
            D[js] = D[js].mean(0)
    return D


def lower_back_collar(objs, neck, head_z, start=0.04, top_rel=1.15):
    """Stand-up collars / fur mantles behind the neck (islands hanging mostly on extra cloth bones, centred behind the
    neck) whose top rises above Barbara's back hairline: their part above neck+start is squashed vertically so the
    top ends at neck + top_rel x (head - neck). A tall donor's mantle stood up behind her head (her updo leaves the
    nape bare - Varka's fur read as white hair)."""
    st = {}
    nz, ny = float(neck[2]), float(neck[1])
    target = top_rel * (head_z - nz)
    for o in objs:
        me = o.data
        P = world_points(o)
        vg = {g.index: g.name for g in o.vertex_groups}
        extra = np.zeros(len(P), bool)
        for v in me.vertices:
            if v.groups:
                g = max(v.groups, key=lambda g: g.weight)
                extra[v.index] = not vg.get(g.group, 'Bip001').startswith('Bip001')
        sel = np.zeros(len(P), bool)
        for c in _islands(me):
            c = np.array(c)
            if extra[c].mean() > 0.6 and P[c, 1].mean() > ny and P[c, 2].max() - nz > target:
                sel[c] = True
        if not sel.any():
            continue
        h = P[sel, 2] - nz
        top = float(h.max())
        f = (target - start) / max(top - start, 1e-6)
        idx = np.nonzero(sel)[0]
        hi = h > start
        if not hi.any():
            continue
        D = np.zeros((len(idx), 3))
        D[hi, 2] = (start + (h[hi] - start) * f) - h[hi]
        _move_each(o, idx[hi], D[hi])
        st[o.name] = dict(verts=int(hi.sum()), top_cm=round(top * 100, 1), factor=round(f, 2))
    return st


def exit_distance(bvh, p, d, reach=0.12):
    """distance along direction d from p to the OUTERMOST surface hit within reach (leaving the hair shell)"""
    t, last = 0.0, None
    o = Vector(p)
    dv = Vector(d)
    for _ in range(12):
        hit = bvh.ray_cast(o + dv * (t + 1e-4), dv, reach - t)
        if hit[0] is None:
            break
        t = t + 1e-4 + hit[3]
        last = t
        if t >= reach:
            break
    return last


def clear_head(objs, bvh, hc, zmin, skip_mats=(), clearance=0.004, sigma=0.02, max_push=0.08, push_from=None):
    """Outfit pieces poking into Barbara's head (a tall donor's collar/mantle sits higher on her shorter body: Varka's
    fur mantle came up through the back of her head and read as white hair): vertices above zmin that are inside
    the outer hair/face surface are pushed out of it - away from push_from (a point above the head: collars and
    mantles go down/back UNDER her hair instead of bulging over it), else radially from the head centre; nearby
    vertices follow with a Gaussian falloff (sigma), so the piece bends instead of tearing. Faces using skip_mats
    (skin) never move."""
    from mathutils.kdtree import KDTree
    st = {}
    for o in objs:
        me = o.data
        P = world_points(o)
        frozen = np.zeros(len(P), bool)
        # neck / head-weighted vertices stay: the neck skin runs up under the hair (Amber's nape became a patch)
        vg = {g.index: g.name for g in o.vertex_groups}
        for v in me.vertices:
            if v.groups and vg.get(max(v.groups, key=lambda g: g.weight).group) in ('Bip001 Neck', 'Bip001 Head'):
                frozen[v.index] = True
        if skip_mats:
            for p in me.polygons:
                m = o.material_slots[p.material_index].material if p.material_index < len(o.material_slots) else None
                if m is not None and any(s in m.name for s in skip_mats):
                    frozen[list(p.vertices)] = True
        cand = np.nonzero((P[:, 2] > zmin) & ~frozen)[0]
        if not len(cand):
            continue
        e = envelope_gap(bvh, hc, P[cand])
        need = np.isfinite(e) & (e < clearance)
        if not need.any():
            continue
        ki = cand[need]
        U = P[ki] - (hc if push_from is None else np.asarray(push_from))
        U /= np.maximum(np.linalg.norm(U, axis=1, keepdims=True), 1e-9)
        if push_from is None:
            amt = clearance - e[need]
        else:
            amt = np.array([(exit_distance(bvh, P[i], U[k], max_push) or 0.0) + clearance for k, i in enumerate(ki)])
        Dk = U * np.minimum(amt, max_push)[:, None]
        kd = KDTree(len(ki))
        for k, i in enumerate(ki):
            kd.insert(Vector(P[i]), k)
        kd.balance()
        area = np.nonzero((P[:, 2] > zmin - 3 * sigma) & ~frozen)[0]
        D = np.zeros((len(area), 3))
        for j, i in enumerate(area):
            nb = kd.find_range(Vector(P[i]), 3 * sigma)
            if not nb:
                continue
            k = np.array([n[1] for n in nb])
            w = np.exp(-0.5 * (np.array([n[2] for n in nb]) / sigma) ** 2)
            D[j] = (Dk[k] * w[:, None]).sum(0) / w.sum() * w.max()
        mv = np.linalg.norm(D, axis=1) > 1e-5
        if mv.any():
            _move_each(o, area[mv], D[mv])
        st[o.name] = dict(inside=int(len(ki)), moved=int(mv.sum()),
                          max_mm=round(float(np.linalg.norm(Dk, axis=1).max()) * 1000, 1))
    return st


def _move_each(obj, idx, Dw):
    me = obj.data
    inv = np.linalg.inv(np.array(obj.matrix_world)[:3, :3])
    d = np.asarray(Dw) @ inv.T
    co = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get('co', co)
    co = co.reshape(-1, 3)
    co[idx] += d
    me.vertices.foreach_set('co', co.ravel())
    if me.shape_keys:
        for kb in me.shape_keys.key_blocks:
            kc = np.empty(len(me.vertices) * 3)
            kb.data.foreach_get('co', kc)
            kc = kc.reshape(-1, 3)
            kc[idx] += d
            kb.data.foreach_set('co', kc.ravel())
    me.update()


def hat_masks(acc_objs, hair_obj, head_z, min_cover=0.05, reach=0.2):
    """accessory groups that cover the top of Barbara's hair (they cast the painted hat shadow) -> [(obj, mask)]"""
    H = world_points(hair_obj)
    top = H[H[:, 2] > head_z + 0.08][::3]
    out = []
    if not len(top):
        return out
    for o in acc_objs:
        m = np.zeros(len(o.data.vertices), bool)
        for g in groups(o):
            gm = np.zeros(len(m), bool)
            gm[g] = True
            b = bvh_of([(o, gm)])
            if b is None:
                continue
            hit = sum(b.ray_cast(Vector(p), Vector((0, 0, 1)), reach)[0] is not None for p in top)
            if hit / len(top) >= min_cover:
                m |= gm
        if m.any():
            out.append((o, m))
    return out


def make_rigid_to_head(obj, head_bone='Bip001 Head'):
    """all vertices 100 % on the head bone (accessory chains the new rig lacks would not deform)."""
    for g in list(obj.vertex_groups):
        obj.vertex_groups.remove(g)
    g = obj.vertex_groups.new(name=head_bone)
    g.add(list(range(len(obj.data.vertices))), 1.0, 'REPLACE')


# ------------------------------------------------------------------ fitting, part 2: hats, eyewear, hair under hats
def hat_clusters(acc_objs, hc, head_z, link=0.02, min_cover=0.25):
    """Accessory clusters (pieces closer than `link` belong together: a hat with its ears, flowers, tassels) that cover
    at least a quarter of the directions over the head -> hats, caps, hoods, veils. Eyewear/masks stay out.
    Returns [(list of (obj, verts), cover)]."""
    out = []
    eyew = {}
    for o in acc_objs:
        eyew[o] = np.zeros(len(o.data.vertices), bool)
        P = world_points(o)
        for g in groups(o):
            if face_group(P[g], hc, head_z):
                eyew[o][g] = True
    for cl in _clusters(acc_objs, link):
        cl = [(o, c) for o, c in cl if not eyew[o][c].all()]
        if not cl:
            continue
        b = bvh_of([(o, _mask_of(o, cl)) for o in {o for o, _ in cl}])
        if b is None:
            continue
        D = _dome(400)
        cover = np.mean([b.ray_cast(Vector(hc + d * 0.03), Vector(d), 0.5)[0] is not None for d in D])
        if cover >= min_cover:
            out.append((cl, float(cover)))
    return out


def _mask_of(o, cl):
    m = np.zeros(len(o.data.vertices), bool)
    for q, c in cl:
        if q is o:
            m[c] = True
    return m


def _dome(n):
    k = np.arange(n) + 0.5
    ph, th = np.arccos(1 - 1.25 * k / n), np.pi * (1 + 5 ** 0.5) * k          # upper hemisphere + a bit below
    return np.stack([np.cos(th) * np.sin(ph), np.sin(th) * np.sin(ph), np.cos(ph)], 1)


def seat_hat(cl, env, hc, iters=10, max_move=0.05, tol=0.010):
    """Whole hat / hood / veil cluster: ONE similarity (scale about the head centre + translation) so that its inner
    surface sits on Barbara's hair. Rays from the head centre: gap = (first hit of the hat) - (outer hair). The
    donor's hair is cut away under hats, so there is no contact to copy (Cyno's hood sank into her hair, Qiqi's hat
    floated). Up to 1 cm of hair may stay beyond the hat - tuck_hair pulls it in; the closest 25 % of the hat
    should touch. Scale is preferred over lifting the hat off."""
    D = _dome(700)
    rb = np.full(len(D), np.nan)
    for i, d in enumerate(D):
        hit = env.ray_cast(Vector(hc + d * 0.6), Vector(-d), 0.6)
        if hit[0] is not None:
            rb[i] = np.linalg.norm(np.array(hit[0]) - hc)
    objs = list({o for o, _ in cl})
    hood = is_hood(bvh_of([(o, _mask_of(o, cl)) for o in objs]), hc)
    smin, smax = (0.8, 1.35) if hood else (0.85, 1.12)
    T, S, gap = np.zeros(3), 1.0, None
    for _ in range(iters):
        b = bvh_of([(o, _mask_of(o, cl)) for o in objs])
        rh = np.full(len(D), np.nan)
        for i, d in enumerate(D):
            hit = b.ray_cast(Vector(hc + d * 0.03), Vector(d), 0.5)
            if hit[0] is not None:
                rh[i] = 0.03 + hit[3]
        ok = np.isfinite(rh) & np.isfinite(rb)
        if ok.sum() < 30:
            return None
        gap = (rh - rb)[ok]
        dd, r = D[ok], rh[ok]
        q = np.percentile(gap, 25)
        # penetration beyond tol: full weight, towards -tol; if nothing penetrates, the closest quarter -> 0
        y = np.where(gap < -tol, -tol - gap, np.where((gap <= q) & (gap > 0), -gap, 0.0))
        w = np.where(gap < -tol, 1.0, np.where(gap <= q, 0.5, 0.02))
        A = np.hstack([dd, r[:, None]])
        reg = np.diag([0.25, 0.25, 0.25, 0.002]) * w.sum()
        x = np.linalg.solve(A.T @ (A * w[:, None]) + reg, A.T @ (w * y))
        t, ds = np.clip(x[:3], -0.02, 0.02), float(np.clip(x[3], -0.06, 0.06))
        if np.linalg.norm(T + t) > max_move:
            t = (T + t) * max_move / np.linalg.norm(T + t) - T
        ds = float(np.clip(S * (1 + ds), smin, smax) / S - 1)
        for o in objs:
            g = np.nonzero(_mask_of(o, cl))[0]
            P = world_points(o)[g]
            _move_each(o, g, (P - hc) * ds + t)
        T, S = T * (1 + ds) + t, S * (1 + ds)
        if np.linalg.norm(t) < 0.0004 and abs(ds) < 0.001:
            break
    return dict(n=int(sum(len(c) for _, c in cl)), move_mm=np.round(T * 1000, 1).tolist(), scale=round(S, 3),
                inside=round(float((gap < -tol).mean()), 3), gap_p25_mm=round(float(np.percentile(gap, 25)) * 1000, 1))


TAIL_X = 0.125


def _beyond(hair, b, hc, head_z, margin=0.004):
    """per hair vertex: how far it lies beyond the hat seen from the head centre (0 = inside / no hat that way)"""
    P = world_points(hair)
    R = np.linalg.norm(P - hc, axis=1)
    need = np.zeros(len(P))
    for i in range(len(P)):
        if P[i, 2] < head_z - 0.17 or R[i] < 0.02:
            continue
        u = (P[i] - hc) / R[i]
        hit = b.ray_cast(Vector(hc + u * 0.02), Vector(u), float(R[i]) + 0.01)
        if hit[0] is not None:
            need[i] = max(0.0, R[i] - (0.02 + hit[3] - margin))
    return P, R, need


def _side_share(P, hc, need, head_z):
    """share of each pigtail's vertices that lie beyond the hat"""
    out = []
    for s in (1, -1):
        m = ((P[:, 0] - hc[0]) * s > TAIL_X) & (P[:, 2] > head_z - 0.02)
        out.append(float((need[m] > 0.003).mean()) if m.any() else 0.0)
    return out


NOT_HOOD = [False]


def is_hood(b, hc):
    if NOT_HOOD[0]:
        return False
    D = _dome(400)
    m = (D[:, 2] < 0.2) & (D[:, 1] > 0.2)
    return float(np.mean([b.ray_cast(Vector(hc + d * 0.03), Vector(d), 0.4)[0] is not None for d in D[m]])) > 0.4


def hood_back(cl, hair, hc, head_z, max_back=0.06):
    """A hood too small for the pigtails cuts through one of them (Razor): pushed back (and slightly down) until it
    either holds a pigtail completely or stays behind it."""
    objs = list({o for o, _ in cl})

    def bv():
        return bvh_of([(o, _mask_of(o, cl)) for o in objs])
    b = bv()
    if not is_hood(b, hc):
        return None
    partial = lambda sh: sum(0.12 < x < 0.6 for x in sh)
    P, R, need = _beyond(hair, b, hc, head_z)
    sh0 = _side_share(P, hc, need, head_z)
    if not partial(sh0):
        return dict(share=[round(x, 2) for x in sh0], back_mm=0)
    best, moved = (partial(sh0), 0.0, sh0), 0.0
    step = 0.01
    while moved < max_back - 1e-6:
        for o in objs:
            g = np.nonzero(_mask_of(o, cl))[0]
            _move(o, g, np.array([0.0, step, -0.3 * step]))
        moved += step
        P, R, need = _beyond(hair, bv(), hc, head_z)
        sh = _side_share(P, hc, need, head_z)
        if partial(sh) < best[0]:
            best = (partial(sh), moved, sh)
            if best[0] == 0:
                break
    back = best[1] - moved
    if abs(back) > 1e-6:
        for o in objs:
            g = np.nonzero(_mask_of(o, cl))[0]
            _move(o, g, np.array([0.0, back, -0.3 * back]))
    return dict(share=[round(x, 2) for x in sh0], back_mm=round(best[1] * 1000), share_after=[round(x, 2) for x in best[2]])


def tuck_hair(hair, hats, hc, head_z, max_pull=0.16, smooth=6, min_dz=-9.0):
    """Barbara's hair (pigtail tops, bows) poking through a hat or hood: hair vertices that lie beyond the hat seen
    from the head centre are pulled back inside it ("hair clipping through hood" - Sayu). The pull is spread over
    the hair mesh so strands bend instead of tearing. A hood that only cuts through part of a pigtail leaves that
    pigtail alone (it would be torn in two)."""
    b = bvh_of(hats)
    if b is None:
        return None
    me = hair.data
    P, R, need = _beyond(hair, b, hc, head_z)
    if not need.any():
        return dict(pulled=0)
    share = _side_share(P, hc, need, head_z)
    if is_hood(b, hc):
        for s, sh in zip((1, -1), share):
            if 0.0 < sh < 0.6:
                need[((P[:, 0] - hc[0]) * s > TAIL_X - 0.02) & (need > 0.012)] = 0.0
    else:
        # per character: a strap or ribbon passing a pigtail must not dent it (Emilie)
        need[P[:, 2] < hc[2] + min_dz] = 0.0
    need = np.minimum(need, max_pull)
    ev = np.empty(len(me.edges) * 2, np.int64)
    me.edges.foreach_get('vertices', ev)
    ev = ev.reshape(-1, 2)
    deg = np.bincount(ev.ravel(), minlength=len(P)).astype(float)
    pull = need.copy()
    for _ in range(smooth):
        s = np.zeros(len(P))
        np.add.at(s, ev[:, 0], pull[ev[:, 1]])
        np.add.at(s, ev[:, 1], pull[ev[:, 0]])
        pull = np.maximum(need, 0.5 * pull + 0.5 * s / np.maximum(deg, 1))
    idx = np.nonzero(pull > 1e-4)[0]
    U = (P - hc) / np.maximum(R, 1e-6)[:, None]
    _move_each(hair, idx, -U[idx] * pull[idx][:, None])
    return dict(pulled=int((need > 0).sum()), moved=int(len(idx)), max_mm=round(float(need.max()) * 1000, 1),
                share=[round(x, 2) for x in share])


def _tube(Q, z0, z1, dz=0.006):
    """smooth centre line and radius of a lock / pigtail between two heights: (z grid, centres, radii)"""
    zs = np.arange(z0, z1 + dz, dz)
    C, R = np.full((len(zs), 2), np.nan), np.full(len(zs), np.nan)
    for i, z in enumerate(zs):
        S = Q[np.abs(Q[:, 2] - z) < 0.012]
        if len(S) >= 6:
            C[i] = (np.percentile(S[:, :2], 4, 0) + np.percentile(S[:, :2], 96, 0)) / 2
            R[i] = np.percentile(np.linalg.norm(S[:, :2] - C[i], axis=1), 90)
    ok = np.isfinite(R)
    if ok.sum() < 3:
        return None
    k = np.ones(7) / 7

    def smooth(v):
        v = np.interp(zs, zs[ok], v[ok])
        return np.convolve(np.pad(v, 3, 'edge'), k, 'valid')
    return zs, np.stack([smooth(C[:, 0]), smooth(C[:, 1])], 1), smooth(R)


def wrap_ties(objs, lock_pts, hair, hc, head_z, z_top, shift):
    """Hair ties / bands of the donor's removed front locks -> wrapped round Barbara's pigtails (Columbina). Every
    vertex keeps its angle round the lock; the lock's smoothed tube (centre, radius per height) -> the pigtail's."""
    H = world_points(hair)
    n, done = 0, {}
    for o in objs:
        P = world_points(o)
        new = P.copy()
        for s in (1, -1):
            cs = [np.array(c) for c in _islands(o.data)]
            cs = [c for c in cs if P[c, 2].max() <= z_top and P[c, 0].mean() * s > 0.03 and P[c, 1].mean() <= 0.0]
            if not cs:
                continue
            idx = np.concatenate(cs)
            zl, zh = P[idx, 2].min(), P[idx, 2].max()
            lk = lock_pts[(lock_pts[:, 0] * s > 0.02) & (lock_pts[:, 0] * s < 0.16) & (lock_pts[:, 1] < 0.03)]
            tl = H[((H[:, 0] - hc[0]) * s > 0.1) & (H[:, 2] > head_z - 0.07)]
            A, B = _tube(lk, zl - 0.02, zh + 0.02), _tube(tl, zl + shift - 0.02, zh + shift + 0.02)
            if A is None or B is None:
                continue
            f = lambda T_, z: (np.stack([np.interp(z, T_[0], T_[1][:, j]) for j in (0, 1)], 1), np.interp(z, T_[0], T_[2]))
            ca, ra = f(A, P[idx, 2])
            cb, rb = f(B, P[idx, 2] + shift)
            d = P[idx, :2] - ca
            r = np.linalg.norm(d, axis=1)
            u = d / np.maximum(r, 1e-6)[:, None]
            out = np.clip(r - ra, 0.0, 0.006)
            new[idx, :2] = cb + u * (rb + 0.003 + out)[:, None]
            new[idx, 2] = P[idx, 2] + shift
            n += len(idx)
            done.setdefault(o, np.zeros(len(P), bool))[idx] = True
        if o in done:
            i_ = np.nonzero(done[o])[0]
            _move_each(o, i_, new[i_] - P[i_])
    return n, done


def hat_surfaces(clusters, hc, min_cover=0.06):
    """the pieces of hat clusters that really cover the head (brims, crowns, hoods, veils - not ribbons, feathers)"""
    D = _dome(400)
    D = D[D[:, 2] > 0.0]
    out = {}
    for cl, _ in clusters:
        for o, c in cl:
            m = np.zeros(len(o.data.vertices), bool)
            m[c] = True
            b = bvh_of([(o, m)])
            if b is None:
                continue
            if np.mean([b.ray_cast(Vector(hc + d * 0.03), Vector(d), 0.4)[0] is not None for d in D]) >= min_cover:
                out[o] = out.get(o, np.zeros(len(m), bool)) | m
    return list(out.items())


def pose_hat(cl, hc, scale=1.0, pitch=0.0, move=(0, 0, 0)):
    """per-character correction of a seated hat: scale and pitch (degrees, + = front down) about the head centre"""
    a = np.radians(pitch)
    Rm = np.array([[1, 0, 0], [0, np.cos(a), -np.sin(a)], [0, np.sin(a), np.cos(a)]])
    for o in {o for o, _ in cl}:
        g = np.nonzero(_mask_of(o, cl))[0]
        P = world_points(o)[g]
        _move_each(o, g, ((P - hc) @ Rm.T) * scale + hc + np.asarray(move) - P)


def hood_down(cl, body_bvh, neck, angle=150.0, thick=0.35):
    """A hood worn down: folded back over its base at the nape and flattened on the back (Razor: too small for
    Barbara's pigtails)."""
    piv = np.array([0.0, float(neck[1]) + 0.03, float(neck[2]) + 0.015])
    n = 0
    for o in {o for o, _ in cl}:
        g = np.nonzero(_mask_of(o, cl))[0]
        P = world_points(o)[g]
        q = P - piv
        w = np.clip(q[:, 2] / 0.13, 0.0, 1.0)
        w = w * w * (3 - 2 * w)
        th = np.radians(angle) * w
        y = q[:, 1] * np.cos(th) + q[:, 2] * np.sin(th)
        z = -q[:, 1] * np.sin(th) + q[:, 2] * np.cos(th)
        new = np.stack([q[:, 0] * (1 - 0.1 * w), y, z], 1) + piv
        ymin = np.percentile(new[:, 1], 5)
        for k in range(len(new)):
            if w[k] < 0.15:
                continue
            h = body_bvh.ray_cast(Vector((new[k, 0], 1.0, new[k, 2])), Vector((0, -1, 0)), 1.6)
            ys = h[0][1] if h[0] is not None else piv[1]
            flat = ys + 0.006 + thick * max(0.0, new[k, 1] - ymin)
            new[k, 1] = new[k, 1] * (1 - w[k]) + flat * w[k]
        _move_each(o, g, new - P)
        n += len(g)
    return n


def face_group(P, hc, head_z):
    """glasses, eye patches, face masks: in front of the face, between chin and brows"""
    return (P[:, 1] < hc[1] - 0.015).mean() > 0.5 and P[:, 2].max() < head_z + 0.135 and P[:, 2].min() > head_z - 0.06


def align_to_eyes(o, g, eye_from, eye_to, ratio):
    """similarity: the donor's eye midpoint -> Barbara's, scaled by the eye distance ratio"""
    P = world_points(o)[g]
    _move_each(o, g, (eye_to + (P - eye_from) * ratio) - P)


def rigid_front(o, g, env, hc, d0, min_gap=0.002):
    """glasses stay rigid: moved forward until the lenses keep their distance to the face"""
    P = world_points(o)[g]
    front = P[:, 1] < hc[1] - 0.03
    if front.sum() < 6:
        return 0.0
    e = envelope_gap(env, hc, P[front])
    ok = np.isfinite(e)
    if not ok.any():
        return 0.0
    want = max(min_gap, float(np.nanmedian(d0[front])) if np.isfinite(d0[front]).any() else min_gap)
    t = float(np.clip(min(want, 0.02) - np.percentile(e[ok], 15), -0.03, 0.03))
    _move(o, g, np.array([0.0, -t, 0.0]))
    return t


def _clusters(objs, link):
    from mathutils.kdtree import KDTree
    items, pts = [], []
    for o in objs:
        P = world_points(o)
        for c in _islands(o.data):
            items.append((o, np.array(c)))
            pts.append(P[c])
    if not items:
        return []
    lab = np.concatenate([np.full(len(p), k) for k, p in enumerate(pts)])
    Q = np.vstack(pts)
    kd = KDTree(len(Q))
    for i, q in enumerate(Q):
        kd.insert(Vector(q), i)
    kd.balance()
    par = list(range(len(items)))

    def find(x):
        while par[x] != x:
            par[x] = par[par[x]]
            x = par[x]
        return x
    for i in range(0, len(Q), 3):
        for _, j, _ in kd.find_range(Vector(Q[i]), link):
            a, b = find(lab[i]), find(lab[j])
            if a != b:
                par[a] = b
    out = {}
    for k in range(len(items)):
        out.setdefault(find(k), []).append(k)
    return [[items[k] for k in v] for v in out.values()]


def drop_loose(acc_objs, body_bvh, head_z, gap=0.02, keep=None, hats=None):
    """Pieces that were tied to the donor's removed hair: hair ties on locks below the head, and clusters floating
    more than 2 cm from everything on Barbara (a ponytail holder without ponytail). Returns verts to delete."""
    kill = {o: np.zeros(len(o.data.vertices), bool) for o in acc_objs}
    info = []
    for cl in _clusters(acc_objs, 0.012):
        if keep and all(o in keep and keep[o][c].any() for o, c in cl):
            continue
        z = max(world_points(o)[c][:, 2].max() for o, c in cl)
        if z < head_z - 0.03:
            for o, c in cl:
                kill[o][c] = True
            info.append(('tie', int(sum(len(c) for _, c in cl)), round(float(z - head_z), 3)))
    for cl in _clusters(acc_objs, 0.025):
        if all(kill[o][c].all() for o, c in cl):
            continue
        if hats and all(o in hats and hats[o][c].any() for o, c in cl):
            continue                                          # hangs off a hat (Lisa's lantern)
        dmin, dvec = 9.0, None
        for o, c in cl:
            for q in world_points(o)[c][::2]:
                hit = body_bvh.find_nearest(Vector(q), 0.1)
                if hit[0] is not None:
                    if hit[3] < dmin:
                        dmin, dvec = hit[3], np.array(hit[0]) - q
                    if dmin <= gap:
                        break
            if dmin <= gap:
                break
        top_ = min(float(world_points(o)[c][:, 2].min()) for o, c in cl) > head_z + 0.12
        if (dmin > gap or (top_ and dmin > 0.006)) and dmin < 0.07 and dvec is not None and sum(len(c) for _, c in cl) >= 100:
            for o, c in cl:
                _move(o, np.array(c), dvec * (1.0 - 0.002 / dmin))
            info.append(('set down', int(sum(len(c) for _, c in cl)), round(float(dmin), 3)))
            continue
        if dmin > gap:
            for o, c in cl:
                kill[o][c] = True
            info.append(('float', int(sum(len(c) for _, c in cl)), round(float(dmin), 3)))
    return kill, info
