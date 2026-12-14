"""Post-build polish for 100 Aemeath.blend:
1. Delete Aemeath's asymmetric 3D shoulder mole island (17 verts at [+0.117, -0.025, 1.201]).
2. Assign 100% of ground-truth RGID==0 bare-skin polygons on Body (Up01) and Dress (Down01) to Barbara's
   skin materials (catches all groin/inner-thigh and armhole faces missed by colour-based skin masks).
3. Clean WuWa baked grey anatomical dirt (back scapula/spine shadows, groin darkness, arm-seam tone
   differences) from RGID==0 bare-skin Diffuse texels and enforce uniform clean Barbara skin Lightmap.
4. Weld coincident bare-skin UV seams (spine x=0, armholes x=±0.119, groin UV seams) while preserving
   per-loop UVs, run clamped volume-preserving Taubin smoothing (cloth borders pinned), and apply
   region-split Spatial Gaussian custom normals (torso+arms, right leg, left leg separately so L/R inner
   thighs never cross-bleed normals).
5. Tuck hidden bare-skin vertices underneath the upper collar plate and lift floating front collar
   pendant tabs & lapel tips cleanly above the chest skin (+2.8 mm clearance, keeping the choker bow intact).
6. Position Halo + Left Crystal Wing cleanly behind Barbara's twin drills / scrunchies.
7. Restore Barbara's No-Cap hair textures and erase residual cap-shadow boundary lines & push-pull
   blocking via dilated harmonic (Laplacian) inpainting + Lightmap.G fringe cleanup.
8. Tuck Barbara Neck cleanly inside black choker, deduplicate packed textures, trim unused materials,
   save 100 Aemeath.blend, and render 100 Aemeath.png turnaround.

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
comp_centers = [(vs, Pw0[vs].mean(0), float((Pw0[vs].max(0) - Pw0[vs].min(0)).max())) for vs in comps.values()]
for vs, c, sz in comp_centers:
    if len(vs) <= 30 and sz < 0.005 and 0.09 < c[0] < 0.15 and 1.17 < c[2] < 1.24 and c[1] < 0.0:
        has_twin = any(len(vs2) == len(vs) and abs(c2[0] + c[0]) < 0.01 and abs(c2[2] - c[2]) < 0.01
                       for vs2, c2, _ in comp_centers)
        if not has_twin:
            mole_verts.update(vs)
            log(f"Removing asymmetric 3D shoulder mole island: {len(vs)} verts, size={sz*1000:.2f}mm")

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

uv = me.uv_layers["UV0"].data
reassigned_body = reassigned_dress = 0
for p in me.polygons:
    mn = outfit.material_slots[p.material_index].material.name
    if "Body2" in mn or "Fx" in mn or "Hair" in mn:
        continue
    is_body = ("Aemeath Body" in mn) or (p.material_index == slot_skin_body)
    is_dress = ("Aemeath Dress" in mn) or (p.material_index == slot_skin_dress)
    if not (is_body or is_dress):
        continue
    rg = rg_up if is_body else rg_dn
    h, w = rg.shape
    us = [uv[li].uv[0] for li in p.loop_indices]
    vs = [uv[li].uv[1] for li in p.loop_indices]
    uc, vc = float(np.mean(us)), float(np.mean(vs))
    samples = [rg[int(v * h) % h, int(u * w) % w] for u, v in list(zip(us, vs)) + [(uc, vc)]]
    if sum(1 for s in samples if s == 0) >= len(samples) * 0.5:
        if is_body and p.material_index != slot_skin_body:
            p.material_index = slot_skin_body
            reassigned_body += 1
        elif is_dress and p.material_index != slot_skin_dress:
            p.material_index = slot_skin_dress
            reassigned_dress += 1

me.update()
log(f"Reassigned ground-truth RGID==0 skin faces: Body +{reassigned_body}, Dress +{reassigned_dress}")

# ------------------------------------------------------------------ 3. Clean bare-skin Diffuse & Lightmap Barbara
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
        delta = px[sk, :3] - BARB_SKIN_TARGET
        delta_clean = np.clip(delta, np.array([-0.008, -0.018, -0.022], np.float32),
                                     np.array([ 0.014,  0.010,  0.012], np.float32)) * 0.22
        px[sk, :3] = np.clip(BARB_SKIN_TARGET + delta_clean, 0.0, 1.0)
        df_im.pixels.foreach_set(px.ravel())
        df_im.pack()
    if lm_im:
        w, h = lm_im.size
        lpx = np.empty((h, w, 4), np.float32)
        lpx[..., 0], lpx[..., 1], lpx[..., 2], lpx[..., 3] = 0.0, 0.502, 0.0, 1.0
        lm_im.pixels.foreach_set(lpx.ravel())
        lm_im.pack()

clean_skin_textures("Aemeath_o0 Diffuse", "Aemeath_o0 Lightmap Barbara", rg_up)
clean_skin_textures("Aemeath_o0_Dress Diffuse", "Aemeath_o0_Dress Lightmap Barbara", rg_dn)

# ------------------------------------------------------------------ 4. Weld bare-skin UV seams + Taubin + region-split Gaussian normals
skin_slots = {slot_skin_body, slot_skin_dress}
nv, nl_pre = len(me.vertices), len(me.loops)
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
        cloth_n_lookup[(fc, tuple(np.round(co_pre[v_], 5)))] = cn_pre[li].copy()

bm = bmesh.new()
bm.from_mesh(me)
bm.verts.ensure_lookup_table()
welded_total = 0
for s_slot in (slot_skin_body, slot_skin_dress):
    cand = [v for v in bm.verts if v.link_faces and all(f.material_index == s_slot for f in v.link_faces)]
    before_n = len(bm.verts)
    bmesh.ops.remove_doubles(bm, verts=cand, dist=0.0020)
    welded_total += (before_n - len(bm.verts))
bm.to_mesh(me)
bm.free()
me.update()
log(f"Welded {welded_total} coincident bare-skin UV-seam vertices")

nv, nl, ne = len(me.vertices), len(me.loops), len(me.edges)
skin_v = np.zeros(nv, bool)
nonskin_v = np.zeros(nv, bool)
for p in me.polygons:
    is_sk = p.material_index in skin_slots
    for v_ in p.vertices:
        if is_sk:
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
    sh[se_mask & (~bnd_v[ev[:, 0]]) & (~bnd_v[ev[:, 1]])] = False
    me.attributes["sharp_edge"].data.foreach_set("value", sh)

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

lam, mu = 0.50, -0.52
for _ in range(TAUBIN_ITERS):
    for step in (lam, mu):
        acc = np.zeros_like(co)
        np.add.at(acc, se[:, 0], co[se[:, 1]])
        np.add.at(acc, se[:, 1], co[se[:, 0]])
        co[mv] += (step * w_smooth[mv])[:, None] * (acc[mv] / deg[mv][:, None] - co[mv])

delta_co = co - co_orig
dlen = np.linalg.norm(delta_co, axis=1)
max_m = TAUBIN_MAX_MM / 1000.0
over = dlen > max_m
if over.any():
    co[over] = co_orig[over] + delta_co[over] * (max_m / dlen[over])[:, None]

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

cn = np.empty(nl * 3, np.float32)
me.corner_normals.foreach_get("vector", cn)
cn = cn.reshape(nl, 3).astype(np.float64)
for p in me.polygons:
    if p.material_index in skin_slots:
        for li in p.loop_indices:
            cn[li] = sm[me.loops[li].vertex_index]
    else:
        fc = tuple(np.round(co[list(p.vertices)].mean(0), 5))
        for li in p.loop_indices:
            old_n = cloth_n_lookup.get((fc, tuple(np.round(co[me.loops[li].vertex_index], 5))))
            if old_n is not None:
                cn[li] = old_n
cn /= np.maximum(np.linalg.norm(cn, axis=1, keepdims=True), 1e-9)
me.normals_split_custom_set(cn.tolist())
me.update()

# ------------------------------------------------------------------ 5. Fix front collar pendants & lapels clipping into upper chest skin
me.calc_loop_triangles()
collar_plate_tris = [list(t.vertices) for t in me.loop_triangles
                     if t.material_index not in skin_slots
                     and 1.238 < Pw[list(t.vertices)].mean(0)[2] < 1.305
                     and abs(Pw[list(t.vertices)].mean(0)[0]) < 0.080]
if collar_plate_tris:
    cp_bvh = BVHTree.FromPolygons([Vector(v) for v in Pw], collar_plate_tris, all_triangles=True)
    tucked_sk = 0
    for v_ in np.where(skin_v)[0]:
        p = Pw[v_]
        if p[2] < 1.240 or abs(p[0]) > 0.075:
            continue
        n_w = sm[v_] @ omw[:3, :3].T
        n_w /= max(float(np.linalg.norm(n_w)), 1e-9)
        h_in = cp_bvh.ray_cast(Vector(p + n_w * 0.004), Vector(-n_w), 0.022)
        if h_in[0] is not None:
            dist_to_collar = float((Vector(p) - h_in[0]).dot(Vector(n_w)))
            if dist_to_collar > -0.0035:
                Pw[v_] -= n_w * (dist_to_collar + 0.0035)
                tucked_sk += 1
    if tucked_sk:
        co = (Pw - omw[:3, 3]) @ omwi[:3, :3].T
        me.vertices.foreach_set("co", co.ravel())
        me.update()

me.calc_loop_triangles()
sk_chest_tris = [list(t.vertices) for t in me.loop_triangles
                 if t.material_index in skin_slots
                 and 1.15 < Pw[list(t.vertices)].mean(0)[2] < 1.32
                 and Pw[list(t.vertices)].mean(0)[1] < 0.03]

if sk_chest_tris:
    chest_bvh = BVHTree.FromPolygons([Vector(v) for v in Pw], sk_chest_tris, all_triangles=True)
    par_ns = list(range(nv))
    def f_ns(x):
        while par_ns[x] != x:
            par_ns[x] = par_ns[par_ns[x]]
            x = par_ns[x]
        return x
    for p in me.polygons:
        if p.material_index not in skin_slots:
            vs = list(p.vertices)
            for v_ in vs[1:]:
                a, b = f_ns(vs[0]), f_ns(v_)
                if a != b:
                    par_ns[a] = b

    ns_islands = defaultdict(set)
    for p in me.polygons:
        if p.material_index not in skin_slots:
            ns_islands[f_ns(p.vertices[0])].update(p.vertices)

    CLR_TARGET = 0.0028
    pushed_v = 0
    for root, vs in ns_islands.items():
        vs_list = list(vs)
        P_isl = Pw[vs_list]
        if not ((P_isl[:, 2].min() < 1.236) and (P_isl[:, 2].max() > 1.195) and (P_isl[:, 1].min() < -0.018) and (np.abs(P_isl[:, 0]).min() < 0.088)):
            continue
        if len(vs_list) > 500:
            continue
        need, max_pen, avg_dir = {}, 0.0, np.zeros(3, np.float64)
        for v_ in vs_list:
            p = Pw[v_]
            if not (1.185 < p[2] < 1.258 and p[1] < -0.015 and abs(p[0]) < 0.092):
                continue
            if p[2] < 1.205 and abs(p[0]) > 0.038:
                continue
            loc, nrm, _, dist = chest_bvh.find_nearest(Vector(p))
            if loc is None or dist > 0.022:
                continue
            nv_arr = np.array([nrm.x, nrm.y, nrm.z], np.float64)
            if nv_arr[1] > 0.25:
                continue
            sd = float((Vector(p) - loc).dot(nrm))
            if sd < CLR_TARGET:
                push = CLR_TARGET - sd
                if push < 0.015:
                    need[v_] = (push, nv_arr)
                    if push > max_pen:
                        max_pen = push
                    avg_dir += nv_arr * push

        if not need:
            continue
        ad_len = float(np.linalg.norm(avg_dir))
        avg_dir = avg_dir / ad_len if ad_len > 1e-9 else np.array([0.0, -0.85, 0.52], np.float64)

        if len(vs_list) <= 80 and P_isl[:, 2].max() < 1.262 and P_isl[:, 1].max() < -0.005:
            shift = avg_dir * min(max_pen, 0.0065)
            for v_ in vs_list:
                fade = float(np.clip((1.262 - Pw[v_, 2]) / 0.022, 0.0, 1.0))
                Pw[v_] += shift * fade
                pushed_v += 1
        else:
            for v_, (push, nv_arr) in need.items():
                fade = float(np.clip((1.260 - Pw[v_, 2]) / 0.020, 0.0, 1.0))
                Pw[v_] += nv_arr * min(push, 0.0065) * fade
                pushed_v += 1

    if pushed_v:
        co = (Pw - omw[:3, 3]) @ omwi[:3, :3].T
        me.vertices.foreach_set("co", co.ravel())
        me.update()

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

# ------------------------------------------------------------------ 7. Restore & clean Barbara's No-Cap hair textures
hair = bpy.data.objects["100 Aemeath | Barbara Hair"]
nocap_df_p = os.path.join(GEN_TEX, "Barbara Summertime - No Cap_Hair_Diffuse.png")
nocap_lm_p = os.path.join(GEN_TEX, "Barbara Summertime - No Cap_Hair_Lightmap.png")
clean_hair_df_p = os.path.join(GEN_TEX, "Barbara Summertime - Clean No Cap_Hair_Diffuse.png")
clean_hair_lm_p = os.path.join(GEN_TEX, "Barbara Summertime - Clean No Cap_Hair_Lightmap.png")

if os.path.exists(nocap_df_p) and os.path.exists(nocap_lm_p):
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

        cap_mask = (lm[..., 1] - clm[..., 1]) > 0.12
        orig_lum = 0.299 * cdf[..., 0] + 0.587 * cdf[..., 1] + 0.114 * cdf[..., 2]
        dark_lines = dilate_mask(orig_lum < 0.58, 2)

        lm_dil = dilate_mask(cap_mask, 10) & (~dark_lines)
        fringe = lm_dil & (lm[..., 1] < 0.495) & (lm[..., 1] > 0.01)
        rim3 = dilate_mask(cap_mask, 4) & (~cap_mask) & (~dark_lines) & (orig_lum > 0.58)
        lm[fringe | rim3, 1] = 0.502

        fill_mask = dilate_mask(cap_mask, 12) & (~dark_lines)
        ys, xs = np.nonzero(fill_mask)
        if len(ys):
            y0, y1 = max(int(ys.min()) - 4, 0), min(int(ys.max()) + 5, hh)
            x0, x1 = max(int(xs.min()) - 4, 0), min(int(xs.max()) + 5, wh)
            sub_m = fill_mask[y0:y1, x0:x1]
            sub_c = df[y0:y1, x0:x1, :3].copy()
            rb = (np.arange(y1 - y0)[:, None] + np.arange(x1 - x0)[None, :]) & 1
            m_even, m_odd = sub_m & (rb == 0), sub_m & (rb == 1)
            for mh in (m_even, m_odd):
                mh[0, :] = mh[-1, :] = mh[:, 0] = mh[:, -1] = False
            omega = 1.82
            for _ in range(350):
                for m_half in (m_even, m_odd):
                    avg = 0.25 * (sub_c[:-2, 1:-1] + sub_c[2:, 1:-1] + sub_c[1:-1, :-2] + sub_c[1:-1, 2:])
                    mh = m_half[1:-1, 1:-1]
                    sub_c[1:-1, 1:-1][mh] = (1.0 - omega) * sub_c[1:-1, 1:-1][mh] + omega * avg[mh]
            df[y0:y1, x0:x1, :3] = np.clip(sub_c, 0.0, 1.0)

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

# ------------------------------------------------------------------ 8. Tuck Barbara Neck cleanly inside black choker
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
