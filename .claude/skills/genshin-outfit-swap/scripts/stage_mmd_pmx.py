"""Stage Japanese-rigged MMD PMX models (La Signora Default & Xiangling New Year's Cheer)
into Blender 5.2 Festivity v3.4 .blend files ready for build_lineup.py.

Usage:
  blender -b --factory-startup --python stage_mmd_pmx.py -- \
    <mode:signora|xiangling> <pmx_path> <template_festivity.blend> <extra_tex_dir> <neutral_ramp.png> <tex_out_dir> <stage_out.blend>
"""
import bpy, bmesh, os, sys, struct, shutil
import numpy as np
from collections import Counter
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
MODE, PMX_PATH, TPL_BLEND, EXTRA_DIR, NEUTRAL_RAMP, TEX_OUT, STAGE_OUT = argv[:7]
PMX_DIR = os.path.dirname(os.path.abspath(PMX_PATH))
os.makedirs(TEX_OUT, exist_ok=True)
os.makedirs(os.path.dirname(os.path.abspath(STAGE_OUT)), exist_ok=True)


def log(*a):
    print(f"[stage_mmd:{MODE}]", *a, flush=True)


# ------------------------------------------------------------------ 1. Parse PMX 2.0 binary
def load_pmx(path):
    with open(path, 'rb') as f:
        data = f.read()
    pos = 0
    assert data[pos:pos + 4] == b'PMX ', "Not a PMX file"
    pos += 8
    gcount = data[pos]; pos += 1
    gl = list(data[pos:pos + gcount]); pos += gcount
    enc = 'utf-16-le' if gl[0] == 0 else 'utf-8'
    add_uv = gl[1]
    v_sz, t_sz, m_sz, b_sz = gl[2:6]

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
        pos += 4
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
        pos += 65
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
                pos += 25 if data[pos] else 1
        bones.append(dict(name=bn, pos=bpos, par=par))
    return dict(verts=verts, normals=normals, uvs=uvs, weights=weights, indices=indices, texs=texs, mats=mats, bones=bones)


pmx = load_pmx(PMX_PATH)
log(f"Loaded {os.path.basename(PMX_PATH)}: verts={len(pmx['verts'])} tris={len(pmx['indices'])//3} bones={len(pmx['bones'])}")

# ------------------------------------------------------------------ 2. Coordinate mapping (PMX -> Genshin meters)
b_by_name = {b['name']: i for i, b in enumerate(pmx['bones'])}
head_y = pmx['bones'][b_by_name['頭']]['pos'][1]

if MODE == 'signora':
    PREFIX = "Monster_LaSignora_Default"
    S = 1.5357 / head_y  # Lady height (Head z=1.5357)
    # Signora's heels sit at y=0 (z=0), while her trailing back train drops to y=-4.49 (-0.344 m).
    # Smoothly C1-compress ONLY points below z=0.35 m so her heels stay exact and her floor train rests at z=0.0!
    Z_MIN_RAW = min(v[1] for v in pmx['verts']) * S
    Z_KNEE = 0.35

    def map_z(z_raw):
        if z_raw >= Z_KNEE or Z_MIN_RAW >= 0.0:
            return z_raw
        u = (Z_KNEE - z_raw) / (Z_KNEE - Z_MIN_RAW)
        d = Z_KNEE - Z_MIN_RAW
        a = d
        b = Z_KNEE - d
        return Z_KNEE - (a * u + b * u * u)

    def to_bl(x, y, z, compress=True):
        zr = y * S
        return (x * S, z * S, map_z(zr) if compress else zr)
else:
    PREFIX = "Avatar_Girl_Pole_XianglingCostumeNewYear"
    S = 1.3270 / head_y  # Girl height (Head z=1.3270, exact Barbara)

    def to_bl(x, y, z, compress=False):
        return (x * S, z * S, y * S)


# ------------------------------------------------------------------ 3. MMD Japanese skeleton -> Genshin Bip001
# Fold MMD twist helpers & duplicate non-D leg bones cleanly into their core Bip001 bones!
MMD_CORE = {
    '腰': 'Bip001',
    '下半身': 'Bip001 Pelvis',
    '上半身': 'Bip001 Spine',
    '上半身3': 'Bip001 Spine1',
    '上半身2': 'Bip001 Spine2',
    '首': 'Bip001 Neck',
    '頭': 'Bip001 Head',
    '左肩': 'Bip001 L Clavicle', '左肩P': 'Bip001 L Clavicle', '左肩C': 'Bip001 L Clavicle',
    '右肩': 'Bip001 R Clavicle', '右肩P': 'Bip001 R Clavicle', '右肩C': 'Bip001 R Clavicle',
    '左腕': 'Bip001 L UpperArm', '左腕捩': 'Bip001 L UpperArm', '左腕捩1': 'Bip001 L UpperArm', '左腕捩2': 'Bip001 L UpperArm', '左腕捩3': 'Bip001 L UpperArm',
    '右腕': 'Bip001 R UpperArm', '右腕捩': 'Bip001 R UpperArm', '右腕捩1': 'Bip001 R UpperArm', '右腕捩2': 'Bip001 R UpperArm', '右腕捩3': 'Bip001 R UpperArm',
    '左ひじ': 'Bip001 L Forearm', '左ひじ補助': 'Bip001 L Forearm', '+左ひじ補助': 'Bip001 L Forearm',
    '左手捩': 'Bip001 L Forearm', '左手捩1': 'Bip001 L Forearm', '左手捩2': 'Bip001 L Forearm', '左手捩3': 'Bip001 L Forearm',
    '右ひじ': 'Bip001 R Forearm', '右ひじ補助': 'Bip001 R Forearm', '+右ひじ補助': 'Bip001 R Forearm',
    '右手捩': 'Bip001 R Forearm', '右手捩1': 'Bip001 R Forearm', '右手捩2': 'Bip001 R Forearm', '右手捩3': 'Bip001 R Forearm',
    '左手首': 'Bip001 L Hand', '左手先': 'Bip001 L Hand', '左ダミー': 'Bip001 L Hand',
    '右手首': 'Bip001 R Hand', '右手先': 'Bip001 R Hand', '右ダミー': 'Bip001 R Hand',
    '左足D': 'Bip001 L Thigh', '左足': 'Bip001 L Thigh', '腰キャンセル左': 'Bip001 L Thigh',
    '右足D': 'Bip001 R Thigh', '右足': 'Bip001 R Thigh', '腰キャンセル右': 'Bip001 R Thigh',
    '左ひざD': 'Bip001 L Calf', '左ひざ': 'Bip001 L Calf',
    '右ひざD': 'Bip001 R Calf', '右ひざ': 'Bip001 R Calf',
    '左足首D': 'Bip001 L Foot', '左足首': 'Bip001 L Foot',
    '右足首D': 'Bip001 R Foot', '右足首': 'Bip001 R Foot',
    '左足先EX': 'Bip001 L Toe0', '左つま先': 'Bip001 L Toe0',
    '右足先EX': 'Bip001 R Toe0', '右つま先': 'Bip001 R Toe0',
}
for jp_s, s in (('左', 'L'), ('右', 'R')):
    # Thumb 0,1,2 -> Finger0, 01, 02
    MMD_CORE[f'{jp_s}親指０'] = f'Bip001 {s} Finger0'
    MMD_CORE[f'{jp_s}親指１'] = f'Bip001 {s} Finger01'
    MMD_CORE[f'{jp_s}親指２'] = f'Bip001 {s} Finger02'
    MMD_CORE[f'{jp_s}親指先'] = f'Bip001 {s} Finger02'
    for fi, jpf in ((1, '人指'), (2, '中指'), (3, '薬指'), (4, '小指')):
        MMD_CORE[f'{jp_s}{jpf}１'] = f'Bip001 {s} Finger{fi}'
        MMD_CORE[f'{jp_s}{jpf}２'] = f'Bip001 {s} Finger{fi}1'
        MMD_CORE[f'{jp_s}{jpf}３'] = f'Bip001 {s} Finger{fi}2'
        MMD_CORE[f'{jp_s}{jpf}先'] = f'Bip001 {s} Finger{fi}2'

# Primary source bone per canonical Bip001 bone (for exact joint position!)
CANON_SRC = {
    'Bip001': ('腰', 'センター'),
    'Bip001 Pelvis': ('下半身', '腰'),
    'Bip001 Spine': ('上半身',),
    'Bip001 Spine1': ('上半身3',),  # if missing (Signora), synthesized at midpoint of Spine and Spine2!
    'Bip001 Spine2': ('上半身2',),
    'Bip001 Neck': ('首',),
    'Bip001 Head': ('頭',),
    'Bip001 L Clavicle': ('左肩',), 'Bip001 R Clavicle': ('右肩',),
    'Bip001 L UpperArm': ('左腕',), 'Bip001 R UpperArm': ('右腕',),
    'Bip001 L Forearm': ('左ひじ',), 'Bip001 R Forearm': ('右ひじ',),
    'Bip001 L Hand': ('左手首',), 'Bip001 R Hand': ('右手首',),
    'Bip001 L Thigh': ('左足D', '左足'), 'Bip001 R Thigh': ('右足D', '右足'),
    'Bip001 L Calf': ('左ひざD', '左ひざ'), 'Bip001 R Calf': ('右ひざD', '右ひざ'),
    'Bip001 L Foot': ('左足首D', '左足首'), 'Bip001 R Foot': ('右足首D', '右足首'),
    'Bip001 L Toe0': ('左足先EX', '左つま先'), 'Bip001 R Toe0': ('右足先EX', '右つま先'),
}
for jp_s, s in (('左', 'L'), ('右', 'R')):
    CANON_SRC[f'Bip001 {s} Finger0'] = (f'{jp_s}親指０',)
    CANON_SRC[f'Bip001 {s} Finger01'] = (f'{jp_s}親指１',)
    CANON_SRC[f'Bip001 {s} Finger02'] = (f'{jp_s}親指２',)
    for fi, jpf in ((1, '人指'), (2, '中指'), (3, '薬指'), (4, '小指')):
        CANON_SRC[f'Bip001 {s} Finger{fi}'] = (f'{jp_s}{jpf}１',)
        CANON_SRC[f'Bip001 {s} Finger{fi}1'] = (f'{jp_s}{jpf}２',)
        CANON_SRC[f'Bip001 {s} Finger{fi}2'] = (f'{jp_s}{jpf}３',)

CORE_PARENTS = {
    'Bip001': None,
    'Bip001 Pelvis': 'Bip001',
    'Bip001 Spine': 'Bip001 Pelvis',
    'Bip001 Spine1': 'Bip001 Spine',
    'Bip001 Spine2': 'Bip001 Spine1',
    'Bip001 Neck': 'Bip001 Spine2',
    'Bip001 Head': 'Bip001 Neck',
}
for s in ('L', 'R'):
    CORE_PARENTS.update({
        f'Bip001 {s} Clavicle': 'Bip001 Spine2',
        f'Bip001 {s} UpperArm': f'Bip001 {s} Clavicle',
        f'Bip001 {s} Forearm': f'Bip001 {s} UpperArm',
        f'Bip001 {s} Hand': f'Bip001 {s} Forearm',
        f'Bip001 {s} Thigh': 'Bip001 Pelvis',
        f'Bip001 {s} Calf': f'Bip001 {s} Thigh',
        f'Bip001 {s} Foot': f'Bip001 {s} Calf',
        f'Bip001 {s} Toe0': f'Bip001 {s} Foot',
    })
    for fi in range(5):
        CORE_PARENTS[f'Bip001 {s} Finger{fi}'] = f'Bip001 {s} Hand'
        CORE_PARENTS[f'Bip001 {s} Finger{fi}1'] = f'Bip001 {s} Finger{fi}'
        CORE_PARENTS[f'Bip001 {s} Finger{fi}2'] = f'Bip001 {s} Finger{fi}1'

# Assign every PMX bone index -> target Blender bone name
seen_extra = Counter()
pmx_to_bl_bone = {}
extra_bones = []  # (bl_name, pmx_idx)

for bi, b in enumerate(pmx['bones']):
    raw = b['name']
    if raw in MMD_CORE:
        pmx_to_bl_bone[bi] = MMD_CORE[raw]
        continue
    # Skip IK / control bones that shouldn't be deform bones
    if raw in ('操作中心', '全ての親', 'センター', 'センター.001', 'センター先', 'グルーブ', '両目') or 'ＩＫ' in raw or 'IK' in raw:
        pmx_to_bl_bone[bi] = 'Bip001'
        continue
    if raw in ('左目', '右目', '左目先', '右目先'):
        pmx_to_bl_bone[bi] = 'Bip001 Head'
        continue
    # Semantic prefixes for head accessories vs hair vs cloth
    if raw == '帽':
        nn = '+Hat 01'
    elif raw == 'Earring':
        nn = '+Earring 01'
    elif raw == '尾':
        nn = '+CoatBow 01'  # Xiangling New Year costume back bow/puff (NOT an animal tail!)
    elif any(k in raw for k in ('Hair', 'hair', '髮', '辮', '前髮', '側髮')):
        nn = '+Hair ' + raw
    else:
        nn = '+' + raw.lstrip('+')
    # Keep under 55 bytes UTF-8
    nn = nn[:48]
    seen_extra[nn] += 1
    if seen_extra[nn] > 1:
        nn = f"{nn}_{seen_extra[nn]}"
    pmx_to_bl_bone[bi] = nn
    extra_bones.append((nn, bi))

# ------------------------------------------------------------------ 4. Build Blender Scene & Armature
bpy.ops.wm.read_factory_settings(use_empty=True)
arm_data = bpy.data.armatures.new(PREFIX)
arm = bpy.data.objects.new(PREFIX, arm_data)
bpy.context.scene.collection.objects.link(arm)
bpy.context.view_layer.objects.active = arm
arm.select_set(True)
bpy.ops.object.mode_set(mode='EDIT')
ebs = arm.data.edit_bones

# Compute core bone positions
core_pos = {}
for cn, cands in CANON_SRC.items():
    for cand in cands:
        if cand in b_by_name:
            x, y, z = pmx['bones'][b_by_name[cand]]['pos']
            core_pos[cn] = Vector(to_bl(x, y, z, compress=False))
            break
if 'Bip001 Spine1' not in core_pos:
    core_pos['Bip001 Spine1'] = 0.5 * (core_pos['Bip001 Spine'] + core_pos['Bip001 Spine2'])
# Ensure Pelvis is cleanly at hip midpoint Z (on Signora, 下半身 is at Spine height y=14.47 while hips are at y=13.27!)
hip_mid = 0.5 * (core_pos['Bip001 L Thigh'] + core_pos['Bip001 R Thigh'])
if core_pos['Bip001 Pelvis'].z > hip_mid.z + 0.05:
    core_pos['Bip001 Pelvis'] = Vector((0.0, hip_mid.y, hip_mid.z))
    core_pos['Bip001'] = core_pos['Bip001 Pelvis'].copy()

for cn in CORE_PARENTS:
    eb = ebs.new(cn)
    eb.head = core_pos[cn]
    eb.tail = core_pos[cn] + Vector((0, 0, 0.06))
for cn, pn in CORE_PARENTS.items():
    if pn and pn in ebs:
        ebs[cn].parent = ebs[pn]

# Point core tails along children for clean bone rolls
CHILD_HINT = {
    'Bip001 Pelvis': 'Bip001 Spine', 'Bip001 Spine': 'Bip001 Spine1', 'Bip001 Spine1': 'Bip001 Spine2',
    'Bip001 Spine2': 'Bip001 Neck', 'Bip001 Neck': 'Bip001 Head',
}
for s in ('L', 'R'):
    CHILD_HINT.update({
        f'Bip001 {s} Clavicle': f'Bip001 {s} UpperArm',
        f'Bip001 {s} UpperArm': f'Bip001 {s} Forearm',
        f'Bip001 {s} Forearm': f'Bip001 {s} Hand',
        f'Bip001 {s} Thigh': f'Bip001 {s} Calf',
        f'Bip001 {s} Calf': f'Bip001 {s} Foot',
        f'Bip001 {s} Foot': f'Bip001 {s} Toe0',
    })
    for fi in range(5):
        CHILD_HINT[f'Bip001 {s} Finger{fi}'] = f'Bip001 {s} Finger{fi}1'
        CHILD_HINT[f'Bip001 {s} Finger{fi}1'] = f'Bip001 {s} Finger{fi}2'
for cn, ch in CHILD_HINT.items():
    if cn in ebs and ch in ebs and (ebs[ch].head - ebs[cn].head).length > 1e-4:
        ebs[cn].tail = ebs[ch].head.copy()

# Create extra bones (only those actually used by kept outfit/head meshes or their ancestors!)
# First create all non-Hair/non-unused extras, then we'll clean unused bones later.
for nn, bi in extra_bones:
    if nn in ebs:
        continue
    x, y, z = pmx['bones'][bi]['pos']
    p = Vector(to_bl(x, y, z, compress=(MODE == 'signora')))
    eb = ebs.new(nn)
    eb.head = p
    eb.tail = p + Vector((0, 0, 0.04))

for nn, bi in extra_bones:
    if nn not in ebs:
        continue
    par_i = pmx['bones'][bi]['par']
    par_n = pmx_to_bl_bone.get(par_i, 'Bip001 Pelvis') if par_i >= 0 else 'Bip001 Pelvis'
    if par_n == nn or par_n not in ebs:
        par_n = 'Bip001 Pelvis'
    ebs[nn].parent = ebs[par_n]

bpy.ops.object.mode_set(mode='OBJECT')

# ------------------------------------------------------------------ 5. Build Meshes from PMX materials
mat_tris = {}
foff = 0
for mi, m in enumerate(pmx['mats']):
    tl = []
    for ti in range(foff, foff + m['ntris']):
        tl.append((pmx['indices'][3 * ti], pmx['indices'][3 * ti + 1], pmx['indices'][3 * ti + 2]))
    foff += m['ntris']
    mat_tris[mi] = (m['name'], m['tex'], tl)


def build_mesh(obj_name, tri_groups, weld_dist=1e-4):
    """tri_groups: list of (slot_idx, tri_list)"""
    all_tris = [(si, t) for si, tl in tri_groups for t in tl]
    used_v = sorted({vi for _, t in all_tris for vi in t})
    vmap = {old: new for new, old in enumerate(used_v)}
    bverts = [to_bl(*pmx['verts'][vi], compress=(MODE == 'signora')) for vi in used_v]
    bfaces = [(vmap[a], vmap[c], vmap[b]) for _, (a, b, c) in all_tris]
    me = bpy.data.meshes.new(obj_name)
    me.from_pydata(bverts, [], bfaces)
    uv0 = me.uv_layers.new(name="UV0")
    uv1 = me.uv_layers.new(name="UV1")
    for pi, (si, _) in enumerate(all_tris):
        me.polygons[pi].material_index = si
        for li in me.polygons[pi].loop_indices:
            vi_old = used_v[me.loops[li].vertex_index]
            u, v = pmx['uvs'][vi_old]
            uv0.data[li].uv = (u, v)
            uv1.data[li].uv = (u, v)
    me.uv_layers.active = uv0
    uv0.active_render = True
    ca = me.color_attributes.new(name="Col", type='BYTE_COLOR', domain='CORNER')
    ca.data.foreach_set("color", np.tile(np.array([1.0, 0.5, 0.5, 0.5], np.float32), (len(me.loops), 1)).ravel())
    me.color_attributes.active_color = ca
    me.color_attributes.render_color_index = 0

    obj = bpy.data.objects.new(obj_name, me)
    bpy.context.scene.collection.objects.link(obj)
    obj.parent = arm
    mod = obj.modifiers.new("Armature", 'ARMATURE')
    mod.object = arm

    vg_map = {}
    for new_i, old_i in enumerate(used_v):
        agg = {}
        for bi, w in pmx['weights'][old_i]:
            if bi < 0 or bi >= len(pmx['bones']) or w <= 0:
                continue
            bn = pmx_to_bl_bone.get(bi, 'Bip001 Pelvis')
            agg[bn] = agg.get(bn, 0.0) + float(w)
        for bn, w in agg.items():
            g = vg_map.get(bn)
            if g is None:
                g = obj.vertex_groups.new(name=bn)
                vg_map[bn] = g
            g.add([new_i], w, 'REPLACE')

    if weld_dist > 0:
        bm = bmesh.new()
        bm.from_mesh(me)
        nv0 = len(bm.verts)
        ce = [e for e in bm.edges if len({f.material_index for f in e.link_faces}) > 1]
        if ce:
            bmesh.ops.split_edges(bm, edges=ce)
        buckets = {}
        for v in bm.verts:
            ms = {f.material_index for f in v.link_faces}
            if len(ms) == 1:
                buckets.setdefault(next(iter(ms)), []).append(v)
        for bvs in buckets.values():
            if len(bvs) > 1:
                bmesh.ops.remove_doubles(bm, verts=bvs, dist=weld_dist)
        bm.to_mesh(me)
        bm.free()
        log(f"  {obj_name:10s}: welded {nv0}->{len(me.vertices)} verts, polys={len(me.polygons)}")
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    me.update()
    return obj


# ------------------------------------------------------------------ 6. Load Festivity v3.4 templates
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


def dds_flip_to_png(dds_path, png_path, colorspace='sRGB'):
    im = bpy.data.images.load(dds_path)
    im.alpha_mode = 'CHANNEL_PACKED'
    w, h = im.size
    a = np.empty(w * h * 4, np.float32)
    im.pixels.foreach_get(a)
    bpy.data.images.remove(im)
    a = a.reshape(h, w, 4)[::-1].copy()
    out = bpy.data.images.new(os.path.basename(png_path), w, h, alpha=True)
    out.colorspace_settings.name = colorspace
    out.alpha_mode = 'CHANNEL_PACKED'
    out.pixels.foreach_set(a.ravel())
    out.filepath_raw = png_path
    out.file_format = 'PNG'
    out.save()
    bpy.data.images.remove(out)
    return png_path


def make_toon_mat(name, df_p, lm_p, rm_p, use_alpha=0.0):
    m = tpl_body.copy()
    m.name = name
    m.use_backface_culling = False
    df_im = load_img(df_p, 'sRGB')
    lm_im = load_img(lm_p, 'Non-Color')
    rm_im = load_img(rm_p, 'sRGB')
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
                    rn.image = rm_im
        elif n.type == 'GROUP' and 'Body' in n.name:
            ins = n.inputs
            ins['Use Alpha'].default_value = use_alpha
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


def add_gn(o, mat_pairs):
    mlv = o.modifiers.new("Light Vectors " + o.name, 'NODES')
    mlv.node_group = ng_lv
    if not mat_pairs:
        return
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
    SLOTS = [('Body', 'Body Outline'), ('Hair', 'Hair Outline'), ('Dress', 'Dress Outline'),
             ('Dress 2', 'Dress 2 Outline'), ('Other', 'Other Outline')]
    for (ka, kb), (ma, mb) in zip(SLOTS, mat_pairs):
        if ka in ids and kb in ids:
            getattr(ins, ids[ka]).value = ma
            getattr(ins, ids[kb]).value = mb


if MODE == 'signora':
    # Convert authentic GIMI DDS Body/Head Diffuse + Lightmap + ShadowRamp -> PNG
    body_df = dds_flip_to_png(os.path.join(EXTRA_DIR, 'LaSignoraBodyDiffuse.dds'),
                              os.path.join(TEX_OUT, 'Signora_Body_Diffuse.png'), 'sRGB')
    body_lm = dds_flip_to_png(os.path.join(EXTRA_DIR, 'LaSignoraBodyLightMap.dds'),
                              os.path.join(TEX_OUT, 'Signora_Body_Lightmap.png'), 'Non-Color')
    # Patch Signora's blank-white alpha=1.0 skin rows (6,7,16,17) with warm peach skin rows from NEUTRAL_RAMP
    # so mixed diamond+skin chest faces shade identically to Barbara's warm peach skin (zero patchy clavicles)!
    body_rm = os.path.join(TEX_OUT, 'Signora_Body_Shadow_Ramp.png')
    im_sr = bpy.data.images.load(os.path.join(EXTRA_DIR, 'LaSignoraBodyShadowRamp.jpg'))
    im_nr = bpy.data.images.load(NEUTRAL_RAMP)
    rw, rh = im_sr.size
    asr = np.empty(rw * rh * 4, np.float32); im_sr.pixels.foreach_get(asr); asr = asr.reshape(rh, rw, 4)
    anr = np.empty(rw * rh * 4, np.float32); im_nr.pixels.foreach_get(anr); anr = anr.reshape(rh, rw, 4)
    for row_i in (6, 7, 16, 17):
        asr[row_i] = anr[row_i]
    out_r = bpy.data.images.new('Signora_Body_Shadow_Ramp.png', rw, rh, alpha=True)
    out_r.pixels.foreach_set(asr.ravel())
    out_r.filepath_raw = body_rm; out_r.file_format = 'PNG'; out_r.save()
    bpy.data.images.remove(im_sr); bpy.data.images.remove(im_nr); bpy.data.images.remove(out_r)

    head_df = dds_flip_to_png(os.path.join(EXTRA_DIR, 'LaSignoraHeadDiffuse.dds'),
                              os.path.join(TEX_OUT, 'Signora_Head_Diffuse.png'), 'sRGB')
    head_lm = dds_flip_to_png(os.path.join(EXTRA_DIR, 'LaSignoraHeadLightMap.dds'),
                              os.path.join(TEX_OUT, 'Signora_Head_Lightmap.png'), 'Non-Color')
    head_rm = os.path.join(TEX_OUT, 'Signora_Head_Shadow_Ramp.png')
    shutil.copyfile(os.path.join(EXTRA_DIR, 'LaSignoraHeadShadowRamp.jpg'), head_rm)

    face_df = os.path.join(PMX_DIR, 'textures', 'Monster_LaSignora_01_Face_Tex_Diffuse.png')

    # Add +Crown 01 bone under Bip001 Head so headacc cleanly identifies & preserves Signora's Harbinger crown!
    bpy.context.view_layer.objects.active = arm
    arm.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    ebs = arm.data.edit_bones
    if '+Crown 01' not in ebs and 'Bip001 Head' in ebs:
        eb = ebs.new('+Crown 01')
        eb.head = ebs['Bip001 Head'].head + Vector((0, -0.05, 0.14))
        eb.tail = eb.head + Vector((0, 0, 0.08))
        eb.parent = ebs['Bip001 Head']
    bpy.ops.object.mode_set(mode='OBJECT')

    # Keep Hair mesh so headacc has her real donor hair surface for contact-fitting Crown & Earring (hair itself is dropped!)
    KEEP_BODY = {'Body', 'Front loincloth', 'Hands', 'Arm furs', 'Earring',
                 'Arm drapes left', 'arm drapes right', 'Back fur', 'Back drape', 'Back loinclothe'}
    body_tris, crown_tris, hair_tris, face_tris = [], [], [], []
    for mi, (mn, _, tl) in mat_tris.items():
        if mn in KEEP_BODY:
            body_tris.extend(tl)
        elif mn == 'Funerary Mask':
            crown_tris.extend(tl)
        elif mn in ('hair', 'hair bang'):
            hair_tris.extend(tl)
        elif mn == 'head':
            face_tris.extend(tl)

    face_obj = build_mesh("Face", [(0, face_tris)], weld_dist=2e-4)
    body_obj = build_mesh("Body", [(0, body_tris)], weld_dist=2e-4)
    crown_obj = build_mesh("Crown", [(0, crown_tris)], weld_dist=2e-4)
    hair_obj = build_mesh("Hair", [(0, hair_tris)], weld_dist=2e-4)

    # Weight Crown exclusively to +Crown 01 so headacc keeps it via ACC_BONE + FORCE
    crown_obj.vertex_groups.clear()
    cg = crown_obj.vertex_groups.new(name='+Crown 01')
    cg.add(list(range(len(crown_obj.data.vertices))), 1.0, 'REPLACE')

    m_body, om_body = make_toon_mat("HoYoverse - LaSignora Body", body_df, body_lm, body_rm)
    m_crown, om_crown = make_toon_mat("HoYoverse - LaSignora Crown", head_df, head_lm, head_rm)
    m_hair, om_hair = make_toon_mat("HoYoverse - LaSignora Hair", head_df, head_lm, head_rm)
    m_face = tpl_face.copy()
    m_face.name = "HoYoverse - LaSignora Face"
    fim = load_img(face_df, 'sRGB')
    for n in m_face.node_tree.nodes:
        if n.type == 'TEX_IMAGE' and 'Diffuse' in n.name:
            n.image = fim

    body_obj.data.materials.append(m_body)
    crown_obj.data.materials.append(m_crown)
    hair_obj.data.materials.append(m_hair)
    face_obj.data.materials.append(m_face)

    add_gn(body_obj, [(m_body, om_body)])
    add_gn(crown_obj, [(m_crown, om_crown)])
    add_gn(hair_obj, [(m_hair, om_hair)])
    add_gn(face_obj, None)

else:  # xiangling
    # Synthesize clean per-material 2048x2048 Lightmaps for tex/t.png (Body) and tex/F.png (Dress)!
    # Skin mats -> A=1.0 (neutral_ramp peach skin row), Metal -> R=0.95, A=0.3, Cloth -> A=0.0, Hair -> A=0.7!
    SKIN_MATS = {'体', '首', '手', '腿'}
    METAL_MATS = {'金属'}
    BODY_CLOTH = {'绳', '领饰', '鞋'}
    HAT_T_MATS = {'帽', '发饰'}
    HAT_F_MATS = {'帽2'}
    DRESS_MATS = {'服', '服内', '尾', '服后', '腿饰', '包', '短裤'}
    HAIR_MATS = {'髮'}
    FACE_MATS = {'脸', '脸2'}

    t_df = os.path.join(PMX_DIR, 'tex', 't.png')
    f_df = os.path.join(PMX_DIR, 'tex', 'F.png')
    face_df = os.path.join(PMX_DIR, 'tex', 'face.png')
    ramp_dst = os.path.join(TEX_OUT, 'XianglingNY_Shadow_Ramp.png')
    shutil.copyfile(NEUTRAL_RAMP, ramp_dst)

    def raster_lm(W, H, tri_val_list, default_rgba, out_path):
        lm = np.broadcast_to(np.array(default_rgba, np.float32), (H, W, 4)).copy()
        for tl, rgba in tri_val_list:
            mask = np.zeros((H, W), bool)
            for (a, b, c) in tl:
                t = np.array([pmx['uvs'][a], pmx['uvs'][b], pmx['uvs'][c]], dtype=np.float64) * [W, H]
                x0, y0 = np.floor(t.min(0)).astype(int) - 1
                x1, y1 = np.ceil(t.max(0)).astype(int) + 1
                if (x1 - x0) * (y1 - y0) > 600000:
                    continue
                xs, ys = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
                xs, ys = xs.ravel(), ys.ravel()
                (ax, ay), (bx, by), (cx, cy) = t
                den = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
                if abs(den) < 1e-12:
                    continue
                l0 = ((by - cy) * (xs - cx) + (cx - bx) * (ys - cy)) / den
                l1 = ((cy - ay) * (xs - cx) + (ax - cx) * (ys - cy)) / den
                ins = (l0 >= -0.02) & (l1 >= -0.02) & (1 - l0 - l1 >= -0.02)
                if ins.any():
                    mask[np.floor(ys[ins]).astype(int) % H, np.floor(xs[ins]).astype(int) % W] = True
            for _ in range(2):
                g = mask.copy()
                g[1:] |= mask[:-1]; g[:-1] |= mask[1:]
                g[:, 1:] |= mask[:, :-1]; g[:, :-1] |= mask[:, 1:]
                mask = g
            lm[mask] = rgba
        im = bpy.data.images.new(os.path.basename(out_path), W, H, alpha=True)
        im.colorspace_settings.name = 'Non-Color'
        im.alpha_mode = 'CHANNEL_PACKED'
        im.pixels.foreach_set(lm.ravel())
        im.filepath_raw = out_path
        im.file_format = 'PNG'
        im.save()
        bpy.data.images.remove(im)
        return out_path

    skin_tl, metal_tl, cloth_tl, hat_t_tl, hat_f_tl, dress_tl, hair_tl, face_tl = [], [], [], [], [], [], [], []
    for mi, (mn, _, tl) in mat_tris.items():
        if mn in SKIN_MATS:
            skin_tl.extend(tl)
        elif mn in METAL_MATS:
            metal_tl.extend(tl)
        elif mn in BODY_CLOTH:
            cloth_tl.extend(tl)
        elif mn in HAT_T_MATS:
            hat_t_tl.extend(tl)
        elif mn in HAT_F_MATS:
            hat_f_tl.extend(tl)
        elif mn in DRESS_MATS:
            dress_tl.extend(tl)
        elif mn in HAIR_MATS:
            hair_tl.extend(tl)
        elif mn in FACE_MATS:
            face_tl.extend(tl)

    im_t = bpy.data.images.load(t_df); tw, th = im_t.size; bpy.data.images.remove(im_t)
    im_f = bpy.data.images.load(f_df); fw, fh = im_f.size; bpy.data.images.remove(im_f)
    body_lm = raster_lm(tw, th, [
        (cloth_tl + hat_t_tl, [0.0, 0.5, 0.0, 0.0]),
        (hair_tl, [0.0, 0.5, 0.0, 0.70]),
        (metal_tl, [0.95, 0.5, 0.80, 0.30]),
        (skin_tl, [0.0, 0.5, 0.0, 1.0]),
    ], [0.0, 0.5, 0.0, 0.0], os.path.join(TEX_OUT, 'XianglingNY_Body_Lightmap.png'))
    dress_lm = raster_lm(fw, fh, [], [0.0, 0.5, 0.0, 0.0], os.path.join(TEX_OUT, 'XianglingNY_Dress_Lightmap.png'))

    # Put Body (slot 0) + Dress (slot 1) in ONE unified Body mesh so main outfit spans full 1.30m height!
    face_obj = build_mesh("Face", [(0, face_tl)], weld_dist=2e-4)
    body_obj = build_mesh("Body", [(0, skin_tl + metal_tl + cloth_tl), (1, dress_tl)], weld_dist=2e-4)
    hat_obj = build_mesh("Hat", [(0, hat_t_tl), (1, hat_f_tl)], weld_dist=2e-4)
    hair_obj = build_mesh("Hair", [(0, hair_tl)], weld_dist=2e-4)

    # Weight entire Hat (帽 + 帽2 + 发饰) cleanly to +Hat 01 so headacc seats it as one complete beret!
    hat_obj.vertex_groups.clear()
    hg = hat_obj.vertex_groups.new(name='+Hat 01')
    hg.add(list(range(len(hat_obj.data.vertices))), 1.0, 'REPLACE')

    m_body, om_body = make_toon_mat("HoYoverse - XianglingNY Body", t_df, body_lm, ramp_dst)
    m_dress, om_dress = make_toon_mat("HoYoverse - XianglingNY Dress", f_df, dress_lm, ramp_dst)
    m_hair, om_hair = make_toon_mat("HoYoverse - XianglingNY Hair", t_df, body_lm, ramp_dst)
    m_face = tpl_face.copy()
    m_face.name = "HoYoverse - XianglingNY Face"
    fim = load_img(face_df, 'sRGB')
    for n in m_face.node_tree.nodes:
        if n.type == 'TEX_IMAGE' and 'Diffuse' in n.name:
            n.image = fim

    body_obj.data.materials.append(m_body)
    body_obj.data.materials.append(m_dress)
    hat_obj.data.materials.append(m_body)
    hat_obj.data.materials.append(m_dress)
    hair_obj.data.materials.append(m_hair)
    face_obj.data.materials.append(m_face)

    add_gn(body_obj, [(m_body, om_body), (m_dress, om_dress)])
    add_gn(hat_obj, [(m_body, om_body), (m_dress, om_dress)])
    add_gn(hair_obj, [(m_hair, om_hair)])
    add_gn(face_obj, None)

for tm in (tpl_body, tpl_outl, tpl_face):
    if tm.users == 0:
        bpy.data.materials.remove(tm)

bpy.data.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
bpy.ops.file.pack_all()
bpy.ops.wm.save_as_mainfile(filepath=STAGE_OUT, compress=True)
log("SAVED", STAGE_OUT, "bones:", len(arm.data.bones))
