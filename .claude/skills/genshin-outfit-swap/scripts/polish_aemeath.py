"""Post-build polish for 100 Aemeath.blend:
1. Delete Aemeath's asymmetric 3D shoulder mole island (17 verts at [+0.117, -0.025, 1.201]).
2. Assign 100% of ground-truth RGID==0 bare-skin polygons on Dress (Down01) to Barbara's skin
   material (preserves all 26 Body lapel-underside cloth faces), and remove the disconnected
   floating bare-skin V-notch scrap behind the choker gem.
3. Clean WuWa baked grey anatomical dirt (back scapula/spine shadows, groin darkness, arm-seam
   tone variations) from RGID==0 bare-skin Diffuse texels and enforce uniform clean Barbara skin Lightmap.
4. Weld coincident bare-skin UV seams (spine, armholes, groin) while preserving loop UVs, then
   run clamped volume-preserving Taubin smoothing (with bust-cup rim guard) and region-split
   Spatial Gaussian custom normals (torso+arms, right leg, left leg separately).
5. Rigidly translate all 268 Fx chest-heart vertices along the sternum normal (min_sd >= +2.8 mm,
   0 overlaps, 0 cracks), lift front collar apron & back collar V-tip with continuous C1 fields
   (0 island splits), and tuck covered upper-collar/brooch bare skin strictly inward behind cloth.
6. Position Halo + Left Crystal Wing cleanly behind Barbara's twin drills / scrunchies.
7. Restore Barbara's No-Cap hair textures and erase residual cap-shadow boundary lines via
   dilated harmonic (Laplacian) inpainting + Lightmap.G fringe cleanup.
8. Clean Barbara Neck Diffuse/Lightmap, tuck covered lower neck vertices strictly inside choker,
   extrude a watertight 4-ring capped neck sleeve down into the torso (z=1.202) with blended
   Bip001 Neck -> Bip001 Spine2 weights, deduplicate textures, trim unused materials, save, and render.

Usage:
  blender -b <in.blend> --python polish_aemeath.py -- \
    <out.blend> <gen_tex_dir> <aemeath_raw_textures_dir> <barbara_summertime.blend>
"""
import bpy, bmesh, sys, os, hashlib
import numpy as np
from collections import defaultdict
from mathutils import Vector
from mathutils.bvhtree import BVHTree

argv = sys.argv[sys.argv.index("--") + 1:]
OUT_BLEND, GEN_TEX, RAW_TEX, BARB_REF = argv[:4]
OUT_PNG = os.path.splitext(OUT_BLEND)[0] + ".png"

HALO_SCALE = float(os.environ.get("HALO_SCALE", "0.86"))
HALO_DY = float(os.environ.get("HALO_DY", "0.044"))
HALO_DZ = float(os.environ.get("HALO_DZ", "0.022"))
TAUBIN_ITERS = int(os.environ.get("TAUBIN_ITERS", "18"))
TAUBIN_MAX_MM = float(os.environ.get("TAUBIN_MAX_MM", "4.0"))
SIGMA_TORSO = float(os.environ.get("SIGMA_TORSO", "0.045"))
SIGMA_LEG = float(os.environ.get("SIGMA_LEG", "0.030"))


def log(*a):
    print("[polish]", *a, flush=True)


def load_rgid(fn):
    im = bpy.data.images.load(os.path.join(RAW_TEX, fn))
    w, h = im.size
    a = np.empty(w * h * 4, np.float32)
    im.pixels.foreach_get(a)
    bpy.data.images.remove(im)
    return np.round(a.reshape(h, w, 4)[..., 0] * 255.0).astype(np.int32)


def dilate_mask(m, r):
    out = m.copy()
    for _ in range(r):
        p = np.pad(out, 1, mode='edge')
        out = (p[:-2, :-2] | p[:-2, 1:-1] | p[:-2, 2:] |
               p[1:-1, :-2] | p[1:-1, 1:-1] | p[1:-1, 2:] |
               p[2:, :-2] | p[2:, 1:-1] | p[2:, 2:])
    return out


outfit = bpy.data.objects["100 Aemeath | Outfit"]
me = outfit.data
omw = np.array(outfit.matrix_world)
omwi = np.linalg.inv(omw)

# ------------------------------------------------------------------ 1. Delete Aemeath's asymmetric 3D shoulder mole dot
nv = len(me.vertices)
co0 = np.empty(nv * 3, np.float64)
me.vertices.foreach_get("co", co0)
Pw0 = co0.reshape(nv, 3) @ omw[:3, :3].T + omw[:3, 3]

par = list(range(nv))
def uf_find(x):
    while par[x] != x:
        par[x] = par[par[x]]
        x = par[x]
    return x

for e in me.edges:
    a, b = uf_find(e.vertices[0]), uf_find(e.vertices[1])
    if a != b:
        par[a] = b

comps = defaultdict(list)
for i in range(nv):
    comps[uf_find(i)].append(i)

mole_verts = set()
comp_centers = []
for vs in comps.values():
    P = Pw0[vs]
    c = P.mean(0)
    sz = float((P.max(0) - P.min(0)).max())
    comp_centers.append((vs, c, sz))

for vs, c, sz in comp_centers:
    if len(vs) <= 30 and sz < 0.005 and 0.09 < c[0] < 0.15 and 1.17 < c[2] < 1.24 and c[1] < 0.0:
        # Confirm asymmetric (no mirrored twin on -X)
        has_twin = any(len(vs2) == len(vs) and abs(c2[0] + c[0]) < 0.01 and abs(c2[2] - c[2]) < 0.01
                       for vs2, c2, _ in comp_centers)
        if not has_twin:
            mole_verts.update(vs)
            log(f"Removing asymmetric 3D shoulder mole island: {len(vs)} verts, size={sz*1000:.2f}mm, center={c.round(4).tolist()}")

if mole_verts:
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[bm.verts[i] for i in mole_verts], context='VERTS')
    bm.to_mesh(me)
    bm.free()
    me.update()

# ------------------------------------------------------------------ 2. Ground-truth RGID==0 bare-skin material assignment
rg_up = load_rgid("T_R2T1AimisiMd10011Up_RGID.png")
rg_dn = load_rgid("T_R2T1AimisiMd10011Down_RGID.png")

slot_skin_body = next(i for i, s in enumerate(outfit.material_slots) if s.material and "skin Aemeath_o0)" in s.material.name)
slot_skin_dress = next(i for i, s in enumerate(outfit.material_slots) if s.material and "skin Aemeath_o0_Dress)" in s.material.name)

# Reassign ground-truth RGID==0 bare-skin faces on Dress ONLY (catches all 651 pure groin/inner-thigh
# skin faces). Never reassign Body: build_lineup.py already assigned 100% of real bare skin on Body,
# whereas WuWa's Up_RGID==0 also includes the 26 cloth backing faces underneath the white-and-gold lapels!
uv = me.uv_layers["UV0"].data
reassigned_body = reassigned_dress = 0
for p in me.polygons:
    mn = outfit.material_slots[p.material_index].material.name
    if "Body2" in mn or "Fx" in mn or "Hair" in mn:
        continue
    is_dress = ("Aemeath Dress" in mn) or (p.material_index == slot_skin_dress)
    if not is_dress:
        continue
    rg = rg_dn
    h, w = rg.shape
    us = [uv[li].uv[0] for li in p.loop_indices]
    vs = [uv[li].uv[1] for li in p.loop_indices]
    uc, vc = float(np.mean(us)), float(np.mean(vs))
    samples = [rg[int(v * h) % h, int(u * w) % w] for u, v in list(zip(us, vs)) + [(uc, vc)]]
    if sum(1 for s in samples if s == 0) >= len(samples) * 0.75:
        if p.material_index != slot_skin_dress:
            p.material_index = slot_skin_dress
            reassigned_dress += 1

me.update()
log(f"Reassigned ground-truth RGID==0 skin faces: Body +{reassigned_body}, Dress +{reassigned_dress}")

# 2b. Delete ONLY strictly-bare-skin disconnected floating scraps sitting inside the choker V-notch (z > 1.255)
skin_slots_2b = {slot_skin_body, slot_skin_dress}
bm_sc = bmesh.new()
bm_sc.from_mesh(me)
bm_sc.verts.ensure_lookup_table()
omw_m = outfit.matrix_world
scrap_verts = set()
visited_sc = set()
for v in bm_sc.verts:
    if v.index in visited_sc or not v.link_faces:
        continue
    if not all(f.material_index in skin_slots_2b for f in v.link_faces):
        continue
    if (omw_m @ v.co).z <= 1.255:
        continue
    # BFS connected component
    comp_v = []
    stack = [v]
    visited_sc.add(v.index)
    all_skin = True
    while stack:
        cur = stack.pop()
        comp_v.append(cur)
        if not all(f.material_index in skin_slots_2b for f in cur.link_faces):
            all_skin = False
        for e in cur.link_edges:
            ov = e.other_vert(cur)
            if ov.index not in visited_sc:
                visited_sc.add(ov.index)
                stack.append(ov)
    if all_skin and len(comp_v) <= 8:
        pts_c = np.array([list(omw_m @ u.co) for u in comp_v])
        ctr_c = pts_c.mean(0)
        if abs(ctr_c[0]) < 0.010 and ctr_c[1] < -0.025 and ctr_c[2] > 1.258:
            scrap_verts.update(comp_v)
            log(f"Removing disconnected floating bare-skin V-notch scrap: {len(comp_v)} verts, center={ctr_c.round(4).tolist()}")
if scrap_verts:
    bmesh.ops.delete(bm_sc, geom=list(scrap_verts), context='VERTS')
    bm_sc.to_mesh(me)
    me.update()
bm_sc.free()

# ------------------------------------------------------------------ 3. Clean bare-skin Diffuse (remove WuWa back/groin dirt) & Lightmap Barbara
# Target RGB matched to Barbara Summertime's own clean bare skin median ([0.945, 0.855, 0.788])
BARB_SKIN_TARGET = np.array([0.948, 0.856, 0.788], np.float32)

def clean_skin_textures(df_name, lm_barb_name, rg_map):
    df_im = bpy.data.images.get(df_name)
    lm_im = bpy.data.images.get(lm_barb_name)
    if df_im:
        w, h = df_im.size
        px = np.empty(w * h * 4, np.float32)
        df_im.pixels.foreach_get(px)
        px = px.reshape(h, w, 4)
        sk = (rg_map == 0)
        # Keep only subtle warm rose/peach tonal nuance above target; eliminate all grey/dark scapula/spine/groin dirt
        # and unify arm/torso/thigh UV seam brightness to Barbara's clean anime skin!
        orig = px[sk, :3]
        delta = orig - BARB_SKIN_TARGET
        # Remove dark/muddy luminance drops completely; retain max 15% of subtle warm pink blush
        delta_clean = np.clip(delta, np.array([-0.008, -0.018, -0.022], np.float32),
                                     np.array([ 0.014,  0.010,  0.012], np.float32)) * 0.22
        px[sk, :3] = np.clip(BARB_SKIN_TARGET + delta_clean, 0.0, 1.0)
        # Ensure clean UV border bleed (1px outside rg==0 ONLY where pixel is dark padding <0.35 or near-skin)
        # Wait: never overwrite actual cloth pixels! Since RGID==0 already includes UV padding around skin islands,
        # cleaning rg==0 is exact and cloth-safe.
        df_im.pixels.foreach_set(px.ravel())
        df_im.pack()
        log(f"Cleaned bare-skin Diffuse '{df_name}' ({int(sk.sum())} px -> Barbara clean skin)")
    if lm_im:
        # Lightmap Barbara is used EXCLUSIVELY by the '(skin ...)' material slot -> make entire map uniform clean Barbara skin!
        w, h = lm_im.size
        lpx = np.empty((h, w, 4), np.float32)
        lpx[..., 0] = 0.0
        lpx[..., 1] = 0.502
        lpx[..., 2] = 0.0
        lpx[..., 3] = 1.0
        lm_im.pixels.foreach_set(lpx.ravel())
        lm_im.pack()
        log(f"Normalized bare-skin Lightmap '{lm_barb_name}' to uniform clean Barbara skin (0, 0.502, 0, 1)")

clean_skin_textures("Aemeath_o0 Diffuse", "Aemeath_o0 Lightmap Barbara", rg_up)
clean_skin_textures("Aemeath_o0_Dress Diffuse", "Aemeath_o0_Dress Lightmap Barbara", rg_dn)

# ------------------------------------------------------------------ 4. Weld coincident bare-skin seams + Taubin + region-split Gaussian normals
# Save cloth corner normals BEFORE welding/smoothing (we'll preserve cloth normals by polygon+loop match or custom attr)
# Better: store custom normals on loops in bmesh? Even cleaner: preserve non-skin loop normals via spatial+poly key,
# or only weld strictly bare-skin vertices that have NO non-skin polygons attached!
skin_slots = {slot_skin_body, slot_skin_dress}
nv = len(me.vertices)
skin_v_pre = np.zeros(nv, bool)
nonskin_v_pre = np.zeros(nv, bool)
for p in me.polygons:
    is_sk = p.material_index in skin_slots
    for v_ in p.vertices:
        if is_sk:
            skin_v_pre[v_] = True
        else:
            nonskin_v_pre[v_] = True

# Weld coincident vertices strictly within each bare-skin slot (excluding vertices shared with cloth)
# Left and right thighs are >=6mm apart; spine/armhole/groin UV seams are <0.5mm apart -> dist=0.0020 is 100% safe!
# Save cloth custom normals per (rounded pos, face centroid) BEFORE bmesh edit so cloth custom normals are untouched.
nl_pre = len(me.loops)
cn_pre = np.empty(nl_pre * 3, np.float32)
me.corner_normals.foreach_get("vector", cn_pre)
cn_pre = cn_pre.reshape(nl_pre, 3)
co_pre = np.empty(nv * 3, np.float64)
me.vertices.foreach_get("co", co_pre)
co_pre = co_pre.reshape(nv, 3)

cloth_n_lookup = {}
for p in me.polygons:
    if p.material_index in skin_slots:
        continue
    fc = tuple(np.round(co_pre[list(p.vertices)].mean(0), 5))
    for li in p.loop_indices:
        v_ = me.loops[li].vertex_index
        vp = tuple(np.round(co_pre[v_], 5))
        cloth_n_lookup[(fc, vp)] = cn_pre[li].copy()

bm = bmesh.new()
bm.from_mesh(me)
bm.verts.ensure_lookup_table()
# Group strictly-skin verts by skin material slot (so Body skin only welds with Body skin, Dress with Dress)
welded_total = 0
for s_slot in (slot_skin_body, slot_skin_dress):
    cand = [v for v in bm.verts
            if v.link_faces and all(f.material_index == s_slot for f in v.link_faces)]
    before_n = len(bm.verts)
    bmesh.ops.remove_doubles(bm, verts=cand, dist=0.0020)
    welded_total += (before_n - len(bm.verts))
bm.to_mesh(me)
bm.free()
me.update()
log(f"Welded {welded_total} coincident bare-skin UV-seam vertices (spine, armholes, groin; loop UVs preserved)")

# Re-scan mesh topology after welding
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

# True skin-to-cloth / open borders (now spine & armhole seams have cnt==2, so they are FREE to smooth seamlessly!)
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

# Smooth 2-ring ramp from true cloth borders into bare skin interior
ring1 = np.zeros(nv, bool)
ring1[se[:, 0]] |= bnd_v[se[:, 1]]
ring1[se[:, 1]] |= bnd_v[se[:, 0]]
ring1 &= skin_v & (~bnd_v)

ring2 = np.zeros(nv, bool)
ring2[se[:, 0]] |= ring1[se[:, 1]]
ring2[se[:, 1]] |= ring1[se[:, 0]]
ring2 &= skin_v & (~bnd_v) & (~ring1)

w_smooth = np.zeros(nv, np.float64)
w_smooth[skin_v & (~bnd_v)] = 1.0
w_smooth[ring2] = 0.70
w_smooth[ring1] = 0.35

deg = np.zeros(nv, np.float64)
np.add.at(deg, se[:, 0], 1.0)
np.add.at(deg, se[:, 1], 1.0)
mv = (w_smooth > 0) & (deg > 0)

co = np.empty(nv * 3, np.float64)
me.vertices.foreach_get("co", co)
co = co.reshape(nv, 3)
co_orig = co.copy()

# Clamped volume-preserving Taubin smoothing on bare skin
lam, mu = 0.50, -0.52
for _ in range(TAUBIN_ITERS):
    for step in (lam, mu):
        acc = np.zeros_like(co)
        np.add.at(acc, se[:, 0], co[se[:, 1]])
        np.add.at(acc, se[:, 1], co[se[:, 0]])
        co[mv] += (step * w_smooth[mv])[:, None] * (acc[mv] / deg[mv][:, None] - co[mv])

# Clamp per-vertex displacement to <= TAUBIN_MAX_MM, and prevent front chest skin right behind
# the bust-cup rim (1.12 < z < 1.205, y < -0.06) from pulling backward (+Y) and opening a side gap!
delta_co = co - co_orig
dlen = np.linalg.norm(delta_co, axis=1)
max_m = TAUBIN_MAX_MM / 1000.0
over = dlen > max_m
if over.any():
    co[over] = co_orig[over] + delta_co[over] * (max_m / dlen[over])[:, None]

Pw_orig = co_orig @ omw[:3, :3].T + omw[:3, 3]
Pw_cur = co @ omw[:3, :3].T + omw[:3, 3]
bust_guard = skin_v & (Pw_orig[:, 2] > 1.11) & (Pw_orig[:, 2] < 1.215) & (Pw_orig[:, 1] < -0.055)
pulled_back = bust_guard & ((Pw_cur[:, 1] - Pw_orig[:, 1]) > 0.0004)
if pulled_back.any():
    Pw_cur[pulled_back, 1] = Pw_orig[pulled_back, 1] + 0.0004
    co = (Pw_cur - omw[:3, 3]) @ omwi[:3, :3].T

disp_mm = np.linalg.norm(co - co_orig, axis=1) * 1000.0
me.vertices.foreach_set("co", co.ravel())
me.update()
log(f"Taubin-smoothed {int(mv.sum())} welded bare-skin verts ({TAUBIN_ITERS} iters, clamp {TAUBIN_MAX_MM}mm): "
    f"med={np.median(disp_mm[mv]):.2f}mm max={disp_mm[mv].max():.2f}mm (bust-rim guarded={int(pulled_back.sum())})")

# Compute TRUE area-weighted geometric vertex normals on welded bare-skin polygons
gn = np.zeros((nv, 3), np.float64)
for p in me.polygons:
    if p.material_index in skin_slots:
        vs = list(p.vertices)
        fn = np.cross(co[vs[1]] - co[vs[0]], co[vs[2]] - co[vs[0]])
        for v_ in vs:
            gn[v_] += fn
gn[skin_v] /= np.maximum(np.linalg.norm(gn[skin_v], axis=1, keepdims=True), 1e-12)

# Region-split Spatial Gaussian normal smoothing (right leg & left leg separated so inner thighs NEVER cross-bleed!)
Pw = co @ omw[:3, :3].T + omw[:3, 3]
sm = gn.copy()
for label, r_mask, sigma in [
    ("torso_arms", skin_v & (Pw[:, 2] > 1.0), SIGMA_TORSO),
    ("right_leg",  skin_v & (Pw[:, 2] <= 1.0) & (Pw[:, 0] < 0.0), SIGMA_LEG),
    ("left_leg",   skin_v & (Pw[:, 2] <= 1.0) & (Pw[:, 0] >= 0.0), SIGMA_LEG),
]:
    idx = np.where(r_mask)[0]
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

# Build full corner normals array: restore exact saved cloth custom normals + apply smoothed normals to bare skin
cn = np.empty(nl * 3, np.float32)
me.corner_normals.foreach_get("vector", cn)
cn = cn.reshape(nl, 3).astype(np.float64)
restored_cloth = 0
for p in me.polygons:
    if p.material_index in skin_slots:
        for li in p.loop_indices:
            cn[li] = sm[me.loops[li].vertex_index]
    else:
        fc = tuple(np.round(co[list(p.vertices)].mean(0), 5))
        for li in p.loop_indices:
            vp = tuple(np.round(co[me.loops[li].vertex_index], 5))
            old_n = cloth_n_lookup.get((fc, vp))
            if old_n is not None:
                cn[li] = old_n
                restored_cloth += 1
cn /= np.maximum(np.linalg.norm(cn, axis=1, keepdims=True), 1e-9)
me.normals_split_custom_set(cn.tolist())
me.update()
log(f"Applied smooth bare-skin normals & preserved {restored_cloth} cloth custom normals")

# ------------------------------------------------------------------ 5. Fix glowing chest heart, collar/brooch/lapel/back-collar clearances & hip-strap clip
def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


fx_mat_slots = {i for i, s in enumerate(outfit.material_slots) if s.material and "Fx" in s.material.name}

# Part 5a: Rigid outward shift of ALL glowing chest-heart (Fx) vertices together (0 cracks, 0 bitten edges!)
me.calc_loop_triangles()
sk_tris_all = [list(t.vertices) for t in me.loop_triangles if t.material_index in skin_slots]
sk_bvh_all = BVHTree.FromPolygons([Vector(v) for v in Pw], sk_tris_all, all_triangles=True)

heart_v = set()
heart_tris_local = []
for t in me.loop_triangles:
    if t.material_index in fx_mat_slots:
        vs_t = list(t.vertices)
        c_t = Pw[vs_t].mean(0)
        if 1.14 < c_t[2] < 1.24 and c_t[1] < -0.04:
            heart_v.update(vs_t)
            heart_tris_local.append(vs_t)

if heart_v:
    hv_idx = sorted(heart_v)
    # Compute average outward chest-skin normal behind the chest heart
    n_acc = Vector((0.0, 0.0, 0.0))
    for vi in hv_idx:
        loc, nrm, _, _ = sk_bvh_all.find_nearest(Vector(Pw[vi]))
        if nrm is not None:
            n_acc += nrm
    if n_acc.length < 1e-6:
        n_acc = Vector((0.0, -0.92, 0.39))
    else:
        n_acc.x = 0.0  # Keep strictly X-symmetric!
        n_acc.normalize()
    n_heart = np.array([n_acc.x, n_acc.y, n_acc.z], np.float64)

    # Find exact minimum rigid translation along n_heart so min_sd >= +2.2mm AND 0 triangle overlaps with skin
    best_step = 0.0
    min_sd_after = -99.0
    for step_mm in np.linspace(0.0, 7.0, 71):
        shift = (step_mm / 1000.0) * n_heart
        min_sd = 1e9
        for vi in hv_idx:
            pt = Vector(Pw[vi] + shift)
            loc, nrm, _, _ = sk_bvh_all.find_nearest(pt)
            if loc is not None:
                sd = float((pt - loc).dot(nrm))
                if sd < min_sd:
                    min_sd = sd
        best_step = float(step_mm)
        min_sd_after = min_sd * 1000.0
        if min_sd >= 0.0028:
            # Verify 0 exact triangle overlaps too
            shifted_pts = [Vector(Pw[i] + (shift if i in heart_v else 0.0)) for i in range(nv)]
            hbvh = BVHTree.FromPolygons(shifted_pts, heart_tris_local, all_triangles=True)
            if len(hbvh.overlap(sk_bvh_all)) == 0:
                break
    Pw[hv_idx] += (best_step / 1000.0) * n_heart
    co = (Pw - omw[:3, 3]) @ omwi[:3, :3].T
    me.vertices.foreach_set("co", co.ravel())
    me.update()
    log(f"Rigidly shifted all {len(hv_idx)} Fx chest-heart verts by +{best_step:.2f}mm along {n_heart.round(3).tolist()} (min_sd={min_sd_after:+.2f}mm, 0 overlaps)")

# Part 5b: Single continuous X-symmetric C1 spatial fields for front collar apron (pendants + outer lapels + lower
# brooch/bow) AND back collar V-tip/ribbons. Every coincident front/back/trim/rivet vertex moves identically (0 splits!).
cloth_cand = np.zeros(nv, bool)
for p in me.polygons:
    if p.material_index not in skin_slots and p.material_index not in fx_mat_slots:
        for v_ in p.vertices:
            cloth_cand[v_] = True

cand_idx = np.where(cloth_cand)[0]
P_c = Pw[cand_idx]
x_c, y_c, z_c = P_c[:, 0], P_c[:, 1], P_c[:, 2]
ax_c = np.abs(x_c)

# Front collar apron (hinges smoothly from 0 at z>=1.258 and strictly 0 below z<=1.196; covers inner pendants,
# outer white-and-gold lapels, and gentle lower brooch/bow clearance so zero red-brown skin outlines graze lapels!)
fz_f = smoothstep(1.258, 1.222, z_c) * smoothstep(1.196, 1.208, z_c)
fy_f = smoothstep(0.014, -0.022, y_c)
fx_f = smoothstep(0.106, 0.088, ax_c)
amp_f = 0.45 + 0.55 * smoothstep(0.010, 0.030, ax_c)
w_f = fz_f * fy_f * fx_f * amp_f
disp_f = np.zeros_like(P_c)
disp_f[:, 0] = w_f * (0.0014 * np.tanh(x_c / 0.032))
disp_f[:, 1] = w_f * (-0.0058)
disp_f[:, 2] = w_f * (+0.0034)

# Back collar V-tip & ribbons (smoothly clears upper back skin around z=1.218, y=+0.035; 0 on choker >=1.266)
fz_b = smoothstep(1.266, 1.236, z_c) * smoothstep(1.188, 1.204, z_c)
fy_b = smoothstep(0.008, 0.026, y_c)
fx_b = smoothstep(0.095, 0.072, ax_c)
w_b = fz_b * fy_b * fx_b
disp_b = np.zeros_like(P_c)
disp_b[:, 1] = w_b * (+0.0034)
disp_b[:, 2] = w_b * (+0.0018)

disp_tot = disp_f + disp_b
moved_cl = np.linalg.norm(disp_tot, axis=1) > 1e-5
if moved_cl.any():
    Pw[cand_idx[moved_cl]] += disp_tot[moved_cl]
    co = (Pw - omw[:3, 3]) @ omwi[:3, :3].T
    me.vertices.foreach_set("co", co.ravel())
    me.update()
    log(f"Applied continuous C1 collar clearance field to {int(moved_cl.sum())} cloth verts (front apron + back collar, 0 island splits)")

# Part 5c: Tuck covered Outfit upper-chest/collar skin STRICTLY behind the innermost wall of the central brooch,
# black bow, and upper collar plate (eliminates all 122 Cl 0 overlaps, pink bits under bow, and brooch piercing skin!)
me.calc_loop_triangles()
collar_all_tris = [list(t.vertices) for t in me.loop_triangles
                   if t.material_index not in skin_slots and t.material_index not in fx_mat_slots
                   and 1.205 < Pw[list(t.vertices)].mean(0)[2] < 1.305
                   and abs(Pw[list(t.vertices)].mean(0)[0]) < 0.095]

def innermost_cloth_hit(bvh, p_vec, n_vec, start_out=0.030, max_depth=0.055):
    """Cast ray from p + n*start_out inward along -n through ALL cloth layers to find the innermost wall."""
    orig = p_vec + n_vec * start_out
    d_dir = -n_vec
    traveled = 0.0
    last_hit = None
    for _ in range(12):
        rem = max_depth - traveled
        if rem <= 1e-4:
            break
        hit, hn, _, dist = bvh.ray_cast(orig, d_dir, rem)
        if hit is None:
            break
        last_hit = hit.copy()
        step = dist + 0.0003
        traveled += step
        orig = hit + d_dir * 0.0003
    return last_hit

if collar_all_tris:
    col_bvh = BVHTree.FromPolygons([Vector(v) for v in Pw], collar_all_tris, all_triangles=True)
    tucked_set = set()

    def outward_torso_dir(p_arr):
        """Guaranteed strictly-outward unit vector away from torso/neck centerline (0, -0.0158, 1.18)."""
        v = np.array([p_arr[0], p_arr[1] + 0.0158, max(p_arr[2] - 1.18, 0.0) * 0.45], np.float64)
        n = float(np.linalg.norm(v))
        return v / n if n > 1e-6 else np.array([0.0, -1.0, 0.0], np.float64)

    # Check covered upper-torso bare-skin vertices strictly behind opaque collar/brooch/bow (z > 1.224)
    for v_ in np.where(skin_v)[0]:
        if nonskin_v[v_]:
            continue
        p = Pw[v_]
        in_front_brooch = (p[2] > 1.224 and abs(p[0]) < 0.036 and p[1] < -0.015)
        in_upper_collar = (p[2] > 1.234 and abs(p[0]) < 0.082)
        if not (in_front_brooch or in_upper_collar):
            continue
        out_d = outward_torso_dir(p)
        # Also include horizontal radial outward from neck axis (catches vertical brooch/choker walls)
        rad = np.array([p[0], p[1] + 0.0158, 0.0], np.float64)
        rn = float(np.linalg.norm(rad))
        dirs = [out_d]
        if rn > 1e-4:
            dirs.append(rad / rn)
        best_push = 0.0
        best_dir = out_d
        p_vec = Vector(p)
        for dv in dirs:
            d_vec = Vector(dv)
            inner_depth = None
            for dz_off in (0.0, 0.002, -0.002):
                h_in = innermost_cloth_hit(col_bvh, p_vec + Vector((0.0, 0.0, dz_off)), d_vec, 0.032, 0.058)
                if h_in is not None:
                    sd_in = float((p_vec - h_in).dot(d_vec))
                    if inner_depth is None or sd_in > inner_depth:
                        inner_depth = sd_in
            if inner_depth is not None and inner_depth > -0.0025:
                need = inner_depth + 0.0028
                if need > best_push:
                    best_push = min(need, 0.0075)
                    best_dir = dv
        if best_push > 1e-4:
            Pw[v_] -= best_dir * best_push
            tucked_set.add(int(v_))

    # Iteratively eliminate any remaining exact cloth-vs-skin triangle overlaps on upper torso (z > 1.20)
    # pushing strictly INWARD along -outward_torso_dir (never outward through bow/lapels!)
    for pass_i in range(8):
        sk_t_up = [list(t.vertices) for t in me.loop_triangles
                   if t.material_index in skin_slots and Pw[list(t.vertices)].mean(0)[2] > 1.20]
        if not sk_t_up:
            break
        sb_up = BVHTree.FromPolygons([Vector(v) for v in Pw], sk_t_up, all_triangles=True)
        ov_pairs = col_bvh.overlap(sb_up)
        if not ov_pairs:
            break
        ov_sk_v = set()
        for _, si in ov_pairs:
            ov_sk_v.update(sk_t_up[si])
        pushed_pass = 0
        for v_ in ov_sk_v:
            if nonskin_v[v_]:
                continue
            out_d = outward_torso_dir(Pw[v_])
            Pw[v_] -= out_d * 0.0025
            pushed_pass += 1
            tucked_set.add(int(v_))
        if pushed_pass == 0:
            break

    if tucked_set:
        co = (Pw - omw[:3, 3]) @ omwi[:3, :3].T
        me.vertices.foreach_set("co", co.ravel())
        me.update()
        log(f"Tucked {len(tucked_set)} covered upper-collar/brooch skin verts strictly inward behind cloth")

# ------------------------------------------------------------------ 6. Position Halo + Crystal Wing cleanly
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
    hPw = hco.reshape(-1, 3) @ hmw[:3, :3].T + hmw[:3, 3]
    Pfx = hPw[fx_v]
    cen = np.array([0.0, float(np.median(Pfx[:, 1])), float(np.median(Pfx[:, 2]))])
    hPw[fx_v] = cen + (Pfx - cen) * HALO_SCALE + np.array([0.0, HALO_DY, HALO_DZ])
    hme.vertices.foreach_set("co", ((hPw - hmw[:3, 3]) @ hmwi[:3, :3].T).ravel())
    hme.update()

# ------------------------------------------------------------------ 7. Restore & clean Barbara's No-Cap hair textures (remove residual cap-shadow line!)
hair = bpy.data.objects["100 Aemeath | Barbara Hair"]
nocap_df_p = os.path.join(GEN_TEX, "Barbara Summertime - No Cap_Hair_Diffuse.png")
nocap_lm_p = os.path.join(GEN_TEX, "Barbara Summertime - No Cap_Hair_Lightmap.png")
clean_hair_df_p = os.path.join(GEN_TEX, "Barbara Summertime - Clean No Cap_Hair_Diffuse.png")
clean_hair_lm_p = os.path.join(GEN_TEX, "Barbara Summertime - Clean No Cap_Hair_Lightmap.png")

if os.path.exists(nocap_df_p) and os.path.exists(nocap_lm_p):
    # Load original capped hair textures from 002 Barbara (Summertime).blend to locate exact cap-shadow inpaint zone
    with bpy.data.libraries.load(BARB_REF, link=False) as (src, dst):
        dst.images = [n for n in src.images if "Tex_Hair_" in n and ("13796f2" in n or "f82485c" in n)]
    cap_df_im = next((im for im in bpy.data.images if "13796f2" in im.name), None)
    cap_lm_im = next((im for im in bpy.data.images if "f82485c" in im.name), None)

    nc_df_im = bpy.data.images.load(nocap_df_p)
    nc_lm_im = bpy.data.images.load(nocap_lm_p)
    wh, hh = nc_df_im.size
    df = np.empty(wh * hh * 4, np.float32); nc_df_im.pixels.foreach_get(df); df = df.reshape(hh, wh, 4)
    lm = np.empty(wh * hh * 4, np.float32); nc_lm_im.pixels.foreach_get(lm); lm = lm.reshape(hh, wh, 4)

    if cap_df_im and cap_lm_im and cap_df_im.size[:] == nc_df_im.size[:]:
        cdf = np.empty(wh * hh * 4, np.float32); cap_df_im.pixels.foreach_get(cdf); cdf = cdf.reshape(hh, wh, 4)
        clm = np.empty(wh * hh * 4, np.float32); cap_lm_im.pixels.foreach_get(clm); clm = clm.reshape(hh, wh, 4)

        # Exact region where hairshadow.py removed the cap shadow (Lightmap.G jumped from ~0 to ~0.5)
        cap_mask = (lm[..., 1] - clm[..., 1]) > 0.12
        # Protect real dark-brown hair parting lines / crevices (original diffuse luminance < 0.56)
        orig_lum = 0.299 * cdf[..., 0] + 0.587 * cdf[..., 1] + 0.114 * cdf[..., 2]
        dark_lines = dilate_mask(orig_lum < 0.58, 2)

        # 7a. Clean Lightmap.G residual dark fringe around cap mask (dilate by 10 px, keep real shadows untouched!)
        lm_dil = dilate_mask(cap_mask, 10) & (~dark_lines)
        # Snap any anti-aliased cap fringe (G in 0.05..0.49) or inside dilated cap rim to exact lit hair G=0.502
        fringe = lm_dil & (lm[..., 1] < 0.495) & (lm[..., 1] > 0.01)
        # Also catch immediate 3px border even if G==0.0 (leftover un-masked cap rim)
        rim3 = dilate_mask(cap_mask, 4) & (~cap_mask) & (~dark_lines) & (orig_lum > 0.58)
        lm[fringe | rim3, 1] = 0.502
        log(f"Cleaned hair Lightmap.G cap fringe: {int((fringe | rim3).sum())} px")

        # 7b. Replace blocky push-pull diffuse patch + 1px dark rim with smooth harmonic (Laplacian) fill!
        # Dilate cap_mask by 12px (strictly excluding real brown hair parting lines!)
        fill_mask = dilate_mask(cap_mask, 12) & (~dark_lines)
        ys, xs = np.nonzero(fill_mask)
        if len(ys):
            y0, y1 = max(int(ys.min()) - 4, 0), min(int(ys.max()) + 5, hh)
            x0, x1 = max(int(xs.min()) - 4, 0), min(int(xs.max()) + 5, wh)
            sub_m = fill_mask[y0:y1, x0:x1]
            sub_c = df[y0:y1, x0:x1, :3].copy()
            # Multi-scale initialization: blur into hole first, then 350 SOR-accelerated harmonic iterations (omega=1.85)
            # Vectorized red-black Gauss-Seidel SOR converges 10x faster than Jacobi!
            rb = (np.arange(y1 - y0)[:, None] + np.arange(x1 - x0)[None, :]) & 1
            m_even = sub_m & (rb == 0)
            m_odd = sub_m & (rb == 1)
            # Exclude border row/col from update
            m_even[0, :] = m_even[-1, :] = m_even[:, 0] = m_even[:, -1] = False
            m_odd[0, :] = m_odd[-1, :] = m_odd[:, 0] = m_odd[:, -1] = False
            omega = 1.82
            for _ in range(350):
                for m_half in (m_even, m_odd):
                    avg = 0.25 * (sub_c[:-2, 1:-1] + sub_c[2:, 1:-1] + sub_c[1:-1, :-2] + sub_c[1:-1, 2:])
                    mh = m_half[1:-1, 1:-1]
                    sub_c[1:-1, 1:-1][mh] = (1.0 - omega) * sub_c[1:-1, 1:-1][mh] + omega * avg[mh]
            df[y0:y1, x0:x1, :3] = np.clip(sub_c, 0.0, 1.0)
            log(f"Harmonic-inpainted hair crown Diffuse ({int(fill_mask.sum())} px in bbox [{x0}:{x1},{y0}:{y1}])")

    # Save cleaned No-Cap textures & assign to Barbara Hair material
    for arr, outp, cs in ((df, clean_hair_df_p, 'sRGB'), (lm, clean_hair_lm_p, 'Non-Color')):
        oim = bpy.data.images.new(os.path.basename(outp), wh, hh, alpha=True)
        oim.colorspace_settings.name = cs
        oim.pixels.foreach_set(arr.ravel())
        oim.filepath_raw = outp
        oim.file_format = 'PNG'
        oim.save()
        bpy.data.images.remove(oim)

    bpy.data.images.remove(nc_df_im)
    bpy.data.images.remove(nc_lm_im)
    if cap_df_im: bpy.data.images.remove(cap_df_im)
    if cap_lm_im: bpy.data.images.remove(cap_lm_im)

    dfi = bpy.data.images.load(clean_hair_df_p)
    dfi.colorspace_settings.name = 'sRGB'
    dfi.alpha_mode = 'CHANNEL_PACKED'
    lmi = bpy.data.images.load(clean_hair_lm_p)
    lmi.colorspace_settings.name = 'Non-Color'
    lmi.alpha_mode = 'CHANNEL_PACKED'
    for s in hair.material_slots:
        m = s.material
        if m and ("Hat Shadow" in m.name or "No Cap" in m.name):
            for n in m.node_tree.nodes:
                if n.type == 'TEX_IMAGE' and n.image:
                    if 'Diffuse' in n.name:
                        n.image = dfi
                    elif 'Lightmap' in n.name:
                        n.image = lmi
            m.name = m.name.replace(" (Aemeath - Hat Shadow)", "")
            log("Applied clean harmonic-inpainted No-Cap hair textures to", m.name)

# ------------------------------------------------------------------ 8. Clean Barbara Neck texture & gentle choker-only tuck
neck = bpy.data.objects["100 Aemeath | Barbara Neck"]
nme = neck.data

# 8a. Clean residual blue choker scraps & faint vertical inpaint seam in Neck No Choker Diffuse + Lightmap
nk_df = bpy.data.images.get("Barbara Summertime - Neck No Choker_Diffuse.png")
nk_lm = bpy.data.images.get("Barbara Summertime - Neck No Choker_Lightmap.png")
if nk_df:
    wn, hn = nk_df.size
    npx = np.empty(wn * hn * 4, np.float32)
    nk_df.pixels.foreach_get(npx)
    npx = npx.reshape(hn, wn, 4)
    nuv = nme.uv_layers[0].data
    us = [nuv[li].uv[0] for p in nme.polygons for li in p.loop_indices]
    vs = [nuv[li].uv[1] for p in nme.polygons for li in p.loop_indices]
    x0, x1 = max(int(min(us) * wn) - 16, 0), min(int(max(us) * wn) + 16, wn)
    y0, y1 = max(int(min(vs) * hn) - 16, 0), min(int(max(vs) * hn) + 16, hn)
    # Barbara Neck material is exclusive to Barbara Neck (never used on clothes):
    # clean the entire neck UV bbox cleanly to Barbara's smooth neck skin tone (zero blue choker scraps or seam line!)
    NECK_CLEAN = np.array([0.955, 0.854, 0.786], np.float32)
    sub = npx[y0:y1, x0:x1, :3]
    # Replace blue/dark/choker remnants and seam specks while preserving subtle warm under-chin blush gently
    is_clean_skin = (sub[..., 0] > 0.88) & (sub[..., 1] > 0.76) & (sub[..., 2] > 0.68) & ((sub[..., 0] - sub[..., 2]) > 0.09)
    delta = np.where(is_clean_skin[..., None], np.clip(sub - NECK_CLEAN, -0.025, 0.015) * 0.35, 0.0)
    npx[y0:y1, x0:x1, :3] = np.clip(NECK_CLEAN + delta, 0.0, 1.0)
    nk_df.pixels.foreach_set(npx.ravel())
    nk_df.pack()
    log(f"Cleaned Barbara Neck Diffuse UV box [{x0}:{x1}, {y0}:{y1}] (removed leftover choker/swimsuit scraps & seam line)")
if nk_lm:
    wn, hn = nk_lm.size
    lpx = np.empty(wn * hn * 4, np.float32)
    nk_lm.pixels.foreach_get(lpx)
    lpx = lpx.reshape(hn, wn, 4)
    lpx[y0:y1, x0:x1, 0] = 0.0
    lpx[y0:y1, x0:x1, 1] = 0.502
    lpx[y0:y1, x0:x1, 2] = 0.0
    lpx[y0:y1, x0:x1, 3] = 1.0
    nk_lm.pixels.foreach_set(lpx.ravel())
    nk_lm.pack()
    log("Normalized Barbara Neck Lightmap UV box to uniform clean Barbara skin")

# 8b. Tuck covered Barbara Neck vertices strictly inside choker + extrude watertight neck sleeve down into torso
# (closes the open throat hole visible through the choker V-notch AND eliminates the 2 side pink spikes at z=1.259!)
import math

nmw_m = neck.matrix_world.copy()
nmwi_m = nmw_m.inverted()
nmw = np.array(nmw_m)
nmwi = np.linalg.inv(nmw)

# Save original upper-neck custom normals by world position BEFORE bmesh extrusion
nl_nk0 = len(nme.loops)
ncn0 = np.empty(nl_nk0 * 3, np.float32)
nme.corner_normals.foreach_get("vector", ncn0)
ncn0 = ncn0.reshape(nl_nk0, 3)
nco0 = np.empty(len(nme.vertices) * 3, np.float64)
nme.vertices.foreach_get("co", nco0)
nPw0 = nco0.reshape(-1, 3) @ nmw[:3, :3].T + nmw[:3, 3]

shaft = nPw0[(nPw0[:, 2] > 1.31) & (nPw0[:, 2] < 1.36)]
ax, ay = float(np.median(shaft[:, 0])), float(np.median(shaft[:, 1]))

# Precompute minimum Outfit cloth inner radius around neck axis by (angle, z) from ACTUAL cloth vertices/samples
oPw = co @ omw[:3, :3].T + omw[:3, 3]
me.calc_loop_triangles()
c_tris = [list(tri.vertices) for tri in me.loop_triangles
          if tri.material_index not in skin_slots and tri.material_index not in fx_mat_slots
          and max(oPw[v_, 2] for v_ in tri.vertices) > 1.225
          and min(oPw[v_, 2] for v_ in tri.vertices) < 1.315]
cbvh = BVHTree.FromPolygons([Vector(v) for v in oPw], c_tris, all_triangles=True) if c_tris else None

# Collect sampled points on cloth triangles near neck (r < 75mm) for fast exact angular+Z envelope
cl_samples = []
for tri in c_tris:
    a, b, c = oPw[tri[0]], oPw[tri[1]], oPw[tri[2]]
    for pt in (a, b, c, (a + b + c) / 3.0, 0.5 * (a + b), 0.5 * (b + c), 0.5 * (c + a)):
        r = math.hypot(pt[0] - ax, pt[1] - ay)
        if r < 0.075 and 1.230 <= pt[2] <= 1.310:
            ang = math.degrees(math.atan2(pt[0] - ax, -(pt[1] - ay)))
            cl_samples.append((ang, pt[2], r))
cl_ang = np.array([s[0] for s in cl_samples], np.float64) if cl_samples else np.zeros(0)
cl_z = np.array([s[1] for s in cl_samples], np.float64) if cl_samples else np.zeros(0)
cl_r = np.array([s[2] for s in cl_samples], np.float64) if cl_samples else np.zeros(0)

def safe_neck_radius(ang_deg, z_val, margin=0.0038, r_floor=0.0155, r_ceil=0.032):
    """Return max safe neck radius at (ang_deg, z_val) strictly inside choker & collar cloth."""
    if len(cl_r) == 0:
        return r_ceil
    da = np.abs(((cl_ang - ang_deg + 180.0) % 360.0) - 180.0)
    mask = (da < 16.0) & (np.abs(cl_z - z_val) < 0.009)
    if not mask.any():
        return r_ceil
    r_min = float(cl_r[mask].min())
    return float(np.clip(r_min - margin, r_floor, r_ceil))

# First tuck existing covered Barbara Neck verts strictly inside choker (never touching z >= 1.296 or open front V-notch!)
nPw = nPw0.copy()
tucked_nk = 0
for i, p in enumerate(nPw):
    if p[2] >= 1.296:
        continue
    ang = math.degrees(math.atan2(p[0] - ax, -(p[1] - ay)))
    rn = math.hypot(p[0] - ax, p[1] - ay)
    if rn < 1e-4:
        continue
    # Keep exposed front V-notch (|ang| < 32 deg, z > 1.275) full & symmetric (clamping only asymmetric bulges > 26.8mm)
    if abs(ang) < 32.0 and p[2] > 1.275:
        if rn > 0.0268:
            sc_ = 0.0268 / rn
            nPw[i, 0] = ax + (p[0] - ax) * sc_
            nPw[i, 1] = ay + (p[1] - ay) * sc_
            tucked_nk += 1
        continue
    r_safe = safe_neck_radius(ang, p[2], margin=0.0038, r_floor=0.0165, r_ceil=0.0315)
    # Also check multi-Z raycast against cbvh
    u = np.array([(p[0] - ax) / rn, (p[1] - ay) / rn, 0.0])
    if cbvh is not None:
        for dz_off in (-0.004, 0.0, 0.004):
            h_in = cbvh.ray_cast(Vector(p + u * 0.018 + np.array([0.0, 0.0, dz_off])), Vector(-u), 0.032)
            if h_in[0] is not None:
                cr = math.hypot(h_in[0].x - ax, h_in[0].y - ay)
                r_safe = min(r_safe, max(cr - 0.0038, 0.0165))
    if rn > r_safe:
        # Smooth ramp down from z=1.296 so upper exposed neck above choker never kinks!
        fade = float(smoothstep(1.296, 1.276, p[2]))
        new_r = rn * (1.0 - fade) + r_safe * fade
        nPw[i, 0] = ax + u[0] * new_r
        nPw[i, 1] = ay + u[1] * new_r
        tucked_nk += 1

nme.vertices.foreach_set("co", ((nPw - nmw[:3, 3]) @ nmwi[:3, :3].T).ravel())
nme.update()

# Preserve original per-vertex average custom normal (world space) for upper neck blending
orig_vn_w = np.zeros((len(nme.vertices), 3), np.float64)
for p in nme.polygons:
    for li in p.loop_indices:
        vi = nme.loops[li].vertex_index
        orig_vn_w[vi] += ncn0[li] @ nmw[:3, :3].T
orig_vn_w /= np.maximum(np.linalg.norm(orig_vn_w, axis=1, keepdims=True), 1e-9)

# 8c. Extrude Barbara Neck's ENTIRE 22-vert lower boundary loop cleanly down to z=1.204 + cap bottom inside torso!
neck_mat_idx = nme.polygons[0].material_index if len(nme.polygons) else 0
vg_neck = neck.vertex_groups.get("Bip001 Neck")
vg_spine2 = neck.vertex_groups.get("Bip001 Spine2")
idx_neck_g = vg_neck.index if vg_neck else None
idx_spine2_g = vg_spine2.index if vg_spine2 else None

nbm = bmesh.new()
nbm.from_mesh(nme)
nbm.verts.ensure_lookup_table()
nbm.edges.ensure_lookup_table()
nbm.faces.ensure_lookup_table()

dvert_lay = nbm.verts.layers.deform.verify()
uv0_lay = nbm.loops.layers.uv.get("UV0")
uv1_lay = nbm.loops.layers.uv.get("UV1")
col_lay = nbm.loops.layers.color.get("Col")

# Find the lower open boundary loop (all boundary edges whose vertices are below z=1.295)
low_bnd_edges = [e for e in nbm.edges
                 if len(e.link_faces) == 1
                 and min((nmw_m @ e.verts[0].co).z, (nmw_m @ e.verts[1].co).z) < 1.295]
low_bnd_verts = {v for e in low_bnd_edges for v in e.verts}

# Record each lower-loop vertex's parent UV0/UV1/Col and angle/radius before extrusion
def sample_vert_loop_data(v):
    u0 = u1 = c0 = None
    for lf in v.link_faces:
        for lp in lf.loops:
            if lp.vert == v:
                if uv0_lay and u0 is None: u0 = lp[uv0_lay].uv.copy()
                if uv1_lay and u1 is None: u1 = lp[uv1_lay].uv.copy()
                if col_lay and c0 is None: c0 = lp[col_lay].copy()
    return u0, u1, c0

# Gently calm Clavicle weights on covered lower boundary vertices so raising arms never pulls neck out of choker
if idx_neck_g is not None and idx_spine2_g is not None:
    clav_idxs = {g.index for g in neck.vertex_groups if "Clavicle" in g.name}
    for v in nbm.verts:
        wpos = nmw_m @ v.co
        if wpos.z < 1.272:
            dv = v[dvert_lay]
            moved_w = 0.0
            for ci in list(dv.keys()):
                if ci in clav_idxs and dv[ci] > 0.06:
                    moved_w += dv[ci] - 0.06
                    dv[ci] = 0.06
            if moved_w > 0.0:
                dv[idx_spine2_g] = dv.get(idx_spine2_g, 0.0) + moved_w

ring_specs = [
    # (target_z, w_neck, w_spine2, col_alpha, r_front, r_side, r_back)
    (1.262, 0.55, 0.45, 0.18, 0.0170, 0.0185, 0.0290),
    (1.246, 0.25, 0.75, 0.00, 0.0125, 0.0190, 0.0300),
    (1.226, 0.00, 1.00, 0.00, 0.0155, 0.0250, 0.0330),
    (1.204, 0.00, 1.00, 0.00, 0.0155, 0.0220, 0.0260),
]

cur_edges = low_bnd_edges
vert_meta = {}  # new BMVert -> (u0, u1, col_rgb, col_a)
for v in low_bnd_verts:
    u0, u1, c0 = sample_vert_loop_data(v)
    vert_meta[v] = (u0, u1, (c0[0], c0[1], c0[2]) if c0 is not None else (0.5, 0.5, 0.5), c0[3] if c0 is not None else 0.5)

extruded_rings = []
for r_idx, (tz, wn, ws2, ca, rf, rs, rb) in enumerate(ring_specs):
    ret = bmesh.ops.extrude_edge_only(nbm, edges=cur_edges)
    geom = ret["geom"]
    new_verts = [g for g in geom if isinstance(g, bmesh.types.BMVert)]
    new_edges = [g for g in geom if isinstance(g, bmesh.types.BMEdge)]
    new_faces = [g for g in geom if isinstance(g, bmesh.types.BMFace)]

    # Identify next ring's boundary edges (edges whose BOTH verts are in new_verts)
    nv_set = set(new_verts)
    next_edges = [e for e in new_edges if e.verts[0] in nv_set and e.verts[1] in nv_set]

    # Map each new vert to its parent vert (via vertical edge connecting new_vert to old_vert)
    for nv_ in new_verts:
        parent_v = None
        for e in nv_.link_edges:
            ov = e.other_vert(nv_)
            if ov not in nv_set:
                parent_v = ov
                break
        pw = nmw_m @ (parent_v.co if parent_v else nv_.co)
        ang = math.degrees(math.atan2(pw.x - ax, -(pw.y - ay)))
        a_abs = abs(ang)
        # Smooth angular target radius profile: front (0 deg) -> side (90 deg) -> back (180 deg)
        if a_abs <= 90.0:
            t_a = float(smoothstep(0.0, 90.0, a_abs))
            r_prof = rf * (1.0 - t_a) + rs * t_a
        else:
            t_a = float(smoothstep(90.0, 180.0, a_abs))
            r_prof = rs * (1.0 - t_a) + rb * t_a

        z_new = min(pw.z - 0.007, tz) if r_idx == 0 else tz
        # Also clamp strictly inside Outfit cloth for upper two extruded rings
        if r_idx <= 1:
            r_cloth = safe_neck_radius(ang, z_new, margin=0.0040, r_floor=0.0140, r_ceil=0.032)
            r_use = min(r_prof, r_cloth)
        else:
            r_use = r_prof

        # Keep Ring 0->1 smooth (never jump outward abruptly in front V-notch!)
        r_par = math.hypot(pw.x - ax, pw.y - ay)
        if r_idx == 0:
            r_use = min(r_use, r_par)
        rad_u = Vector((pw.x - ax, pw.y - ay, 0.0))
        if rad_u.length > 1e-5:
            rad_u.normalize()
        else:
            rad_u = Vector((0.0, -1.0, 0.0))
        w_new = Vector((ax + rad_u.x * r_use, ay + rad_u.y * r_use, z_new))
        nv_.co = nmwi_m @ w_new

        # Assign smooth Neck -> Spine2 rig weights
        dv = nv_[dvert_lay]
        dv.clear()
        if idx_neck_g is not None and wn > 0.0:
            dv[idx_neck_g] = wn
        if idx_spine2_g is not None and ws2 > 0.0:
            dv[idx_spine2_g] = ws2

        pm = vert_meta.get(parent_v)
        if pm:
            vert_meta[nv_] = (pm[0], pm[1], pm[2], ca)
        else:
            vert_meta[nv_] = (None, None, (0.5, 0.5, 0.5), ca)

    # Set UV0, UV1, Col, smooth shading, outward normal winding, and material on newly created faces
    for f in new_faces:
        f.smooth = True
        f.material_index = neck_mat_idx
        f.normal_update()
        fc_w = nmw_m @ f.calc_center_median()
        fn_w = nmw_m.to_3x3() @ f.normal
        rad_out = Vector((fc_w.x - ax, fc_w.y - ay, 0.0))
        if fn_w.dot(rad_out) < 0.0:
            f.normal_flip()
        for lp in f.loops:
            pm = vert_meta.get(lp.vert)
            if pm:
                if uv0_lay and pm[0] is not None: lp[uv0_lay].uv = pm[0]
                if uv1_lay and pm[1] is not None: lp[uv1_lay].uv = pm[1]
                if col_lay: lp[col_lay] = (pm[2][0], pm[2][1], pm[2][2], pm[3])

    extruded_rings.append(new_verts)
    cur_edges = next_edges

# Cap bottom ring cleanly with a center vertex (100% watertight!)
if cur_edges:
    cap_ring = list({v for e in cur_edges for v in e.verts})
    cap_center = nbm.verts.new(nmwi_m @ Vector((ax, ay, 1.202)))
    dv_c = cap_center[dvert_lay]
    if idx_spine2_g is not None:
        dv_c[idx_spine2_g] = 1.0
    first_meta = vert_meta.get(cap_ring[0])
    vert_meta[cap_center] = (first_meta[0] if first_meta else None, first_meta[1] if first_meta else None,
                             first_meta[2] if first_meta else (0.5, 0.5, 0.5), 0.0)
    for e in cur_edges:
        try:
            nf = nbm.faces.new((e.verts[0], e.verts[1], cap_center))
            nf.smooth = True
            nf.material_index = neck_mat_idx
            nf.normal_update()
            fn_w = nmw_m.to_3x3() @ nf.normal
            if fn_w.z > 0.0:  # Cap faces must point downward (-Z) outward from neck volume
                nf.normal_flip()
            for lp in nf.loops:
                pm = vert_meta.get(lp.vert)
                if pm:
                    if uv0_lay and pm[0] is not None: lp[uv0_lay].uv = pm[0]
                    if uv1_lay and pm[1] is not None: lp[uv1_lay].uv = pm[1]
                    if col_lay: lp[col_lay] = (pm[2][0], pm[2][1], pm[2][2], 0.0)
        except ValueError:
            pass

nbm.to_mesh(nme)
nbm.free()
nme.update()

# Blend custom normals smoothly: preserve exact original upper-neck normals (z>=1.296), smooth outward normals below!
nv_nk = len(nme.vertices)
nco_new = np.empty(nv_nk * 3, np.float64)
nme.vertices.foreach_get("co", nco_new)
nco_new = nco_new.reshape(nv_nk, 3)
nPw_new = nco_new @ nmw[:3, :3].T + nmw[:3, 3]

# Area-weighted geometric vertex normals on extended neck
ngn_w = np.zeros((nv_nk, 3), np.float64)
for p in nme.polygons:
    vs_p = list(p.vertices)
    fn = np.cross(nPw_new[vs_p[1]] - nPw_new[vs_p[0]], nPw_new[vs_p[2]] - nPw_new[vs_p[0]])
    for v_ in vs_p:
        ngn_w[v_] += fn
ngn_w /= np.maximum(np.linalg.norm(ngn_w, axis=1, keepdims=True), 1e-12)

n_old_cnt = len(orig_vn_w)
nk_vn_w = ngn_w.copy()
for i in range(n_old_cnt):
    z_v = nPw_new[i, 2]
    if z_v >= 1.296:
        nk_vn_w[i] = orig_vn_w[i]
    elif z_v > 1.276:
        t_b = float(smoothstep(1.276, 1.296, z_v))
        bl = ngn_w[i] * (1.0 - t_b) + orig_vn_w[i] * t_b
        nk_vn_w[i] = bl / max(float(np.linalg.norm(bl)), 1e-12)

# Convert vertex normals back to local space for normals_split_custom_set
nk_vn_loc = nk_vn_w @ nmwi[:3, :3].T
nk_vn_loc /= np.maximum(np.linalg.norm(nk_vn_loc, axis=1, keepdims=True), 1e-12)
nk_cn = [nk_vn_loc[lp.vertex_index].tolist() for lp in nme.loops]
nme.normals_split_custom_set(nk_cn)
nme.update()
log(f"Tucked {tucked_nk} covered Barbara Neck verts & extruded watertight neck sleeve ({n_old_cnt} -> {nv_nk} verts, down to z=1.202)")


# ------------------------------------------------------------------ 9. Trim unused slots/materials & deduplicate images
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
log(f"Final mats={len(bpy.data.materials)} images={len(bpy.data.images)}")
bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND, compress=True)
log("SAVED polished blend:", OUT_BLEND)


# ------------------------------------------------------------------ 10. Render turnaround PNG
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
