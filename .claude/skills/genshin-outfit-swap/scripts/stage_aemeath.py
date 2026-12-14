"""Stage Wuthering Waves Aemeath FBX into a Blender 5.2 Festivity v3.4 Genshin-compatible .blend
ready for build_lineup.py.

Usage:
  blender -b --factory-startup --python stage_aemeath.py -- \
    <aemeath_raw_dir> <template_festivity.blend> <neutral_ramp.png> <tex_out_dir> <stage_out.blend>

Generates Genshin-format Diffuse / Lightmap / Normalmap textures from WuWa's _D, _FTM, _RGID, _N
maps, converts the WuWa Bip001 skeleton to Genshin Bip001 naming (preserving all skirt/piao/chest/
sleeve/twist bones), and sets up Festivity v3.4 toon + Outlines + Light Vectors modifiers.
"""
import bpy, bmesh, os, sys, shutil
import numpy as np
from collections import Counter
from mathutils import Matrix

argv = sys.argv[sys.argv.index("--") + 1:]
RAW, TPL_BLEND, RAMP_SRC, TEX_OUT, STAGE_OUT = argv[:5]
FBX = os.path.join(RAW, "Aemeath.fbx")
TEX_IN = os.path.join(RAW, "Textures")
os.makedirs(TEX_OUT, exist_ok=True)
os.makedirs(os.path.dirname(os.path.abspath(STAGE_OUT)), exist_ok=True)

PREFIX = "Avatar_Lady_WuWa_Aemeath"


def log(*a):
    print("[stage_aemeath]", *a, flush=True)


# ------------------------------------------------------------------ 1. Texture conversion (WuWa -> Genshin Festivity)
def load_px(fn):
    p = os.path.join(TEX_IN, fn)
    im = bpy.data.images.load(p)
    w, h = im.size
    a = np.empty(w * h * 4, np.float32)
    im.pixels.foreach_get(a)
    bpy.data.images.remove(im)
    return a.reshape(h, w, 4)


def save_px(arr, path, colorspace='sRGB'):
    h, w = arr.shape[:2]
    im = bpy.data.images.new(os.path.basename(path), w, h, alpha=True)
    im.colorspace_settings.name = colorspace
    im.pixels.foreach_set(np.clip(arr, 0.0, 1.0).astype(np.float32).ravel())
    im.filepath_raw = path
    im.file_format = 'PNG'
    im.save()
    bpy.data.images.remove(im)
    return path


def build_normalmap(n_arr, flip_y=True, has_z=False):
    h, w = n_arr.shape[:2]
    nx = n_arr[..., 0] * 2.0 - 1.0
    ny = n_arr[..., 1] * 2.0 - 1.0
    if flip_y:
        ny = -ny
    if has_z:
        nz = np.clip(n_arr[..., 2] * 2.0 - 1.0, 0.0, 1.0)
    else:
        nz = np.sqrt(np.clip(1.0 - nx * nx - ny * ny, 0.0, 1.0))
    out = np.empty((h, w, 4), np.float32)
    out[..., 0] = nx * 0.5 + 0.5
    out[..., 1] = ny * 0.5 + 0.5
    out[..., 2] = nz * 0.5 + 0.5
    out[..., 3] = 1.0
    return out


def map_rgid_to_band(rg_u8, mapping, default=0.0):
    out = np.full(rg_u8.shape, default, np.float32)
    for k, v in mapping.items():
        out[rg_u8 == k] = v
    return out


def convert_textures():
    paths = {}
    ramp_dst = os.path.join(TEX_OUT, f"{PREFIX}_Tex_Body_Shadow_Ramp.png")
    if os.environ.get("SKIP_TEX") == "1" and os.path.exists(ramp_dst):
        paths['ramp'] = ramp_dst
        for k in ('Body', 'Dress', 'Body2', 'Fx'):
            for t in ('Diffuse', 'Lightmap', 'Normalmap'):
                paths[f'{k}_{t}'] = os.path.join(TEX_OUT, f"{PREFIX}_Tex_{k}_{t}.png")
        paths['Hair_Diffuse'] = os.path.join(TEX_OUT, f"{PREFIX}_Tex_Hair_Diffuse.png")
        paths['Hair_Lightmap'] = os.path.join(TEX_OUT, f"{PREFIX}_Tex_Hair_Lightmap.png")
        paths['Face_Diffuse'] = os.path.join(TEX_OUT, f"{PREFIX}_Tex_Face_Diffuse.png")
        if all(os.path.exists(v) for v in paths.values()):
            log("Reusing converted textures in", TEX_OUT)
            return paths
    shutil.copyfile(RAMP_SRC, ramp_dst)
    paths['ramp'] = ramp_dst

    # --- Body (Up01): bodice, collar, sleeves, gloves, upper chest/shoulders/neck skin, feather clip
    D = load_px("T_R2T1AimisiMd10011Up01_D.png")
    F = load_px("T_R2T1AimisiMd10011Up_FTM.png")
    R = load_px("T_R2T1AimisiMd10011Up_RGID.png")
    N = load_px("T_R2T1AimisiMd10011Up_N.png")
    rg = np.round(R[..., 0] * 255.0).astype(np.int32)
    is_skin = (rg == 0)
    is_metal = ((rg == 3) | (rg == 49) | (F[..., 1] > 0.78)) & ~is_skin
    is_glow = (D[..., 3] > 0.70) & ~is_skin

    df_out = D.copy()
    df_out[..., 3] = np.where(is_glow, 1.0, 0.0)
    paths['Body_Diffuse'] = save_px(df_out, os.path.join(TEX_OUT, f"{PREFIX}_Tex_Body_Diffuse.png"), 'sRGB')

    lm = np.zeros_like(D)
    smooth = np.clip(1.0 - N[..., 3], 0.0, 1.0)
    lm[..., 0] = np.where(is_skin, 0.0, np.where(is_metal, 0.95, np.where(smooth > 0.62, 0.42, 0.12)))
    ao = np.clip((F[..., 2] - 0.485) * 0.9 + 0.50, 0.18, 0.85)
    ao = np.where(F[..., 0] < 0.95, np.maximum(ao, 0.56), ao)
    ao = np.where(is_glow, 0.95, ao)
    lm[..., 1] = np.where(is_skin, 0.50, ao)
    lm[..., 2] = np.where(is_skin, 0.0, np.where(is_metal, np.clip(smooth * 1.1, 0.50, 0.88),
                                                 np.clip(smooth * F[..., 1] * 0.85, 0.04, 0.42)))
    # A: Material ID (1.0=Mat2 peach skin; 0.0=Mat1 white cloth cool lilac; 0.5=gold; 0.3=dark/sheer; 0.7=cyan glow)
    lm[..., 3] = map_rgid_to_band(rg, {0: 1.0, 1: 0.0, 3: 0.5, 49: 0.5, 2: 0.3, 33: 0.3, 4: 0.7, 67: 0.7}, default=0.0)
    paths['Body_Lightmap'] = save_px(lm, os.path.join(TEX_OUT, f"{PREFIX}_Tex_Body_Lightmap.png"), 'Non-Color')
    paths['Body_Normalmap'] = save_px(build_normalmap(N, flip_y=True), os.path.join(TEX_OUT, f"{PREFIX}_Tex_Body_Normalmap.png"), 'Non-Color')
    log("Converted Body (Up01): skin_px=", int(is_skin.sum()), "metal_px=", int(is_metal.sum()), "glow_px=", int(is_glow.sum()))

    # --- Dress (Down01): bare right leg, upper left thigh skin, left stocking, bustle/bow, boots, garters
    D = load_px("T_R2T1AimisiMd10011Down01_D.png")
    F = load_px("T_R2T1AimisiMd10011Down_FTM.png")
    R = load_px("T_R2T1AimisiMd10011Down_RGID.png")
    N = load_px("T_R2T1AimisiMd10011Down_N.png")
    rg = np.round(R[..., 0] * 255.0).astype(np.int32)
    is_skin = (rg == 0)
    is_metal = ((rg == 4) | (rg == 65) | (F[..., 1] > 0.80)) & ~is_skin
    is_glow = (D[..., 3] > 0.70) & ~is_skin

    df_out = D.copy()
    df_out[..., 3] = np.where(is_glow, 1.0, 0.0)
    paths['Dress_Diffuse'] = save_px(df_out, os.path.join(TEX_OUT, f"{PREFIX}_Tex_Dress_Diffuse.png"), 'sRGB')

    lm = np.zeros_like(D)
    smooth = np.clip(1.0 - N[..., 3], 0.0, 1.0)
    lm[..., 0] = np.where(is_skin, 0.0, np.where(is_metal, 0.95, np.where(smooth > 0.62, 0.42, 0.12)))
    ao = np.clip((F[..., 2] - 0.485) * 0.9 + 0.50, 0.18, 0.85)
    ao = np.where(is_glow, 0.95, ao)
    lm[..., 1] = np.where(is_skin, 0.50, ao)
    lm[..., 2] = np.where(is_skin, 0.0, np.where(is_metal, np.clip(smooth * 1.1, 0.50, 0.88),
                                                 np.clip(smooth * F[..., 1] * 0.85, 0.04, 0.42)))
    lm[..., 3] = map_rgid_to_band(rg, {0: 1.0, 1: 0.0, 16: 0.0, 4: 0.5, 65: 0.5, 2: 0.3, 49: 0.3, 3: 0.7}, default=0.0)
    paths['Dress_Lightmap'] = save_px(lm, os.path.join(TEX_OUT, f"{PREFIX}_Tex_Dress_Lightmap.png"), 'Non-Color')
    paths['Dress_Normalmap'] = save_px(build_normalmap(N, flip_y=True), os.path.join(TEX_OUT, f"{PREFIX}_Tex_Dress_Normalmap.png"), 'Non-Color')
    log("Converted Dress (Down01): skin_px=", int(is_skin.sum()), "metal_px=", int(is_metal.sum()), "glow_px=", int(is_glow.sum()))

    # --- Body2 (Item): feathered wing tails + left hanging draped sleeve (no skin, opaque)
    D = load_px("T_R2T1AimisiMd10011Item_D.png")
    F = load_px("T_R2T1AimisiMd10011Item_FTM.png")
    R = load_px("T_R2T1AimisiMd10011Item_RGID.png")
    N = load_px("T_R2T1AimisiMd10011Item_N.png")
    rg = np.round(R[..., 0] * 255.0).astype(np.int32)
    is_metal = (rg == 3) | (rg == 48) | (rg == 49)

    df_out = D.copy()
    df_out[..., 3] = 1.0
    paths['Body2_Diffuse'] = save_px(df_out, os.path.join(TEX_OUT, f"{PREFIX}_Tex_Body2_Diffuse.png"), 'sRGB')

    lm = np.zeros_like(D)
    smooth = np.clip(1.0 - N[..., 3], 0.0, 1.0)
    lm[..., 0] = np.where(is_metal, 0.94, 0.25)
    lm[..., 1] = np.clip((F[..., 2] - 0.485) * 0.7 + 0.52, 0.30, 0.80)
    lm[..., 2] = np.where(is_metal, 0.78, np.clip(smooth * 0.45, 0.08, 0.35))
    lm[..., 3] = map_rgid_to_band(rg, {0: 0.0, 1: 0.3, 2: 0.7, 32: 0.7, 33: 0.7, 3: 0.5, 48: 0.5, 49: 0.5}, default=0.0)
    paths['Body2_Lightmap'] = save_px(lm, os.path.join(TEX_OUT, f"{PREFIX}_Tex_Body2_Lightmap.png"), 'Non-Color')
    paths['Body2_Normalmap'] = save_px(build_normalmap(N, flip_y=True), os.path.join(TEX_OUT, f"{PREFIX}_Tex_Body2_Normalmap.png"), 'Non-Color')
    log("Converted Body2 (Item)")

    # --- Fx (Fx01): halo + pink star, left cyan crystal wing, chest crystal heart, shoulder/wrist holo rings
    D = load_px("T_R2T1AimisiMd10011Fx01_D.png")
    N = load_px("T_R2T1AimisiMd10011Fx_N.png")
    paths['Fx_Diffuse'] = save_px(D, os.path.join(TEX_OUT, f"{PREFIX}_Tex_Fx_Diffuse.png"), 'sRGB')
    lm = np.zeros_like(D)
    lm[..., 0] = 0.35
    lm[..., 1] = 0.88
    lm[..., 2] = 0.65
    lm[..., 3] = 0.70
    paths['Fx_Lightmap'] = save_px(lm, os.path.join(TEX_OUT, f"{PREFIX}_Tex_Fx_Lightmap.png"), 'Non-Color')
    paths['Fx_Normalmap'] = save_px(build_normalmap(N, flip_y=True, has_z=True), os.path.join(TEX_OUT, f"{PREFIX}_Tex_Fx_Normalmap.png"), 'Non-Color')
    log("Converted Fx (Fx01)")

    # --- Hair & Face (donor references only, removed/replaced by build_lineup.py)
    Dh = load_px("T_R2T1AimisiMd10011Hair_D.png")
    Dh[..., 3] = 1.0
    paths['Hair_Diffuse'] = save_px(Dh, os.path.join(TEX_OUT, f"{PREFIX}_Tex_Hair_Diffuse.png"), 'sRGB')
    lmh = np.zeros((512, 512, 4), np.float32)
    lmh[..., 1] = 0.5
    lmh[..., 3] = 1.0
    paths['Hair_Lightmap'] = save_px(lmh, os.path.join(TEX_OUT, f"{PREFIX}_Tex_Hair_Lightmap.png"), 'Non-Color')

    Df = load_px("T_R2T1AimisiMd10011Face_D.png")
    Df[..., 3] = 1.0
    paths['Face_Diffuse'] = save_px(Df, os.path.join(TEX_OUT, f"{PREFIX}_Tex_Face_Diffuse.png"), 'sRGB')
    return paths


# ------------------------------------------------------------------ 2. Import FBX & convert skeleton/meshes
bpy.ops.wm.read_factory_settings(use_empty=True)
tex_paths = convert_textures()

bpy.ops.import_scene.fbx(filepath=FBX)
bpy.context.view_layer.update()

arm = [o for o in bpy.data.objects if o.type == 'ARMATURE'][0]
mesh = [o for o in bpy.data.objects if o.type == 'MESH'][0]

if mesh.data.shape_keys:
    mesh.shape_key_clear()

# Bake Armature scale (0.01) & Mesh rotation (90 deg X) into world-space meters
bpy.context.view_layer.update()
arm_mw = arm.matrix_world.copy()
mesh_mw = mesh.matrix_world.copy()

mesh.parent = None
mesh.matrix_world = Matrix.Identity(4)
mesh.data.transform(mesh_mw)
mesh.data.update()

arm.matrix_world = Matrix.Identity(4)
arm.data.transform(arm_mw)

mesh.parent = arm
mesh.matrix_parent_inverse = Matrix.Identity(4)
mesh.matrix_world = Matrix.Identity(4)
for m in mesh.modifiers:
    if m.type == 'ARMATURE':
        m.object = arm
bpy.context.view_layer.update()

CORE_RENAME = {
    "Bip001": "Bip001",
    "Bip001Pelvis": "Bip001 Pelvis",
    "Bip001Spine": "Bip001 Spine",
    "Bip001Spine1": "Bip001 Spine1",
    "Bip001Spine2": "Bip001 Spine2",
    "Bip001Neck": "Bip001 Neck",
    "Bip001Head": "Bip001 Head",
}
for s in ("L", "R"):
    for part in ("Clavicle", "UpperArm", "Forearm", "Hand", "Thigh", "Calf", "Foot", "Toe0"):
        CORE_RENAME[f"Bip001{s}{part}"] = f"Bip001 {s} {part}"
    for f in range(5):
        CORE_RENAME[f"Bip001{s}Finger{f}"] = f"Bip001 {s} Finger{f}"
        CORE_RENAME[f"Bip001{s}Finger{f}1"] = f"Bip001 {s} Finger{f}1"
        CORE_RENAME[f"Bip001{s}Finger{f}2"] = f"Bip001 {s} Finger{f}2"

HEAD_ACC_BONES = {
    "Bone_Piao001_L": "+Headdress Clip L",
    "Bone_Piao011_M": "+Headdress Halo M",
    "Bone_Piao251_L": "+Headdress Wing01 L",
    "Bone_Piao253_L": "+Headdress Wing02 L",
    "Bone_Piao255_L": "+Headdress Wing03 L",
    "Bone_Piao257_L": "+Headdress Wing04 L",
}

vg_names = {g.index: g.name for g in mesh.vertex_groups}
used_vgs = {vg_names[g.group] for v in mesh.data.vertices for g in v.groups if g.weight > 1e-5}
DROP_BONES = {b.name for b in arm.data.bones
              if b.name not in used_vgs and any(k in b.name for k in ("Prop", "Case", "Camera", "Root"))}

rename_map = {}
for b in arm.data.bones:
    n = b.name
    if n in DROP_BONES:
        continue
    if n in CORE_RENAME:
        rename_map[n] = CORE_RENAME[n]
    elif n in HEAD_ACC_BONES:
        rename_map[n] = HEAD_ACC_BONES[n]
    elif n.startswith("Bone_Hair"):
        rename_map[n] = "+Hair " + n[len("Bone_Hair"):]
    elif n.startswith("Facial_"):
        rename_map[n] = "+Face " + n[len("Facial_"):]
    else:
        rename_map[n] = n

bpy.context.view_layer.objects.active = arm
arm.select_set(True)
bpy.ops.object.mode_set(mode='EDIT')
ebs = arm.data.edit_bones
for dn in DROP_BONES:
    if dn in ebs:
        eb = ebs[dn]
        for ch in list(eb.children):
            ch.parent = eb.parent
        ebs.remove(eb)
for old, new in rename_map.items():
    if old != new and old in ebs:
        ebs[old].name = "__TMP__" + new
for old, new in rename_map.items():
    if old != new and ("__TMP__" + new) in ebs:
        ebs["__TMP__" + new].name = new
bpy.ops.object.mode_set(mode='OBJECT')
arm.name = arm.data.name = PREFIX

for vg in mesh.vertex_groups:
    if vg.name in rename_map and rename_map[vg.name] != vg.name:
        vg.name = "__TMP__" + rename_map[vg.name]
for vg in mesh.vertex_groups:
    if vg.name.startswith("__TMP__"):
        vg.name = vg.name[len("__TMP__"):]

# ------------------------------------------------------------------ 3. UVs & Col vertex colors
me = mesh.data
uv_single = me.uv_layers["UV_SINGLE"]
uv_single.name = "UV0"
for u in list(me.uv_layers):
    if u.name != "UV0":
        me.uv_layers.remove(u)
uv1 = me.uv_layers.new(name="UV1")
uv0_data = np.empty(len(me.loops) * 2, np.float32)
me.uv_layers["UV0"].data.foreach_get("uv", uv0_data)
uv1.data.foreach_set("uv", uv0_data)
me.uv_layers.active = me.uv_layers["UV0"]
me.uv_layers["UV0"].active_render = True

for ca in list(me.color_attributes):
    me.color_attributes.remove(ca)
col_attr = me.color_attributes.new(name="Col", type='BYTE_COLOR', domain='CORNER')
cols = np.tile(np.array([1.0, 0.5, 0.5, 0.5], np.float32), (len(me.loops), 1))
fx_slot_idx = next((i for i, s in enumerate(mesh.material_slots) if s.material and "Fx01" in s.material.name), -1)
for p in me.polygons:
    if p.material_index == fx_slot_idx:
        for li in p.loop_indices:
            cols[li, 3] = 0.25
col_attr.data.foreach_set("color", cols.ravel())
me.color_attributes.active_color = col_attr
me.color_attributes.render_color_index = 0


# ------------------------------------------------------------------ 4. Split into Body + Face (drop Eye)
def split_by_mats(src_obj, keep_substrings, new_name):
    ob = src_obj.copy()
    ob.data = src_obj.data.copy()
    ob.name = ob.data.name = new_name
    bpy.context.scene.collection.objects.link(ob)
    keep_slots = {i for i, s in enumerate(ob.material_slots)
                  if s.material and any(k in s.material.name for k in keep_substrings)}
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.material_index not in keep_slots], context='FACES')
    del_verts = [v for v in bm.verts if not v.link_faces]
    if del_verts:
        bmesh.ops.delete(bm, geom=del_verts, context='VERTS')
    bm.to_mesh(ob.data)
    bm.free()
    ob.data.update()
    orig_mi = [p.material_index for p in ob.data.polygons]
    used = set(orig_mi)
    old_to_new, new_mats = {}, []
    for i, s in enumerate(ob.material_slots):
        if i in used:
            old_to_new[i] = len(new_mats)
            new_mats.append(s.material)
    ob.data.materials.clear()
    for m in new_mats:
        ob.data.materials.append(m)
    for p, oi in zip(ob.data.polygons, orig_mi):
        p.material_index = old_to_new[oi]
    ob.data.update()
    return ob


body_obj = split_by_mats(mesh, ("Up01", "Down01", "Item", "Fx01", "Hair", "Bangs"), "Body")
face_obj = split_by_mats(mesh, ("Face",), "Face")
bpy.data.objects.remove(mesh, do_unlink=True)

# Trim hanging donor ponytail cards (< z=1.32) and weld duplicate donor hair verts so headacc runs fast
hair_slots_raw = {i for i, s in enumerate(body_obj.material_slots)
                  if s.material and ("Hair" in s.material.name or "Bangs" in s.material.name)}
bm = bmesh.new()
bm.from_mesh(body_obj.data)
del_f = [f for f in bm.faces if f.material_index in hair_slots_raw and f.calc_center_median().z < 1.32]
if del_f:
    bmesh.ops.delete(bm, geom=del_f, context='FACES')
hair_verts = list({v for f in bm.faces if f.material_index in hair_slots_raw for v in f.verts})
if hair_verts:
    bmesh.ops.remove_doubles(bm, verts=hair_verts, dist=0.005)
del_v = [v for v in bm.verts if not v.link_faces]
if del_v:
    bmesh.ops.delete(bm, geom=del_v, context='VERTS')
bm.to_mesh(body_obj.data)
bm.free()
body_obj.data.update()
log("Split Body verts:", len(body_obj.data.vertices), "Face verts:", len(face_obj.data.vertices))

# ------------------------------------------------------------------ 5. Append Festivity v3.4 materials + GNs
with bpy.data.libraries.load(TPL_BLEND, link=False) as (src, dst):
    body_name = next(m for m in src.materials if m.endswith(" Body") and "Barbara" not in m)
    outl_name = next(m for m in src.materials if m.endswith(" Body Outlines") and "Barbara" not in m)
    face_name = next(m for m in src.materials if m.endswith(" Face") and "Barbara" not in m)
    dst.materials = [body_name, outl_name, face_name]
    dst.node_groups = ["Light Vectors", "HoYoverse - Genshin Impact Outlines"]

tpl_body = bpy.data.materials[body_name]
tpl_outl = bpy.data.materials[outl_name]
tpl_face = bpy.data.materials[face_name]
ng_lv = bpy.data.node_groups["Light Vectors"]
ng_ol = bpy.data.node_groups["HoYoverse - Genshin Impact Outlines"]


def load_img(path, colorspace='sRGB'):
    im = bpy.data.images.load(path)
    im.colorspace_settings.name = colorspace
    im.alpha_mode = 'CHANNEL_PACKED'
    return im


ramp_img = load_img(tex_paths['ramp'], 'sRGB')


def make_toon_mat(name, df_p, lm_p, nm_p=None, use_alpha=0.0, alpha_mode=0.0, cutoff=0.5, emit_str=1.5,
                  use_normal=1.0, metal_bright=3.2, spec_mult=0.22):
    m = tpl_body.copy()
    m.name = name
    m.use_backface_culling = False
    df_im = load_img(df_p, 'sRGB')
    lm_im = load_img(lm_p, 'Non-Color')
    nm_im = load_img(nm_p, 'Non-Color') if nm_p else None
    for n in m.node_tree.nodes:
        if n.type == 'TEX_IMAGE':
            if 'Diffuse' in n.name:
                n.image = df_im
            elif 'Lightmap' in n.name:
                n.image = lm_im
            elif 'Normalmap' in n.name:
                n.image = nm_im
        elif n.type == 'GROUP' and 'Ramp' in n.name:
            rg = n.node_tree.copy()
            rg.name = f"{name} Shadow Ramp"
            n.node_tree = rg
            for rn in rg.nodes:
                if rn.type == 'TEX_IMAGE':
                    rn.image = ramp_img
        elif n.type == 'GROUP' and 'Body' in n.name:
            ins = n.inputs
            ins['Use Alpha'].default_value = use_alpha
            ins['0 = Emission, 1 = Transparency'].default_value = alpha_mode
            ins['Transparency Cutoff'].default_value = cutoff
            ins['Emission Strength'].default_value = emit_str
            ins['Use Normal Map'].default_value = use_normal if nm_im else 0.0
            ins['Use Lightmap AO'].default_value = 1.0
            ins['Use Vertex Color AO'].default_value = 1.0
            ins['Use Shadow Ramp'].default_value = 1.0
            ins['Enable Metallics?'].default_value = 1.0
            ins['Metallic Matcap Brightness'].default_value = metal_bright
            ins['Metallic Matcap Dark Color'].default_value = (0.48, 0.42, 0.36, 1.0)
            ins['Metallic Matcap Light Color'].default_value = (1.0, 0.98, 0.94, 1.0)
            ins['Metallic Matcap Shadow Multiply Color'].default_value = (0.76, 0.74, 0.80, 1.0)
            ins['MT Specular Color'].default_value = (1.0, 0.98, 0.92, 1.0)
            for k in ('Specular Multiplier', 'Specular Multiplier 2', 'Specular Multiplier 3', 'Specular Multiplier 4', 'Specular Multiplier 5'):
                if k in ins:
                    ins[k].default_value = spec_mult
            for k in ('Daytime Shadow Color', 'Daytime Shadow Color 2', 'Daytime Shadow Color 3', 'Daytime Shadow Color 4', 'Daytime Shadow Color 5'):
                if k in ins:
                    ins[k].default_value = (0.85, 0.84, 0.90, 1.0)
    om = tpl_outl.copy()
    om.name = f"{name} Outlines"
    om.use_backface_culling = True
    for n in om.node_tree.nodes:
        if n.type == 'TEX_IMAGE':
            if 'Diffuse' in n.name:
                n.image = df_im
            elif 'Lightmap' in n.name:
                n.image = lm_im
        elif n.type == 'GROUP' and 'Outline' in n.name:
            n.inputs['Use Alpha'].default_value = 1.0 if (use_alpha > 0.5 and alpha_mode > 0.5) else 0.0
            n.inputs['Transparency Cutoff'].default_value = cutoff
            for k in ('Use Material 2', 'Use Material 3', 'Use Material 4', 'Use Material 5'):
                if k in n.inputs:
                    n.inputs[k].default_value = 1.0
    return m, om


m_body, om_body = make_toon_mat(
    "HoYoverse - Aemeath Body",
    tex_paths['Body_Diffuse'], tex_paths['Body_Lightmap'], tex_paths['Body_Normalmap'],
    use_alpha=1.0, alpha_mode=0.0, emit_str=1.6, use_normal=1.0,
)
m_dress, om_dress = make_toon_mat(
    "HoYoverse - Aemeath Dress",
    tex_paths['Dress_Diffuse'], tex_paths['Dress_Lightmap'], tex_paths['Dress_Normalmap'],
    use_alpha=1.0, alpha_mode=0.0, emit_str=1.6, use_normal=1.0,
)
m_body2, om_body2 = make_toon_mat(
    "HoYoverse - Aemeath Body2",
    tex_paths['Body2_Diffuse'], tex_paths['Body2_Lightmap'], tex_paths['Body2_Normalmap'],
    use_alpha=0.0, alpha_mode=0.0, emit_str=0.0, use_normal=1.0, spec_mult=0.25,
)
m_fx, om_fx = make_toon_mat(
    "HoYoverse - Aemeath Fx",
    tex_paths['Fx_Diffuse'], tex_paths['Fx_Lightmap'], tex_paths['Fx_Normalmap'],
    use_alpha=1.0, alpha_mode=1.0, cutoff=0.3333, emit_str=0.0, use_normal=1.0, spec_mult=0.35,
)
m_hair, om_hair = make_toon_mat(
    "HoYoverse - Aemeath Hair",
    tex_paths['Hair_Diffuse'], tex_paths['Hair_Lightmap'], None,
    use_alpha=0.0, use_normal=0.0,
)

m_face = tpl_face.copy()
m_face.name = "HoYoverse - Aemeath Face"
face_im = load_img(tex_paths['Face_Diffuse'], 'sRGB')
for n in m_face.node_tree.nodes:
    if n.type == 'TEX_IMAGE' and 'Diffuse' in n.name:
        n.image = face_im

for s in body_obj.material_slots:
    nm = s.material.name
    if "Up01" in nm:
        s.material = m_body
    elif "Down01" in nm:
        s.material = m_dress
    elif "Item" in nm:
        s.material = m_body2
    elif "Fx01" in nm:
        s.material = m_fx
    elif "Hair" in nm or "Bangs" in nm:
        s.material = m_hair

orig_mi = [p.material_index for p in body_obj.data.polygons]
used_mats, remap = [], {}
for i, s in enumerate(body_obj.material_slots):
    if s.material not in used_mats:
        used_mats.append(s.material)
    remap[i] = used_mats.index(s.material)
body_obj.data.materials.clear()
for m in used_mats:
    body_obj.data.materials.append(m)
for p, oi in zip(body_obj.data.polygons, orig_mi):
    p.material_index = remap[oi]
body_obj.data.update()
log("Body polygon material counts:", dict(Counter(body_obj.material_slots[p.material_index].material.name for p in body_obj.data.polygons)))

face_obj.data.materials.clear()
face_obj.data.materials.append(m_face)

for tm in (tpl_body, tpl_outl, tpl_face):
    if tm.users == 0:
        bpy.data.materials.remove(tm)


# ------------------------------------------------------------------ 6. Add Light Vectors & Outlines GN modifiers
def add_gn_mods(o, is_body=True):
    mlv = o.modifiers.new("Light Vectors " + o.name, 'NODES')
    mlv.node_group = ng_lv
    if is_body:
        mol = o.modifiers.new("Outlines " + o.name, 'NODES')
        mol.node_group = ng_ol
        ids = {it.name: it.identifier for it in ng_ol.interface.items_tree
               if it.item_type == 'SOCKET' and it.in_out == 'INPUT'}
        ins = mol.properties.inputs
        getattr(ins, ids['Base Geometry']).value = True
        getattr(ins, ids['Use Vertex Colors?']).value = True
        getattr(ins, ids['Outline Thickness']).value = 0.25
        vc = getattr(ins, ids['Vertex Colors'])
        vc.type = 'ATTRIBUTE'
        vc.attribute_name = "Col"
        pairs = [
            ('Body', 'Body Outline', m_body, om_body),
            ('Dress', 'Dress Outline', m_dress, om_dress),
            ('Dress 2', 'Dress 2 Outline', m_body2, om_body2),
            ('Other', 'Other Outline', m_fx, om_fx),
            ('Hair', 'Hair Outline', m_hair, om_hair),
        ]
        for ka, kb, ma, mb in pairs:
            if ka in ids and kb in ids:
                getattr(ins, ids[ka]).value = ma
                getattr(ins, ids[kb]).value = mb


add_gn_mods(body_obj, is_body=True)
add_gn_mods(face_obj, is_body=False)

bpy.data.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
bpy.ops.file.pack_all()
bpy.ops.wm.save_as_mainfile(filepath=STAGE_OUT, compress=True)
log("SAVED STAGED BLEND:", STAGE_OUT, "bones:", len(arm.data.bones))
