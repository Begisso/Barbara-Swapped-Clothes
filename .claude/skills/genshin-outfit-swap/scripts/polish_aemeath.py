"""Post-build polish for 100 Aemeath.blend:
1. Volume-preserving Taubin smoothing on interior bare-skin mesh vertices (boundaries pinned) +
   spatial Gaussian custom-normal smoothing on bare skin (sigma=4.5cm torso, 2.5cm legs) so Barbara's
   bare chest, shoulders, back, and leg shade smoothly like native Genshin anime skin.
2. Position Aemeath's glowing Halo + Left Crystal Wing cleanly behind Barbara's twin drills / scrunchies
   while keeping the feather hair clip seated on her left bangs.
3. Restore Barbara's clean No-Cap hair textures (glowing floating crystals shouldn't paint a dark hat shadow).
4. Tuck Barbara Neck vertices covered by the black choker cleanly inside the collar.
5. Deduplicate packed textures, drop unused empty slots/materials, save, and render turnaround PNG.

Usage:
  blender -b <in.blend> --python polish_aemeath.py -- <out.blend> <gen_tex_dir>
"""
import bpy, sys, os, hashlib
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

argv = sys.argv[sys.argv.index("--") + 1:]
OUT_BLEND = argv[0]
GEN_TEX = argv[1]
OUT_PNG = os.path.splitext(OUT_BLEND)[0] + ".png"

HALO_SCALE = float(os.environ.get("HALO_SCALE", "0.86"))
HALO_DY = float(os.environ.get("HALO_DY", "0.044"))
HALO_DZ = float(os.environ.get("HALO_DZ", "0.022"))
TAUBIN_ITERS = int(os.environ.get("TAUBIN_ITERS", "12"))
SIGMA_TORSO = float(os.environ.get("SIGMA_TORSO", "0.045"))
SIGMA_LEG = float(os.environ.get("SIGMA_LEG", "0.025"))


def log(*a):
    print("[polish]", *a, flush=True)


# ------------------------------------------------------------------ 1. Bare-skin Taubin + Spatial Gaussian normals
outfit = bpy.data.objects["100 Aemeath | Outfit"]
me = outfit.data
skin_slots = {i for i, s in enumerate(outfit.material_slots) if s.material and "(skin " in s.material.name}
nv, nl, ne = len(me.vertices), len(me.loops), len(me.edges)

skin_v = np.zeros(nv, bool)
nonskin_v = np.zeros(nv, bool)
skin_loops = np.zeros(nl, bool)
for p in me.polygons:
    is_sk = p.material_index in skin_slots
    for li in p.loop_indices:
        v_ = me.loops[li].vertex_index
        if is_sk:
            skin_loops[li] = True
            skin_v[v_] = True
        else:
            nonskin_v[v_] = True

edge_fc = {}
for p in me.polygons:
    if p.material_index in skin_slots:
        vs = list(p.vertices)
        for a, b in zip(vs, vs[1:] + vs[:1]):
            k = (a, b) if a < b else (b, a)
            edge_fc[k] = edge_fc.get(k, 0) + 1

bnd_v = nonskin_v.copy()
for (a, b), cnt in edge_fc.items():
    if cnt != 2:
        bnd_v[a] = True
        bnd_v[b] = True

ev = np.empty(ne * 2, np.int64)
me.edges.foreach_get("vertices", ev)
ev = ev.reshape(ne, 2)
se_mask = skin_v[ev[:, 0]] & skin_v[ev[:, 1]]
se = ev[se_mask]

if "sharp_edge" in me.attributes:
    sh = np.empty(ne, bool)
    me.attributes["sharp_edge"].data.foreach_get("value", sh)
    int_se = se_mask & (~bnd_v[ev[:, 0]]) & (~bnd_v[ev[:, 1]])
    sh[int_se] = False
    me.attributes["sharp_edge"].data.foreach_set("value", sh)

ring1 = np.zeros(nv, bool)
ring1[se[:, 0]] |= bnd_v[se[:, 1]]
ring1[se[:, 1]] |= bnd_v[se[:, 0]]
ring1 &= skin_v & (~bnd_v)

w_smooth = np.zeros(nv, np.float64)
w_smooth[skin_v & (~bnd_v)] = 1.0
w_smooth[ring1] = 0.5

deg = np.zeros(nv, np.float64)
np.add.at(deg, se[:, 0], 1.0)
np.add.at(deg, se[:, 1], 1.0)
mv = (w_smooth > 0) & (deg > 0)

cn = np.empty(nl * 3, np.float32)
me.corner_normals.foreach_get("vector", cn)
cn = cn.reshape(nl, 3).astype(np.float64)

co = np.empty(nv * 3, np.float64)
me.vertices.foreach_get("co", co)
co = co.reshape(nv, 3)

lam, mu = 0.50, -0.52
for _ in range(TAUBIN_ITERS):
    for step in (lam, mu):
        acc = np.zeros_like(co)
        np.add.at(acc, se[:, 0], co[se[:, 1]])
        np.add.at(acc, se[:, 1], co[se[:, 0]])
        co[mv] += (step * w_smooth[mv])[:, None] * (acc[mv] / deg[mv][:, None] - co[mv])

me.vertices.foreach_set("co", co.ravel())
me.update()

gn = np.zeros((nv, 3), np.float64)
for p in me.polygons:
    if p.material_index in skin_slots:
        vs = list(p.vertices)
        fn = np.cross(co[vs[1]] - co[vs[0]], co[vs[2]] - co[vs[0]])
        for v_ in vs:
            gn[v_] += fn
gn[skin_v] /= np.maximum(np.linalg.norm(gn[skin_v], axis=1, keepdims=True), 1e-12)

omw = np.array(outfit.matrix_world)
Pw = co @ omw[:3, :3].T + omw[:3, 3]
sm = gn.copy()
for label, z_mask, sigma in [
    ("torso", skin_v & (Pw[:, 2] > 1.0), SIGMA_TORSO),
    ("legs",  skin_v & (Pw[:, 2] <= 1.0), SIGMA_LEG),
]:
    idx = np.where(z_mask)[0]
    if len(idx) == 0:
        continue
    P_sub, N_sub = Pw[idx], gn[idx]
    diff = P_sub[:, None, :] - P_sub[None, :, :]
    W = np.exp(-(diff * diff).sum(axis=2) / (2.0 * sigma * sigma))
    W *= np.clip(N_sub @ N_sub.T, 0.0, 1.0) ** 2
    N_new = W @ N_sub
    N_new /= np.maximum(np.linalg.norm(N_new, axis=1, keepdims=True), 1e-12)
    sm[idx] = N_new
    log(f"Spatial Gaussian normal smooth ({label}, sigma={sigma*100:.1f}cm): {len(idx)} verts")

vi = np.empty(nl, np.int64)
me.loops.foreach_get("vertex_index", vi)
cn[skin_loops] = sm[vi[skin_loops]]
cn /= np.maximum(np.linalg.norm(cn, axis=1, keepdims=True), 1e-9)
me.normals_split_custom_set(cn.tolist())
me.update()

# ------------------------------------------------------------------ 2. Position Halo + Crystal Wing cleanly
ha = bpy.data.objects["100 Aemeath | Head Accessories"]
hme = ha.data
hmw = np.array(ha.matrix_world)
hmwi = np.linalg.inv(hmw)

fx_slots = {i for i, s in enumerate(ha.material_slots) if s.material and s.material.name.endswith(" Fx")}
fx_v = np.zeros(len(hme.vertices), bool)
for p in hme.polygons:
    if p.material_index in fx_slots:
        for v_ in p.vertices:
            fx_v[v_] = True

if fx_v.any():
    hco = np.empty(len(hme.vertices) * 3, np.float64)
    hme.vertices.foreach_get("co", hco)
    hco = hco.reshape(-1, 3)
    hPw = hco @ hmw[:3, :3].T + hmw[:3, 3]
    Pfx = hPw[fx_v]
    cen = np.array([0.0, float(np.median(Pfx[:, 1])), float(np.median(Pfx[:, 2]))])
    hPw[fx_v] = cen + (Pfx - cen) * HALO_SCALE + np.array([0.0, HALO_DY, HALO_DZ])
    hco_new = (hPw - hmw[:3, 3]) @ hmwi[:3, :3].T
    hme.vertices.foreach_set("co", hco_new.ravel())
    hme.update()

# ------------------------------------------------------------------ 3. Remove dark hat shadow from Barbara's hair
hair = bpy.data.objects["100 Aemeath | Barbara Hair"]
nocap_df = os.path.join(GEN_TEX, "Barbara Summertime - No Cap_Hair_Diffuse.png")
nocap_lm = os.path.join(GEN_TEX, "Barbara Summertime - No Cap_Hair_Lightmap.png")
if os.path.exists(nocap_df) and os.path.exists(nocap_lm):
    for s in hair.material_slots:
        m = s.material
        if m and "Hat Shadow" in m.name:
            dfi = bpy.data.images.load(nocap_df)
            dfi.colorspace_settings.name = 'sRGB'
            dfi.alpha_mode = 'CHANNEL_PACKED'
            lmi = bpy.data.images.load(nocap_lm)
            lmi.colorspace_settings.name = 'Non-Color'
            lmi.alpha_mode = 'CHANNEL_PACKED'
            for n in m.node_tree.nodes:
                if n.type == 'TEX_IMAGE' and n.image:
                    if 'Diffuse' in n.name:
                        n.image = dfi
                    elif 'Lightmap' in n.name:
                        n.image = lmi
            m.name = m.name.replace(" (Aemeath - Hat Shadow)", "")

# ------------------------------------------------------------------ 4. Tuck Barbara Neck cleanly inside black choker
neck = bpy.data.objects["100 Aemeath | Barbara Neck"]
nme = neck.data
nmw = np.array(neck.matrix_world)
nmwi = np.linalg.inv(nmw)
nco = np.empty(len(nme.vertices) * 3, np.float64)
nme.vertices.foreach_get("co", nco)
nPw = nco.reshape(-1, 3) @ nmw[:3, :3].T + nmw[:3, 3]

oPw = co @ omw[:3, :3].T + omw[:3, 3]
me.calc_loop_triangles()
c_tris = [list(tri.vertices) for tri in me.loop_triangles
          if tri.material_index not in skin_slots
          and max(oPw[v_, 2] for v_ in tri.vertices) > 1.22
          and min(oPw[v_, 2] for v_ in tri.vertices) < 1.36]

if c_tris:
    cbvh = BVHTree.FromPolygons([Vector(v) for v in oPw], c_tris, all_triangles=True)
    shaft = nPw[(nPw[:, 2] > 1.31) & (nPw[:, 2] < 1.36)]
    ax, ay = float(np.median(shaft[:, 0])), float(np.median(shaft[:, 1]))
    tucked = 0
    for i, p in enumerate(nPw):
        if p[2] > 1.325:
            continue
        rad = np.array([p[0] - ax, p[1] - ay, 0.0])
        rn = float(np.linalg.norm(rad))
        if rn < 1e-4:
            continue
        u = rad / rn
        h_in = cbvh.ray_cast(Vector(p + u * 0.020), Vector(-u), 0.035)
        _, _, _, dist_near = cbvh.find_nearest(Vector(p))
        target_r = None
        if h_in[0] is not None:
            target_r = float(np.hypot(h_in[0].x - ax, h_in[0].y - ay)) - 0.0045
        elif dist_near is not None and dist_near < 0.012 and p[2] < 1.312:
            target_r = rn - 0.0045
        if target_r is not None and rn > target_r:
            fade = float(np.clip((1.325 - p[2]) / 0.013, 0.0, 1.0))
            new_r = rn * (1.0 - fade) + max(target_r, 0.018) * fade
            nPw[i, 0] = ax + u[0] * new_r
            nPw[i, 1] = ay + u[1] * new_r
            tucked += 1
    if tucked:
        nme.vertices.foreach_set("co", ((nPw - nmw[:3, 3]) @ nmwi[:3, :3].T).ravel())
        nme.update()
        log(f"Tucked {tucked} Barbara Neck vertices inside collar")


# ------------------------------------------------------------------ 5. Trim unused slots/materials & deduplicate images
def iter_gn_inputs(mod):
    if mod.type != 'NODES' or not mod.node_group:
        return
    ins = mod.properties.inputs
    for it in mod.node_group.interface.items_tree:
        if it.item_type == 'SOCKET' and it.in_out == 'INPUT':
            inp = getattr(ins, it.identifier, None)
            if inp is not None:
                yield inp


m_body_orig = bpy.data.materials.get("HoYoverse - Aemeath Body")
m_body_skin = bpy.data.materials.get("HoYoverse - Aemeath Body (Barbara skin)")
if m_body_orig and m_body_skin:
    for o in bpy.data.objects:
        if o.type != 'MESH':
            continue
        for s in o.material_slots:
            if s.material == m_body_orig:
                s.material = m_body_skin
        for mod in o.modifiers:
            for inp in iter_gn_inputs(mod):
                try:
                    if inp.value == m_body_orig:
                        inp.value = m_body_skin
                except Exception:
                    pass

OUTLINE_PAIRS = [
    ("Input_10", "Input_5"), ("Input_11", "Input_9"), ("Input_14", "Input_15"),
    ("Input_18", "Input_19"), ("Input_24", "Input_25"), ("Input_26", "Input_27"),
]
for o in bpy.data.objects:
    if o.type != 'MESH':
        continue
    used_mats_obj = {o.material_slots[p.material_index].material for p in o.data.polygons
                     if p.material_index < len(o.material_slots) and o.material_slots[p.material_index].material}
    for mod in o.modifiers:
        if mod.type == 'NODES' and mod.node_group and 'Outlines' in mod.name:
            ins = mod.properties.inputs
            for k_base, k_out in OUTLINE_PAIRS:
                ib, io_ = getattr(ins, k_base, None), getattr(ins, k_out, None)
                if ib is not None and io_ is not None:
                    v = getattr(ib, 'value', None)
                    if isinstance(v, bpy.types.Material) and v not in used_mats_obj:
                        ib.value = None
                        io_.value = None

for out_prefix, src_mat_name in [
    ("HoYoverse - Aemeath Body Outlines", "HoYoverse - Aemeath Body (Barbara skin)"),
    ("HoYoverse - Aemeath Dress Outlines", "HoYoverse - Aemeath Dress (Barbara skin)"),
]:
    sm_ = bpy.data.materials.get(src_mat_name)
    if not sm_ or not sm_.node_tree:
        continue
    src_df = next((n.image for n in sm_.node_tree.nodes if n.type == 'TEX_IMAGE' and 'Diffuse' in n.name and n.image), None)
    src_lm = next((n.image for n in sm_.node_tree.nodes if n.type == 'TEX_IMAGE' and 'Lightmap' in n.name and n.image), None)
    for om in bpy.data.materials:
        if om.name.startswith(out_prefix) and om.node_tree:
            for n in om.node_tree.nodes:
                if n.type == 'TEX_IMAGE' and n.image:
                    if 'Diffuse' in n.name and src_df:
                        n.image = src_df
                    elif 'Lightmap' in n.name and src_lm:
                        n.image = src_lm

for o in (outfit, ha):
    me_ = o.data
    used_idx = {p.material_index for p in me_.polygons}
    if len(used_idx) < len(me_.materials):
        orig_mi = [p.material_index for p in me_.polygons]
        kept_mats = [me_.materials[i] for i in range(len(me_.materials)) if i in used_idx]
        idx_map = {old_i: new_i for new_i, old_i in enumerate(sorted(used_idx))}
        me_.materials.clear()
        for km in kept_mats:
            me_.materials.append(km)
        for p, old_i in zip(me_.polygons, orig_mi):
            p.material_index = idx_map[old_i]

active_mats = set()
for o in bpy.data.objects:
    if o.type == 'MESH':
        active_mats.update(s.material for s in o.material_slots if s.material)
    for mod in o.modifiers:
        for inp in iter_gn_inputs(mod):
            try:
                if isinstance(inp.value, bpy.types.Material):
                    active_mats.add(inp.value)
            except Exception:
                pass

for m in list(bpy.data.materials):
    if m not in active_mats:
        m.use_fake_user = False
        if m.users == 0:
            bpy.data.materials.remove(m)

bpy.ops.file.pack_all()
md5_canon, remap_img = {}, {}
for im in sorted(bpy.data.images, key=lambda x: (len(x.name), x.name)):
    if im.packed_file:
        h = hashlib.md5(bytes(im.packed_file.data)).hexdigest()
        if h in md5_canon:
            remap_img[im] = md5_canon[h]
        else:
            md5_canon[h] = im

if remap_img:
    def remap_nt(nt, seen):
        if not nt or nt in seen:
            return
        seen.add(nt)
        for n in nt.nodes:
            if n.type == 'TEX_IMAGE' and n.image in remap_img:
                n.image = remap_img[n.image]
            elif n.type == 'GROUP' and n.node_tree:
                remap_nt(n.node_tree, seen)
    seen_nt = set()
    for m in active_mats:
        remap_nt(m.node_tree, seen_nt)

active_imgs = set()
def collect_nt_imgs(nt):
    if not nt:
        return
    for n in nt.nodes:
        if n.type == 'TEX_IMAGE' and n.image:
            active_imgs.add(n.image)
        elif n.type == 'GROUP' and n.node_tree:
            collect_nt_imgs(n.node_tree)


for m in active_mats:
    collect_nt_imgs(m.node_tree)

for im in list(bpy.data.images):
    if im not in active_imgs and im.name != 'Render Result':
        im.use_fake_user = False
        if im.users == 0:
            bpy.data.images.remove(im)

bpy.data.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
bpy.ops.file.pack_all()
bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND, compress=True)
log("SAVED polished blend:", OUT_BLEND)


# ------------------------------------------------------------------ 6. Render turnaround PNG
def pack_tiles(tiles, margin=40, gap=60, thr=0.02):
    crops, rows = [], []
    for t in tiles:
        a = t[..., 3] > thr
        cs, rs = np.nonzero(a.any(0))[0], np.nonzero(a.any(1))[0]
        if not len(cs):
            continue
        crops.append(t[:, cs[0]:cs[-1] + 1])
        rows += [rs[0], rs[-1]]
    if not crops:
        return np.concatenate(tiles, axis=1)
    y0, y1 = max(min(rows) - margin, 0), min(max(rows) + margin + 1, tiles[0].shape[0])
    parts = [np.zeros((y1 - y0, margin, 4), np.float32)]
    for k, c in enumerate(crops):
        if k:
            parts.append(np.zeros((y1 - y0, gap, 4), np.float32))
        parts.append(c[y0:y1])
    parts.append(np.zeros((y1 - y0, margin, 4), np.float32))
    return np.concatenate(parts, axis=1)


sc = bpy.context.scene
cam = bpy.data.objects["Camera"]
sc.camera = cam
for o in bpy.data.objects:
    if "EyeStar" in o.name:
        o.hide_render = True
r = sc.render
r.engine = 'BLENDER_EEVEE'
r.resolution_x, r.resolution_y, r.resolution_percentage = 1100, 1300, 100
r.image_settings.file_format = 'PNG'
r.image_settings.color_mode = 'RGBA'
r.film_transparent = True
sc.view_settings.view_transform = 'Standard'
try:
    sc.eevee.taa_render_samples = 32
except Exception:
    pass
cam.data.type = 'PERSP'
cam.data.lens = 50
cam.data.sensor_fit = 'VERTICAL'
cam.data.sensor_height = 36.0 * 1300 / 1100
tgt = Vector((0, 0, 0.94))
views = [('front', Vector((0, -2.75, 1.0))), ('left', Vector((2.75, 0, 1.0))),
         ('right', Vector((-2.75, 0, 1.0))), ('back', Vector((0, 2.75, 1.0)))]
tiles = []
for k, loc in views:
    cam.location = loc
    cam.rotation_euler = (tgt - loc).to_track_quat('-Z', 'Y').to_euler()
    fp = OUT_PNG[:-4] + f'_{k}_tmp.png'
    r.filepath = fp
    bpy.ops.render.render(write_still=True)
    im = bpy.data.images.load(fp)
    a = np.empty(im.size[0] * im.size[1] * 4, np.float32)
    im.pixels.foreach_get(a)
    tiles.append(a.reshape(im.size[1], im.size[0], 4))
    bpy.data.images.remove(im)
    os.remove(fp)
s = pack_tiles(tiles)
img = bpy.data.images.new('turnaround', s.shape[1], s.shape[0], alpha=True)
img.pixels.foreach_set(s.ravel())
img.filepath_raw = OUT_PNG
img.file_format = 'PNG'
img.save()
log("RENDERED polished turnaround:", OUT_PNG)
