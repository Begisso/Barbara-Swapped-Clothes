"""Convert one GIMI PlayerCharacterData dump into a GI-Assets-style character folder (FBX + PNG textures) that the
user's Setup Wizard stages like any GI-Assets character.

- meshes: gimi_mesh (Unity -> Blender axes, UVs as-is, Col, custom normals)
- skeleton: core Bip001 bones named by gimi_skel matching; bone positions/orientations copied from the best-fitting
  staged model of the same body type (all GI models of a type share the core skeleton). Remaining indices = the
  character's own extra bones, parented by shared vertex weights (BFS from the core), head at the shared-weight joint.
- textures: DDS (BC7) -> PNG flipped vertically (bit-identical to GI-Assets PNGs, verified on Lynette).
  GIMI has no shadow ramps -> Barbara Summertime's ramps (consistent with her body).
- face: the reference model's Face mesh (same body-type UV layout) with this character's face diffuse, so skinfix
  can still read the character's skin colour; Barbara's head replaces it in every swap anyway.

usage: blender -b --factory-startup --python gimi_to_folder.py -- <gimi_char_dir> <refs_dir> <stage_dir> <out_root>
       <Name> <ramp_body.png> <ramp_hair.png>
"""
import bpy, sys, os, json, glob, shutil, re
import numpy as np
from mathutils import Vector, Matrix

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gimi_mesh as gm
import gimi_skel as gs

CH, REFS, STAGE, OUTR, NAME, RAMP_B, RAMP_H = sys.argv[sys.argv.index('--') + 1:][:7]
rep = dict(name=NAME)


def log(*a):
    print('[gimi]', *a, flush=True)


# ---------------------------------------------------------------- parse
hj = json.load(open(os.path.join(CH, 'hash.json')))
plist = gm.parts(CH)
# part -> (component, classification): old dumps 'Head/Body/Dress/Extra' (component ''), newer ones lettered parts of
# named components (Bangs A, Body A/B/C, Tail A, ...)
cls_tex = {}
for c in hj:
    cn = c.get('component_name', '')
    for cls, th in zip(c.get('object_classifications', []), c.get('texture_hashes', [])):
        cls_tex[(cn, cls)] = next((h for t, e, h in th if t == 'Diffuse'), None)
part_cls = {}
for pname, _, _ in plist:
    for (cn, cls) in cls_tex:
        if pname.endswith(cn + cls) and (pname not in part_cls or len(cn + cls) > len(''.join(part_cls[pname]))):
            part_cls[pname] = (cn, cls)
# not clothes: the donor's eyes, effect meshes, held/skill props, Columbina's face mask (would hide Barbara's face)
SKIP_COMP = re.compile(r'^(Eyes|Face|NatlanFX|CapeGlow|Glow|Transparencies|Lantern|Mask|Weapon)$')
skipped = [p for p, _, _ in plist if SKIP_COMP.match(part_cls.get(p, ('', ''))[0] or '')]
plist = [t for t in plist if t[0] not in skipped]
rep['skipped_parts'] = skipped
comps = {}
for pname, ibp, vbp in plist:
    comps.setdefault(vbp, []).append((pname, ibp))
sems = {vbp: gm.parse_vb(vbp) for vbp in comps}
tris = {pname: gm.parse_ib(ibp)[2] for pname, ibp, _ in plist}


def comp_stats(vbp):
    st = {}
    for pname, _ in comps[vbp]:
        for g, (w, c) in gm.group_stats(sems[vbp], tris[pname]).items():
            s = st.setdefault(g, [0.0, np.zeros(3)])
            s[0] += w
            s[1] += w * c
    return {g: (w, c / w) for g, (w, c) in st.items()}


def nverts(vbp):
    return sum(len(np.unique(tris[p])) for p, _ in comps[vbp])


main_vb = max(comps, key=nverts)
refs = gs.load_refs(REFS)
stats = {vbp: comp_stats(vbp) for vbp in comps}
btype, main_map, trep, SCALE = gs.choose_type(stats[main_vb], refs)
if trep[btype][0] > 3.0:
    # no body type fits at its own size (Varka ~2 m): search a uniform size factor
    btype, main_map, trep, SCALE = gs.choose_type(stats[main_vb], refs, scales=np.linspace(0.85, 1.25, 33))
    # broader than the type too: per-axis scale from the matched bones, re-matched
    SCALE, main_map, cost_, missing_ = gs.refine_axes(stats[main_vb], refs[btype]['core'], SCALE)
    rep['refined'] = dict(scale=[round(float(x), 4) for x in SCALE], cost=round(float(cost_), 3),
                          matched=len(main_map), missing=missing_)
    log('refined', rep['refined'])
SCALE = np.broadcast_to(np.asarray(SCALE, float), (3,)).copy()
rep.update(type=btype, type_scores=trep, skeleton_scale=[round(float(x), 4) for x in SCALE])
log('type', btype, 'scale', SCALE, trep)
# matching below (other components, reference choice) works in the reference's size; bones get scaled back up
stats_m = {vbp: {g: (w, c / SCALE) for g, (w, c) in stats[vbp].items()} for vbp in stats}
core = refs[btype]['core']
maps = {main_vb: main_map}
for vbp in comps:
    if vbp != main_vb:
        maps[vbp] = gs.match(stats_m[vbp], core)[0]

# best reference model (skeleton donor): smallest centroid distance over the matched core bones
best = None
for r in refs[btype]['models']:
    d = [np.linalg.norm(np.array(r['groups'][b]['c']) - stats_m[main_vb][g][1])
         for g, b in main_map.items() if b in r['groups']]
    if len(d) >= 0.8 * len(main_map):
        m = float(np.median(d))
        if best is None or m < best[0]:
            best = (m, r)
ref = best[1]
rep.update(ref_model=ref['name'], ref_median_dist_mm=round(best[0] * 1000, 1))
log('ref', ref['name'], 'median centroid dist mm', round(best[0] * 1000, 1))

# ---------------------------------------------------------------- texture sets / materials per part
# one material per distinct diffuse texture set: the hair atlas (Bangs/FrontHair, old 'Head', else Body A) -> Hair,
# the most used other set -> Body, further sets -> Body2, Body1 (the wizard's GI >= 5.7 material slots)
hash_of = {p: cls_tex.get(part_cls.get(p)) for p, _, _ in plist}
hair_hash = next((hash_of[p] for p, _, _ in plist if part_cls.get(p, ('', ''))[0] in ('Bangs', 'FrontHair')), None) \
    or next((hash_of[p] for p, _, _ in plist if part_cls.get(p) == ('', 'Head')), None) \
    or next((hash_of[p] for p, _, _ in plist if part_cls.get(p) == ('Body', 'A')), None)
use = {}
for p, _, _ in plist:
    if hash_of[p] and hash_of[p] != hair_hash:
        use[hash_of[p]] = use.get(hash_of[p], 0) + len(tris[p])
kind_of_hash = {hair_hash: 'Hair'}
for h, k in zip(sorted(use, key=lambda h: -use[h]), ('Body', 'Body2', 'Body1')):
    kind_of_hash[h] = k
kind_of_part = {p: kind_of_hash.get(hash_of[p], 'Body') for p, _, _ in plist}
rep['parts'] = {p: dict(cls=part_cls.get(p), kind=kind_of_part[p], tris=int(len(tris[p]))) for p in tris}
log('parts', rep['parts'])

PREFIX = f'Avatar_{btype}_GIMI_{NAME}'
OUT = os.path.join(OUTR, NAME)
os.makedirs(OUT, exist_ok=True)


def dds_to_png(src, dst):
    img = bpy.data.images.load(src)
    w, h = img.size
    px = np.array(img.pixels[:], np.float32).reshape(h, w, 4)[::-1]
    new = bpy.data.images.new(os.path.basename(dst), w, h, alpha=True)
    new.pixels.foreach_set(px.ravel())
    new.filepath_raw = dst
    new.file_format = 'PNG'
    new.save()
    bpy.data.images.remove(img)
    bpy.data.images.remove(new)


def first(*names):
    for n in names:
        hits = glob.glob(os.path.join(CH, '**', n), recursive=True)
        if hits:
            return hits[0]
    return None


# textures of each set: from its biggest part whose '<part>Diffuse.dds' exists (files are named after the part)
texmap = {}
kinds = sorted(set(kind_of_part.values()))
for kind in kinds:
    cands = sorted([p for p, _, _ in plist if kind_of_part[p] == kind], key=lambda p: -len(tris[p]))
    part = next((p for p in cands if first(f'{p}Diffuse.dds')), None)
    if not part:
        continue
    maps_ = (('Diffuse', 'Diffuse'), ('LightMap', 'Lightmap'), ('NormalMap', 'Normalmap'))
    if kind in ('Body1', 'Body2'):
        maps_ = maps_[:2]       # the wizard puts any 'Body..Normalmap' on the Body material
    for src_t, dst_t in maps_:
        f = first(f'{part}{src_t}.dds')
        if f:
            dds_to_png(f, os.path.join(OUT, f'{PREFIX}_Tex_{kind}_{dst_t}.png'))
            texmap[f'{kind}_{dst_t}'] = os.path.basename(f)
f = first('*FaceHeadDiffuse.dds', '*FaceADiffuse.dds', '*Face*Diffuse.dds')
if f:
    dds_to_png(f, os.path.join(OUT, f'{PREFIX}_Tex_Face_Diffuse.png'))
    texmap['Face_Diffuse'] = os.path.basename(f)
shutil.copyfile(RAMP_B, os.path.join(OUT, f'{PREFIX}_Tex_Body_Shadow_Ramp.png'))
shutil.copyfile(RAMP_H, os.path.join(OUT, f'{PREFIX}_Tex_Hair_Shadow_Ramp.png'))
if 'Body2' in kinds:
    shutil.copyfile(RAMP_B, os.path.join(OUT, f'{PREFIX}_Tex_Body2_Shadow_Ramp.png'))
rep['textures'] = texmap
log('textures', texmap)

# ---------------------------------------------------------------- material data JSON (wizard: import_material_data)
# Without one the wizard leaves debug outline colours (pure red/lime/green/blue/purple) and generic shadow/specular
# values. Shader settings come from the reference model's JSONs; the outline colours are computed from this
# character's own textures: GI material ID by lightmap alpha (0.0->1, 1.0->2, 0.5->3, 0.3->4, 0.7->5, verified on
# Lynette) and outline = 0.45 x the mean base colour of that ID (Lynette's real outlines are 0.4-0.55x).
SLOT_OF_BAND = {0.0: '_OutlineColor', 1.0: '_OutlineColor2', 0.5: '_OutlineColor3', 0.3: '_OutlineColor4',
                0.7: '_OutlineColor5'}
jobs = json.load(open(os.path.join(os.path.dirname(STAGE), 'jobs.json')))
ref_dir = next((j['dir'] for j in jobs if os.path.splitext(os.path.basename(j['out']))[0] == ref['name']), None)
ref_prefix = ref['armature'].split('.')[0]


def _ref_json(kind):
    d = ref_dir
    for _ in range(2):
        for sub in ('Materials', 'Material'):
            md = os.path.join(d, sub) if d else None
            if md and os.path.isdir(md):
                exact = os.path.join(md, f'{ref_prefix}_Mat_{kind}.json')
                if os.path.exists(exact):
                    return exact
                anyk = sorted(glob.glob(os.path.join(md, f'*_Mat_{kind}.json')))
                if anyk:
                    return anyk[0]
        d = os.path.dirname(d) if d else None
    return None


def _setp(sp, section, key, value):
    """set a material property in either JSON layout: {name: value} or [{"Key": name, "Value": value}]"""
    c = sp.setdefault(section, {})
    if isinstance(c, dict):
        c[key] = value
        return
    for it in c:
        if isinstance(it, dict) and it.get('Key') == key:
            it['Value'] = value
            return
    c.append({'Key': key, 'Value': value})


def _px(path):
    im = bpy.data.images.load(path)
    a = np.array(im.pixels[:], np.float32).reshape(-1, 4)
    bpy.data.images.remove(im)
    return a


os.makedirs(os.path.join(OUT, 'Materials'), exist_ok=True)
mat_rep = {}
for kind in kinds + ['Face']:
    src = _ref_json('Body' if kind in ('Body1', 'Body2') else kind)
    if not src:
        mat_rep[kind] = 'no reference json'
        continue
    txt = open(src, encoding='utf-8').read().replace(os.path.basename(src).split('_Mat_')[0], PREFIX)
    js = json.loads(txt)
    sp = js.setdefault('m_SavedProperties', {})
    info = dict(src=os.path.basename(src))
    dif = os.path.join(OUT, f'{PREFIX}_Tex_{kind}_Diffuse.png')
    lmp = os.path.join(OUT, f'{PREFIX}_Tex_{kind}_Lightmap.png')
    if kind != 'Face' and os.path.exists(dif) and os.path.exists(lmp):
        D = _px(dif)
        A = _px(lmp)[:, 3]
        okp = D[:, :3].sum(1) > 0.03
        cent = np.array(sorted(SLOT_OF_BAND))
        band = cent[np.argmin(np.abs(A[:, None] - cent[None]), 1)]
        allmean = D[okp, :3].mean(0)
        for b, slot in SLOT_OF_BAND.items():
            m = okp & (band == b)
            base = D[m, :3].mean(0) if m.sum() > 200 else allmean
            o = 0.45 * base
            _setp(sp, 'm_Colors', slot, dict(r=float(o[0]), g=float(o[1]), b=float(o[2]), a=1.0))
            info[slot] = [round(float(x), 3) for x in o]
        # diffuse alpha: mostly 1 = opacity (cut-out where low); mostly 0 = glow mask -> off (no false glow)
        al = D[:, 3]
        use = 1.0 if (al > 0.95).mean() > 0.9 else 0.0
        _setp(sp, 'm_Floats', '_MainTexAlphaUse', use)
        info['_MainTexAlphaUse'] = use
    json.dump(js, open(os.path.join(OUT, 'Materials', f'{PREFIX}_Mat_{kind}.json'), 'w'), indent=1)
    mat_rep[kind] = info
rep['material_json'] = mat_rep
log('material json', mat_rep)

# ---------------------------------------------------------------- armature
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o, do_unlink=True)
sc = bpy.context.scene
ad = bpy.data.armatures.new(PREFIX)
arm = bpy.data.objects.new(PREFIX, ad)
sc.collection.objects.link(arm)
bpy.context.view_layer.objects.active = arm
bpy.ops.object.mode_set(mode='EDIT')
eb = ad.edit_bones
B = ref['bones']
core_names = [n for n in B if n.startswith('Bip001')]
for n in core_names:
    b = eb.new(n)
    b.head = Vector(np.array(B[n]['head']) * SCALE)
    b.tail = Vector(np.array(B[n]['tail']) * SCALE)
    if (b.tail - b.head).length < 1e-4:
        b.tail = b.head + Vector((0, 0.01, 0))
    M = np.array(B[n]['mat'])
    b.align_roll(Vector(M[:, 2]))
for n in core_names:
    p = B[n]['parent']
    while p and p not in eb:
        p = B[p]['parent'] if p in B else None
    if p:
        eb[n].parent = eb[p]


def seg_dist(P, a, b):
    ab = b - a
    t = np.clip(np.dot(P - a, ab) / max(np.dot(ab, ab), 1e-12), 0, 1)
    return np.linalg.norm(P - (a + t * ab))


names = {}            # (vbp, idx) -> bone name
extra_info = []
for ci, vbp in enumerate(sorted(comps, key=lambda v: v != main_vb)):
    sem = sems[vbp]
    m = maps[vbp]
    used = np.unique(np.concatenate([tris[p].ravel() for p, _ in comps[vbp]]))
    bi = sem['BLENDINDICES'][used].astype(np.int64)
    bw = sem['BLENDWEIGHT'][used]
    P, _ = gm.to_blender(sem)
    P = P[used]
    allg = sorted({int(g) for g, w in zip(bi.ravel(), bw.ravel()) if w > 0})
    for g in allg:
        if g in m:
            names[(vbp, g)] = m[g]
    # co-weights and joints between index pairs
    co, jt = {}, {}
    for k in range(bi.shape[1]):
        for l in range(bi.shape[1]):
            if l <= k:
                continue
            mk = (bw[:, k] > 0) & (bw[:, l] > 0)
            for v in np.nonzero(mk)[0]:
                a, b2 = int(bi[v, k]), int(bi[v, l])
                w = min(bw[v, k], bw[v, l])
                for key in ((a, b2), (b2, a)):
                    co[key] = co.get(key, 0.0) + w
                    s = jt.setdefault(key, [0.0, np.zeros(3)])
                    s[0] += w
                    s[1] += w * P[v]
    cen = {g: stats[vbp][g][1] for g in allg if g in stats[vbp]}
    placed = {g for g in allg if g in m}
    todo = [g for g in allg if g not in m]
    parent = {}
    while todo:
        bestp = None
        near_core = None
        for g in todo:
            for p in placed:
                w = co.get((g, p), 0.0)
                if w > 0 and (bestp is None or w > bestp[0]):
                    bestp = (w, g, p)
        if bestp is None:
            # nothing placed shares weights with what is left: start from its heaviest group and hang it on the
            # nearest CORE bone segment of the whole skeleton (Lohen's bangs are a separate component whose palette
            # matched no core bone -> they hung on the root, never counted as head and wouldn't follow it)
            g = max(todo, key=lambda q: stats[vbp].get(q, (0.0,))[0])
            dmin = None
            for bn in core_names:
                if bn not in eb or bn == 'Bip001':
                    continue
                d = seg_dist(cen.get(g, np.zeros(3)), np.array(eb[bn].head), np.array(eb[bn].tail))
                if dmin is None or d < dmin[0]:
                    dmin = (d, bn)
            parent[g] = None
            near_core = dmin[1] if dmin else None
        else:
            _, g, p = bestp
            parent[g] = p
        placed.add(g)
        todo.remove(g)
        pname_ = names.get((vbp, parent[g])) if parent[g] is not None else (near_core or 'Bip001')
        # region label from the core ancestor
        anc = pname_
        while anc and not anc.startswith('Bip001'):
            anc = eb[anc].parent.name if eb[anc].parent else None
        lab = (anc or 'Bip001').replace('Bip001', '').strip().replace(' ', '') or 'Root'
        bn = f'+GIMI{ci} {lab} {g:03d}'
        names[(vbp, g)] = bn
        c = cen.get(g, np.zeros(3))
        if parent[g] is not None and (g, parent[g]) in jt:
            w, s = jt[(g, parent[g])]
            head = s / w
        else:
            head = c
        d = c - head
        L = np.linalg.norm(d)
        if L < 0.005:
            pb = eb[pname_]
            dv = np.array(pb.tail - pb.head)
            d = dv / max(np.linalg.norm(dv), 1e-9) * 0.02
        else:
            d = d / L * min(max(2 * L, 0.01), 0.15)
        b = eb.new(bn)
        b.head = Vector(head)
        b.tail = Vector(head + d)
        b.parent = eb[pname_] if pname_ in eb else None
        extra_info.append((bn, pname_))
bpy.ops.object.mode_set(mode='OBJECT')
rep['bones'] = dict(core=len(core_names), mapped_core=sum(1 for n in names.values() if n.startswith('Bip001')),
                    extra=len(extra_info))
log('bones', rep['bones'])

# ---------------------------------------------------------------- materials + meshes
mats = {}
for k in kinds + ['Face']:
    mats[k] = bpy.data.materials.new(f'{PREFIX}_Mat_{k}')
objs = []
for vbp in comps:
    for pname, _ in comps[vbp]:
        ob = gm.build_mesh(bpy, pname, sems[vbp], tris[pname])
        for vg in ob.vertex_groups:
            g = int(vg.name.split()[1])
            vg.name = names.get((vbp, g), f'+GIMI unknown {g}')
        ob.data.materials.append(mats[kind_of_part[pname]])
        sc.collection.objects.link(ob)
        objs.append(ob)
# merge same-named groups that two parts of different palettes may both use: join handles it by name
bpy.ops.object.select_all(action='DESELECT')
for o in objs:
    o.select_set(True)
bpy.context.view_layer.objects.active = objs[0]
bpy.ops.object.join()
body = bpy.context.view_layer.objects.active
body.name = 'Body'
body.data.name = 'Body'

# reference Face (same body-type UV layout) -> this character's face diffuse
ref_blend = os.path.join(STAGE, ref['name'] + '.blend')
with bpy.data.libraries.load(ref_blend, link=False) as (src, dst):
    dst.objects = [n for n in src.objects if n == 'Face']
face = None
for o in dst.objects:
    if o is None:
        continue
    face = o
    sc.collection.objects.link(face)
    # world matrix composed explicitly (the stored matrix_world of a freshly appended object is not evaluated)
    par = face.parent
    mw = (par.matrix_basis if par else Matrix.Identity(4)) @ face.matrix_parent_inverse @ face.matrix_basis
    face.parent = None
    if par is not None and par.name not in sc.objects:
        bpy.data.objects.remove(par, do_unlink=True)
    face.data = face.data.copy()
    face.data.transform(Matrix.Diagonal((float(SCALE[0]), float(SCALE[1]), float(SCALE[2]), 1.0)) @ mw)
    face.matrix_world = Matrix.Identity(4)
    if face.data.shape_keys:
        face.shape_key_clear()
    face.modifiers.clear()
    face.data.materials.clear()
    face.data.materials.append(mats['Face'])
    for vg in list(face.vertex_groups):
        if vg.name not in ad.bones:
            face.vertex_groups.remove(vg)
for o in [body] + ([face] if face else []):
    o.parent = arm
    o.matrix_parent_inverse = Matrix.Identity(4)      # the library Face kept its stage parent-inverse
    o.matrix_basis = Matrix.Identity(4)
    md = o.modifiers.new('Armature', 'ARMATURE')
    md.object = arm
rep['face_from'] = ref['name'] if face else None

# sanity: every weighted group has a bone
missing = [vg.name for vg in body.vertex_groups if vg.name not in ad.bones]
rep['groups_without_bone'] = missing
rep['verts'] = len(body.data.vertices)

# ---------------------------------------------------------------- FBX
# GI-Assets layout: armature/mesh DATA in Unity-like Y-up, armature object rotated +90 deg about X. The wizard's
# fix_transformations clears the object rotation, sets X = 90 deg and applies it (Z-up data ended up lying down).
import math
R = Matrix.Rotation(-math.pi / 2, 4, 'X')
ad.transform(R)
for o in (body, face):
    if o:
        o.data.transform(R)
arm.rotation_euler = (math.pi / 2, 0, 0)
bpy.context.view_layer.update()
bpy.ops.object.select_all(action='DESELECT')
for o in (arm, body, face):
    if o:
        o.select_set(True)
fbx = os.path.join(OUT, PREFIX + '.fbx')
bpy.ops.export_scene.fbx(filepath=fbx, use_selection=True, object_types={'ARMATURE', 'MESH'},
                         use_mesh_modifiers=False, mesh_smooth_type='OFF', add_leaf_bones=False,
                         primary_bone_axis='Y', secondary_bone_axis='X', armature_nodetype='NULL',
                         bake_anim=False, colors_type='SRGB', path_mode='STRIP', embed_textures=False,
                         use_custom_props=False, apply_unit_scale=True, global_scale=1.0)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUTR, NAME + '_gimi_debug.blend'))
rep['fbx'] = fbx
json.dump(rep, open(os.path.join(OUTR, NAME + '_gimi_report.json'), 'w'), indent=1, default=str)
log('DONE', fbx)
