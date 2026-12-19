"""Stage Lumine (As Heaven and Earth Are Made Anew — BlueVenom Unity Humanoid FBX)
into a Blender 5.2 Festivity v3.4 .blend ready for build_lineup.py.

Usage:
  blender -b --factory-startup --python stage_lumine_cwxr.py -- \
    <lumine_dir> <template_festivity.blend> <stage_out.blend>
"""
import bpy, bmesh, os, sys, re
import numpy as np
from mathutils import Matrix, Vector

argv = sys.argv[sys.argv.index("--") + 1:]
LUM_DIR, TPL_BLEND, STAGE_OUT = argv[:3]
os.makedirs(os.path.dirname(os.path.abspath(STAGE_OUT)), exist_ok=True)
PREFIX = "Avatar_Girl_Sword_PlayerGirlCostumeCWXR"


def log(*a):
    print("[stage_lumine]", *a, flush=True)


bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=os.path.join(LUM_DIR, "Lumine.fbx"))
bpy.context.view_layer.update()

arm = [o for o in bpy.data.objects if o.type == 'ARMATURE'][0]
arm_mw = arm.matrix_world.copy()

# Drop Pupil and inner FX shells (InnerFX / InnerFX2 are interior NYX shader effect shells without standard diffuse UVs)
# Keep Face (for skinfix ref), Bang, Body, and GlowyParts (emissive star/gem accents)
for o in list(bpy.data.objects):
    if o.type == 'MESH' and o.name.split('.')[0] in ('Pupil', 'InnerFX', 'InnerFX2'):
        me_ = o.data
        bpy.data.objects.remove(o, do_unlink=True)
        if me_.users == 0:
            bpy.data.meshes.remove(me_)

meshes = [o for o in bpy.data.objects if o.type == 'MESH']

# Bake scale (0.01) and X-90 rotation into world-space meters
for o in meshes:
    if o.data.shape_keys:
        o.shape_key_clear()
    mw = o.matrix_world.copy()
    o.parent = None
    o.matrix_world = Matrix.Identity(4)
    o.data.transform(mw)
    o.data.update()

arm.matrix_world = Matrix.Identity(4)
arm.data.transform(arm_mw)
arm.name = arm.data.name = PREFIX

for o in meshes:
    o.parent = arm
    o.matrix_parent_inverse = Matrix.Identity(4)
    o.matrix_world = Matrix.Identity(4)
    has_arm = False
    for m in o.modifiers:
        if m.type == 'ARMATURE':
            m.object = arm
            has_arm = True
    if not has_arm:
        m = o.modifiers.new("Armature", 'ARMATURE')
        m.object = arm
bpy.context.view_layer.update()

# ------------------------------------------------------------------ 1. Drop Mat_Brow from Face & weld meshes per (mat, bone_class)
face_obj = bpy.data.objects.get("Face")
if face_obj is not None:
    brow_slots = {i for i, s in enumerate(face_obj.material_slots) if s.material and 'Brow' in s.material.name}
    if brow_slots:
        bm = bmesh.new()
        bm.from_mesh(face_obj.data)
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.material_index in brow_slots], context='FACES')
        dv = [v for v in bm.verts if not v.link_faces]
        if dv:
            bmesh.ops.delete(bm, geom=dv, context='VERTS')
        bm.to_mesh(face_obj.data)
        bm.free()
        face_obj.data.update()

for o in meshes:
    me = o.data
    if not me.uv_layers:
        me.uv_layers.new(name="UV0")
    elif "UV0" not in me.uv_layers:
        me.uv_layers[0].name = "UV0"
    if "UV1" not in me.uv_layers:
        uv1 = me.uv_layers.new(name="UV1")
        d0 = np.empty(len(me.loops) * 2, np.float32)
        me.uv_layers["UV0"].data.foreach_get("uv", d0)
        uv1.data.foreach_set("uv", d0)
    me.uv_layers.active = me.uv_layers["UV0"]
    me.uv_layers["UV0"].active_render = True
    if "Col" not in me.color_attributes:
        if me.color_attributes:
            me.color_attributes[0].name = "Col"
        else:
            ca = me.color_attributes.new(name="Col", type='BYTE_COLOR', domain='CORNER')
            ca.data.foreach_set("color", np.tile(np.array([1.0, 0.5, 0.5, 0.5], np.float32), (len(me.loops), 1)).ravel())
    me.color_attributes.active_color = me.color_attributes["Col"]
    me.color_attributes.render_color_index = 0

    # On Body, classify each face as bare skin (Body_Lightmap.A > 0.85) vs cloth so neck skin NEVER fuses into the white dress!
    face_skin = {}
    if o.name == "Body":
        lm_p = os.path.join(LUM_DIR, "Textures", f"{PREFIX}_Tex_Body_Lightmap.png")
        im_l = bpy.data.images.load(lm_p)
        im_l.alpha_mode = 'CHANNEL_PACKED'
        lw, lh = im_l.size
        la = np.empty(lw * lh * 4, np.float32)
        im_l.pixels.foreach_get(la)
        la = la.reshape(lh, lw, 4)[..., 3]
        bpy.data.images.remove(im_l)
        body_slots = {i for i, s in enumerate(o.material_slots) if s.material and s.material.name.endswith("_Mat_Body")}
        uvd = me.uv_layers["UV0"].data
        for poly in me.polygons:
            if poly.material_index in body_slots:
                us = [uvd[li].uv for li in poly.loop_indices]
                uc = sum(u.x for u in us) / len(us)
                vc = sum(u.y for u in us) / len(us)
                face_skin[poly.index] = bool(la[int((vc % 1.0) * lh) % lh, int((uc % 1.0) * lw) % lw] > 0.85)
            else:
                face_skin[poly.index] = False

    # Split cross-material AND skin-vs-cloth edges & weld strictly within (mat, is_skin, bone_class)
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    nv0 = len(bm.verts)
    fsk = {f: face_skin.get(f.index, False) for f in bm.faces}
    ce = [e for e in bm.edges if len({(f.material_index, fsk[f]) for f in e.link_faces}) > 1]
    if ce:
        bmesh.ops.split_edges(bm, edges=ce)
    dlay = bm.verts.layers.deform.active
    vgn = {g.index: g.name for g in o.vertex_groups}
    buckets = {}
    for v in bm.verts:
        ms = {(f.material_index, fsk[f]) for f in v.link_faces}
        if len(ms) != 1:
            continue
        mi, sk = next(iter(ms))
        bn = vgn.get(max(v[dlay].items(), key=lambda kv: kv[1])[0], '') if (dlay and v[dlay]) else ''
        bc = 'hair' if bn.startswith('Bone_Hair') else ('acc' if bn.startswith('Bone_Ring') else 'other')
        buckets.setdefault((mi, sk, bc), []).append(v)
    for bvs in buckets.values():
        if len(bvs) > 1:
            bmesh.ops.remove_doubles(bm, verts=bvs, dist=1e-4)
    bm.to_mesh(me)
    bm.free()
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    me.update()
    log(f"  mesh {o.name:12s}: welded {nv0}->{len(me.vertices)} verts")

# ------------------------------------------------------------------ 2. Remap Unity Humanoid bones -> Genshin Bip001
HUM_MAP = {
    'Hips': 'Bip001 Pelvis',
    'Spine': 'Bip001 Spine',
    'Chest': 'Bip001 Spine1',
    'Upper Chest': 'Bip001 Spine2',
    'Neck': 'Bip001 Neck',
    'Head': 'Bip001 Head',
    'Left Eye': '+EyeBone L Extra',
    'Right Eye': '+EyeBone R Extra',
    'Left Shoulder': 'Bip001 L Clavicle',
    'Left Upper Arm': 'Bip001 L UpperArm',
    'Left Lower Arm': 'Bip001 L Forearm',
    'Left Hand': 'Bip001 L Hand',
    'Right Shoulder': 'Bip001 R Clavicle',
    'Right Upper Arm': 'Bip001 R UpperArm',
    'Right Lower Arm': 'Bip001 R Forearm',
    'Right Hand': 'Bip001 R Hand',
    'Left Upper Leg': 'Bip001 L Thigh',
    'Left Lower Leg': 'Bip001 L Calf',
    'Left Foot': 'Bip001 L Foot',
    'Left Toes': 'Bip001 L Toe0',
    'Right Upper Leg': 'Bip001 R Thigh',
    'Right Lower Leg': 'Bip001 R Calf',
    'Right Foot': 'Bip001 R Foot',
    'Right Toes': 'Bip001 R Toe0',
}
for side, s in (('Left', 'L'), ('Right', 'R')):
    for fi, fname in enumerate(('Thumb', 'Index', 'Middle', 'Ring', 'Little')):
        HUM_MAP[f'{side} {fname} Proximal'] = f'Bip001 {s} Finger{fi}'
        HUM_MAP[f'{side} {fname} Intermediate'] = f'Bip001 {s} Finger{fi}1'
        HUM_MAP[f'{side} {fname} Distal'] = f'Bip001 {s} Finger{fi}2'

rename_map = dict(HUM_MAP)
for b in arm.data.bones:
    n = b.name
    if n in rename_map or n.startswith(('Bip001', '+')):
        continue
    if re.match(r'^Bone_(Hair|EarHair|FaceHair)', n):
        rename_map[n] = "+Hair " + n[len("Bone_"):]
    elif n.startswith('Bone_Ring'):
        rename_map[n] = "+Hairpin " + n[len("Bone_"):]

bpy.context.view_layer.objects.active = arm
arm.select_set(True)
bpy.ops.object.mode_set(mode='EDIT')
ebs = arm.data.edit_bones
for old, new in rename_map.items():
    if old in ebs:
        ebs[old].name = "__TMP__" + new
for old, new in rename_map.items():
    if ("__TMP__" + new) in ebs:
        ebs["__TMP__" + new].name = new
# Add Bip001 root above Bip001 Pelvis
if 'Bip001' not in ebs and 'Bip001 Pelvis' in ebs:
    pel = ebs['Bip001 Pelvis']
    rt = ebs.new('Bip001')
    rt.head = pel.head.copy()
    rt.tail = pel.head + Vector((0, 0, 0.08))
    pel.parent = rt
bpy.ops.object.mode_set(mode='OBJECT')

for o in meshes:
    for vg in o.vertex_groups:
        if vg.name in rename_map:
            vg.name = "__TMP__" + rename_map[vg.name]
    for vg in o.vertex_groups:
        if vg.name.startswith("__TMP__"):
            vg.name = vg.name[len("__TMP__"):]

log(f"  Remapped {len(rename_map)} Unity Humanoid + Hair/Ring bones -> Bip001")

# ------------------------------------------------------------------ 3. Festivity v3.4 Materials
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

tdir = os.path.join(LUM_DIR, "Textures")
img_cache = {}


def load_img(fn, colorspace='sRGB'):
    p = os.path.join(tdir, fn)
    if not os.path.exists(p):
        return None
    key = (fn.lower(), colorspace)
    if key in img_cache:
        return img_cache[key]
    im = bpy.data.images.load(p)
    im.colorspace_settings.name = colorspace
    im.alpha_mode = 'CHANNEL_PACKED'
    img_cache[key] = im
    return im


def make_mat(new_name, df_fn, lm_fn, nm_fn, rm_fn, use_alpha=0.0, alpha_mode=0.0, emit_str=1.2):
    m = tpl_body.copy()
    m.name = new_name
    m.use_backface_culling = False
    df_im = load_img(df_fn, 'sRGB')
    lm_im = load_img(lm_fn, 'Non-Color')
    nm_im = load_img(nm_fn, 'Non-Color') if nm_fn else None
    rm_im = load_img(rm_fn, 'sRGB')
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
            rg.name = f"{new_name} Shadow Ramp"
            n.node_tree = rg
            for rn in rg.nodes:
                if rn.type == 'TEX_IMAGE':
                    rn.image = rm_im
        elif n.type == 'GROUP' and 'Body' in n.name:
            ins = n.inputs
            ins['Use Alpha'].default_value = use_alpha
            ins['0 = Emission, 1 = Transparency'].default_value = alpha_mode
            ins['Emission Strength'].default_value = emit_str
            ins['Use Normal Map'].default_value = 1.0 if nm_im else 0.0
            ins['Use Lightmap AO'].default_value = 1.0 if lm_im else 0.0
            ins['Use Vertex Color AO'].default_value = 1.0
            ins['Use Shadow Ramp'].default_value = 1.0
    om = tpl_outl.copy()
    om.name = f"{new_name} Outlines"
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


m_body, om_body = make_mat(
    "HoYoverse - LumineCWXR Body",
    f"{PREFIX}_Tex_Body_Diffuse.png",
    f"{PREFIX}_Tex_Body_Lightmap.png",
    f"{PREFIX}_Tex_Body_Normal.png",
    f"{PREFIX}_Tex_Body_Shadow_Ramp.png",
    use_alpha=1.0, alpha_mode=0.0, emit_str=1.0,
)
m_hair, om_hair = make_mat(
    "HoYoverse - LumineCWXR Hair",
    f"{PREFIX}_Tex_Hair_Diffuse.png",
    f"{PREFIX}_Tex_Hair_Lightmap.png",
    f"{PREFIX}_Tex_Hair_Normal.png",
    f"{PREFIX}_Tex_Hair_Shadow_Ramp.png",
    use_alpha=1.0, alpha_mode=0.0, emit_str=1.0,
)

# GlowyParts: clean emissive celestial gems/accents from GlowyParts.png (alpha-blended glow)
m_glow = bpy.data.materials.new("HoYoverse - LumineCWXR GlowyParts")
m_glow.use_backface_culling = False
nt = m_glow.node_tree
nt.nodes.clear()
out_g = nt.nodes.new('ShaderNodeOutputMaterial')
tex_g = nt.nodes.new('ShaderNodeTexImage')
tex_g.image = load_img("GlowyParts.png", 'sRGB')
em_g = nt.nodes.new('ShaderNodeEmission')
em_g.inputs['Strength'].default_value = 1.6
nt.links.new(tex_g.outputs['Color'], em_g.inputs['Color'])
nt.links.new(em_g.outputs[0], out_g.inputs[0])

om_glow = bpy.data.materials.new("HoYoverse - LumineCWXR GlowyParts Outlines")
om_glow.use_backface_culling = True
nt_o = om_glow.node_tree
nt_o.nodes.clear()
nt_o.links.new(nt_o.nodes.new('ShaderNodeBsdfTransparent').outputs[0],
               nt_o.nodes.new('ShaderNodeOutputMaterial').inputs[0])

m_face = tpl_face.copy()
m_face.name = "HoYoverse - LumineCWXR Face"
fim = load_img(f"{PREFIX}_Tex_Face_Diffuse.png", 'sRGB')
for n in m_face.node_tree.nodes:
    if n.type == 'TEX_IMAGE' and 'Diffuse' in n.name:
        n.image = fim

mat_map = {
    'Avatar_Girl_Sword_PlayerGirlCostumeCWXR_Mat_Body': (m_body, om_body),
    'Avatar_Girl_Sword_PlayerGirlCostumeCWXR_Mat_Hair': (m_hair, om_hair),
    'Avatar_Girl_Sword_PlayerGirlCostumeCWXR_Mat_Bangs': (m_hair, om_hair),
    'GlowyParts': (m_glow, om_glow),
}
outl_of = {m_body: om_body, m_hair: om_hair, m_glow: om_glow}

for o in meshes:
    if o is face_obj:
        o.data.materials.clear()
        o.data.materials.append(m_face)
        continue
    # Compact only actually used slots on each object (save orig_mi BEFORE clear()!)
    orig_mi = [p.material_index for p in o.data.polygons]
    used_mi = sorted(set(orig_mi))
    new_mats, remap = [], {}
    for oi in used_mi:
        orig_m = o.material_slots[oi].material
        oname = orig_m.name if orig_m else ''
        nm_ = mat_map.get(oname, (m_body, om_body))[0]
        if nm_ not in new_mats:
            new_mats.append(nm_)
        remap[oi] = new_mats.index(nm_)
    o.data.materials.clear()
    for nm_ in new_mats:
        o.data.materials.append(nm_)
    for p, oi in zip(o.data.polygons, orig_mi):
        p.material_index = remap[oi]
    o.data.update()

for tm in (tpl_body, tpl_outl, tpl_face):
    if tm.users == 0:
        bpy.data.materials.remove(tm)

SLOTS_ORDER = [
    ('Body', 'Body Outline'),
    ('Hair', 'Hair Outline'),
    ('Dress', 'Dress Outline'),
    ('Dress 2', 'Dress 2 Outline'),
    ('Other', 'Other Outline'),
]
for o in meshes:
    mlv = o.modifiers.new("Light Vectors " + o.name, 'NODES')
    mlv.node_group = ng_lv
    if o is face_obj or o.name == 'GlowyParts':
        continue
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
    for (ka, kb), m in zip(SLOTS_ORDER, [s.material for s in o.material_slots if s.material]):
        if ka in ids and kb in ids:
            getattr(ins, ids[ka]).value = m
            getattr(ins, ids[kb]).value = outl_of[m]

bpy.data.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
bpy.ops.file.pack_all()
bpy.ops.wm.save_as_mainfile(filepath=STAGE_OUT, compress=True)
log("SAVED", STAGE_OUT, "bones:", len(arm.data.bones))
