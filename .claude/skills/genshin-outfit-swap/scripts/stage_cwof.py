"""Stage La Signora (Crimson Witch of Flames) PMX model (cwof.pmx + Genshin Diffuse/Lightmap textures)
into a Blender 5.2 Festivity v3.4 Genshin-compatible .blend ready for build_lineup.py.

Usage:
  blender -b --factory-startup --python stage_cwof.py -- \
    <cwof_dir> <template_festivity.blend> <neutral_ramp.png> <tex_out_dir> <stage_out.blend>
"""
import bpy, bmesh, os, sys, struct, shutil
import numpy as np
from collections import Counter
from mathutils import Matrix, Vector

argv = sys.argv[sys.argv.index("--") + 1:]
CWOF_DIR, TPL_BLEND, RAMP_SRC, TEX_OUT, STAGE_OUT = argv[:5]
os.makedirs(TEX_OUT, exist_ok=True)
os.makedirs(os.path.dirname(os.path.abspath(STAGE_OUT)), exist_ok=True)

PREFIX = "Monster_LaSignora_CrimsonWitch"


def log(*a):
    print("[stage_cwof]", *a, flush=True)


# ------------------------------------------------------------------ 1. Parse PMX 2.0 binary
def load_pmx(path):
    with open(path, 'rb') as f:
        data = f.read()
    pos = 0
    sig = data[pos:pos + 4]; pos += 4
    assert sig == b'PMX ', f"Not PMX: {sig}"
    pos += 4  # version
    gcount = data[pos]; pos += 1
    globals_ = list(data[pos:pos + gcount]); pos += gcount
    enc = 'utf-16-le' if globals_[0] == 0 else 'utf-8'
    add_uv = globals_[1]
    v_sz, t_sz, m_sz, b_sz, mo_sz, r_sz = globals_[2:8]

    def r_text():
        nonlocal pos
        n = struct.unpack_from('<i', data, pos)[0]; pos += 4
        s = data[pos:pos + n].decode(enc, errors='replace'); pos += n
        return s

    def r_idx(sz, unsigned=False):
        nonlocal pos
        fmt = ({1: '<B', 2: '<H', 4: '<I'} if unsigned else {1: '<b', 2: '<h', 4: '<i'})[sz]
        val = struct.unpack_from(fmt, data, pos)[0]; pos += sz
        return val

    for _ in range(4):
        r_text()
    nv = struct.unpack_from('<i', data, pos)[0]; pos += 4
    verts, normals, uvs, weights = [], [], [], []
    for _ in range(nv):
        x, y, z = struct.unpack_from('<3f', data, pos); pos += 12
        nx, ny, nz = struct.unpack_from('<3f', data, pos); pos += 12
        u, v = struct.unpack_from('<2f', data, pos); pos += 8
        pos += 16 * add_uv
        wt = data[pos]; pos += 1
        if wt == 0:
            ws = [(r_idx(b_sz), 1.0)]
        elif wt == 1:
            b0, b1 = r_idx(b_sz), r_idx(b_sz)
            w0 = struct.unpack_from('<f', data, pos)[0]; pos += 4
            ws = [(b0, w0), (b1, 1.0 - w0)]
        elif wt in (2, 4):
            bs = [r_idx(b_sz) for _ in range(4)]
            wf = struct.unpack_from('<4f', data, pos); pos += 16
            ws = [(b, w) for b, w in zip(bs, wf) if b >= 0 and w > 0]
        elif wt == 3:
            b0, b1 = r_idx(b_sz), r_idx(b_sz)
            w0 = struct.unpack_from('<f', data, pos)[0]; pos += 4
            pos += 36
            ws = [(b0, w0), (b1, 1.0 - w0)]
        pos += 4  # edge scale
        verts.append((x, y, z))
        normals.append((nx, ny, nz))
        uvs.append((u, 1.0 - v))
        weights.append(ws)

    ni = struct.unpack_from('<i', data, pos)[0]; pos += 4
    indices = [r_idx(v_sz, unsigned=True) for _ in range(ni)]
    nt = struct.unpack_from('<i', data, pos)[0]; pos += 4
    texs = [r_text() for _ in range(nt)]
    nm = struct.unpack_from('<i', data, pos)[0]; pos += 4
    mats = []
    for _ in range(nm):
        mn = r_text(); r_text()
        pos += 16 + 16 + 12 + 1 + 16 + 4
        tidx = r_idx(t_sz); r_idx(t_sz); pos += 1
        st = data[pos]; pos += 1
        if st == 0:
            r_idx(t_sz)
        else:
            pos += 1
        r_text()
        fcnt = struct.unpack_from('<i', data, pos)[0]; pos += 4
        mats.append(dict(name=mn, tex=texs[tidx] if 0 <= tidx < len(texs) else None, ntris=fcnt // 3))

    nb = struct.unpack_from('<i', data, pos)[0]; pos += 4
    bones = []
    for _ in range(nb):
        bn = r_text(); r_text()
        bpos = struct.unpack_from('<3f', data, pos); pos += 12
        par = r_idx(b_sz); pos += 4
        bf = struct.unpack_from('<H', data, pos)[0]; pos += 2
        if bf & 1:
            r_idx(b_sz)
        else:
            pos += 12
        if (bf & 0x100) or (bf & 0x200):
            r_idx(b_sz); pos += 4
        if bf & 0x400:
            pos += 12
        if bf & 0x800:
            pos += 24
        if bf & 0x2000:
            pos += 4
        if bf & 0x20:
            r_idx(b_sz); pos += 8
            nl = struct.unpack_from('<i', data, pos)[0]; pos += 4
            for _ in range(nl):
                r_idx(b_sz)
                if data[pos]:
                    pos += 25
                else:
                    pos += 1
        bones.append(dict(name=bn, pos=bpos, par=par))
    return dict(verts=verts, normals=normals, uvs=uvs, weights=weights, indices=indices, texs=texs, mats=mats, bones=bones)


pmx = load_pmx(os.path.join(CWOF_DIR, "cwof.pmx"))
log("Parsed cwof.pmx: verts=", len(pmx['verts']), "tris=", len(pmx['indices']) // 3, "bones=", len(pmx['bones']))

# ------------------------------------------------------------------ 2. Coordinate mapping (PMX -> Genshin Lady meters)
# Scale upper body to Lady proportions (Head z = 1.5357 m, Neck z = 1.459 m, shoulder width ~0.20 m)
S = 0.115
HEAD_Y_PMX = pmx['bones'][28]['pos'][1]  # Head = 18.849
DZ = 1.5357 - HEAD_Y_PMX * S             # -0.631935
# Lowest skirt point in PMX is y = 0 -> z_raw = DZ = -0.6319 m.
# Smoothly compress ONLY the hovering skirt below hip height (z_raw < 1.00 m) into [0.00, 1.00]
# so her upper torso/arms/wings are 100% undistorted and her floor-length gown reaches ground z=0.00!
Z_KNEE = 1.00
Z_MIN_RAW = DZ


def map_z(z_raw):
    if z_raw >= Z_KNEE:
        return z_raw
    # Linear compression from [Z_MIN_RAW, Z_KNEE] -> [0.0, Z_KNEE] with smooth blend near Z_KNEE
    u = (Z_KNEE - z_raw) / (Z_KNEE - Z_MIN_RAW)  # 0 at Z_KNEE, 1 at Z_MIN_RAW
    # Blend slope from 1.0 near Z_KNEE to compressed so skirt hangs straight and reaches z=0.0
    # Smooth C1 polynomial: f(0)=0, f'(0)=1, f(1)=Z_KNEE
    # Wait: let's check monotonic: f(u) = a*u + b*u^2 with f(1)=Z_KNEE, f'(0)=Z_KNEE-Z_MIN_RAW=1.632 -> if b=-0.632, f'(1)=1.632-1.264=0.368 > 0!
    d = Z_KNEE - Z_MIN_RAW  # 1.6319
    a = d
    b = Z_KNEE - d          # -0.6319
    drop = a * u + b * u * u
    return Z_KNEE - drop


def pmx_to_blender(x, y, z):
    zr = y * S + DZ
    return (x * S, z * S, map_z(zr))


def pmx_to_blender_upper(x, y, z):
    # For wings / upper bones / torso (no skirt compression on wings!)
    return (x * S, z * S, y * S + DZ)


# ------------------------------------------------------------------ 3. Unique bone names & Genshin Bip001 mapping
CORE_MAP = {
    'pelvis': 'Bip001 Spine',       # CWOF pelvis sits at Lady waist (z=1.168)
    'Spine': 'Bip001 Spine1',       # z=1.238
    'Spine1': 'Bip001 Spine2',      # z=1.302
    'Neck': 'Bip001 Neck',          # z=1.459
    'Head': 'Bip001 Head',          # z=1.536
}
for s in ('L', 'R'):
    for part in ('Clavicle', 'UpperArm', 'Forearm', 'Hand'):
        CORE_MAP[f'{s} {part}'] = f'Bip001 {s} {part}'
    for f in range(5):
        CORE_MAP[f'{s} Finger{f}'] = f'Bip001 {s} Finger{f}'
        CORE_MAP[f'{s} Finger{f}1'] = f'Bip001 {s} Finger{f}1'
        CORE_MAP[f'{s} Finger{f}2'] = f'Bip001 {s} Finger{f}2'
    CORE_MAP[f'UpperArm1 {s} A01'] = f'+UpperArmTwist {s} A01'
    CORE_MAP[f'UpperArm1 {s} A02'] = f'+UpperArmTwist {s} A02'

seen_b = Counter()
bone_names = []
for idx, b in enumerate(pmx['bones']):
    raw_n = b['name']
    if raw_n in CORE_MAP:
        nn = CORE_MAP[raw_n]
    elif raw_n.startswith('Hair_'):
        nn = '+Hair ' + raw_n[5:]
    elif raw_n.startswith('Tentacles_'):
        nn = '+Horn ' + raw_n
    elif raw_n.startswith('+'):
        nn = raw_n
    else:
        nn = '+' + raw_n
    seen_b[nn] += 1
    if seen_b[nn] > 1:
        nn = f"{nn}_{seen_b[nn]}"
    bone_names.append(nn)

# ------------------------------------------------------------------ 4. Prepare lightmap & ramp textures
bpy.ops.wm.read_factory_settings(use_empty=True)

ramp_dst = os.path.join(TEX_OUT, f"{PREFIX}_Shadow_Ramp.png")
shutil.copyfile(RAMP_SRC, ramp_dst)


def remap_body_lm(src_path, dst_path):
    """CWOF Body_Tex_Lightmap stores skin on alpha ~0.31 and cloth/armor on alpha ~1.0.
    Swap 0.31 <-> 1.0 so skin lands on neutral_ramp's peach skin band (1.0) and armor on cool band (0.3)!"""
    im = bpy.data.images.load(src_path)
    im.alpha_mode = 'CHANNEL_PACKED'
    w, h = im.size
    a = np.empty(w * h * 4, np.float32)
    im.pixels.foreach_get(a)
    bpy.data.images.remove(im)
    a = a.reshape(h, w, 4)
    al = a[..., 3]
    is_skin_id = (al > 0.20) & (al < 0.42)
    is_armor_id = (al > 0.85)
    new_al = al.copy()
    new_al[is_skin_id] = 1.0
    new_al[is_armor_id] = 0.30
    a[..., 3] = new_al
    # Keep G (AO) at least 0.45 on skin band so skin isn't shadowed dark
    a[..., 1] = np.where(is_skin_id, np.clip(a[..., 1], 0.45, 0.55), a[..., 1])
    out = bpy.data.images.new("cwof_body_lm", w, h, alpha=True)
    out.colorspace_settings.name = 'Non-Color'
    out.pixels.foreach_set(a.ravel())
    out.filepath_raw = dst_path
    out.file_format = 'PNG'
    out.save()
    bpy.data.images.remove(out)
    return dst_path


def copy_lm_no_skin_band(src_path, dst_path):
    """For Dress and Wings (no bare skin), move alpha ~1.0 -> 0.0 so white/gold/red cloth never hits the peach skin ramp row."""
    im = bpy.data.images.load(src_path)
    im.alpha_mode = 'CHANNEL_PACKED'
    w, h = im.size
    a = np.empty(w * h * 4, np.float32)
    im.pixels.foreach_get(a)
    bpy.data.images.remove(im)
    a = a.reshape(h, w, 4)
    a[..., 3] = np.where(a[..., 3] > 0.85, 0.0, a[..., 3])
    out = bpy.data.images.new("cwof_cloth_lm", w, h, alpha=True)
    out.colorspace_settings.name = 'Non-Color'
    out.pixels.foreach_set(a.ravel())
    out.filepath_raw = dst_path
    out.file_format = 'PNG'
    out.save()
    bpy.data.images.remove(out)
    return dst_path


body_df_p = os.path.join(CWOF_DIR, "Monster_LaSignora_Harbinger_Body_Tex_Diffuse.png")
skirt_df_p = os.path.join(CWOF_DIR, "Monster_LaSignora_Harbinger_Skirt_Tex_Diffuse.png")
wing_df_p = os.path.join(CWOF_DIR, "Monster_LaSignora_Harbinger_Wing_Tex_Diffuse.png")

body_lm_p = remap_body_lm(os.path.join(CWOF_DIR, "Monster_LaSignora_Harbinger_Body_Tex_Lightmap.png"),
                          os.path.join(TEX_OUT, f"{PREFIX}_Body_Lightmap.png"))
skirt_lm_p = copy_lm_no_skin_band(os.path.join(CWOF_DIR, "Monster_LaSignora_Harbinger_Skirt_Tex_Lightmap.png"),
                                  os.path.join(TEX_OUT, f"{PREFIX}_Dress_Lightmap.png"))
wing_lm_p = copy_lm_no_skin_band(os.path.join(CWOF_DIR, "Monster_LaSignora_Harbinger_Wing_Tex_Lightmap.png"),
                                 os.path.join(TEX_OUT, f"{PREFIX}_Wing_Lightmap.png"))

# ------------------------------------------------------------------ 5. Build Armature with synthetic Lady Pelvis + Legs
arm_data = bpy.data.armatures.new(PREFIX)
arm = bpy.data.objects.new(PREFIX, arm_data)
bpy.context.scene.collection.objects.link(arm)
bpy.context.view_layer.objects.active = arm
arm.select_set(True)
bpy.ops.object.mode_set(mode='EDIT')
ebs = arm.data.edit_bones

# Synthetic Lady lower body (Pelvis + L/R Thigh, Calf, Foot, Toe0) matching Lady standard coords
# so conform.py refits CWOF cleanly as a Lady onto Barbara!
LADY_LOWER = {
    'Bip001':            (Vector((0.0, -0.030, 1.017)), None),
    'Bip001 Pelvis':     (Vector((0.0, -0.030, 1.017)), 'Bip001'),
    'Bip001 L Thigh':    (Vector(( 0.088, -0.044, 1.014)), 'Bip001 Pelvis'),
    'Bip001 L Calf':     (Vector(( 0.059, -0.027, 0.556)), 'Bip001 L Thigh'),
    'Bip001 L Foot':     (Vector(( 0.029,  0.013, 0.107)), 'Bip001 L Calf'),
    'Bip001 L Toe0':     (Vector(( 0.040, -0.071, 0.000)), 'Bip001 L Foot'),
    'Bip001 R Thigh':    (Vector((-0.088, -0.044, 1.014)), 'Bip001 Pelvis'),
    'Bip001 R Calf':     (Vector((-0.059, -0.027, 0.556)), 'Bip001 R Thigh'),
    'Bip001 R Foot':     (Vector((-0.029,  0.013, 0.107)), 'Bip001 R Calf'),
    'Bip001 R Toe0':     (Vector((-0.040, -0.071, 0.000)), 'Bip001 R Foot'),
}
for bn, (h, pn) in LADY_LOWER.items():
    eb = ebs.new(bn)
    eb.head = h
    eb.tail = h + Vector((0, 0, -0.08 if 'Pelvis' not in bn and bn != 'Bip001' else 0.08))
    if pn:
        eb.parent = ebs[pn]

# Add all 148 PMX bones
is_wing_bone = [any(k in b['name'] for k in ('Wing', 'Spikes', 'Sword')) for b in pmx['bones']]
b_pos_bl = []
for i, b in enumerate(pmx['bones']):
    x, y, z = b['pos']
    p = Vector(pmx_to_blender_upper(x, y, z) if is_wing_bone[i] else pmx_to_blender(x, y, z))
    b_pos_bl.append(p)
    eb = ebs.new(bone_names[i])
    eb.head = p
    eb.tail = p + Vector((0, 0, 0.05))

# Set parents & clean tails
for i, b in enumerate(pmx['bones']):
    eb = ebs[bone_names[i]]
    if b['par'] >= 0:
        eb.parent = ebs[bone_names[b['par']]]
    else:
        # CWOF root ('pelvis' -> Bip001 Spine) attaches under Bip001 Pelvis!
        eb.parent = ebs['Bip001 Pelvis']
    # Skirt/Hem/Wing/Spikes bones originally parented to CWOF pelvis (idx 0): keep Wings/Spikes on Bip001 Spine2, Skirt/Hem on Bip001 Pelvis!
    if b['par'] == 0:
        if is_wing_bone[i]:
            eb.parent = ebs['Bip001 Spine2']
        elif any(k in b['name'] for k in ('Skirt', 'Hem')):
            eb.parent = ebs['Bip001 Pelvis']

# Point tails toward first child where available
for i, b in enumerate(pmx['bones']):
    eb = ebs[bone_names[i]]
    ch = [ebs[bone_names[j]] for j, b2 in enumerate(pmx['bones']) if b2['par'] == i]
    if ch:
        tgt = ch[0].head
        if (tgt - eb.head).length > 1e-4:
            eb.tail = tgt

bpy.ops.object.mode_set(mode='OBJECT')

# ------------------------------------------------------------------ 6. Build Meshes (Face, Body, Dress, Wings)
# Split triangles by PMX material: 0=head(Body_Tex), 1=dress(Skirt_Tex), 2=wings(Wing_Tex)
# Within mat 0 ('head'): separate Face skin island, DROP donor hair + eye-covering moth mask + moth horns!
im_b = bpy.data.images.load(body_df_p)
im_b.alpha_mode = 'CHANNEL_PACKED'
bw, bh = im_b.size
px_b = np.empty(bw * bh * 4, np.float32)
im_b.pixels.foreach_get(px_b)
px_b = px_b.reshape(bh, bw, 4)
bpy.data.images.remove(im_b)

# Build submesh helper
def build_mesh_obj(name, tri_list, use_upper_coords=False, weld_dist=1e-4):
    used_v = sorted({vi for t in tri_list for vi in t})
    vmap = {old: new for new, old in enumerate(used_v)}
    if use_upper_coords:
        bverts = [pmx_to_blender_upper(*pmx['verts'][vi]) for vi in used_v]
    else:
        bverts = [pmx_to_blender(*pmx['verts'][vi]) for vi in used_v]
    bfaces = [(vmap[a], vmap[c], vmap[b]) for (a, b, c) in tri_list]  # flip winding for MMD->Blender
    me = bpy.data.meshes.new(name)
    me.from_pydata(bverts, [], bfaces)
    uv0 = me.uv_layers.new(name="UV0")
    uv1 = me.uv_layers.new(name="UV1")
    for poly in me.polygons:
        for li in poly.loop_indices:
            vi_old = used_v[me.loops[li].vertex_index]
            u, v = pmx['uvs'][vi_old]
            uv0.data[li].uv = (u, v)
            uv1.data[li].uv = (u, v)
    me.uv_layers.active = uv0
    uv0.active_render = True
    col_attr = me.color_attributes.new(name="Col", type='BYTE_COLOR', domain='CORNER')
    cols = np.tile(np.array([1.0, 0.5, 0.5, 0.5], np.float32), (len(me.loops), 1))
    col_attr.data.foreach_set("color", cols.ravel())
    me.color_attributes.active_color = col_attr
    me.color_attributes.render_color_index = 0

    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    obj.parent = arm
    mod = obj.modifiers.new("Armature", 'ARMATURE')
    mod.object = arm

    # Vertex groups
    vg_map = {}
    for new_i, old_i in enumerate(used_v):
        for bi, w in pmx['weights'][old_i]:
            if bi < 0 or bi >= len(bone_names) or w <= 0:
                continue
            bn = bone_names[bi]
            g = vg_map.get(bn)
            if g is None:
                g = obj.vertex_groups.new(name=bn)
                vg_map[bn] = g
            g.add([new_i], float(w), 'ADD')

    if weld_dist > 0:
        bm = bmesh.new()
        bm.from_mesh(me)
        nv0 = len(bm.verts)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=weld_dist)
        bm.to_mesh(me)
        bm.free()
        log(f"  {name:8s}: welded verts {nv0}->{len(me.vertices)}, polys={len(me.polygons)}")
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    me.update()
    return obj


# Collect triangles per PMX material
mat_tris = [[], [], []]
foff = 0
for mi, m in enumerate(pmx['mats']):
    for ti in range(foff, foff + m['ntris']):
        mat_tris[mi].append((pmx['indices'][3 * ti], pmx['indices'][3 * ti + 1], pmx['indices'][3 * ti + 2]))
    foff += m['ntris']

# Load Body lightmap alpha BEFORE welding so we separate Face (Head-weighted + skin lmA~0.31) cleanly!
im_lm_orig = bpy.data.images.load(os.path.join(CWOF_DIR, "Monster_LaSignora_Harbinger_Body_Tex_Lightmap.png"))
im_lm_orig.alpha_mode = 'CHANNEL_PACKED'
lw, lh = im_lm_orig.size
px_l = np.empty(lw * lh * 4, np.float32)
im_lm_orig.pixels.foreach_get(px_l)
px_l = px_l.reshape(lh, lw, 4)
bpy.data.images.remove(im_lm_orig)

# Classify each PMX mat-0 triangle BEFORE welding: Face vs Hair/Mask/Horns (drop) vs Outfit Body!
head_b_idx = 28  # Head
hair_horn_idxs = {i for i, b in enumerate(pmx['bones']) if b['name'].startswith(('Hair_', 'Tentacles_'))}
face_tris, body_tris, drop_tris = [], [], []
for (a, b, c) in mat_tris[0]:
    vs = (a, b, c)
    # Dominant bone of each vertex
    doms = [max(pmx['weights'][v], key=lambda t: t[1])[0] if pmx['weights'][v] else -1 for v in vs]
    zs = [pmx['verts'][v][1] for v in vs]  # PMX Y = height (Neck=18.18, Head=18.85)
    # Check lightmap alpha (0.31 = skin, 0.70 = hair, 1.0 = armor/mask)
    lmas = [px_l[int((pmx['uvs'][v][1] % 1) * lh) % lh, int((pmx['uvs'][v][0] % 1) * lw) % lw, 3] for v in vs]
    if any(d in hair_horn_idxs for d in doms):
        drop_tris.append((a, b, c))
    elif all(d == head_b_idx for d in doms):
        if sum(1 for la in lmas if 0.20 < la < 0.42) >= 2 and min(zs) >= 18.60 and max(zs) <= 19.65:
            face_tris.append((a, b, c))
        else:
            drop_tris.append((a, b, c))
    elif sum(1 for d in doms if d == head_b_idx) >= 2 and min(zs) >= 18.70:
        if sum(1 for la in lmas if 0.20 < la < 0.42) >= 2 and max(zs) <= 19.65:
            face_tris.append((a, b, c))
        else:
            drop_tris.append((a, b, c))
    else:
        body_tris.append((a, b, c))

log(f"  Pre-weld mat-0 split: face_tris={len(face_tris)}, body_tris={len(body_tris)}, dropped_head_tris={len(drop_tris)}")
face_obj = build_mesh_obj("Face", face_tris, use_upper_coords=False, weld_dist=2e-4)
raw_body = build_mesh_obj("Body", body_tris, use_upper_coords=False, weld_dist=2e-4)
log(f"  Split CWOF: Face={len(face_obj.data.vertices)} verts, Body(outfit)={len(raw_body.data.vertices)} verts")

dress_obj = build_mesh_obj("Dress", mat_tris[1], use_upper_coords=False, weld_dist=2e-4)
wings_obj = build_mesh_obj("Wings", mat_tris[2], use_upper_coords=True, weld_dist=2e-4)

# ------------------------------------------------------------------ 7. Festivity v3.4 Materials & Outlines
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


ramp_im = load_img(ramp_dst, 'sRGB')


def make_mat(name, df_p, lm_p):
    m = tpl_body.copy()
    m.name = name
    m.use_backface_culling = False
    df_im = load_img(df_p, 'sRGB')
    lm_im = load_img(lm_p, 'Non-Color')
    for n in m.node_tree.nodes:
        if n.type == 'TEX_IMAGE':
            if 'Diffuse' in n.name:
                n.image = df_im
            elif 'Lightmap' in n.name:
                n.image = lm_im
            elif 'Normalmap' in n.name:
                n.image = None
        elif n.type == 'GROUP' and 'Ramp' in n.name:
            rg = n.node_tree.copy()
            rg.name = f"{name} Shadow Ramp"
            n.node_tree = rg
            for rn in rg.nodes:
                if rn.type == 'TEX_IMAGE':
                    rn.image = ramp_im
        elif n.type == 'GROUP' and 'Body' in n.name:
            ins = n.inputs
            ins['Use Alpha'].default_value = 0.0
            ins['Use Normal Map'].default_value = 0.0
            ins['Use Lightmap AO'].default_value = 1.0
            ins['Use Vertex Color AO'].default_value = 1.0
            ins['Use Shadow Ramp'].default_value = 1.0
            ins['Enable Metallics?'].default_value = 1.0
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
            n.inputs['Use Alpha'].default_value = 0.0
            for k in ('Use Material 2', 'Use Material 3', 'Use Material 4', 'Use Material 5'):
                if k in n.inputs:
                    n.inputs[k].default_value = 1.0
    return m, om


m_body, om_body = make_mat("HoYoverse - CrimsonWitch Body", body_df_p, body_lm_p)
m_dress, om_dress = make_mat("HoYoverse - CrimsonWitch Dress", skirt_df_p, skirt_lm_p)
m_wings, om_wings = make_mat("HoYoverse - CrimsonWitch Wings", wing_df_p, wing_lm_p)

m_face = tpl_face.copy()
m_face.name = "HoYoverse - CrimsonWitch Face"
f_im = load_img(body_df_p, 'sRGB')
for n in m_face.node_tree.nodes:
    if n.type == 'TEX_IMAGE' and 'Diffuse' in n.name:
        n.image = f_im

raw_body.data.materials.append(m_body)
dress_obj.data.materials.append(m_dress)
wings_obj.data.materials.append(m_wings)
face_obj.data.materials.append(m_face)

for tm in (tpl_body, tpl_outl, tpl_face):
    if tm.users == 0:
        bpy.data.materials.remove(tm)


def add_gn(o, mat_pair=None):
    mlv = o.modifiers.new("Light Vectors " + o.name, 'NODES')
    mlv.node_group = ng_lv
    if mat_pair:
        ma, mb = mat_pair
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
        getattr(ins, ids['Body']).value = ma
        getattr(ins, ids['Body Outline']).value = mb


add_gn(raw_body, (m_body, om_body))
add_gn(dress_obj, (m_dress, om_dress))
add_gn(wings_obj, (m_wings, om_wings))
add_gn(face_obj, None)

bpy.data.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
bpy.ops.file.pack_all()
bpy.ops.wm.save_as_mainfile(filepath=STAGE_OUT, compress=True)
log("SAVED", STAGE_OUT, "bones:", len(arm.data.bones))
