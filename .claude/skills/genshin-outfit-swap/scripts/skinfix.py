"""Barbara's skin on other characters' outfits.

Exposed skin of an outfit = texels of its 'Body'-material faces that are skin-coloured AND share the skin's material
ID (lightmap alpha) - the ID test also catches the darker painted muscle lines inside the skin.
  male / boy outfits : skin -> Barbara's flat skin colour, neutral lightmap shading, flat normal map;
                       bare torso/upper-arm skin geometry smoothed (abs/pecs) with rebuilt custom normals
  other outfits      : skin tone matched to Barbara's (detail kept)
Works on material copies with new textures (Generated Textures/skin/...), the original materials stay untouched."""
import os
import bpy, bmesh
import numpy as np
from mathutils import Vector
from hairshadow import raster_texels, lightmap_of, _save

BARBARA_SKIN = np.array([0.957, 0.835, 0.765])
TORSO = ('Bip001 Spine', 'Bip001 Spine1', 'Bip001 Spine2', 'Bip001 Pelvis', 'Bip001 L Clavicle', 'Bip001 R Clavicle',
         'Bip001 L UpperArm', 'Bip001 R UpperArm', 'Bip001 Neck')


def hsv(rgb):
    mx, mn = rgb.max(-1), rgb.min(-1)
    d = mx - mn
    s = np.where(mx > 1e-6, d / np.maximum(mx, 1e-6), 0)
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    h = np.zeros_like(mx)
    m = d > 1e-6
    rc = np.where(m & (mx == r), ((g - b) / np.maximum(d, 1e-6)) % 6, 0)
    gc = np.where(m & (mx == g) & (mx != r), (b - r) / np.maximum(d, 1e-6) + 2, 0)
    bc = np.where(m & (mx == b) & (mx != r) & (mx != g), (r - g) / np.maximum(d, 1e-6) + 4, 0)
    h = (rc + gc + bc) * 60.0
    return h, s, mx


def find_tex(mat, key):
    return next((n.image for n in mat.node_tree.nodes if n.type == 'TEX_IMAGE' and n.image and key in n.name
                 and 'UV1' not in n.name), None)


def face_skin_ref(face_obj, lit=False):
    """The character's true skin colour = median of its face texture over the face mesh (skin dominates the face)."""
    if face_obj is None or not face_obj.material_slots or face_obj.material_slots[0].material is None:
        return None
    img = find_tex(face_obj.material_slots[0].material, 'Diffuse')
    if img is None:
        return None
    W, H = img.size
    px_ = np.array(img.pixels[:], dtype=np.float32).reshape(H, W, 4)
    seen = np.zeros((H, W), bool)
    for slot in range(len(face_obj.material_slots)):
        px, py, _, _ = raster_texels(face_obj, slot, 'UV0', W, H, -1e9)
        seen[py, px] = True
    if seen.sum() < 1000:
        return None
    c = px_[seen][:, :3]
    med = np.median(c, 0)
    if not lit:
        return med
    # faces with a large painted shadow (under the hair, scalp): the median is the SHADOW colour (Thoma's face read as
    # (0.84, 0.58, 0.49), so his gold rope was 'skin' and his hands were not) -> the lit skin, as on the body
    lum = c @ np.array([0.3, 0.59, 0.11])
    a, b = np.percentile(lum, (65, 92))
    br = c[(lum >= a) & (lum <= b)].mean(0)
    w = np.array([0.3, 0.59, 0.11])
    return br if float(med @ w) < 0.93 * float(br @ w) else med


def _grow(m, n):
    for _ in range(n):
        g = m.copy()
        g[1:] |= m[:-1]
        g[:-1] |= m[1:]
        g[:, 1:] |= m[:, :-1]
        g[:, :-1] |= m[:, 1:]
        m = g
    return m


def _shrink(m, n):
    return ~_grow(~m, n)


def _box(a, r):
    """box blur (sum over a (2r+1)^2 window, edges clamped) via integral image; a: (H, W[, C])."""
    p = np.pad(a, ((r + 1, r), (r + 1, r)) + ((0, 0),) * (a.ndim - 2), mode='edge')
    c = p.cumsum(0).cumsum(1)
    H, W = a.shape[:2]
    k = 2 * r + 1
    return c[k:k + H, k:k + W] - c[:H, k:k + W] - c[k:k + H, :W] + c[:H, :W]


def flatten_painted_shading(rgb, mask, r=24):
    """Painted muscle shading (abs/pec lines AND their highlights) on tight clothing -> the cloth's local base
    colour. Two passes: a plain local mean finds the cloth colour, then a mean over only the texels near it
    (trims, gold, patterns of a clearly different colour/brightness excluded) is written to those texels.
    (v1 replaced only slightly darker texels: Alhaitham's shirt still showed faint abs.)"""
    ys, xs = np.nonzero(mask)
    if len(ys) == 0:
        return rgb, 0
    y0, y1 = max(ys.min() - r, 0), min(ys.max() + r + 1, mask.shape[0])
    x0, x1 = max(xs.min() - r, 0), min(xs.max() + r + 1, mask.shape[1])
    sub, cnt = _flatten_crop(rgb[y0:y1, x0:x1], mask[y0:y1, x0:x1], r)
    out = rgb.copy()
    out[y0:y1, x0:x1] = sub
    return out, cnt


def _flatten_crop(rgb, mask, r):
    lw = np.array([0.3, 0.59, 0.11])
    rgbf = rgb.astype(np.float64)
    lD = rgbf @ lw
    inl = mask.copy()
    M = None
    for _ in range(3):
        w = inl.astype(np.float64)
        C = _box(w, r)
        M = _box(rgbf * w[..., None], r) / np.maximum(C, 1e-9)[..., None]
        lM = M @ lw
        chroma = np.linalg.norm(rgbf / np.maximum(lD, 1e-4)[..., None] - M / np.maximum(lM, 1e-4)[..., None],
                                axis=-1)
        inl = mask & (C > 0.2 * (2 * r + 1) ** 2) & (lD > 0.45 * lM) & (lD < 1.8 * lM) & (chroma < 0.25)
    out = rgb.copy()
    out[inl] = M[inl]
    return out, int(inl.sum())


def flagged_texels(obj, slot, flag, W, H, uv_name='UV0'):
    """texel mask (H, W) covered by triangles of `slot` whose vertices are all flagged."""
    me = obj.data
    me.calc_loop_triangles()
    m = np.zeros((H, W), bool)
    if uv_name not in me.uv_layers:
        return m
    uv = me.uv_layers[uv_name].data
    for tri in me.loop_triangles:
        if tri.material_index != slot or not all(flag[v] for v in tri.vertices):
            continue
        t = np.array([uv[l].uv for l in tri.loops], dtype=np.float64) * [W, H]
        x0, y0 = np.floor(t.min(0)).astype(int)
        x1, y1 = np.ceil(t.max(0)).astype(int)
        xs, ys = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
        xs, ys = xs.ravel(), ys.ravel()
        (ax, ay), (bx, by), (cx, cy) = t
        den = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
        if abs(den) < 1e-12:
            continue
        l0 = ((by - cy) * (xs - cx) + (cx - bx) * (ys - cy)) / den
        l1 = ((cy - ay) * (xs - cx) + (ax - cx) * (ys - cy)) / den
        ins = (l0 >= -1e-6) & (l1 >= -1e-6) & (1 - l0 - l1 >= -1e-6)
        m[np.floor(ys[ins]).astype(int) % H, np.floor(xs[ins]).astype(int) % W] = True
    return m


SKIN_ID_LOG = []


def skin_mask(obj, slot, DF, LM, ref, male=False, strict=False, fill=None, onbody_tex=None, seed_tex=None):
    """Skin = same hue family as the character's face skin, not too far from it in colour (darker painted muscle
    lines still count, leather/fur/cloth don't), and sharing the skin's material ID in the lightmap.
    male: wider colour window + hole filling inside the skin-ID area, so the darker painted muscle shading
    (Ororon's thighs, abs) is flattened too instead of standing out against the flat skin."""
    H, W = DF.shape[:2]
    seen = np.zeros((H, W), bool)
    for uvn in ('UV0', 'UV1'):
        if uvn in obj.data.uv_layers:
            px, py, _, _ = raster_texels(obj, slot, uvn, W, H, -1e9)
            seen[py, px] = True
    rgb = DF[..., :3]
    dist = np.linalg.norm(rgb - ref, axis=2)
    h, s, v = hsv(rgb)
    rh, rs, rv = hsv(ref[None, :])
    dh = np.abs(((h - rh[0]) + 180) % 360 - 180)
    cand = seen & (dist < 0.10)
    if cand.sum() < 3000:
        return None, 0
    # the skin's material ID is read on faces that lie on Barbara's body (Sethos' orange cape is closer in size and
    # colour to his skin than his skin: its ID won, and the cape became skin)
    if seed_tex is not None:
        for d_ in (0.07, 0.10):
            c2 = seen & seed_tex & (dist < d_)
            if c2.sum() >= 1500:
                cand = c2
                break
    ids = np.round(LM[..., 3][cand], 2)
    vals, cnt = np.unique(ids, return_counts=True)
    skin_id = vals[np.argmax(cnt)]
    idm = seen & (np.abs(LM[..., 3] - skin_id) < 0.02)
    # on-body texels (faces lying on the body): painted skin shading on ANOTHER material ID still counts there for men
    # (Cyno's upper chest under the collar is darker skin on a third ID and kept his tone/material)
    reach = idm | (onbody_tex if onbody_tex is not None else False)
    # strict (Hair/Dress atlases): gold/beige trims sit close to skin colour there (Alhaitham's cape trims)
    d_max, h_max = (0.16, 10) if strict else (0.30, 22)
    # (the colour rule stays on the skin's ID: on-body beige cloth close to skin colour - Zhongli's shirt - must not
    # become skin; darker painted skin elsewhere is added for men below)
    skin = idm & (dist < d_max) & (dh < h_max) & (v > rv[0] * 0.55) \
        & (s > max(min(0.08, rs[0] * 0.55), rs[0] * 0.45))   # white bandages / fabric have ~no saturation (the
    # floor follows very pale donors: half of Columbina's legs stayed her own skin)
    if rs[0] < 0.2 and skin.any():
        # pale donors: their skin fades to near white (no hue, no saturation), which the rules above take for white
        # cloth - blotches on Aino's, Prune's, Linnea's legs. Grown from the confident skin over light texels of the SAME
        # material ID (white cloth has another one)
        wide = idm & (dist < 0.25) & (v > 0.72)
        grown = skin.copy()
        for _ in range(160):
            nxt = grown | (_grow(grown, 1) & wide)
            if nxt.sum() == grown.sum():
                break
            grown = nxt
        skin = grown
    if strict and skin.sum() < 2000:
        return None, 0
    if male:
        # only DARKER, at least as saturated shading (painted muscle lines/shadows) - not light beige cloth that
        # shares the skin's material ID (Zhongli's shirt turned skin-coloured)
        wide = reach & (dist < 0.45) & (dh < (18 if strict else 32)) & (v > rv[0] * 0.38) & (v < rv[0] * 1.0) \
            & (s > max(0.08, rs[0] * 0.6))
        # grow from the confident skin into the wider window only (muscle lines/shadows touch real skin), then
        # close small holes that are still inside the skin-ID area
        grown = skin.copy()
        for _ in range(60):
            nxt = grown | (_grow(grown, 1) & wide)
            if nxt.sum() == grown.sum():
                break
            grown = nxt
        skin = grown | (_shrink(_grow(grown, 3), 3) & idm & (dh < 40))
        # (NOT: every darker skin-hued on-body texel - that took the darker shades of Cyno's gold collar)
        # painted marks ENCLOSED by skin, lighter ones too (Cyno's chest highlights kept his tan as two blotches):
        # close the mask over 12 px, same material ID, skin-like hue, not dark (leather straps stay)
        skin = skin | (_shrink(_grow(skin, 20), 20) & reach & seen & (dh < 40) & (v > rv[0] * 0.5))
    if fill == 'tattoo':
        # the donor's tattoos / body markings (Itto, Ororon): anything enclosed by skin (Itto's big red chest mark is
        # ~70 px wide and not on the skin's material ID)
        skin = skin | (_shrink(_grow(skin, 40), 40) & seen)
    return skin, float(skin_id)


def barbara_skin_lm(body_obj, face_obj):
    """Barbara's own skin lightmap values (median R, G, B, A over her body skin texels) + her Body material."""
    ref = face_skin_ref(face_obj)
    for slot, ms in enumerate(body_obj.material_slots):
        mat = ms.material
        if mat is None or not mat.name.endswith(' Body'):
            continue
        dif, lm = find_tex(mat, 'Diffuse'), lightmap_of(mat)
        W, H = dif.size
        DF = np.array(dif.pixels[:], dtype=np.float32).reshape(H, W, 4)
        LM = np.array(lm.pixels[:], dtype=np.float32).reshape(H, W, 4)
        skin, sid = skin_mask(body_obj, slot, DF, LM, ref)
        if skin is None:
            continue
        return dict(mat=mat, lm=np.median(LM[skin], 0).astype(np.float32), skin=np.median(DF[skin][:, :3], 0))
    return None


def skin_faces(obj, slot, skin, W, H, thr):
    """bool per polygon: in this slot and >= thr of its corner + centre UV0 samples on skin texels."""
    me = obj.data
    n = len(me.polygons)
    mi = np.empty(n, np.int64)
    me.polygons.foreach_get('material_index', mi)
    lt = np.empty(n, np.int64)
    me.polygons.foreach_get('loop_total', lt)
    uv = np.empty(len(me.loops) * 2)
    me.uv_layers['UV0'].data.foreach_get('uv', uv)
    uv = uv.reshape(-1, 2)
    poly_of = np.repeat(np.arange(n), lt)

    def sample(u):
        x = np.floor((u[:, 0] % 1.0) * W).astype(np.int64) % W
        y = np.floor((u[:, 1] % 1.0) * H).astype(np.int64) % H
        return skin[y, x].astype(np.float64)
    hits = np.bincount(poly_of, weights=sample(uv), minlength=n)
    cen = np.stack([np.bincount(poly_of, weights=uv[:, k], minlength=n) for k in range(2)], 1) / np.maximum(lt, 1)[:, None]
    hits += sample(cen)
    return (mi == slot) & (hits / (lt + 1) >= thr)


def face_texels(obj, slot, sel, W, H, uv_name='UV0'):
    """texel mask covered by the UV triangles of the selected polygons."""
    me = obj.data
    me.calc_loop_triangles()
    m = np.zeros((H, W), bool)
    uv = me.uv_layers[uv_name].data
    for tri in me.loop_triangles:
        if not sel[tri.polygon_index]:
            continue
        t = np.array([uv[l].uv for l in tri.loops], dtype=np.float64) * [W, H]
        x0, y0 = np.floor(t.min(0)).astype(int)
        x1, y1 = np.ceil(t.max(0)).astype(int)
        xs, ys = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
        xs, ys = xs.ravel(), ys.ravel()
        (ax, ay), (bx, by), (cx, cy) = t
        den = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
        if abs(den) < 1e-12:
            continue
        l0 = ((by - cy) * (xs - cx) + (cx - bx) * (ys - cy)) / den
        l1 = ((cy - ay) * (xs - cx) + (ax - cx) * (ys - cy)) / den
        ins = (l0 >= -1e-6) & (l1 >= -1e-6) & (1 - l0 - l1 >= -1e-6)
        m[np.floor(ys[ins]).astype(int) % H, np.floor(xs[ins]).astype(int) % W] = True
    return m


def assign_skin_faces(obj, slot, skin, W, H, barbara, new_df, new_lm, tag):
    """Faces of this slot whose texels are skin -> a copy of BARBARA's own Body material (her ramp, material ID,
    shader settings) reading this outfit's fixed textures, so exposed skin shades exactly like hers on every outfit
    ("Barbara body color inconsistency": the donor's ramp/colours tinted it red, orange or grey). The new material
    gets an outline mapping in a free slot of the Outlines modifier."""
    me = obj.data
    n = len(me.polygons)
    if not n or 'UV0' not in me.uv_layers:
        return 0
    mi = np.empty(n, np.int64)
    me.polygons.foreach_get('material_index', mi)
    lt = np.empty(n, np.int64)
    me.polygons.foreach_get('loop_total', lt)
    uv = np.empty(len(me.loops) * 2)
    me.uv_layers['UV0'].data.foreach_get('uv', uv)
    uv = uv.reshape(-1, 2)
    poly_of = np.repeat(np.arange(n), lt)

    def sample(u):
        x = np.floor((u[:, 0] % 1.0) * W).astype(np.int64) % W
        y = np.floor((u[:, 1] % 1.0) * H).astype(np.int64) % H
        return skin[y, x].astype(np.float64)
    hits = np.bincount(poly_of, weights=sample(uv), minlength=n)
    cen = np.stack([np.bincount(poly_of, weights=uv[:, k], minlength=n) for k in range(2)], 1) / np.maximum(lt, 1)[:, None]
    hits += sample(cen)
    frac = hits / (lt + 1)
    sel = (mi == slot) & (frac >= 0.4)
    # big triangles whose corners land on the neighbouring cloth (Cyno's upper chest under the collar): decide by the
    # skin share of their texel AREA instead
    me.calc_loop_triangles()
    uvd = me.uv_layers['UV0'].data
    cov_n = np.zeros(n)
    cov_s = np.zeros(n)
    for tri in me.loop_triangles:
        pi = tri.polygon_index
        if mi[pi] != slot or sel[pi]:
            continue
        t = np.array([uvd[l].uv for l in tri.loops], dtype=np.float64) * [W, H]
        x0, y0 = np.floor(t.min(0)).astype(int)
        x1, y1 = np.ceil(t.max(0)).astype(int)
        if (x1 - x0) * (y1 - y0) > 400000:
            continue
        xs, ys = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
        xs, ys = xs.ravel(), ys.ravel()
        (ax, ay), (bx, by), (cx, cy) = t
        den = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
        if abs(den) < 1e-12:
            continue
        l0 = ((by - cy) * (xs - cx) + (cx - bx) * (ys - cy)) / den
        l1 = ((cy - ay) * (xs - cx) + (ax - cx) * (ys - cy)) / den
        ins = (l0 >= -1e-6) & (l1 >= -1e-6) & (1 - l0 - l1 >= -1e-6)
        if not ins.any():
            continue
        yy = np.floor(ys[ins]).astype(int) % H
        xx = np.floor(xs[ins]).astype(int) % W
        cov_n[pi] += ins.sum()
        cov_s[pi] += skin[yy, xx].sum()
    sel |= (mi == slot) & (cov_n > 0) & (cov_s >= 0.5 * np.maximum(cov_n, 1))
    if not sel.any():
        return 0
    new = barbara['mat'].copy()
    new.name = f"{barbara['mat'].name} (skin {tag})"
    for nd in new.node_tree.nodes:
        if nd.type == 'TEX_IMAGE' and nd.image is not None:
            if 'Diffuse' in nd.name:
                nd.image = new_df
            elif 'Lightmap' in nd.name:
                nd.image = new_lm
        # Barbara's material uses diffuse alpha as an EMISSION mask (strength 5; her skin texels have alpha 0) -
        # donor atlases carry alpha 1 -> the skin glowed white. Skin needs neither emission nor transparency.
        if nd.type == 'GROUP' and 'Use Alpha' in nd.inputs:
            nd.inputs['Use Alpha'].default_value = 0.0
    me.materials.append(new)
    mi[sel] = len(me.materials) - 1
    me.polygons.foreach_set('material_index', mi)
    me.update()
    for md in obj.modifiers:
        if md.type != 'NODES' or not md.node_group or 'Outlines' not in md.node_group.name:
            continue
        ident = {it.name: it.identifier for it in md.node_group.interface.items_tree
                 if getattr(it, 'in_out', None) == 'INPUT'}
        ins = md.properties.inputs
        for nm in ('Other', 'Dress 2', 'Dress', 'Face'):
            if nm in ident and f'{nm} Outline' in ident:
                try:
                    a, b = getattr(ins, ident[nm]), getattr(ins, ident[f'{nm} Outline'])
                except Exception:
                    continue
                if getattr(a, 'value', 'x') is None:
                    a.value = new
                    b.value = barbara.get('outline')
                    break
    return int(sel.sum())


def nonskin_islands(obj, ref):
    """per vertex: on a loose piece without any skin-like colour (chokers, straps, metal): never skin, whatever the
    mask's hole closing does (Gaming's choker became skin)"""
    import headacc
    col = headacc._vertex_colours(obj)
    h, s, v = headacc._hsv(np.nan_to_num(col))
    rh, rs, rv = (x[0] for x in headacc._hsv(np.asarray(ref)))
    sk = (np.linalg.norm(col - ref, axis=1) < 0.25) & (np.abs((h - rh + 180) % 360 - 180) < 25) & (v > 0.55 * rv)
    out = np.zeros(len(col), bool)
    for c in headacc._islands(obj.data):
        c = np.array(c)
        ok = ~np.isnan(col[c, 0])
        if ok.sum() >= 3 and sk[c][ok].mean() < 0.05:
            out[c] = True
    headacc._PX.clear()
    return out


def body_faces(obj, body_bvh, tol=0.022, tol_ends=0.045):
    """bool per polygon: lies on Barbara's body surface (hands and feet with a wider tolerance)."""
    from mathutils import Vector
    me = obj.data
    mw = obj.matrix_world
    out = np.zeros(len(me.polygons), bool)
    for p in me.polygons:
        c = mw @ p.center
        t = tol_ends if (abs(c.x) > 0.33 or c.z < 0.12) else tol
        out[p.index] = body_bvh.find_nearest(c, t)[0] is not None
    return out


def veto_cloth(obj, slot, skin, DF, ref, on_body, log):
    """Pieces of cloth in a skin-like colour (Sethos' cape, Sayu's cloak, Thoma's rope) are not skin: a UV/loose piece
    whose skin faces mostly do not lie on Barbara's body, or whose colour is far from the face skin, is taken out of
    the mask."""
    import headacc
    H, W = skin.shape
    me = obj.data
    sf = skin_faces(obj, slot, skin, W, H, 0.5)
    if not sf.any():
        return skin
    isl = np.zeros(len(me.vertices), np.int64)
    for k, c in enumerate(headacc._islands(me)):
        isl[np.asarray(c)] = k
    fi = np.array([isl[p.vertices[0]] for p in me.polygons])
    uv = me.uv_layers['UV0'].data
    bad = np.zeros(len(me.polygons), bool)

    def colour(i):
        u = np.mean([uv[l].uv[:] for l in me.polygons[i].loop_indices], 0)
        return DF[int((u[1] % 1) * H) % H, int((u[0] % 1) * W) % W, :3]
    # the body's own tone, read on the hands (Thoma's rope lies on his shoulder and waist, in a tanned colour)
    hand = [p.index for p in me.polygons if sf[p.index] and on_body[p.index] and abs((obj.matrix_world @ p.center).x) > 0.36]
    tone = np.median([colour(i) for i in hand], 0) if len(hand) >= 20 else None
    if tone is not None and np.linalg.norm(tone - ref) > 0.25:
        tone = None                             # gloves, nails
    for k in np.unique(fi[sf]):
        f = np.nonzero((fi == k) & sf)[0]
        share = float(on_body[f].mean())
        med = np.median([colour(i) for i in f[:: max(1, len(f) // 60)]], 0)
        d = float(np.linalg.norm(med - ref))
        hm_, sm_, _ = hsv(med[None, :])
        hr_, sr_, _ = hsv(np.asarray(ref)[None, :])
        # (cream and white cloth is yellower than skin: Ayato's trousers, the lining of Kinich's jacket)
        dhue = float(abs((hm_[0] - hr_[0] + 180) % 360 - 180)) if sm_[0] > 0.05 and sr_[0] > 0.05 else 0.0
        dt = float(np.linalg.norm(med - tone)) if tone is not None else 0.0
        if os.environ.get('VETO_DEBUG') and len(f) >= 8:
            print('VETODBG', obj.name, obj.material_slots[slot].material.name[-20:], len(f), 'share', round(share, 2), 'd', round(d, 2), 'dh', round(dhue),  'dt', round(dt, 2),
                  np.round(med, 2).tolist(), 'tone', None if tone is None else np.round(tone, 2).tolist(), 'hand', len(hand), 'ref', np.round(ref, 2).tolist())
        if share < 0.5 or d > 0.3 or (dhue > 16 and d > 0.05) or (d > 0.14 and len(f) < 80) or (d > 0.22 and share < 0.9) or (dt > 0.22 and d > 0.2):
            bad |= (fi == k) & sf
            log.append([int(len(f)), round(share, 2), round(d, 2)])
    if not bad.any():
        return skin
    keep = face_texels(obj, slot, sf & ~bad, W, H)
    drop = face_texels(obj, slot, bad, W, H)
    return skin & ~(drop & ~keep)


def enclosed_faces(obj, sf, max_area=0.012):
    """Non-skin faces completely surrounded by skin faces on the welded mesh (body paint across the mirrored UV seam:
    Itto's black and red chest mark; Cyno's painted shadow on the chest)."""
    me = obj.data
    P = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get('co', P)
    _, weld = np.unique(np.round(P.reshape(-1, 3), 4), axis=0, return_inverse=True)
    weld = weld.ravel()
    ef = {}
    for p in me.polygons:
        vs = [int(weld[v]) for v in p.vertices]
        for a, b in zip(vs, vs[1:] + vs[:1]):
            if a != b:
                ef.setdefault((min(a, b), max(a, b)), []).append(p.index)
    n = len(me.polygons)
    par = list(range(n))

    def find(x):
        while par[x] != x:
            par[x] = par[par[x]]
            x = par[x]
        return x
    for fs in ef.values():
        ns = [f for f in fs if not sf[f]]
        for f in ns[1:]:
            a, b = find(ns[0]), find(f)
            if a != b:
                par[a] = b
    area, border, opened = {}, {}, {}
    for p in me.polygons:
        if not sf[p.index]:
            area[find(p.index)] = area.get(find(p.index), 0.0) + p.area
    for fs in ef.values():
        ns = [f for f in fs if not sf[f]]
        if not ns:
            continue
        r = find(ns[0])
        if len(ns) < len(fs):
            border[r] = border.get(r, 0) + 1
        elif len(fs) == 1:
            opened[r] = opened.get(r, 0) + 1
    sc = float(np.mean([obj.matrix_world.to_scale()[k] for k in range(3)])) ** 2
    good = {r for r in area if area[r] * sc < max_area and border.get(r, 0) >= 4 and opened.get(r, 0) <= 0.1 * border.get(r, 0)}
    out = np.zeros(n, bool)
    for p in me.polygons:
        if not sf[p.index] and find(p.index) in good:
            out[p.index] = True
    return out


def fix_outfit(obj, body_type, out_dir, tag, reuse=True, ref=None, fill=None, barbara=None, extra_skin=None,
               body_bvh=None, no_skin_below=None, dark_cloth=False):
    """Apply Barbara's skin to the outfit object's Body-material slots. ref = character's face skin colour.
    fill='tattoo': also paint out the donor's tattoos/markings inside skin areas. barbara = barbara_skin_lm(...)
    (+ 'outline' material): skin texels get her lightmap values and skin faces her own Body material."""
    male = body_type in ('Male', 'Boy')
    stats = {}
    if ref is None:
        return {'skipped': 'no face skin reference'}
    os.makedirs(out_dir, exist_ok=True)
    nonskin = nonskin_islands(obj, ref)
    on_body = body_faces(obj, body_bvh) if body_bvh is not None else None
    mi_ = np.empty(len(obj.data.polygons), np.int64)
    obj.data.polygons.foreach_get('material_index', mi_)
    for slot, ms in enumerate(obj.material_slots):
        mat = ms.material
        # every toon material but the face: skin is often on the Hair atlas (Ororon's legs/arms, stockings)
        if mat is None or not mat.name.startswith('HoYoverse - ') or not mat.name.endswith((' Body', ' Hair', ' Dress')):
            continue
        dif, lm = find_tex(mat, 'Diffuse'), lightmap_of(mat)
        if dif is None or lm is None or tuple(dif.size) != tuple(lm.size):
            continue
        nm = find_tex(mat, 'Normalmap')
        SKIN_ID_LOG.clear()
        kind = mat.name.rsplit(' ', 1)[-1]
        mtag = tag if kind == 'Body' else f'{tag}_{kind}'
        paths = {k: os.path.join(out_dir, f'{mtag}_{k}.png') for k in ('Diffuse', 'Lightmap', 'Normalmap')}
        W, H = dif.size
        DF = np.array(dif.pixels[:], dtype=np.float32).reshape(H, W, 4)
        LM = np.array(lm.pixels[:], dtype=np.float32).reshape(H, W, 4)
        oba = obj.data.attributes.get('bb_onbody')
        ob_tex = None
        seed = face_texels(obj, slot, on_body & (mi_ == slot), W, H) if on_body is not None and \
            'UV0' in obj.data.uv_layers else None
        if oba is not None:
            fo = np.zeros(len(obj.data.vertices), bool)
            oba.data.foreach_get('value', fo)
            ob_tex = flagged_texels(obj, slot, fo, W, H)
        if kind != 'Body' and ob_tex is not None:
            # Hair/Dress atlases: normal skin rules, but only on texels of faces lying on the body
            skin, sid = skin_mask(obj, slot, DF, LM, ref, male=male, fill=fill,
                                  onbody_tex=ob_tex if male else None, seed_tex=seed)
            if skin is not None:
                skin = skin & ob_tex
        else:
            skin, sid = skin_mask(obj, slot, DF, LM, ref, male=male, strict=(kind != 'Body'), fill=fill,
                                  onbody_tex=ob_tex if male else None, seed_tex=seed)
        if skin is not None and no_skin_below is not None:
            low = np.array([(obj.matrix_world @ p.center).z < no_skin_below and p.material_index == slot for p in obj.data.polygons])
            skin = skin & ~face_texels(obj, slot, low, W, H)
        if skin is not None and on_body is not None:
            vlog = []
            skin = veto_cloth(obj, slot, skin, DF, ref, on_body, vlog)
            if vlog:
                stats[f'{mat.name} not skin'] = vlog
        if skin is not None and nonskin.any():
            skin = skin & ~flagged_texels(obj, slot, nonskin, W, H)
        nk = obj.vertex_groups.get('bb_neckskin')
        if nk is not None:
            # the donor's kept neck-connector skin (tagged by the head split): always skin
            fl_ = np.zeros(len(obj.data.vertices), bool)
            for v in obj.data.vertices:
                for g in v.groups:
                    if g.group == nk.index and g.weight > 0.5:
                        fl_[v.index] = True
            nt_ = flagged_texels(obj, slot, fl_, W, H)
            if nt_.any():
                skin = nt_ if skin is None else (skin | nt_)
                sid = sid if skin is not None else 0
        for k_, u0, u1, v0, v1 in (extra_skin or []):
            # per-character skin islands no colour/ID rule can tell from the clothes (Cyno's upper chest: same gold
            # tone and lightmap ID as his collar and belt)
            if k_ != kind:
                continue
            me_ = obj.data
            uvl = me_.uv_layers['UV0'].data
            sel = np.zeros(len(me_.polygons), bool)
            for p_ in me_.polygons:
                if p_.material_index == slot:
                    c_ = np.mean([uvl[l].uv[:] for l in p_.loop_indices], 0)
                    sel[p_.index] = u0 <= c_[0] <= u1 and v0 <= c_[1] <= v1
            et = face_texels(obj, slot, sel, W, H)
            stats.setdefault('extra_skin_faces', {})[mat.name] = int(sel.sum())
            skin = et if skin is None else (skin | et)
        if fill == 'tattoo' and skin is not None and skin.any():
            # tattoos on a mirrored UV seam are never 'enclosed' in texture space (Itto's red chest marks): every
            # texel of a face that is mostly skin becomes skin
            skin = skin | face_texels(obj, slot, skin_faces(obj, slot, skin, W, H, 0.5), W, H)
        if fill == 'tattoo' and skin is not None and skin.any():
            sf_ = skin_faces(obj, slot, skin, W, H, 0.5)
            enc = enclosed_faces(obj, sf_) if kind == 'Body' else np.zeros(len(mi_), bool)
            # only paint on the skin piece itself (its loose piece is mostly skin), not gems or chokers lying on it
            import headacc
            isl_ = np.zeros(len(obj.data.vertices), np.int64)
            for k_, c_ in enumerate(headacc._islands(obj.data)):
                isl_[np.asarray(c_)] = k_
            fi_ = np.array([isl_[p_.vertices[0]] for p_ in obj.data.polygons])
            tot_ = np.bincount(fi_, minlength=isl_.max() + 1)
            enc &= (np.bincount(fi_, weights=sf_, minlength=isl_.max() + 1) / np.maximum(tot_, 1))[fi_] > 0.3
            if (enc & (mi_ == slot)).any():
                stats[f'{mat.name} enclosed'] = int((enc & (mi_ == slot)).sum())
                skin = skin | face_texels(obj, slot, enc & (mi_ == slot), W, H)
        if fill == 'tattoo' and skin is not None and dark_cloth and kind == 'Body':
            # dark straps painted on the skin are clothes, only the body paint goes (Itto's chest straps)
            v_, s_ = DF[..., :3].max(-1), (DF[..., :3].max(-1) - DF[..., :3].min(-1)) / np.maximum(DF[..., :3].max(-1), 1e-3)
            dark = (v_ < 0.36) & (s_ < 0.45)
            skin = skin & ~_grow(_grow(_shrink(dark, 3), 3), 1)
        if skin is not None and skin.sum() < 2000:
            skin = None
        # men's outfits: the tight torso layer marked by the body fit -> no normal-map bumps / painted shading there
        flat = None
        fa = obj.data.attributes.get('bb_first')
        if male and fa is not None:
            fl = np.zeros(len(obj.data.vertices), bool)
            fa.data.foreach_get('value', fl)
            if fl.any():
                flat = flagged_texels(obj, slot, fl, W, H)
                if flat.sum() < 500:
                    flat = None
        if skin is None and flat is None:
            stats[mat.name] = 'no exposed skin'
            continue
        if skin is None:
            skin = np.zeros((H, W), bool)
        need_nm = male and nm is not None and tuple(nm.size) == (W, H)
        if reuse and os.path.exists(paths['Diffuse']) and os.path.exists(paths['Lightmap']) and \
                (not need_nm or os.path.exists(paths['Normalmap'])):
            new_df, new_lm = bpy.data.images.load(paths['Diffuse']), bpy.data.images.load(paths['Lightmap'])
            new_df.colorspace_settings.name = dif.colorspace_settings.name
            new_lm.colorspace_settings.name = lm.colorspace_settings.name
            new_nm = None
            if need_nm:
                new_nm = bpy.data.images.load(paths['Normalmap'])
                new_nm.colorspace_settings.name = nm.colorspace_settings.name
            st = 'reused'
        else:
            med = np.median(DF[skin][:, :3], 0) if skin.any() else BARBARA_SKIN
            DFn, LMn = DF.copy(), LM.copy()
            bskin = barbara['skin'] if barbara is not None else BARBARA_SKIN
            if male and skin.any():
                DFn[skin, :3] = bskin
                # one fixed neutral shadow threshold for every material: per-material medians differed (Body vs Hair
                # atlas), so the toon shadow line jumped where two materials meet on the chest (Cyno)
                LMn[skin, 1] = 0.5
                LMn[skin, 0] = float(np.median(LM[skin][:, 0]))
                LMn[skin, 2] = float(np.median(LM[skin][:, 2]))
            elif skin.any():
                # Barbara's colour; only the donor's soft painted light/dark is kept (luminance, narrow range) -
                # per-channel ratios kept the donor's hue in shading and tinted some Barbaras red/orange/grey
                lw = np.array([0.3, 0.59, 0.11])
                rel = np.clip((DF[skin][:, :3] @ lw) / max(float(med @ lw), 1e-3), 0.85, 1.08)
                DFn[skin, :3] = np.clip(bskin[None, :] * rel[:, None], 0, 1)
            if barbara is not None and skin.any():
                # her lightmap values on her skin (shadow threshold, specular); the material ID (alpha) stays the
                # donor's here - faces left on the donor material keep its own skin ramp row - and her ID goes into a
                # separate copy read only by her skin material (one shared ID put the donor's ramp row for HER ID on
                # the boundary faces: lavender patches on Cyno's chest)
                LMn[skin, :3] = barbara['lm'][:3]
            n_flat_df = 0
            if flat is not None:
                # painted ambient-occlusion of sculpted muscles on tight clothing -> neutral; keep the cloth colour
                g = LM[flat][:, 1]
                LMn[flat, 1] = np.maximum(g, 0.5) if g.size else 0.5
                # ... and the muscle lines painted into the colour texture itself (Alhaitham's shirt)
                fl = flat & ~skin
                if fl.any():
                    DFn[..., :3], n_flat_df = flatten_painted_shading(DFn[..., :3], fl)
            new_df = _save(DFn, dif, f'{mtag} Diffuse', paths['Diffuse'])
            new_lm = _save(LMn, lm, f'{mtag} Lightmap', paths['Lightmap'])
            new_nm = None
            if need_nm:
                NM = np.array(nm.pixels[:], dtype=np.float32).reshape(H, W, 4)
                NM[skin, 0] = 0.5
                NM[skin, 1] = 0.5
                if flat is not None:
                    NM[flat, 0] = 0.5
                    NM[flat, 1] = 0.5
                new_nm = _save(NM, nm, f'{mtag} Normalmap', paths['Normalmap'])
            st = dict(skin_texels=int(skin.sum()), skin_id=sid, extra_skin_ids=sorted(set(SKIN_ID_LOG)),
                      donor_skin=[round(float(c), 3) for c in med],
                      flattened_texels=int(flat.sum()) if flat is not None else 0)
        new = mat.copy()
        new.name = f'{mat.name} (Barbara skin)'
        for n in new.node_tree.nodes:
            if n.type == 'TEX_IMAGE':
                if n.image == dif:
                    n.image = new_df
                elif n.image == lm:
                    n.image = new_lm
                elif nm is not None and n.image == nm and new_nm is not None:
                    n.image = new_nm
        from hairshadow import _swap_material
        _swap_material(obj, slot, mat, new)
        if male and skin.any():
            st_geo = smooth_torso_skin(obj, slot, skin, W, H)
            if isinstance(st, dict):
                st['smoothed_verts'] = st_geo
        if barbara is not None and skin.any():
            bpath = os.path.join(out_dir, f'{mtag}_Lightmap_Barbara.png')
            if reuse and os.path.exists(bpath):
                lm_b = bpy.data.images.load(bpath)
                lm_b.colorspace_settings.name = lm.colorspace_settings.name
            else:
                LMb = np.array(new_lm.pixels[:], dtype=np.float32).reshape(H, W, 4)
                LMb[skin, 3] = barbara['lm'][3]
                lm_b = _save(LMb, lm, f'{mtag} Lightmap Barbara', bpath)
            nf = assign_skin_faces(obj, slot, skin, W, H, barbara, new_df, lm_b, mtag)
            if isinstance(st, dict):
                st['barbara_skin_faces'] = nf
            else:
                st = dict(state=st, barbara_skin_faces=nf)
        stats[mat.name] = st
    for an in ('bb_first', 'bb_onbody'):
        fa = obj.data.attributes.get(an)
        if fa is not None:
            obj.data.attributes.remove(fa)
    nk = obj.vertex_groups.get('bb_neckskin')
    if nk is not None:
        obj.vertex_groups.remove(nk)
    return stats


def smooth_torso_skin(obj, slot, skin, W, H, iters=8, lam=0.5):
    """Laplacian-smooth bare torso/upper-arm skin (muscle sculpt); seams to clothing stay fixed. Rebuild normals."""
    me = obj.data
    uv = me.uv_layers['UV0'].data
    vg = {g.index: g.name for g in obj.vertex_groups}
    skin_faces = []
    for poly in me.polygons:
        if poly.material_index != slot:
            continue
        u = sum(uv[l].uv[0] for l in poly.loop_indices) / poly.loop_total
        v = sum(uv[l].uv[1] for l in poly.loop_indices) / poly.loop_total
        x, y = int((u % 1.0) * W) % W, int((v % 1.0) * H) % H
        if skin[y, x]:
            skin_faces.append(poly.index)
    if not skin_faces:
        return 0
    sf = set(skin_faces)
    vert_skin = set(v for i in skin_faces for v in me.polygons[i].vertices)
    vert_other = set(v for p in me.polygons if p.index not in sf for v in p.vertices)
    # open edges stay put too: Laplacian smoothing pulls a mesh boundary inward, so the chest skin's cut edge under a
    # collar retracted and left a see-through hole (Cyno)
    ecount = {}
    for p in me.polygons:
        for ek in p.edge_keys:
            ecount[ek] = ecount.get(ek, 0) + 1
    vert_bnd = set(v for ek, c in ecount.items() if c == 1 for v in ek)
    movable = []
    for vi in vert_skin - vert_other - vert_bnd:
        gs = me.vertices[vi].groups
        if gs and vg.get(max(gs, key=lambda g: g.weight).group) in TORSO:
            movable.append(vi)
    if not movable:
        return 0
    old_normals = [tuple(cn.vector) for cn in me.corner_normals]
    nbr = {vi: set() for vi in movable}
    mv = set(movable)
    for e in me.edges:
        a, b = e.vertices
        if a in mv:
            nbr[a].add(b)
        if b in mv:
            nbr[b].add(a)
    co = {i: Vector(me.vertices[i].co) for i in set(movable) | set(j for s in nbr.values() for j in s)}
    for _ in range(iters):
        new = {}
        for vi in movable:
            if nbr[vi]:
                avg = sum((co[j] for j in nbr[vi]), Vector()) / len(nbr[vi])
                new[vi] = co[vi] + (avg - co[vi]) * lam
        co.update(new)
    for vi in movable:
        me.vertices[vi].co = co[vi]
    me.update()
    vn = [tuple(v.normal) for v in me.vertices]
    loops = []
    for poly in me.polygons:
        for li in poly.loop_indices:
            vi = me.loops[li].vertex_index
            loops.append(vn[vi] if (poly.index in sf and vi in mv) else old_normals[li])
    me.normals_split_custom_set(loops)
    me.update()
    return len(movable)
