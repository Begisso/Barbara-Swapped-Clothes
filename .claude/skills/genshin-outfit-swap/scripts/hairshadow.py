"""Adapt the hand-painted headwear shadows in a Genshin hair lightmap (green channel = painted shadow/AO).

Each hair texel is mapped back to its 3D point on the hair (UV rasterisation), then a ray is cast from that
point towards the 'shadow direction' (surface normal tilted up). If it hits a headwear mesh within `reach`,
the texel lies under that headwear.
  - texels under the OLD headwear that are not under the NEW one -> set to the lit hair value (shadow removed)
  - texels under the NEW headwear                                  -> set to the painted shadow value
Only the green channel is changed; everything else in the lightmap is preserved.
"""
import bpy, bmesh, os
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree


def bvh_from(objs_and_masks):
    """[(obj, vert_mask or None)] -> BVH in world space (evaluated rest geometry of the given verts)."""
    bm_all = bmesh.new()
    for obj, mask in objs_and_masks:
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        bm.verts.ensure_lookup_table()
        if mask is not None:
            bmesh.ops.delete(bm, geom=[v for v in bm.verts if not mask[v.index]], context='VERTS')
        bm.transform(obj.matrix_world)
        tmp = bpy.data.meshes.new('tmp_bvh')
        bm.to_mesh(tmp)
        bm.free()
        bm_all.from_mesh(tmp)
        bpy.data.meshes.remove(tmp)
    bvh = BVHTree.FromBMesh(bm_all)
    bm_all.free()
    return bvh


def raster_texels(obj, slot, uv_name, W, H, zmin):
    """Yield (px, py, world_pos, world_normal) for texel centres covered by faces of material `slot`."""
    me = obj.data
    me.calc_loop_triangles()
    mw = obj.matrix_world
    n3 = mw.to_3x3().inverted().transposed()
    uv = me.uv_layers[uv_name].data
    co = [mw @ v.co for v in me.vertices]
    nr = [(n3 @ v.normal).normalized() for v in me.vertices]
    out_px, out_py, out_p, out_n = [], [], [], []
    for tri in me.loop_triangles:
        if tri.material_index != slot:
            continue
        vs = tri.vertices
        if max(co[v].z for v in vs) < zmin:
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
        l2 = 1 - l0 - l1
        inside = (l0 >= -1e-6) & (l1 >= -1e-6) & (l2 >= -1e-6)
        if not inside.any():
            continue
        P = np.array([co[v] for v in vs])
        N = np.array([nr[v] for v in vs])
        L = np.stack([l0[inside], l1[inside], l2[inside]], 1)
        out_px.append(np.floor(xs[inside]).astype(int) % W)
        out_py.append(np.floor(ys[inside]).astype(int) % H)
        out_p.append(L @ P)
        out_n.append(L @ N)
    if not out_px:
        return (np.zeros(0, int),) * 2 + (np.zeros((0, 3)),) * 2
    return np.concatenate(out_px), np.concatenate(out_py), np.concatenate(out_p), np.concatenate(out_n)


def covered(bvh, P, N, up_tilt, reach):
    up = np.array([0.0, 0.0, 1.0])
    hit = np.zeros(len(P), bool)
    for i in range(len(P)):
        n = N[i] / (np.linalg.norm(N[i]) + 1e-9)
        d = n + up * up_tilt
        d = d / (np.linalg.norm(d) + 1e-9)
        o = Vector(P[i] + n * 0.0015)
        hit[i] = bvh.ray_cast(o, Vector(d), reach)[0] is not None
    return hit


def texel_mask(obj, slot, uv_names, img_size, bvh, up_tilt, reach, zmin):
    W, H = img_size
    m = np.zeros((H, W), bool)
    seen = np.zeros((H, W), bool)
    for uvn in uv_names:
        px, py, P, N = raster_texels(obj, slot, uvn, W, H, zmin)
        if len(px) == 0:
            continue
        seen[py, px] = True
        if bvh is None:
            continue
        h = covered(bvh, P, N, up_tilt, reach)
        m[py[h], px[h]] = True
    return m, seen


def grow(mask, allowed, iters):
    """Binary dilation of `mask` restricted to `allowed` (4-neighbour), `iters` steps."""
    m = mask.copy()
    for _ in range(iters):
        d = m.copy()
        d[1:, :] |= m[:-1, :]
        d[:-1, :] |= m[1:, :]
        d[:, 1:] |= m[:, :-1]
        d[:, :-1] |= m[:, 1:]
        m = m | (d & allowed)
    return m


def pushpull(vals, known):
    """Fill unknown texels from known ones (multi-resolution push-pull, smooth). vals (h,w,c), known (h,w)."""
    c = vals.shape[2]
    v = vals * known[..., None]
    k = known.astype(np.float64)
    levels = []
    while min(v.shape[:2]) > 1:
        levels.append((v, k))
        h, w = v.shape[:2]
        ph, pw = h % 2, w % 2
        v = np.pad(v, ((0, ph), (0, pw), (0, 0)))
        k = np.pad(k, ((0, ph), (0, pw)))
        v = v.reshape(v.shape[0] // 2, 2, v.shape[1] // 2, 2, c).sum((1, 3))
        k = k.reshape(k.shape[0] // 2, 2, k.shape[1] // 2, 2).sum((1, 3))
    fill = v / np.maximum(k, 1e-9)[..., None]
    for v, k in reversed(levels):
        up = np.repeat(np.repeat(fill, 2, 0), 2, 1)[:v.shape[0], :v.shape[1]]
        fill = np.where((k > 0)[..., None], v / np.maximum(k, 1e-9)[..., None], up)
    return fill


def adapt_hair_textures(obj, slot, old_bvh, new_bvh, out_dir, tag, zmin, tilt=1.0, reach=0.1, grow_px=12,
                        uv_names=('UV0', 'UV1'), default_ratio=(0.89, 0.84, 0.77)):
    """Remove painted shadows of old headwear, paint shadows of new headwear. Returns (new_material, stats)."""
    mat = obj.material_slots[slot].material
    lm = lightmap_of(mat)
    dif = next(n.image for n in mat.node_tree.nodes if n.type == 'TEX_IMAGE' and n.image and 'Diffuse' in n.name)
    W, H = lm.size
    LM = np.array(lm.pixels[:], dtype=np.float32).reshape(H, W, 4)
    DF = np.array(dif.pixels[:], dtype=np.float32).reshape(dif.size[1], dif.size[0], 4)
    if DF.shape[:2] != LM.shape[:2]:
        raise RuntimeError('diffuse/lightmap size mismatch')
    old_m, seen = texel_mask(obj, slot, uv_names, (W, H), old_bvh, tilt, reach, zmin)
    new_m, _ = (texel_mask(obj, slot, uv_names, (W, H), new_bvh, tilt, reach, zmin) if new_bvh is not None
                else (np.zeros((H, W), bool), None))
    G = LM[:, :, 1]
    dark = seen & (G < 0.2)
    uncover = grow(old_m & seen & dark, dark, grow_px) if old_bvh is not None else np.zeros((H, W), bool)
    cover = new_m & seen
    lit = seen & ~uncover & (G >= 0.4)
    stats = dict(uncover=int(uncover.sum()), cover=int(cover.sum()))
    ring = grow(uncover, seen, 30) & lit
    if uncover.sum() > 500 and ring.sum() > 500:
        ratio = np.clip(np.median(DF[uncover][:, :3], 0) / np.maximum(np.median(DF[ring][:, :3], 0), 1e-3), 0.5, 1.0)
    else:
        ratio = np.array(default_ratio)
    stats['shadow_ratio'] = [round(float(r), 3) for r in ratio]
    LMn, DFn = LM.copy(), DF.copy()
    if uncover.any():
        ys, xs = np.nonzero(uncover)
        y0, y1 = max(ys.min() - 64, 0), min(ys.max() + 65, H)
        x0, x1 = max(xs.min() - 64, 0), min(xs.max() + 65, W)
        kn = lit[y0:y1, x0:x1]
        tg = uncover[y0:y1, x0:x1] & ~cover[y0:y1, x0:x1]
        fl = pushpull(DF[y0:y1, x0:x1, :3].astype(np.float64), kn)
        DFn[y0:y1, x0:x1, :3][tg] = fl[tg]
        fg = pushpull(LM[y0:y1, x0:x1, 1:2].astype(np.float64), kn)
        LMn[y0:y1, x0:x1, 1][tg] = fg[tg][:, 0]
    if cover.any():
        LMn[:, :, 1][cover] = np.minimum(LMn[:, :, 1][cover], 0.0)
        base = DFn[cover][:, :3]
        DFn[cover, :3] = base * ratio
    os.makedirs(out_dir, exist_ok=True)
    lm_new = _save(LMn, lm, f'{tag} Hair Lightmap', os.path.join(out_dir, f'{tag}_Hair_Lightmap.png'))
    df_new = _save(DFn, dif, f'{tag} Hair Diffuse', os.path.join(out_dir, f'{tag}_Hair_Diffuse.png'))
    new = mat.copy()
    new.name = f'{mat.name} ({tag})'
    for n in new.node_tree.nodes:
        if n.type == 'TEX_IMAGE':
            if n.image == lm:
                n.image = lm_new
            elif n.image == dif:
                n.image = df_new
    _swap_material(obj, slot, mat, new)
    return new, stats


def clean_skin_piece(obj, out_dir, tag, thresh=0.12, reuse=False):
    """Paint out accessories drawn into a skin piece's texture (e.g. Barbara Summertime's choker on her neck skin):
    texels of this piece whose diffuse differs from the skin colour are inpainted from the surrounding skin.
    Works on a material copy, so other users of the texture keep the original."""
    out = {}
    for slot in sorted({p.material_index for p in obj.data.polygons}):
        mat = obj.material_slots[slot].material
        lm = lightmap_of(mat)
        dif = next((n.image for n in mat.node_tree.nodes if n.type == 'TEX_IMAGE' and n.image and 'Diffuse' in n.name), None)
        if lm is None or dif is None:
            continue
        lm_p = os.path.join(out_dir, f'{tag}_Lightmap.png')
        df_p = os.path.join(out_dir, f'{tag}_Diffuse.png')
        if reuse and os.path.exists(lm_p) and os.path.exists(df_p):
            lm_new, df_new = bpy.data.images.load(lm_p), bpy.data.images.load(df_p)
            lm_new.colorspace_settings.name = lm.colorspace_settings.name
            df_new.colorspace_settings.name = dif.colorspace_settings.name
            out[mat.name] = 'reused'
        else:
            W, H = dif.size
            DF = np.array(dif.pixels[:], dtype=np.float32).reshape(H, W, 4)
            LM = np.array(lm.pixels[:], dtype=np.float32).reshape(lm.size[1], lm.size[0], 4)
            seen = np.zeros((H, W), bool)
            for uvn in ('UV0', 'UV1'):
                if uvn in obj.data.uv_layers:
                    px, py, _, _ = raster_texels(obj, slot, uvn, W, H, -1e9)
                    seen[py, px] = True
            skin = np.median(DF[seen][:, :3], 0)
            acc = seen & (np.linalg.norm(DF[:, :, :3] - skin, axis=2) > thresh)
            acc = grow(acc, seen, 2)
            known = seen & ~acc
            DFn, LMn = DF.copy(), LM.copy()
            if acc.any():
                ys, xs = np.nonzero(acc)
                y0, y1 = max(ys.min() - 32, 0), min(ys.max() + 33, H)
                x0, x1 = max(xs.min() - 32, 0), min(xs.max() + 33, W)
                fl = pushpull(DF[y0:y1, x0:x1, :3].astype(np.float64), known[y0:y1, x0:x1])
                tg = acc[y0:y1, x0:x1]
                DFn[y0:y1, x0:x1, :3][tg] = fl[tg]
                if LM.shape[:2] == DF.shape[:2]:
                    LMn[acc] = np.median(LM[known], 0)
            out[mat.name] = dict(skin=[round(float(c), 3) for c in skin], painted_texels=int(acc.sum()))
            os.makedirs(out_dir, exist_ok=True)
            df_new = _save(DFn, dif, f'{tag} Diffuse', df_p)
            lm_new = _save(LMn, lm, f'{tag} Lightmap', lm_p)
        new = mat.copy()
        new.name = f'{mat.name} ({tag})'
        for n in new.node_tree.nodes:
            if n.type == 'TEX_IMAGE':
                if n.image == lm:
                    n.image = lm_new
                elif n.image == dif:
                    n.image = df_new
        _swap_material(obj, slot, mat, new)
    return out


def _save(arr, like, name, path):
    H, W = arr.shape[:2]
    img = bpy.data.images.new(name, W, H, alpha=True)
    img.colorspace_settings.name = like.colorspace_settings.name
    img.alpha_mode = like.alpha_mode
    img.pixels = arr.astype(np.float32).ravel()
    img.filepath_raw = path
    img.file_format = 'PNG'
    img.save()
    img.source = 'FILE'
    img.filepath = path
    img.reload()
    return img


def _swap_material(obj, slot, old, new):
    obj.data.materials[slot] = new
    for md in obj.modifiers:
        if md.type == 'NODES' and md.node_group and 'Outlines' in md.node_group.name:
            ins = md.properties.inputs
            for k in dir(ins):
                if k.startswith(('Input_', 'Socket_')):
                    try:
                        it = getattr(ins, k)
                        if getattr(it, 'value', None) == old:
                            it.value = new
                    except Exception:
                        pass


def adapt_lightmap(src_img, new_name, out_path, uncover, cover, lit_value, shadow_value):
    W, H = src_img.size
    px = np.array(src_img.pixels[:], dtype=np.float32).reshape(H, W, 4)
    g = px[:, :, 1]
    g[uncover & ~cover] = lit_value
    g[cover] = np.minimum(g[cover], shadow_value)
    img = bpy.data.images.new(new_name, W, H, alpha=True, float_buffer=False)
    img.colorspace_settings.name = src_img.colorspace_settings.name
    img.alpha_mode = src_img.alpha_mode
    img.pixels = px.ravel()
    img.filepath_raw = out_path
    img.file_format = 'PNG'
    img.save()
    img.filepath = out_path
    img.source = 'FILE'
    img.reload()
    return img


def retarget_material(obj, slot, src_img, new_img, suffix):
    """Copy the slot's material (so other users keep the original texture) and point every texture node that
    used src_img at new_img. Also update Outlines modifiers that map this material."""
    old = obj.material_slots[slot].material
    new = old.copy()
    new.name = f'{old.name} ({suffix})'
    for n in new.node_tree.nodes:
        if n.type == 'TEX_IMAGE' and n.image == src_img:
            n.image = new_img
    obj.material_slots[slot].link = 'OBJECT' if obj.material_slots[slot].link == 'OBJECT' else obj.material_slots[slot].link
    obj.data.materials[slot] = new
    for md in obj.modifiers:
        if md.type == 'NODES' and md.node_group and 'Outlines' in md.node_group.name:
            ins = md.properties.inputs
            for k in dir(ins):
                if k.startswith(('Input_', 'Socket_')):
                    try:
                        it = getattr(ins, k)
                        if getattr(it, 'value', None) == old:
                            it.value = new
                    except Exception:
                        pass
    return new


def lightmap_of(mat):
    """The hair lightmap image used by a HoYoverse hair material (node named *Lightmap_UV0)."""
    for n in mat.node_tree.nodes:
        if n.type == 'TEX_IMAGE' and n.image and 'Lightmap' in n.name:
            return n.image
    return None
