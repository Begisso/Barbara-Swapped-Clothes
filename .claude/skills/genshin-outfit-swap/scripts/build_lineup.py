"""Barbara outfit lineup / single swap files. Blender 5.2, starts from the user's Barbara.blend (never written).
usage:
  lineup : blender52 -b Barbara.blend --python build_lineup.py -- <jobs.json> <out.blend> <report.json> tex=<dir> [only=a,b] [cols=12]
  single : ... -- <jobs.json> <out.blend> <report.json> tex=<dir> single=<display> number=<NNN>

Entry 001 = Barbara default (user's model; outline colours set from the game's material data),
entry 002 = Barbara Summertime (user's model), then every staged outfit:
Barbara's head (Summertime face + hair, cap removed, cap's painted hair shadow removed) on that outfit, refit to
Barbara's skeleton (conform.py), own rig = Barbara's skeleton + the outfit's extra bones.
"""
import bpy, bmesh, sys, os, json, re, traceback, math
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from hatsel import barbara_cap_mask
from conform import build_bone_matrices, lbs_positions, low_torso, REQUIRED
from hairshadow import bvh_from, adapt_hair_textures

argv = sys.argv[sys.argv.index("--") + 1:]
JOBS, OUT, REPORT = argv[0], argv[1], argv[2]
opts = dict(a.split('=', 1) for a in argv[3:] if '=' in a)
ONLY = [s.strip().lower() for s in opts.get('only', '').split(',') if s.strip()]
SINGLE = opts.get('single')
NUMBER = int(opts.get('number', 0))
COLS = int(opts.get('cols', 12))
TEX_DIR = opts.get('tex') or os.path.join(os.path.dirname(OUT), 'Generated Textures')
STAGE_DEFAULT = os.path.join(HERE, 'stage', 'Barbara__Default.blend')
BODYFIT = None
if opts.get('profiles') and os.path.exists(opts['profiles']):
    import numpy as _np
    import bodyfit as _bf
    _pj = json.load(open(opts['profiles']))
    BODYFIT = dict(types=_pj['types'], prepared=_bf.prepare(_pj['profiles']), SEG=_bf.segments(_pj['BJ']))
    BODYFIT['F'] = _bf.frames(BODYFIT['SEG'])
    if 'barbara_ref' in _pj:                    # v2: every outfit takes Barbara's own body (bodyfit2.py)
        import bodyfit2 as _bf2
        BODYFIT['R'] = {k: _np.array(v) for k, v in _pj['barbara_ref'].items()}
        BODYFIT['TP'] = {T: {k: _np.array(v) for k, v in d.items()} for T, d in _pj['profiles'].items()}
        # type body priors (low percentile over each type's outfits, relative to Barbara) from the measuring pass
        BODYFIT['TQ'] = {T: {k: _np.array(v) for k, v in d.items()} for T, d in _pj.get('type_body_q', {}).items()}
    import bodyfit3 as _bf3
    BODYFIT['F3'] = _bf3.chain_frames(_pj['BJ'])
    BODYFIT['HF3'] = _bf3.hand_frames(_pj['BJ'])
    if 'v3' in _pj and 'v4' not in _pj:         # v3: Barbara's whole body surface on every outfit (bodyfit3.py)
        BODYFIT['V3'] = dict(R={c: _np.array(t) for c, t in _pj['v3']['R'].items()}, hands=_pj['v3']['hands'])
    if 'v4' in _pj:                             # v4: spatial, symmetric, all-triangle body fit (bodyfit4.py)
        import bodyfit4 as _bf4
        _v4 = _pj['v4']
        BODYFIT['ZC'] = _v4['zc']
        BODYFIT['F4'] = _bf4.frames(_pj['BJ'], _v4['zc'], _v4.get('off'))
        if 'R' in _v4:
            BODYFIT['V4'] = dict(R={c: _np.array(t) for c, t in _v4['R'].items()}, hands=_v4['hands'])
DX, DY = 1.0, 1.7
HEAD = 'Bip001 Head'
# Barbara wears girls', tall women's and kids' outfits only: men's and boys' outfits were dropped (user, 2026-12-03:
# "males are all failed. Remove males and boys"), with every rule that existed only for them.
# body types whose bodies differ from Barbara's at the hips: groin filled to her surface (a narrower donor crotch
# dipped up to 2.4 cm inside her thighs)
HIP_TYPES = ('Lady', 'Loli')
STOCKINGS = {'Escoffier': 0.64, 'Vesna': 0.85}             # sheer white stockings in a skin-like white: nothing below this height is skin
BODY_BVH = None
CUR_DISPLAY = ['']
BARBARA_SKIN_INFO = None
HEADLIKE_MISSING = re.compile(r'^\+(Hair|Ear|Eardrop|Hat|Horn|Eye|Tooth|Face|Head)', re.I)   # not LetF: leather straps
# and belts (Itto, Charlotte, Eula ...); the ones on faces (Dottore's mask) hang under the head bone anyway
TAIL_BONE = re.compile(r'^\+Tail', re.I)        # animal tails are the donor's body
# (and Aino's stowed mechanical arm: its segments came apart on Barbara's skeleton)
TAIL_EXTRA = {'Aino': re.compile(r'^\+GIMI2 ')}   # rebuilt rig without bone names
TAIL_KEEP = {'Sayu', 'Yelan'}                   # costume tail, fur of the coat
CLASSIFY_LOG = []          # islands moved to the head side by the v2 rules (back hair / hood / nape hair)
SKILL_OBJ = re.compile(r'^(SkillObj_|AvatarItem_)|_Eff_Model|^EffectHair', re.I)
CLOTH_BONE = re.compile(r'^\+(Cape|Coat|Overcoat|Cloak|Skirt|Scarf|Muffler|Collar)', re.I)   # not Amice: Kaeya's
# front hair lock hangs on '+AmiceF' bones
ARM_CORE = {f'Bip001 {s} {b}' for s in ('L', 'R') for b in ('UpperArm', 'Forearm', 'Hand')}
MEASURE = opts.get('measure') == '1'    # measuring pass: dump unfitted body profiles, build nothing
HEADACC = opts.get('headacc', '1') == '1'     # keep the donor's head accessories on Barbara's head
SCANACC = opts.get('scanacc') == '1'          # detection pass only: log the head-side islands, build nothing
import numpy as _np
import headacc


def p(*a):
    print('[lineup]', *a, flush=True)


sc = bpy.context.scene
OB = bpy.data.objects
rep = {'entries': [], 'skipped': []}


# ------------------------------------------------------------------ helpers
def lv_mods(o):
    return [m for m in o.modifiers if m.type == 'NODES' and m.node_group and m.node_group.name.startswith('Light Vectors')]


def lv_refs(o):
    refs = set()
    for m in lv_mods(o):
        ins = m.properties.inputs
        for k in ('Input_3', 'Input_4', 'Input_5', 'Input_6'):
            v = getattr(ins, k).value
            if v:
                refs.add(v)
    return refs


def set_lv(o, ld, ho=None, hf=None, hu=None):
    for m in lv_mods(o):
        ins = m.properties.inputs
        ins.Input_3.value = ld
        if ho is not None:
            ins.Input_4.value, ins.Input_5.value, ins.Input_6.value = ho, hf, hu


def set_active(o):
    for x in bpy.context.view_layer.objects:
        x.select_set(False)
    bpy.context.view_layer.objects.active = o
    o.select_set(True)


def islands(me):
    nv = len(me.vertices)
    par = list(range(nv))

    def find(x):
        while par[x] != x:
            par[x] = par[par[x]]
            x = par[x]
        return x
    for e in me.edges:
        a, b = find(e.vertices[0]), find(e.vertices[1])
        if a != b:
            par[a] = b
    comps = {}
    for i in range(nv):
        comps.setdefault(find(i), []).append(i)
    return list(comps.values())


def face_seam_kd(face_obj, head_z):
    """KD-tree of the face mesh's open lower boundary (the jaw/neck seam), world space."""
    from mathutils.kdtree import KDTree
    from collections import Counter
    me = face_obj.data
    ec = Counter(ek for poly in me.polygons for ek in poly.edge_keys)
    mw = face_obj.matrix_world
    pts = [mw @ me.vertices[v].co for ek, c in ec.items() if c == 1 for v in ek]
    pts = [p_ for p_ in pts if p_.z < head_z + 0.035]
    kd = KDTree(max(len(pts), 1))
    for i, p_ in enumerate(pts):
        kd.insert(p_, i)
    kd.balance()
    SEAM_N[0] = len(pts)
    return kd if pts else None


SEAM_N = [0]


def seam_neck_mask(obj, neck_top, seam_kd, tol, cut_z=None):
    """Skin pieces that start below the jaw and touch the face's lower seam = the face-to-neck connector.
    cut_z: only the part ABOVE this height is removed (Barbara's own neck replaces it). Removing the whole piece left
    holes in the chest where the connector continues down under the collar (Cyno)."""
    me = obj.data
    vmat = [0] * len(me.vertices)
    for poly in me.polygons:
        for vi in poly.vertices:
            vmat[vi] = poly.material_index
    skin_slots = {i for i, s in enumerate(obj.material_slots) if s.material and s.material.name.endswith(' Body')}
    mw = obj.matrix_world
    m = [False] * len(me.vertices)
    for comp in islands(me):
        if sum(1 for i in comp if vmat[i] in skin_slots) <= len(comp) / 2:
            continue
        ws = [mw @ me.vertices[i].co for i in comp]
        if min(w.z for w in ws) < neck_top and any(seam_kd.find(w)[2] < tol for w in ws):
            for i, w in zip(comp, ws):
                m[i] = cut_z is None or w.z > cut_z
    return m


def classify(obj, rig, neck_top, seam_kd=None, tol=0.006):
    """True = head side (hair / face / head accessories), per loose part. Pieces weighted to hair/ear bones that the
    rig doesn't even contain (some NPC exports) count as head too. Neck skin (skin piece starting below the jaw that
    touches the face's lower seam) stays with the outfit."""
    me = obj.data
    vg = {g.index: g.name for g in obj.vertex_groups}
    bones = {b.name for b in rig.data.bones}
    head_bones = ({HEAD} | {b.name for b in rig.data.bones[HEAD].children_recursive}) if HEAD in bones else set()
    gimi = any(b.startswith('+GIMI') for b in bones)

    def headlike(n):
        # '+Hair...' chains count as head even when the rig parents them to the spine/neck (Wriothesley's back hair)
        return n in head_bones or (n is not None and (n not in bones or n.lower().startswith('+hair'))
                                   and bool(HEADLIKE_MISSING.match(n)))
    dom = []
    for v in me.vertices:
        best, bw = None, -1.0
        for g in v.groups:
            if g.weight > bw:
                bw, best = g.weight, vg.get(g.group)
        dom.append(best)
    vmat = [0] * len(me.vertices)
    for poly in me.polygons:
        for vi in poly.vertices:
            vmat[vi] = poly.material_index
    skin_slots = {i for i, s in enumerate(obj.material_slots) if s.material and s.material.name.endswith(' Body')}
    hair_slots = {i for i, s in enumerate(obj.material_slots) if s.material and s.material.name.endswith(' Hair')}
    eff_slots = {i for i, s in enumerate(obj.material_slots) if s.material and s.material.name.startswith('Eff_')}
    mw = obj.matrix_world
    rmw = rig.matrix_world
    head_z = (rmw @ rig.data.bones[HEAD].head_local).z if HEAD in bones else neck_top
    neck_z = (rmw @ rig.data.bones['Bip001 Neck'].head_local).z if 'Bip001 Neck' in bones else head_z - 0.07
    is_head = [False] * len(me.vertices)
    hair_bones, rest = set(), []
    for comp in islands(me):
        hair = None
        if CUR_DISPLAY[0] not in TAIL_KEEP and sum(1 for i in comp if TAIL_BONE.match(dom[i] or '') or (CUR_DISPLAY[0] in TAIL_EXTRA and TAIL_EXTRA[CUR_DISPLAY[0]].match(dom[i] or ''))) > len(comp) / 2:
            CLASSIFY_LOG.append((obj.name, len(comp), 0.0, 'tail', 0.0))
            for i in comp:
                is_head[i] = True
            continue
        frac = sum(1 for i in comp if headlike(dom[i])) / len(comp)
        has_neck = any(dom[i] == 'Bip001 Neck' for i in comp)
        head = frac >= 0.98 or (frac >= 0.5 and not has_neck)
        if head and any(dom[i] and dom[i].lower().startswith('+hair') and dom[i] in bones
                        and dom[i] not in head_bones for i in comp):
            CLASSIFY_LOG.append((obj.name, len(comp), round(frac, 2), 'hairchain', 0.0))
        if not head:
            # the donor's own back hair / hood often carries a few Neck-weighted verts (Tighnari, Sethos): mostly
            # head-weighted AND (hair-textured or sitting at head height) -> head side
            hair = sum(1 for i in comp if vmat[i] in hair_slots) > len(comp) / 2
            zs = sorted((mw @ me.vertices[i].co).z for i in comp)
            zmed = zs[len(zs) // 2]
            if frac >= 0.5 and (hair or zmed >= head_z):
                head = True
            # hair-textured bits on the nape, weighted only to Neck/Head -> stray donor hair
            elif hair and zmed >= neck_z + 0.03 and all(dom[i] == 'Bip001 Neck' or headlike(dom[i]) for i in comp):
                head = True
            # donor hair weighted mostly to the upper spine / clavicles (Ororon's spiky back hair, Cyno's and Razor's
            # strands): hair-textured, reaching above the head joint, centred around the neck or higher, some head
            # weight, and not hanging on cape/coat bones (Kaeya's fur collar is on the hair atlas too)
            elif hair and zs[-1] >= head_z and zmed >= neck_z - 0.05 and frac >= 0.05 and not any(
                    CLOTH_BONE.match(b or '') for b, _ in sorted(
                        ((d, sum(1 for i in comp if dom[i] == d)) for d in {dom[i] for i in comp}),
                        key=lambda t: -t[1])[:2]):
                head = True
                hair = 'hairhigh'
            # rigs rebuilt from GIMI dumps have no '+Hair' bone names (their extra bones are '+GIMI...'): a
            # hair-textured island reaching 4 cm above the head joint is donor hair (Aino's front locks hang on
            # chains the rebuild parented to the clavicles)
            elif gimi and hair and zs[-1] >= head_z + 0.04:
                head = True
                hair = 'hairhigh'
            # ... and the lock's small stray bits reaching above the neck (Aino's 18-vert piece on the collarbone)
            elif gimi and hair and zs[-1] >= neck_z + 0.03 and len(comp) < 100:
                head = True
                hair = 'hairbit'
            # tiny pieces floating entirely above the neck joint: ear drops (Nefer's 3-vert teal diamonds)
            elif gimi and len(comp) < 12 and zs[0] >= neck_z + 0.015:
                head = True
                hair = 'headbit'
            # effect shells (Eff_* materials, not toon-shaded) reaching the head: Gaming's lion-hat glow covered her head
            elif sum(1 for i in comp if vmat[i] in eff_slots) > len(comp) / 2 and zs[-1] >= neck_z:
                head = True
                hair = 'effect'
            else:
                # stowed combat gear: pieces hanging on extra bones under an arm but lying far from it at rest
                # (Wriothesley's gauntlets sit on the floor and would follow the forearm with that offset)
                cnt = {}
                for i in comp:
                    cnt[dom[i]] = cnt.get(dom[i], 0) + 1
                b = rig.data.bones.get(max(cnt, key=cnt.get) or '')
                while b is not None and b.name not in ARM_CORE:
                    b = b.parent
                if b is not None:
                    a_, t_ = rmw @ b.head_local, rmw @ b.tail_local
                    c_ = sum((mw @ me.vertices[i].co for i in comp), Vector()) / len(comp)
                    ab = t_ - a_
                    u_ = max(0.0, min(1.0, (c_ - a_).dot(ab) / max(ab.length_squared, 1e-9)))
                    # far from the arm AND down at the floor (sleeve tassels of Raiden/Scaramouche/Wanderer hang
                    # 0.5-0.8 m below the neck and must stay; Wriothesley's gauntlets lie 1.6-1.8 m below it, many of
                    # their small plates only 0.5-0.64 m from the forearm segment -> 0.35; scan: nothing else changes)
                    if (c_ - (a_ + ab * u_)).length > 0.35 and zs[-1] < neck_z - 1.0:
                        head = True
                        hair = 'stowed'
            if head:
                CLASSIFY_LOG.append((obj.name, len(comp), round(frac, 2), hair, round(zmed - neck_z, 3)))
                if hair == 'hairhigh':
                    top2 = sorted({dom[i] for i in comp}, key=lambda d: -sum(1 for i in comp if dom[i] == d))[:2]
                    for b in top2:
                        if b and b.startswith('+') and b in bones:
                            hair_bones.add(b)
                            hair_bones.update(c.name for c in rig.data.bones[b].children_recursive)
                            if gimi:
                                # rebuilt chains: the lock's own extra ancestors too (up to the first core bone)
                                a = rig.data.bones[b].parent
                                while a is not None and a.name.startswith('+GIMI'):
                                    hair_bones.add(a.name)
                                    a = a.parent
            elif hair is True:
                rest.append(comp)
        # neck skin: 'Body'-material head piece that starts below the jaw AND touches the face's lower seam.
        # ('Body' material also carries hair/jewellery/hat strings on many costumes - those don't touch the seam)
        # (not a face mask on facial bones: Dottore's touches the seam too)
        if head and seam_kd is not None and sum(1 for i in comp if vmat[i] in skin_slots) > len(comp) / 2 \
                and not any((dom[i] or '').lower().startswith('+letf') and dom[i] in head_bones for i in comp):
            ws = [mw @ me.vertices[i].co for i in comp]
            if min(w.z for w in ws) < neck_top and any(seam_kd.find(w)[2] < tol for w in ws):
                head = False
        for i in comp:
            is_head[i] = head
    # the rest of a removed hair lock: hair-textured pieces hanging on the same extra bones further down (Kaeya's
    # front lock continues on '+AmiceF L B02/B03' below the head; the mirrored collar trims are Body material)
    for comp in rest:
        top = max({dom[i] for i in comp}, key=lambda d: sum(1 for i in comp if dom[i] == d))
        # rebuilt rigs: the lock's lower bits are often dominated by the clavicle the chain hangs on
        lock = top in hair_bones or (gimi and sum(1 for i in comp if dom[i] in hair_bones) >= 0.3 * len(comp))
        if lock:
            CLASSIFY_LOG.append((obj.name, len(comp), 0.0, 'hairlock', 0.0))
            for i in comp:
                is_head[i] = True
    return is_head


def trim(o, keep):
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bm.verts.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[bm.verts[i] for i in range(len(bm.verts)) if not keep[i]], context='VERTS')
    bm.to_mesh(o.data)
    bm.free()
    o.data.update()


def copy_obj(src, name, coll):
    o = src.copy()
    if src.data is not None:
        o.data = src.data.copy()
        o.data.name = name
    o.name = name
    coll.objects.link(o)
    return o


def joints(rig):
    mw = rig.matrix_world
    return {b.name: mw @ b.head_local for b in rig.data.bones}


def hair_slot(o):
    # (the template's hair material copy is named '... Hair (Barbara Summertime - No Cap)')
    return [i for i, s in enumerate(o.material_slots) if s.material and
            (s.material.name.endswith(' Hair') or ' Hair (' in s.material.name)][0]


# ------------------------------------------------------------------ 1. Barbara entries from the user's file
B_DEF = OB['Avatar_Girl_Catalyst_Barbara']
B_SUM = OB['Avatar_Girl_Catalyst_BarbaraCostumeSummertime']
LD = OB['Light Direction']                       # Summertime's tuned light direction -> shared by everyone


def entry_objects(rig):
    objs = {rig} | set(rig.children)
    for c in list(rig.children):
        for r in lv_refs(c):
            objs.add(r)
            objs |= set(r.children)
    return objs


keep = entry_objects(B_DEF) | entry_objects(B_SUM) | {LD}
for n in ('Camera', 'Light'):
    if n in OB:
        keep.add(OB[n])
for o in list(OB):
    if o not in keep:
        bpy.data.objects.remove(o, do_unlink=True)
for o in list(OB):
    if o.type == 'EMPTY' and o.name.startswith('Light Direction') and o is not LD:
        bpy.data.objects.remove(o, do_unlink=True)
for c in B_DEF.children:
    set_lv(c, LD)
bpy.context.view_layer.update()


def fix_default_outlines():
    """User's default Barbara was set up without material data -> placeholder outline colours. Copy the game's
    outline colours from a fresh wizard setup of the same outfit (only the outline materials' input values)."""
    if not os.path.exists(STAGE_DEFAULT):
        return 'no staged default'
    with bpy.data.libraries.load(STAGE_DEFAULT, link=False) as (src, dst):
        dst.materials = [m for m in src.materials if m.endswith('Outlines')]
    done = []
    for sm in [m for m in dst.materials if m]:
        part = sm.name.replace('HoYoverse - ', '').rsplit('.', 1)[0]          # e.g. 'Barbara Hair Outlines'
        tgt = bpy.data.materials.get('HoYoverse - ' + part)
        if tgt is None or tgt == sm:
            continue
        n_set = 0
        for sn in sm.node_tree.nodes:
            tn = tgt.node_tree.nodes.get(sn.name)
            if tn is None:
                continue
            for si in sn.inputs:
                if si.is_linked or not hasattr(si, 'default_value'):
                    continue
                ti = next((x for x in tn.inputs if x.identifier == si.identifier), None)
                if ti is None or ti.is_linked:
                    continue
                try:
                    ti.default_value = si.default_value
                    n_set += 1
                except Exception:
                    pass
        done.append((tgt.name, n_set))
        bpy.data.materials.remove(sm)
    return done


rep['default_outlines'] = fix_default_outlines()
p('default outline colours:', rep['default_outlines'])

# ------------------------------------------------------------------ 2. Barbara head template (Summertime face + hair, no cap)
SUM_BODY = [c for c in B_SUM.children if c.type == 'MESH' and c.name.startswith('Body')][0]
SUM_FACE = [c for c in B_SUM.children if c.type == 'MESH' and c.name.startswith('Face')][0]
SUM_EYE = [c for c in B_SUM.children if c.type == 'MESH' and c.name.startswith('EyeStar')][0]
SUM_HO = [r for r in lv_refs(SUM_FACE) if r.name.startswith('Head Origin')][0]
BJ = joints(B_SUM)
tpl_coll = bpy.data.collections.new('TEMPLATE')
sc.collection.children.link(tpl_coll)
SUM_SEAM = face_seam_kd(SUM_FACE, BJ[HEAD].z)
head_m = classify(SUM_BODY, B_SUM, BJ[HEAD].z + 0.003, SUM_SEAM)
print('[lineup] Barbara template: v2 head rules moved', CLASSIFY_LOG, flush=True)
CLASSIFY_LOG.clear()
# Barbara's own face-to-neck connector skin, used on refit (non-Girl) bodies where the donor's neck can't meet her jaw
neck_m = seam_neck_mask(SUM_BODY, BJ[HEAD].z + 0.003, SUM_SEAM, 0.006)
TPL_HAIR = copy_obj(SUM_BODY, 'TPL Barbara Hair', tpl_coll)
TPL_HAIR.parent = B_SUM
trim(TPL_HAIR, head_m)
bpy.context.view_layer.update()
cap_tpl = barbara_cap_mask(TPL_HAIR)
trim(TPL_HAIR, [not c for c in cap_tpl])
bpy.context.view_layer.update()
# the cap's hand-painted shadow on the hair -> removed (no headwear on the swapped Barbaras)
cap_body = barbara_cap_mask(SUM_BODY)
tag = 'Barbara Summertime - No Cap'
lm_p = os.path.join(TEX_DIR, f'{tag}_Hair_Lightmap.png')
df_p = os.path.join(TEX_DIR, f'{tag}_Hair_Diffuse.png')
if opts.get('reuse_tex') == '1' and os.path.exists(lm_p) and os.path.exists(df_p):
    from hairshadow import lightmap_of, _swap_material
    sl = hair_slot(TPL_HAIR)
    mat = TPL_HAIR.material_slots[sl].material
    lm, dif = lightmap_of(mat), next(n.image for n in mat.node_tree.nodes if n.type == 'TEX_IMAGE' and n.image and 'Diffuse' in n.name)
    new = mat.copy()
    new.name = f'{mat.name} ({tag})'
    lmi, dfi = bpy.data.images.load(lm_p), bpy.data.images.load(df_p)
    lmi.colorspace_settings.name = lm.colorspace_settings.name
    dfi.colorspace_settings.name = dif.colorspace_settings.name
    for n in new.node_tree.nodes:
        if n.type == 'TEX_IMAGE' and n.image == lm:
            n.image = lmi
        elif n.type == 'TEX_IMAGE' and n.image == dif:
            n.image = dfi
    _swap_material(TPL_HAIR, sl, mat, new)
    rep['hair_shadow'] = 'reused'
else:
    _, rep['hair_shadow'] = adapt_hair_textures(TPL_HAIR, hair_slot(TPL_HAIR), bvh_from([(SUM_BODY, cap_body)]), None,
                                                TEX_DIR, tag, BJ[HEAD].z + 0.05)
TPL_NECK = copy_obj(SUM_BODY, 'TPL Barbara Neck', tpl_coll)
TPL_NECK.parent = B_SUM
trim(TPL_NECK, neck_m)
bpy.context.view_layer.update()
rep['barbara_neck_verts'] = len(TPL_NECK.data.vertices)
# Summertime's choker is painted into the neck skin texture -> paint it out for the refit bodies' neck
from hairshadow import clean_skin_piece
rep['neck_clean'] = clean_skin_piece(TPL_NECK, TEX_DIR, 'Barbara Summertime - Neck No Choker',
                                     reuse=opts.get('reuse_tex') == '1')
p('neck clean:', rep['neck_clean'])
p("template hair verts", len(TPL_HAIR.data.vertices), "neck verts", len(TPL_NECK.data.vertices),
  "hair shadow", rep['hair_shadow'])

BJ_FEET = (BJ['Bip001 L Foot'] + BJ['Bip001 R Foot']) / 2
BJ_UP = (BJ[HEAD] - BJ_FEET).length
B_HEADSET = {HEAD} | {b.name for b in B_SUM.data.bones[HEAD].children_recursive}
TEMPLATE_BONES = {b.name for b in B_SUM.data.bones
                  if b.name.startswith('Bip001') or b.name in B_HEADSET or 'Twist' in b.name}


# ------------------------------------------------------------------ 3. per staged character
def load_stage(path):
    with bpy.data.libraries.load(path, link=False) as (src, dst):
        dst.objects = list(src.objects)
    objs = [o for o in dst.objects if o is not None]
    tmp = bpy.data.collections.new('tmp_stage')
    sc.collection.children.link(tmp)
    for o in objs:
        tmp.objects.link(o)
    return objs, tmp


def normalize_donor(arm):
    """Stand a donor rig upright, facing -Y, feet on the ground, centred (some exports lie along Y or sit far away).
    Children (the meshes) follow the armature object. Returns a description of what was changed."""
    D0 = joints(arm)
    feet = (D0['Bip001 L Foot'] + D0['Bip001 R Foot']) / 2
    up = D0[HEAD] - feet
    right = D0['Bip001 L UpperArm'] - D0['Bip001 R UpperArm']
    upright = up.normalized().z > 0.97 and right.normalized().x > 0.9
    centred = Vector((feet.x, feet.y)).length < 0.3 and abs(feet.z - BJ_FEET.z * up.length / BJ_UP) < 0.1
    if upright and centred:
        return None
    z = up.normalized()
    x = (right - z * right.dot(z)).normalized()
    y = z.cross(x)
    R0 = Matrix((x, y, z))                          # rows: donor frame -> world axes
    target_feet = Vector((0, 0, BJ_FEET.z * up.length / BJ_UP))
    M0 = Matrix.Translation(target_feet - R0 @ feet) @ R0.to_4x4()
    arm.matrix_world = M0 @ arm.matrix_world
    bpy.context.view_layer.update()
    return 'rotated' if not upright else 'moved'


LIMB_PARENT = {}       # +GIMI bone -> limb bone it wraps (limb_follow); the rig parents it there so posing the arm moves it
LIMB_SEGS = [(f'Bip001 {s} {a}', f'Bip001 {s} {b}') for s in 'LR'
             for a, b in (('UpperArm', 'Forearm'), ('Forearm', 'Hand'), ('Thigh', 'Calf'), ('Calf', 'Foot'))]


def limb_follow(meshes, D, M, arm, log):
    """Rebuilt rigs (+GIMI bones) can hang limb skin on bones parented elsewhere: Varka's upper arm is weighted to two
    bones under the CLAVICLE, so it kept his shoulder angle while the forearm followed Barbara's -> the arm broke at the
    elbow. A +GIMI bone whose vertices mostly wrap a limb segment follows that segment."""
    pts = {}
    for o in meshes:
        gn = {g.index: g.name for g in o.vertex_groups}
        mw = o.matrix_world
        for v in o.data.vertices:
            if not v.groups:
                continue
            g = gn.get(max(v.groups, key=lambda x: x.weight).group)
            if g and g.startswith('+GIMI') and g in M:
                pts.setdefault(g, []).append(_np.array(mw @ v.co))
    for g, P in pts.items():
        if len(P) < 20:
            continue
        P = _np.array(P)
        best = None
        for a, b in LIMB_SEGS:
            if a not in D or b not in D or a not in M:
                continue
            A, B_ = _np.array(D[a]), _np.array(D[b])
            u = B_ - A
            L = float(_np.linalg.norm(u))
            u /= L
            t = (P - A) @ u / L
            r = _np.linalg.norm((P - A) - _np.outer((P - A) @ u, u), axis=1)
            share = float(((t > 0.02) & (t < 0.98) & (r < 0.08)).mean())
            if share > 0.7 and (best is None or share > best[0]):
                best = (share, a)
        if best and M[g] is not M[best[1]]:
            old = M[g]
            M[g] = M[best[1]]
            LIMB_PARENT[g] = best[1]
            log.setdefault('limb_follow', []).append((g, best[1], round(best[0], 2)))
            # its own children that followed the same core bone go with it (Varka's sleeve hem hangs under the
            # upper-arm bone and stayed at the shoulder, leaving a gap)
            stack = [c.name for c in arm.data.bones[g].children] if g in arm.data.bones else []
            while stack:
                c = stack.pop()
                if c in M and M[c] is old and not c.startswith('Bip001'):
                    M[c] = M[best[1]]
                    log['limb_follow'].append((c, best[1], 'child'))
                    stack += [x.name for x in arm.data.bones[c].children]


def mesh_hand_dirs(objs, D, BJ_, log):
    """Rebuilt rigs: the hand's direction from the mesh - wrist joint -> centroid of the middle finger segments
    (Finger11/21/31/41), on the donor and on Barbara's own body. Varka's template hand bone pointed elsewhere than his
    mesh hand, so the hand came out bent at the wrist."""
    def cents(meshes):
        S, N = {}, {}
        for o in meshes:
            gn = {g.index: g.name for g in o.vertex_groups}
            mw = o.matrix_world
            for v in o.data.vertices:
                if v.groups:
                    g = gn.get(max(v.groups, key=lambda x: x.weight).group)
                    if g and g.startswith('Bip001') and 'Finger' in g and g[-1] == '1' and g[-2] in '1234':
                        S[g] = S.get(g, Vector()) + mw @ v.co
                        N[g] = N.get(g, 0) + 1
        return {g: S[g] / N[g] for g in S if N[g] >= 8}
    cd, cb = cents(objs), cents([SUM_BODY])
    out = {}
    for s in 'LR':
        names = [f'Bip001 {s} Finger{f}1' for f in range(1, 5)]
        names = [n for n in names if n in cd and n in cb]
        h = f'Bip001 {s} Hand'
        if len(names) < 3 or h not in D or h not in BJ_:
            continue
        dd = sum((cd[n] for n in names), Vector()) / len(names) - D[h]
        db = sum((cb[n] for n in names), Vector()) / len(names) - BJ_[h]
        out[h] = (dd, db)
        tmpl = D[f'Bip001 {s} Finger2'] - D[h] if f'Bip001 {s} Finger2' in D else dd
        log.setdefault('hand_dir', {})[h] = round(float(math.degrees(dd.angle(tmpl))), 1)
    return out

def make_rig(name, donor, M, donor_head_desc, coll):
    rig = B_SUM.copy()
    rig.data = B_SUM.data.copy()
    rig.name = rig.data.name = name
    rig.animation_data_clear()
    coll.objects.link(rig)
    set_active(rig)
    bpy.ops.object.mode_set(mode='EDIT')
    ebs = rig.data.edit_bones
    for eb in [eb for eb in ebs if eb.name not in TEMPLATE_BONES]:
        ebs.remove(eb)
    dmw = donor.matrix_world
    rinv = rig.matrix_world.inverted()
    added = []
    for b in sorted(donor.data.bones, key=lambda b: len(b.parent_recursive)):
        if b.name in ebs or b.name in donor_head_desc or b.name == HEAD:
            continue
        m = M[b.name]
        h = m @ (dmw @ b.head_local)
        t = m @ (dmw @ b.tail_local)
        if (t - h).length < 1e-5:
            t = h + Vector((0, 0, 0.01))
        z = (m.to_3x3() @ (dmw.to_3x3() @ b.z_axis)).normalized()
        eb = ebs.new(b.name)
        eb.head, eb.tail = rinv @ h, rinv @ t
        eb.align_roll(rinv.to_3x3() @ z)
        pa = b.parent
        while pa is not None and pa.name not in ebs:
            pa = pa.parent
        eb.parent = ebs[pa.name] if pa is not None else ebs.get('Bip001 Pelvis')
        if b.name in LIMB_PARENT and LIMB_PARENT[b.name] in ebs:
            eb.parent = ebs[LIMB_PARENT[b.name]]
        eb.use_deform = b.use_deform
        added.append(b.name)
    bpy.ops.object.mode_set(mode='OBJECT')
    for n in added:
        rig.pose.bones[n].rotation_mode = donor.pose.bones[n].rotation_mode
    return rig, added


def refit_mesh(o, M, fallback, low=None):
    me = o.data
    vg = {g.index: g.name for g in o.vertex_groups}
    groups = [[(vg[g.group], g.weight) for g in v.groups if g.group in vg] for v in me.vertices]
    mw = o.matrix_world.copy()
    mwi = mw.inverted()
    if me.shape_keys:
        for kb in me.shape_keys.key_blocks:
            new = lbs_positions([mw @ d.co for d in kb.data], groups, M, fallback, low)
            for d, nw in zip(kb.data, new):
                d.co = mwi @ nw
    new = lbs_positions([mw @ v.co for v in me.vertices], groups, M, fallback, low)
    for v, nw in zip(me.vertices, new):
        v.co = mwi @ nw
    me.update()


def load_hair_textures(obj, slot, lm_p, df_p, tag):
    """swap a hair material copy with previously generated lightmap/diffuse (reuse_tex)"""
    from hairshadow import lightmap_of, _swap_material
    mat = obj.material_slots[slot].material
    lm = lightmap_of(mat)
    dif = next(n.image for n in mat.node_tree.nodes if n.type == 'TEX_IMAGE' and n.image and 'Diffuse' in n.name)
    new = mat.copy()
    new.name = f'{mat.name} ({tag})'
    lmi, dfi = bpy.data.images.load(lm_p), bpy.data.images.load(df_p)
    lmi.colorspace_settings.name = lm.colorspace_settings.name
    dfi.colorspace_settings.name = dif.colorspace_settings.name
    for n in new.node_tree.nodes:
        if n.type == 'TEX_IMAGE' and n.image == lm:
            n.image = lmi
        elif n.type == 'TEX_IMAGE' and n.image == dif:
            n.image = dfi
    _swap_material(obj, slot, mat, new)
    return 'reused'


ACC_HAIR_X = 0.125      # Barbara's skull hair lies within |x| < 12.5 cm of the head axis; her twin drills beyond it


def fit_head_accessories(acc_objs, hair, face, donor_face, s, safe, eyes_d=None, body=(), neck=None, ties=None, display=None):
    """donor head accessories on Barbara's head: scaled to her head size (face box vs the donor's), each group moved
    radially to sit on her hair as it sat on the donor's (headacc.fit_groups); hats paint their shadow into her hair."""
    hc, bsz = headacc.head_centre(face)
    k = 1.0
    if donor_face is not None:
        dsz = headacc.head_centre(donor_face)[1]
        if dsz[2] < 0.12:
            # Genshin 6.x partial Face mask (mouth/cheeks only, ~0.06-0.09 m tall instead of full ~0.18-0.21 m head):
            # preserve true 1:1 anime head size by undoing global body height scale s instead of clamping to 1.45!
            k = min(1.20, max(0.85, 1.0 / max(s, 1e-6)))
        else:
            k = float(_np.sqrt((bsz[0] * bsz[2]) / max(dsz[0] * dsz[2] * s * s, 1e-12)))
            # (was 0.8-1.25: every kid outfit sat on 0.8 for a true ~0.72 and kept hats ~11 % too big - Klee; men on 1.25)
            k = min(1.45, max(0.65, k))
    for a in acc_objs:
        headacc.scale_about(a, hc, k)
    HP = headacc.world_points(hair)
    skull = _np.abs(HP[:, 0] - hc[0]) < ACC_HAIR_X
    # her skull hair + face = the surface the accessories sit on (glasses / veils sit on the face; the donor side is
    # measured against the donor's hair + face too)
    hb = headacc.bvh_of([(hair, skull), (face, None)])
    # straps at the nape rest on her neck (Emilie's hat strap floated off it); hats are seated on hair + face only
    hbn = headacc.bvh_of([(hair, skull), (face, None)] + ([(neck, None)] if neck is not None else []))
    eyes = None
    if eyes_d is not None:
        # eye landmarks: the donor's eye bones (mapped with the head, then the head scale) -> Barbara's
        ed = [hc + (_np.array(e) - hc) * k for e in eyes_d]
        eb = [_np.array(BJ[f'+EyeBone {x} A02']) for x in ('L', 'R')]
        eyes = ((ed[0] + ed[1]) / 2, (eb[0] + eb[1]) / 2,
                float(_np.clip(_np.linalg.norm(eb[0] - eb[1]) / max(_np.linalg.norm(ed[0] - ed[1]), 1e-6), 0.8, 1.4)))
    # hats, caps, hoods, veils: every cluster that covers the head is seated on her hair as ONE piece
    mc = MIN_COVER.get(display, 0.25)
    headacc.NOT_HOOD[0] = display in NOT_HOOD
    hats, skip = headacc.hat_clusters(acc_objs, hc, BJ[HEAD].z, link=HAT_LINK.get(display, 0.02), min_cover=mc), {}
    st = dict(k=round(k, 3), seat=[])
    down = []
    for cl, cover in hats:
        if display in HOOD_DOWN:
            bvh_b = headacc.bvh_of([(o, None) for o in body])
            down.append(headacc.hood_down(cl, bvh_b, _np.array(BJ['Bip001 Neck'])))
            for o in {o for o, _ in cl}:
                skip[o] = skip.get(o, False) | headacc._mask_of(o, cl)
                g_ = o.vertex_groups.get('Bip001 Spine2') or o.vertex_groups.new(name='Bip001 Spine2')
                idx_ = [int(i) for i in _np.nonzero(headacc._mask_of(o, cl))[0]]
                o.vertex_groups[HEAD].remove(idx_)
                g_.add(idx_, 1.0, 'REPLACE')
            continue
        if display not in NO_SEAT:
            # a kid's hat is already at her head size (k): seating never makes it bigger - her fuller hair pushed
            # Dori's to x1.12, Diona's to x1.06 ("kid hats are still oversized"); the hair under it is tucked instead
            # ... nor a small hat (under a quarter of the head: Furina's tilted top hat grew x1.06)
            kid = bool(BODYFIT) and BODYFIT['types'].get(display) == 'Loli'
            st['seat'].append(dict(cover=round(cover, 2), **(headacc.seat_hat(cl, hb, hc, grow=1.0 if kid or cover < 0.25 else None) or {}),
                                   back=headacc.hood_back(cl, hair, hc, BJ[HEAD].z)))
        if display in HAT_POSE:
            headacc.pose_hat(cl, hc, **HAT_POSE[display])
        for o in {o for o, _ in cl}:
            skip[o] = skip.get(o, False) | headacc._mask_of(o, cl)
    st['hood_down'] = down
    # what eye patches and monocles sit on: her face, eyes, AND eyelashes - eyes & lashes are part of the hair mesh
    # and stand 5-12 mm in front of the face skin (Chevreuse's iris / Fischl Highness's lashes poked through)
    fbv = headacc.bvh_of([(face, None)])
    eyem = _np.zeros(len(HP), bool)
    for x_ in ('L', 'R'):
        if f'+EyeBone {x_} A02' in BJ:
            eyem |= _np.linalg.norm(HP - _np.array(BJ[f'+EyeBone {x_} A02']), axis=1) < 0.035
    if fbv is not None:
        for i_ in _np.nonzero(eyem)[0]:
            eyem[i_] = fbv.find_nearest(Vector(HP[i_]), 0.015)[0] is not None
    st['eye_verts'] = int(eyem.sum())
    fpts = _np.vstack([headacc.world_points(face), HP[eyem]]) if eyem.any() else headacc.world_points(face)
    bang_bvh = headacc.bvh_of([(hair, skull & ~eyem)])
    st['groups'] = headacc.fit_groups(acc_objs, hbn, hc, s * k, BJ[HEAD].z, eyes=eyes, skip=skip,
                                       rigid=display in RIGID, eyes_rigid=display in RIGID_EYES,
                                       face_bvh=headacc.bvh_of([(face, None), (hair, eyem)]),
                                       face_pts=fpts, bang_bvh=bang_bvh) if hbn else None
    if eyes is not None:
        st['eyes'] = [_np.round(eyes[1] - eyes[0], 4).tolist(), round(eyes[2], 3)]
    bpy.context.view_layer.update()
    # pieces that hung on the donor's removed hair
    bb = headacc.bvh_of([(hair, None), (face, None)] + [(o, None) for o in body])
    tied = None
    if ties is not None:
        lock = hc + (_np.asarray(ties['lock']) - hc) * k
        st['ties'], tied = headacc.wrap_ties(acc_objs, lock, hair, hc, BJ[HEAD].z, BJ[HEAD].z + ties['z_top'], ties['shift'])
    kill, st['loose'] = headacc.drop_loose(acc_objs, bb, BJ[HEAD].z, keep=tied, hats=skip,
                                           hair_bvh=headacc.bvh_of([(hair, None)]), hc=hc)
    if display in ACC_MOVE:
        dz_, mv_ = ACC_MOVE[display]
        for o in acc_objs:
            for g in headacc.groups(o):
                if headacc.world_points(o)[g][:, 2].min() > BJ[HEAD].z + dz_:
                    headacc._move(o, g, _np.array(mv_))
    for o in list(acc_objs):
        if kill[o].all():
            acc_objs.remove(o)
            me_ = o.data
            bpy.data.objects.remove(o, do_unlink=True)
            bpy.data.meshes.remove(me_)
        elif kill[o].any():
            trim(o, [not x for x in kill[o]])
    if not acc_objs:
        return st
    bpy.context.view_layer.update()
    if display in EYEPATCH_STRAPS:
        st['eyepatch_straps'] = headacc.add_eyepatch_straps(acc_objs, face, hc, BJ[HEAD].z)
        bpy.context.view_layer.update()
    if display in VEIL_TAILS:
        st['tails_front'] = headacc.tails_front(acc_objs, hair, hc, BJ[HEAD].z, tie_dz=VEIL_TAILS[display], skip=tied)
        bpy.context.view_layer.update()
    masks = headacc.hat_masks(acc_objs, hair, BJ[HEAD].z)
    # (the trim above re-indexed the vertices: hats found again)
    hcl = headacc.hat_clusters(acc_objs, hc, BJ[HEAD].z, link=HAT_LINK.get(display, 0.02), min_cover=mc)
    tk = headacc.hat_surfaces(hcl, hc)
    if tk and hats:
        st['tuck'] = headacc.tuck_hair(hair, tk, hc, BJ[HEAD].z, min_dz=TUCK_ABOVE.get(display, -9.0),
                                       hood=False if display in VEIL_TAILS else None)
        bpy.context.view_layer.update()
        if display not in NO_SEAT:
            HP2 = headacc.world_points(hair)
            hb2 = headacc.bvh_of([(hair, _np.abs(HP2[:, 0] - hc[0]) < ACC_HAIR_X), (face, None)])
            if hb2 is not None:
                sm = sum(headacc.push_hat_straps(cl_, hb2, hc, BJ[HEAD].z) for cl_, _ in hcl)
                if sm:
                    st['hat_straps'] = sm
                    bpy.context.view_layer.update()
    st['hat_groups'] = [(o.name, int(m.sum())) for o, m in masks]
    if masks:
        tag = f'{safe} - Hat Shadow'
        d = os.path.join(TEX_DIR, 'hats')
        lm_p, df_p = os.path.join(d, f'{tag}_Hair_Lightmap.png'), os.path.join(d, f'{tag}_Hair_Diffuse.png')
        if opts.get('reuse_tex') == '1' and os.path.exists(lm_p) and os.path.exists(df_p):
            st['hair_shadow'] = load_hair_textures(hair, hair_slot(hair), lm_p, df_p, tag)
        else:
            # the painted shadow only right under the hat: reaching 10 cm it coloured hair well below a small cap's
            # edge in a skin-like band ("what is it between hair and hat" - Klee)
            _, st['hair_shadow'] = adapt_hair_textures(hair, hair_slot(hair), None, bvh_from(masks), d, tag,
                                                       BJ[HEAD].z - 0.02, reach=0.05)
    return st


def scan_render(meshes, faces, hms, acc_masks, D, png):
    """detection check: the donor's head in flat colours - accessories kept (red), head side removed (grey), outfit
    (light blue), face (beige); front | left | back, workbench."""
    import numpy as np
    cols = {'acc': (0.95, 0.1, 0.1, 1), 'head': (0.55, 0.55, 0.55, 1), 'out': (0.55, 0.75, 0.95, 1),
            'face': (0.95, 0.8, 0.65, 1)}
    mats = {}
    for k, c in cols.items():
        m = bpy.data.materials.get(f'scan_{k}') or bpy.data.materials.new(f'scan_{k}')
        m.diffuse_color = c
        mats[k] = m
    shown = []
    for o in list(meshes) + list(faces):
        me = o.data.copy()
        hm = np.asarray(hms.get(o, [True] * len(me.vertices)), bool) if o in hms else np.ones(len(me.vertices), bool)
        am = np.asarray(acc_masks.get(o, np.zeros(len(me.vertices), bool)), bool)
        me.materials.clear()
        for k in ('acc', 'head', 'out', 'face'):
            me.materials.append(mats[k])
        isface = o in faces
        for p in me.polygons:
            vs = list(p.vertices)
            if isface:
                p.material_index = 3
            elif am[vs].mean() > 0.5:
                p.material_index = 0
            elif hm[vs].mean() > 0.5:
                p.material_index = 1
            else:
                p.material_index = 2
        t = bpy.data.objects.new('scan_' + o.name, me)
        t.matrix_world = o.matrix_world.copy()
        sc.collection.objects.link(t)
        shown.append(t)
    hidden = []
    for o in sc.objects:
        if o not in shown and o.type in ('MESH', 'CURVE', 'FONT', 'ARMATURE') and not o.hide_render:
            o.hide_render = True
            hidden.append(o)
    r = sc.render
    old = (r.engine, r.resolution_x, r.resolution_y, r.film_transparent, sc.camera)
    r.engine = 'BLENDER_WORKBENCH'
    sc.display.shading.light = 'STUDIO'
    sc.display.shading.color_type = 'MATERIAL'
    r.resolution_x = r.resolution_y = 400
    r.film_transparent = False
    cd = bpy.data.cameras.new('scan_cam')
    cd.type = 'ORTHO'
    cd.ortho_scale = 0.62 * (D['Bip001 Head'].z / 1.33)
    cam_ = bpy.data.objects.new('scan_cam', cd)
    sc.collection.objects.link(cam_)
    sc.camera = cam_
    c0 = D['Bip001 Head'] + Vector((0, 0, 0.1 * D['Bip001 Head'].z / 1.33))
    tiles = []
    for k, d in (('f', Vector((0, -1, 0))), ('l', Vector((1, 0, 0))), ('b', Vector((0, 1, 0)))):
        cam_.location = c0 + d * 3.0
        cam_.rotation_euler = (-d).to_track_quat('-Z', 'Y').to_euler()
        fp = png[:-4] + f'_{k}.png'
        r.filepath = fp
        bpy.ops.render.render(write_still=True)
        im = bpy.data.images.load(fp)
        tiles.append(np.array(im.pixels[:], np.float32).reshape(im.size[1], im.size[0], 4))
        bpy.data.images.remove(im)
        os.remove(fp)
    s = np.concatenate(tiles, 1)
    img = bpy.data.images.new('scan_sheet', s.shape[1], s.shape[0], alpha=True)
    img.pixels = s.ravel()
    img.filepath_raw = png
    img.file_format = 'PNG'
    img.save()
    bpy.data.images.remove(img)
    for t in shown:
        me = t.data
        bpy.data.objects.remove(t, do_unlink=True)
        bpy.data.meshes.remove(me)
    bpy.data.objects.remove(cam_, do_unlink=True)
    for o in hidden:
        o.hide_render = False
    r.engine, r.resolution_x, r.resolution_y, r.film_transparent, sc.camera = old
    return png


def neck_skin_islands(o, ref):
    """per vertex: its island is skin-coloured (median colour near the face skin: hue, brightness)"""
    n = len(o.data.vertices)
    if ref is None:
        return [True] * n
    col = headacc._vertex_colours(o)
    rh, rs, rv = (x[0] for x in headacc._hsv(_np.asarray(ref)))
    out = [True] * n
    for c in islands(o.data):
        cc = col[c]
        cc = cc[~_np.isnan(cc[:, 0])]
        if len(cc) < 3:
            continue
        med = _np.median(cc, 0)
        h, s, v = (x[0] for x in headacc._hsv(med))
        if _np.linalg.norm(med - ref) > 0.32 or abs((h - rh + 180) % 360 - 180) > 28 or v < 0.55 * rv:
            for i in c:
                out[i] = False
    # a choker painted on the neck skin (Cyno): its ring of faces is kept as a piece of clothing of its own
    me = o.data
    if 'UV0' in me.uv_layers:
        uvl = me.uv_layers['UV0'].data
        hit = []
        for p_ in me.polygons:
            if not all(out[v_] for v_ in p_.vertices) or p_.material_index >= len(o.material_slots):
                continue
            img = headacc._img(o.material_slots[p_.material_index].material)
            if img is None:
                continue
            px, W, H = headacc._pixels(img)
            if not W:
                continue
            uv = _np.array([uvl[l].uv[:] for l in p_.loop_indices])
            cen = uv.mean(0)
            smp = _np.vstack([cen[None], (uv + cen) / 2, uv * 0.85 + cen * 0.15])
            cs = _np.array([px[int(v_ % 1 * H) % H, int(u_ % 1 * W) % W, :3] for u_, v_ in smp])
            h_, s_, v_ = headacc._hsv(cs)
            if (v_ < 0.45 * rv).mean() >= 0.3:
                hit.append(p_.index)
        if len(hit) >= 10:
            for f_ in hit:
                for v_ in me.polygons[f_].vertices:
                    out[v_] = False
    return out


def map_outlines(o, info):
    """Every material used by the mesh needs an outline pair in the Outlines modifier: an unmapped one draws its own
    flipped shell over the surface with the lining (UV1) colours (Body2 of Columbina, Varka, Nicole, Sandrone)."""
    used = {p.material_index for p in o.data.polygons}
    mats = [o.material_slots[i].material for i in sorted(used) if i < len(o.material_slots)]
    PAIRS = (('Other', 'Other Outline'), ('Dress 2', 'Dress 2 Outline'), ('Dress', 'Dress Outline'),
             ('Face', 'Face Outline'), ('Hair', 'Hair Outline'), ('Body', 'Body Outline'))
    for md in o.modifiers:
        if md.type != 'NODES' or not md.node_group or 'utline' not in md.node_group.name:
            continue
        ids = {it.name: it.identifier for it in md.node_group.interface.items_tree
               if it.item_type == 'SOCKET' and it.in_out == 'INPUT' and it.socket_type == 'NodeSocketMaterial'}
        val = lambda n: getattr(md.properties.inputs, ids[n]).value if n in ids else None
        for m in mats:
            if m is None or any(val(a) == m for a, _ in PAIRS if a in ids):
                continue
            base = m.name.split(' (')[0]                       # 'HoYoverse - Columbina Body2'
            stem = base.rsplit(' ', 1)[0]
            om = next((bpy.data.materials.get(f'{stem} {k} Outlines') for k in (base.rsplit(' ', 1)[-1], 'Body', 'Hair')
                       if bpy.data.materials.get(f'{stem} {k} Outlines')), None)
            if om is None:
                om = next((val(b) for _, b in PAIRS if val(b) is not None), None)
            free = next(((a, b) for a, b in PAIRS if a in ids and (val(a) is None or val(a) not in mats)), None)
            if om is None or free is None:
                info.setdefault('unmapped_outlines', []).append((o.name, m.name))
                continue
            getattr(md.properties.inputs, ids[free[0]]).value = m
            getattr(md.properties.inputs, ids[free[1]]).value = om
            info.setdefault('outlines_mapped', []).append((o.name.split('|')[-1].strip(), m.name, om.name))


def fix_outlines_alpha_and_color(objs, info, display):
    """1. Propagate alpha cutout (Use Alpha + Cutoff) from any toon material with transparent cutout pixels to its
       Outline material (fixes solid black cards behind Lauma's arm leaves and any cutout ribbons/lace).
       2. Set donor outline colors to the darkened linear average of each Material ID's diffuse pixels for each
       character (removes neon-red placeholders on Beidou/Dori/Xinyan, pitch-black [0,0,0] on Iansan/Shenhe Dai/
       Xiangling/Lauma/Ganyu Yu, pure-white [1,1,1] on Furina/Ayaka/Keqing/etc., salmon-on-black on Emilie/Ganyu,
       and washed-out sRGB-as-linear outlines on GIMI characters). Barbara's own outfits & head/skin stay untouched."""
    import numpy as _np
    PAIRS = (('Body', 'Body Outline'), ('Hair', 'Hair Outline'), ('Dress', 'Dress Outline'),
             ('Dress 2', 'Dress 2 Outline'), ('Other', 'Other Outline'))
    BANDS = ((0.0, 'Outline Color 1', None), (1.0, 'Outline Color 2', 'Use Material 2'),
             (0.5, 'Outline Color 3', 'Use Material 3'), (0.3, 'Outline Color 4', 'Use Material 4'),
             (0.7, 'Outline Color 5', 'Use Material 5'))
    cents = _np.array([b for b, _, _ in BANDS])
    done_outl = {}
    is_barb_own = display in ('Barbara', 'Barbara (Default)', 'Barbara (Summertime)')
    for o in objs:
        used = {o.material_slots[p.material_index].material for p in o.data.polygons if p.material_index < len(o.material_slots)}
        for md in o.modifiers:
            if md.type != 'NODES' or not md.node_group or 'utline' not in md.node_group.name:
                continue
            ids = {it.name: it.identifier for it in md.node_group.interface.items_tree
                   if it.item_type == 'SOCKET' and it.in_out == 'INPUT' and it.socket_type == 'NodeSocketMaterial'}
            for ka, kb in PAIRS:
                if ka not in ids or kb not in ids:
                    continue
                ma = getattr(md.properties.inputs, ids[ka]).value
                mb = getattr(md.properties.inputs, ids[kb]).value
                if ma is None or mb is None or ma not in used:
                    continue
                if 'BarbaraCostumeSummertime' in mb.name or 'Face' in mb.name or not ma.use_nodes or not mb.use_nodes:
                    continue
                # Unique key per (outline mat, paired toon mat): if two different toon mats share one outline mat, copy it
                if mb.name in done_outl and done_outl[mb.name] != ma.name:
                    mb = mb.copy()
                    mb.name = f'{mb.name} ({ma.name.split()[-1]})'
                    getattr(md.properties.inputs, ids[kb]).value = mb
                elif mb.name in done_outl:
                    continue
                done_outl[mb.name] = ma.name
                dif = next((n.image for n in ma.node_tree.nodes if n.type == 'TEX_IMAGE' and n.image and 'Diffuse' in n.name and 'UV0' in n.name), None) \
                    or next((n.image for n in ma.node_tree.nodes if n.type == 'TEX_IMAGE' and n.image and 'Diffuse' in n.name), None)
                lmp = next((n.image for n in ma.node_tree.nodes if n.type == 'TEX_IMAGE' and n.image and 'Lightmap' in n.name and 'UV0' in n.name), None) \
                    or next((n.image for n in ma.node_tree.nodes if n.type == 'TEX_IMAGE' and n.image and 'Lightmap' in n.name), None)
                og = next((n for n in mb.node_tree.nodes if n.type == 'GROUP' and 'Outline' in n.name), None)
                if og is None or dif is None:
                    continue
                # --- Part A: alpha-cutout sync ---
                mg = next((n for n in ma.node_tree.nodes if n.type == 'GROUP' and 'Use Alpha' in n.inputs), None)
                D = _np.empty(dif.size[0] * dif.size[1] * 4, _np.float32)
                dif.pixels.foreach_get(D)
                D = D.reshape(-1, 4)[::4]
                use_alpha = bool(mg and mg.inputs['Use Alpha'].default_value > 0.5)
                has_cutout = use_alpha and float((D[:, 3] < 0.5).mean()) > 0.01 and float((D[:, 3] > 0.5).mean()) > 0.05
                if has_cutout and 'Use Alpha' in og.inputs:
                    og.inputs['Use Alpha'].default_value = 1.0
                    if 'Transparency Cutoff' in og.inputs and mg and 'Transparency Cutoff' in mg.inputs:
                        og.inputs['Transparency Cutoff'].default_value = mg.inputs['Transparency Cutoff'].default_value
                    od = next((n for n in mb.node_tree.nodes if n.type == 'TEX_IMAGE' and 'Diffuse' in n.name), None)
                    if od is not None:
                        od.image = dif
                        if not og.inputs['Diffuse Alpha'].is_linked:
                            mb.node_tree.links.new(od.outputs['Alpha'], og.inputs['Diffuse Alpha'])
                    info.setdefault('outlines_alpha', []).append(mb.name)
                if is_barb_own:
                    continue
                # --- Part B: darkened linear average outline color per material ID ---
                okp = (D[:, :3].sum(1) > 0.03) & (D[:, 3] > 0.5 if has_cutout else True)
                if not okp.any():
                    continue
                # sRGB -> linear RGB
                def to_lin(rgb):
                    rgb = _np.clip(rgb, 0.0, 1.0)
                    return _np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
                def darken_avg(rgb_srgb):
                    # Check if this band is exposed skin (keep Barbara's exact skin outline)
                    h_, s_, v_ = headacc._hsv(rgb_srgb[None, :])
                    if 5 <= h_[0] <= 38 and 0.08 <= s_[0] <= 0.35 and v_[0] >= 0.78:
                        return _np.array([0.51, 0.26, 0.24])
                    lin = to_lin(rgb_srgb) * 0.28
                    lum = float(0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2])
                    if lum < 0.025:
                        # lift near-black cloth gently while preserving its hue
                        if lum > 1e-4:
                            lin = lin * (0.025 / lum)
                        else:
                            lin = _np.array([0.025, 0.025, 0.03])
                    elif lum > 0.30:
                        lin = lin * (0.30 / lum)
                    return _np.clip(lin, 0.012, 0.45)
                all_mean = D[okp, :3].mean(0)
                all_col = darken_avg(all_mean)
                A = None
                if lmp is not None and tuple(lmp.size) == tuple(dif.size):
                    L_ = _np.empty(lmp.size[0] * lmp.size[1] * 4, _np.float32)
                    lmp.pixels.foreach_get(L_)
                    A = L_.reshape(-1, 4)[::4, 3]
                    band = cents[_np.argmin(_np.abs(A[:, None] - cents[None, :]), 1)]
                else:
                    band = None
                if lmp is not None:
                    olm = next((n for n in mb.node_tree.nodes if n.type == 'TEX_IMAGE' and 'Lightmap' in n.name), None)
                    if olm is not None:
                        olm.image = lmp
                ol_cols = {}
                for bval, cname, uname in BANDS:
                    if cname not in og.inputs:
                        continue
                    if band is not None:
                        bm = okp & (band == bval)
                        if bm.sum() >= 50:
                            col = darken_avg(D[bm, :3].mean(0))
                            if uname and uname in og.inputs:
                                og.inputs[uname].default_value = 1.0
                        else:
                            col = all_col
                    else:
                        col = all_col
                    og.inputs[cname].default_value = (float(col[0]), float(col[1]), float(col[2]), 1.0)
                    ol_cols[cname[-1]] = [round(float(x), 3) for x in col]
                info.setdefault('outline_avg', {})[mb.name] = ol_cols


HAT_POSE = {'Qiqi': dict(scale=0.93, pitch=8.0, move=(0.0, -0.012, -0.032)),
            'Klee': dict(scale=0.78, pitch=20.0, move=(0.0, -0.005, -0.04)),    # 'hat still toooooo big', 'still too big' (user)
            # Diona's cap sits tilted back on her head; tipped forward it showed its whole crown ("heavily oversized")
            'Diona': dict(scale=0.9, pitch=4.0, move=(0.0, 0.0, -0.03)),
            'Dori': dict(scale=0.93, pitch=8.0, move=(0.0, 0.0, -0.03)),   # "on front... slightly smaller"
            'Sucrose': dict(scale=0.95, pitch=10.0, move=(0.0, -0.005, -0.02)),
            'Sigewinne': dict(scale=0.95, pitch=4.0, move=(0.0, -0.005, -0.03)),
            'Iansan': dict(scale=0.97, move=(0.0, 0.0, -0.012)),
            'Lisa (Studentin)': dict(scale=0.95, move=(0.0, 0.0, -0.03)),
            'Nicole': dict(scale=0.92, pitch=4.0, move=(0.0, -0.005, -0.03)),
            'Kirara (Errantry)': dict(scale=0.97, move=(0.0, 0.0, -0.02)),
            'Chevreuse': dict(scale=0.97, move=(0.0, 0.0, -0.018))}
MIN_COVER = {'Diona': 0.15, 'Sucrose': 0.12, 'Sigewinne': 0.12, 'Clorinde': 0.1,          # caps worn far back cover less of the dome
             # small tilted top hats: fitted vertex by vertex as an ornament, the brim bent into her hair and left a
             # dark gap with hair poking through ("Furina hat got weird missing sides") -> seated whole, hair tucked
             'Furina': 0.06, 'Furina (Funingna)': 0.06}
ACC_MOVE = {'Aino': (0.15, (0.0, 0.0, -0.02))}
HAT_LINK = {'Lisa': 0.10}           # the lantern hangs off the tip of her hat
NOT_HOOD = {'Charlotte', 'Jahoda', 'Klee', 'Sandrone', 'Lisa', 'Klee (Alternate)', 'Kirara (Errantry)'}   # big caps that reach low at the back
TUCK_ABOVE = {'Emilie': 0.05}       # hats whose straps / ribbons pass a pigtail
VEIL_TAILS = {'Nilou': 0.03,        # veils / long back ribbons that go behind her pigtails (height of the ties above hc)
              'Columbina': 0.03,    # (the wing ornament's long ribbons ran through her pigtails: "white lent clipping")
              'Emilie': 0.03}       # (her long back black bow tails hang behind her pigtail)
KEEP_BUN = {'Chiori'}               # the hair bun the kept hairpin goes through stays, in Barbara's hair colour
RIBBONS_UP = {'Sandrone'}           # ribbons whose start the donor's hair hid: stretched up to the headdress
EYEPATCH_STRAPS = {'Fischl', 'Fischl (Highness)'}  # Fischl's original models omit eyepatch straps (hidden by her bangs)
_BHC = []


def barb_hair_colour():
    """Barbara's median hair colour (diffuse at her hair vertices)"""
    if not _BHC:
        col = headacc._vertex_colours(TPL_HAIR)
        sl = hair_slot(TPL_HAIR)
        vm = _np.zeros(len(TPL_HAIR.data.vertices), bool)
        for p in TPL_HAIR.data.polygons:
            if p.material_index == sl:
                vm[list(p.vertices)] = True
        c = col[vm]
        c = c[_np.isfinite(c[:, 0])]
        _BHC.append(_np.median(c, 0) if len(c) else _np.array([0.85, 0.74, 0.6]))
    return _BHC[0]
RIGID = {'Noelle', 'Fischl (Highness)', 'Sangonomiya Kokomi', 'Chiori', 'Zibai', 'Beidou', 'YaoYao', 'Aino', 'Aemeath', 'La Signora'}
RIGID_EYES = set()
NO_SEAT = {'Klee'}                  # loose cap hanging off the back of the head: seating it lifts it off
HOOD_DOWN = set()                   # hood too small for the pigtails -> worn down, flattened on the back
LOCK_COL = {'Lisa (Studentin)': [(0.57, 0.44, 0.38), (0.47, 0.36, 0.30), (0.60, 0.49, 0.42), (0.55, 0.41, 0.35)]}
HAIR_LOCKS = {'Lisa'}               # whole locks lying on the chest
HAIR_SCRAPS = {'Lisa'}              # tiny hair bits left on clavicle / neck bones
WRAP_TIES = {'Columbina': dict(z_top=0.05, shift=0.085)}     # bands of the donor's front locks -> Barbara's pigtails


def build_entry(idx, job):
    name = f"{idx:03d} {job['display']}"
    objs, tmp = load_stage(job['out'])
    info = dict(display=job['display'], name=name, number=idx)
    try:
        arms = [o for o in objs if o.type == 'ARMATURE']
        if len(arms) != 1:
            raise RuntimeError(f'{len(arms)} armatures')
        arm = arms[0]
        missing = [b for b in REQUIRED if b not in arm.data.bones]
        if missing:
            raise RuntimeError(f'not a humanoid Bip001 rig (missing {missing[:4]}...)')
        bpy.context.view_layer.update()
        info['normalized'] = normalize_donor(arm)
        D = joints(arm)
        # stray root/pelvis joint (La Signora's sits ~20 m away from an otherwise fine skeleton)
        if (D['Bip001 Pelvis'] - D['Bip001 Spine']).length > 0.3:
            fixp = D['Bip001 Spine'] + Vector((0, 0, -0.1))
            for n in ('Bip001', 'Bip001 Pelvis'):
                if n in D:
                    D[n] = fixp.copy()
            info['pelvis_fixed'] = True
        meshes_chk = [o for o in objs if o.type == 'MESH' and not o.name.startswith(('Face', 'EyeStar'))]
        if meshes_chk:
            pts = [o.matrix_world @ o.data.vertices[i].co for o in meshes_chk for i in range(0, len(o.data.vertices), 50)]
            mid = sum(pts, Vector()) / len(pts)
            if (Vector((mid.x, mid.y)) - Vector((D['Bip001 Spine'].x, D['Bip001 Spine'].y))).length > 1.0:
                raise RuntimeError('outfit mesh does not sit on its skeleton (broken model transforms)')
        parents_D = {b.name: (b.parent.name if b.parent else None) for b in arm.data.bones}
        gimi_rig = any(b_.name.startswith('+GIMI') for b_ in arm.data.bones)
        seg_dirs = mesh_hand_dirs([o for o in objs if o.type == 'MESH' and not o.name.startswith(('Face', 'EyeStar'))], D, BJ, info) if gimi_rig else None
        M, cinfo = build_bone_matrices(D, BJ, parents_D, seg_dirs=seg_dirs, hip_align=opts.get('dbg_nohip') != '1')
        if cinfo.get('hip_align'):
            info['hip_align_mm'] = [round(x * 1000, 1) for x in cinfo['hip_align']]
        info['scale'] = cinfo['scale']
        head_desc = {b.name for b in arm.data.bones[HEAD].children_recursive}
        meshes = [o for o in objs if o.type == 'MESH' and not o.name.startswith(('Face', 'EyeStar'))
                  and any(m.type == 'ARMATURE' and m.object == arm for m in o.modifiers)]
        # skill / weapon / special-state objects are not clothes (Cyno's burst wraps, Mualani's shark and launcher,
        # Kachina's drills, Lan Yan's ring blades, Neuvillette's wings, Xilonen's Nightsoul skates/cloak, Gaming's glow)
        skill = [o for o in meshes if SKILL_OBJ.search(o.name)]
        info['skill_objects_removed'] = [o.name for o in skill]
        meshes = [o for o in meshes if o not in skill]
        limb_follow(meshes, D, M, arm, info)
        # coat tails / skirts weighted to the spine but hanging below it follow the hip anchor there (conform.lbs_positions)
        LOW_ = low_torso(D, M, M['Bip001 Pelvis']) if opts.get('dbg_nolow') != '1' else None
        info['low_torso_bones'] = len(LOW_['bones']) if LOW_ else 0
        coll = bpy.data.collections.new(name)
        sc.collection.children.link(coll)
        rig, added = make_rig(f'{name} | Rig', arm, M, head_desc, coll)
        info['extra_bones'] = len(added)
        outfit = []
        neck_top = D[HEAD].z + 0.003
        faces = [o for o in objs if o.type == 'MESH' and o.name.startswith('Face')]
        seam = face_seam_kd(faces[0], D[HEAD].z) if faces else None
        info['face_seam'] = seam is not None
        tol = 0.006 / cinfo['scale']
        # same body type as Barbara (Girl) -> joints identical, the donor's own neck meets her face exactly.
        # refit bodies -> the donor's face-to-neck connector is replaced by Barbara's own (fits her jaw).
        exact = abs(cinfo['scale'] - 1) < 0.002 and all(abs(k - 1) < 0.01 for k in cinfo['k'].values())
        info['exact_body'] = exact
        neck_found = False
        seam_cov = set()
        import skinfix
        CUR_DISPLAY[0] = job['display']
        hms = {o: classify(o, arm, neck_top, seam, tol) for o in meshes}
        # the donor's head accessories (hats, headdresses, hair ornaments) stay: they are clothes ("head accessories
        # are missing too?" - Emilie). Tagged here, split into their own object after the refit (headacc.py)
        acc_log = []
        if HEADACC:
            import skinfix
            sref = skinfix.face_skin_ref(faces[0]) if faces else None
            fbvh = headacc.bvh_of([(faces[0], None)]) if faces else None
            hcol, hid, hmats = headacc.hair_colour(list(hms.items()), D[HEAD].z, fbvh)
            info['donor_hair_colour'] = [round(float(c), 3) for c in hcol] if hcol is not None else None
            info['donor_hair_id'] = hid
            info['donor_hair_mats'] = sorted(hmats)
            acc_masks = {}
            for o in meshes:
                FP = headacc.world_points(faces[0]) if faces else None
                am = headacc.accessory_mask(o, hms[o], sref, hcol, acc_log, D[HEAD].z, hid, hmats, job['display'],
                                            fbvh, float(FP[:, 2].max()) if faces else None,
                                            (FP.min(0), FP.max(0)) if faces else None)
                if am.any():
                    hms[o] = [h and not a for h, a in zip(hms[o], am)]
                    # kept pieces hanging on neck / spine bones (collars, chokers) are outfit, not headwear
                    gn = {g.index: g.name for g in o.vertex_groups}
                    for c_ in islands(o.data):
                        if not am[c_[0]]:
                            continue
                        dm = [gn.get(max(o.data.vertices[i].groups, key=lambda g: g.weight).group)
                              if o.data.vertices[i].groups else HEAD for i in c_]
                        if sum(1 for d_ in dm if d_ in arm.data.bones and d_ != HEAD and d_ not in head_desc) > len(c_) / 2 \
                                and max((o.matrix_world @ o.data.vertices[i].co).z for i in c_) < D[HEAD].z + 0.05:
                            am[c_] = False
                    if not am.any():
                        continue
                    vg_ = o.vertex_groups.get('bb_headacc') or o.vertex_groups.new(name='bb_headacc')
                    vg_.add([int(i) for i in _np.nonzero(am)[0]], 1.0, 'REPLACE')
                    acc_masks[o] = am
            info['head_acc'] = acc_log
            if job['display'] in KEEP_BUN and acc_masks:
                bun_ = headacc.keep_bun(hms, acc_masks, D[HEAD])
                for o_, m_ in bun_.items():
                    for gname_ in ('bb_headacc', 'bb_bun'):
                        vg_ = o_.vertex_groups.get(gname_) or o_.vertex_groups.new(name=gname_)
                        vg_.add([int(i) for i in _np.nonzero(m_)[0]], 1.0, 'REPLACE')
                info['bun'] = {o_.name: int(m_.sum()) for o_, m_ in bun_.items()}
            if job['display'] in HAIR_SCRAPS and hcol is not None:
                info['hair_scraps'] = headacc.hair_continuations(hms, hid, tol=0.02, max_n=800 if job['display'] in HAIR_LOCKS else 60,
                                                                 hair_col=hcol, skip=acc_masks, zmin=D['Bip001 Neck'].z - (0.5 if job['display'] in HAIR_LOCKS else 0.1))
            if job['display'] in LOCK_COL:
                info['hair_locks'] = headacc.drop_locks(hms, LOCK_COL[job['display']], acc_masks)
            if any(b.name.startswith('+GIMI') for b in arm.data.bones):
                # rebuilt rigs have no hair bone names: lock ends hanging on chest bones (Columbina) -> by contact + ID
                info['hair_continuations'] = headacc.hair_continuations(hms, hid)
            headacc._PX.clear()             # full-size float copies of every texture (the scan grew to 14 GB)
            if job['display'] in WRAP_TIES:
                # the donor's front locks (removed): what her bands are wrapped round
                lock_pts = _np.vstack([headacc.world_points(o)[_np.asarray(hms[o], bool)] for o in meshes
                                       if any(hms[o])])
                lock_pts = lock_pts[(lock_pts[:, 2] < D[HEAD].z + 0.16) & (lock_pts[:, 1] < 0.03)]
            if SCANACC and opts.get('scanrender'):
                info['scan_png'] = scan_render(meshes, faces, hms, acc_masks, D,
                                               os.path.join(opts['scanrender'], f"{name}.png"))
            if SCANACC:
                for o_ in list(coll.objects):
                    bpy.data.objects.remove(o_, do_unlink=True)
                bpy.data.collections.remove(coll)
                return info
            if acc_masks:
                # how each accessory sat on the donor's own hair (radial gap to its outer surface) -> kept on Barbara's
                hc_d = headacc.head_centre(faces[0])[0] if faces else _np.array(D[HEAD]) + [0, 0, 0.08]
                rest = [(o, hms[o]) for o in meshes] + ([(faces[0], None)] if faces else [])
                for o, g in headacc.donor_gaps(list(acc_masks.items()), rest, hc_d).items():
                    at = o.data.attributes.get('bb_accgap') or o.data.attributes.new('bb_accgap', 'FLOAT', 'POINT')
                    at.data.foreach_set('value', _np.where(_np.isfinite(g), g, 9.0).astype(_np.float32))
                if faces:
                    # ... and on the donor's FACE alone: eye patches and monocles sit on the face, under the bangs
                    for o, g in headacc.donor_gaps(list(acc_masks.items()), [(faces[0], None)], hc_d).items():
                        at = o.data.attributes.get('bb_facegap') or o.data.attributes.new('bb_facegap', 'FLOAT', 'POINT')
                        at.data.foreach_set('value', _np.where(_np.isfinite(g), g, 9.0).astype(_np.float32))
                info['donor_face_size'] = [round(float(x), 4) for x in headacc.head_centre(faces[0])[1]] if faces else None
        sref_ = skinfix.face_skin_ref(faces[0]) if faces else None
        for o in meshes:
            hm = hms[o]
            if not exact and seam is not None:
                skinny = neck_skin_islands(o, sref_)
                # keep the donor's neck skin below its neck joint (+2 cm at Barbara's scale): Barbara's neck overlaps
                # it there and neckseam.stitch() blends the two
                sm = seam_neck_mask(o, neck_top, seam, tol, cut_z=D['Bip001 Neck'].z + 0.02 / cinfo['scale'])
                sm = [a_ and b_ for a_, b_ in zip(sm, skinny)]
                hm = [h or s for h, s in zip(hm, sm)]
                # the kept lower part of the donor's neck connector is the donor's SKIN (on a tall man it reaches over
                # Barbara's upper chest; its texels sit on a separate head-skin island the colour rules never reach):
                # tag it so skinfix gives it her skin and material
                full = [a_ and b_ for a_, b_ in zip(seam_neck_mask(o, neck_top, seam, tol), skinny)]
                keep_neck = [f and not s for f, s in zip(full, sm)]
                if any(keep_neck):
                    vg_ = o.vertex_groups.get('bb_neckskin') or o.vertex_groups.new(name='bb_neckskin')
                    vg_.add([i for i, k in enumerate(keep_neck) if k], 1.0, 'REPLACE')
            keep_m = [not h for h in hm]
            if not any(keep_m):
                continue
            if exact and seam is not None:
                # does the kept outfit still reach the jaw seam ALL ROUND (= the donor's own neck)? Nilou's neck island
                # went to the head side -> no neck at all ("neck is missing again"); Sandrone's neck skin is on the
                # dump's face part (never imported) and only her high collar touched the jaw ("Sandrone neck does not
                # exist") -> coverage of the seam points, not any single touch
                mwo = o.matrix_world
                for v, k in zip(o.data.vertices, keep_m):
                    if k:
                        for _c, i_, _d in seam.find_range(mwo @ v.co, 0.01):
                            seam_cov.add(i_)
            trim(o, keep_m)
            import layers as _layers
            _layers.remember(o)
            refit_mesh(o, M, M['Bip001 Pelvis'], LOW_)
            mw = o.matrix_world.copy()
            for uc in list(o.users_collection):
                uc.objects.unlink(o)
            coll.objects.link(o)
            o.parent = rig
            o.matrix_parent_inverse = Matrix.Identity(4)
            o.matrix_world = mw
            for m in o.modifiers:
                if m.type == 'ARMATURE':
                    m.object = rig
                    m.name = rig.name
            o.name = o.data.name = f'{name} | Outfit' + ('' if not outfit else f' {len(outfit) + 1}')
            outfit.append(o)
        if not outfit:
            raise RuntimeError('no outfit geometry left after removing the head')
        # head accessories -> own object(s), rigid on Barbara's head bone (the donor's hat/hair chains aren't in the
        # rig), kept out of the body fit / skin fix / neck fit
        acc_objs = []
        for o in list(outfit):
            g = o.vertex_groups.get('bb_headacc')
            if g is None:
                continue
            am = [any(x.group == g.index and x.weight > 0.5 for x in v.groups) for v in o.data.vertices]
            o.vertex_groups.remove(g)
            if not any(am):
                continue
            a = copy_obj(o, f'{name} | Head Accessories' + (f' {len(acc_objs) + 1}' if acc_objs else ''), coll)
            trim(a, am)
            gb_ = a.vertex_groups.get('bb_bun')
            if gb_ is not None:
                # the kept bun in her hair colour
                bm_ = [any(x.group == gb_.index and x.weight > 0.5 for x in v.groups) for v in a.data.vertices]
                if any(bm_):
                    info['bun_colour'] = headacc.recolour_hair(a, bm_, barb_hair_colour(), os.path.join(TEX_DIR, 'bun'),
                                                               re.sub(r'[^\w\-]+', '_', job['display']))
            headacc.make_rigid_to_head(a)
            acc_objs.append(a)
            if all(am):
                outfit.remove(o)
                me_ = o.data
                bpy.data.objects.remove(o, do_unlink=True)
                bpy.data.meshes.remove(me_)
            else:
                trim(o, [not x for x in am])
        for o in outfit:
            for an_ in ('bb_accgap', 'bb_facegap'):
                if o.data.attributes.get(an_) is not None:
                    o.data.attributes.remove(o.data.attributes[an_])
        if not outfit:
            raise RuntimeError('no outfit geometry left after removing the head')
        info['head_acc_verts'] = sum(len(a.data.vertices) for a in acc_objs)
        info['classified_head_v2'] = [c for c in CLASSIFY_LOG]
        CLASSIFY_LOG.clear()
        if MEASURE:
            # measuring pass for the body-type priors: unfitted (conformed) body profile of this outfit
            parents_r = {b.name: (b.parent.name if b.parent else None) for b in rig.data.bones}
            bpy.context.view_layer.update()
            loc_r = _np.array(rig.matrix_world.translation)
            pr = _bf2.profile(_bf.outfit_samples(outfit, loc_r, None, BODYFIT['SEG'], BODYFIT['F'], parents_r), 20)
            info['body_type'] = BODYFIT['types'].get(job['display'])
            info['prof0'] = {k: [[None if _np.isnan(x) else round(float(x), 5) for x in row] for row in v]
                             for k, v in pr.items()}
            info['exact_body'] = exact
            fh = _bf3.measure(outfit, loc_r, parents_r, BODYFIT['F3'])
            info['fh0'] = {c: _bf3.tab_json(t) for c, t in fh.items()}
            info['hand0'] = _bf3.hand_measure(outfit, loc_r, parents_r, BODYFIT['HF3'])
            if BODYFIT.get('F4'):
                fh4 = _bf4.measure(outfit, loc_r, BODYFIT['F4'], BODYFIT['ZC'])
                info['fh4'] = {c: _bf3.tab_json(t) for c, t in fh4.items()}
            return info
        if BODYFIT and BODYFIT.get('V4') and opts.get('dbg_nofit') != '1':
            # body fit v4: spatial (gap-free), symmetric, all-triangle measurement (bodyfit4.py)
            V4, F4, ZC = BODYFIT['V4'], BODYFIT['F4'], BODYFIT['ZC']
            parents_r = {b.name: (b.parent.name if b.parent else None) for b in rig.data.bones}
            bpy.context.view_layer.update()
            info['body_type'] = BODYFIT['types'].get(job['display'])
            loc_r = _np.array(rig.matrix_world.translation)
            HF3 = BODYFIT['HF3']
            fh0 = _bf4.measure(outfit, loc_r, F4, ZC)
            # refitted kids are scaled up to Barbara's height and come out thicker: their body surface sat above the
            # body/cloth threshold, half of it stayed unfitted (Klee, Sigewinne, Dori +10-20 %) -> thresholds x1.15
            _bf4.TYPE_Q = 1.15 if info['body_type'] == 'Loli' else 1.0
            PL, info['fit4_plan'] = _bf4.plans(fh0, V4['R'])
            info['fit4_dev_before'] = {c: _bf4.deviation(fh0[c], V4['R'][c], c) for c in PL}
            hd = _bf3.hand_measure(outfit, loc_r, parents_r, HF3)
            K = _bf3.hand_factors(hd, V4['hands'])
            info['fit4_hands'] = {b: v for b, v in K.items() if b.endswith('Hand')}
            import layers as _layers
            nahida_seam = None
            if job['display'] == 'Nahida':
                # Record exact coincident waist-seam pairs (top bodice <-> bottom skirt) from pre-refit donor coords
                from mathutils.kdtree import KDTree as _KDTree
                nahida_seam = []
                for o_ in outfit:
                    at_ = o_.data.attributes.get(_layers.ATTR)
                    if at_ is None:
                        continue
                    nv_ = len(o_.data.vertices)
                    p0_ = _np.empty(nv_ * 3, _np.float32)
                    at_.data.foreach_get('vector', p0_)
                    P0_ = p0_.reshape(nv_, 3) * cinfo['scale']
                    isls_ = [_np.array(c_) for c_ in islands(o_.data)]
                    vg_ = {g_.index: g_.name for g_ in o_.vertex_groups}
                    top_i = [k_ for k_, c_ in enumerate(isls_)
                             if 0.89 <= P0_[c_, 2].min() <= 0.96 and P0_[c_, 2].max() > 1.00 and _np.abs(P0_[c_, 0]).min() < 0.16]
                    bot_i = [k_ for k_, c_ in enumerate(isls_)
                             if 0.90 <= P0_[c_, 2].max() <= 0.96 and P0_[c_, 2].min() < 0.80 and _np.abs(P0_[c_, 0]).min() < 0.19]
                    if not top_i or not bot_i:
                        continue
                    top_v = _np.concatenate([isls_[k_] for k_ in top_i])
                    bot_v = _np.concatenate([isls_[k_] for k_ in bot_i])
                    kd_ = _KDTree(len(bot_v))
                    for k_, v_ in enumerate(bot_v):
                        kd_.insert(Vector(P0_[v_]), k_)
                    kd_.balance()
                    pairs_ = []
                    for v_ in top_v:
                        _, k_, d_ = kd_.find(Vector(P0_[v_]))
                        if d_ < 0.002:
                            pairs_.append((int(v_), int(bot_v[k_])))
                    if not pairs_:
                        continue
                    # Move the top dress islands plus any small front/back Spine1/Spine2 trim on the upper dress
                    tmask_ = _np.zeros(nv_, bool)
                    tmask_[top_v] = True
                    bot_set = set(bot_i)
                    for k_, c_ in enumerate(isls_):
                        if k_ in bot_set or tmask_[c_[0]]:
                            continue
                        if len(c_) < 120 and P0_[c_, 2].min() >= 0.92 and P0_[c_, 2].max() <= 1.25 and _np.abs(P0_[c_, 0]).max() < 0.16:
                            doms_ = [vg_[max(o_.data.vertices[u_].groups, key=lambda g_: g_.weight).group]
                                     for u_ in c_ if o_.data.vertices[u_].groups]
                            if doms_ and sum(1 for b_ in doms_ if b_ in ('Bip001 Spine1', 'Bip001 Spine2')) / len(doms_) > 0.6:
                                tmask_[c_] = True
                    nahida_seam.append((o_, pairs_, tmask_))
            snap_ = _layers.snapshot(outfit, loc_r, F4, cinfo['scale']) if opts.get('layers', '1') == '1' else None
            info['bodyfit'] = _bf4.apply_fit(outfit, loc_r, parents_r, F4, PL, ZC, HF3, K)
            if snap_ is not None:
                bpy.context.view_layer.update()
                info['layers'] = _layers.restore(snap_, outfit, loc_r)
            if nahida_seam:
                # Adapt Nahida's upper white dress seamlessly down onto the lower skirt along the 87 donor seam pairs
                bpy.context.view_layer.update()
                from mathutils.kdtree import KDTree as _KDTree
                st_n = []
                for o_, pairs_, tmask_ in nahida_seam:
                    P_ = headacc.world_points(o_)
                    ti_ = _np.array([a_ for a_, _ in pairs_], dtype=_np.int64)
                    bi_ = _np.array([b_ for _, b_ in pairs_], dtype=_np.int64)
                    pin_p = P_[ti_]
                    pin_d = P_[bi_] - P_[ti_]
                    kd_ = _KDTree(len(ti_))
                    for k_, q_ in enumerate(pin_p):
                        kd_.insert(Vector(q_), k_)
                    kd_.balance()
                    idx_ = _np.nonzero(tmask_)[0]
                    D_ = _np.zeros((len(idx_), 3))
                    for j_, v_ in enumerate(idx_):
                        q_ = P_[v_]
                        nb = kd_.find_n(Vector(q_), 6)
                        ks = _np.array([n[1] for n in nb])
                        ds = _np.array([n[2] for n in nb])
                        w_ = 1.0 / _np.maximum(ds, 1e-4) ** 2
                        d_interp = (pin_d[ks] * w_[:, None]).sum(0) / w_.sum()
                        z_ref = float((pin_p[ks, 2] * w_).sum() / w_.sum())
                        t_h = float(_np.clip((q_[2] - z_ref) / 0.18, 0.0, 1.0))
                        # C1 smoothstep decay from 1.0 at the waist seam to 0.0 at upper chest (+18 cm)
                        wz = (1.0 - t_h) ** 2 * (1.0 + 2.0 * t_h)
                        D_[j_] = d_interp * wz
                    # Exact pin at the 87 coincident seam vertices (0.0 mm step)
                    loc_m = {int(v_): j_ for j_, v_ in enumerate(idx_)}
                    for k_, v_ in enumerate(ti_):
                        if int(v_) in loc_m:
                            D_[loc_m[int(v_)]] = pin_d[k_]
                    headacc._move_each(o_, idx_, D_)
                    st_n.append(dict(obj=o_.name, pairs=len(pairs_), verts=int(len(idx_)),
                                     max_mm=round(float(_np.linalg.norm(pin_d, axis=1).max()) * 1000, 1)))
                info['nahida_waist_stitch'] = st_n
            bpy.context.view_layer.update()
            fh1 = _bf4.measure(outfit, loc_r, F4, ZC)
            info['fit4_dev_after'] = {c: _bf4.deviation(fh1[c], V4['R'][c], c) for c in PL}
            hd1 = _bf3.hand_measure(outfit, loc_r, parents_r, HF3)
            info['fit4_hand_stats'] = {b: dict(before=hd.get(b), after=hd1.get(b), barbara=V4['hands'].get(b))
                                       for b in ('Bip001 L Hand', 'Bip001 R Hand', 'Bip001 L Finger21')}
        elif BODYFIT and BODYFIT.get('V3'):
            # body fit v3: the whole body surface of EVERY outfit becomes Barbara's (bodyfit3.py)
            V3 = BODYFIT['V3']
            parents_r = {b.name: (b.parent.name if b.parent else None) for b in rig.data.bones}
            bpy.context.view_layer.update()
            info['body_type'] = BODYFIT['types'].get(job['display'])
            loc_r = _np.array(rig.matrix_world.translation)
            F3, HF3 = BODYFIT['F3'], BODYFIT['HF3']
            fh0 = _bf3.measure(outfit, loc_r, parents_r, F3)
            plans, pinfo = {}, {}
            for c, Rt in V3['R'].items():
                Dp, Dl, st = _bf3.plan(fh0[c], Rt, c)
                plans[c] = (Dp, Dl)
                pinfo[c] = st
            info['fit3_plan'] = pinfo
            info['fit3_dev_before'] = {c: _bf3.deviation(fh0[c], V3['R'][c], c) for c in plans}
            hd = _bf3.hand_measure(outfit, loc_r, parents_r, HF3)
            K = _bf3.hand_factors(hd, V3['hands'])
            info['fit3_hands'] = {b: v for b, v in K.items() if b.endswith('Hand')}
            info['bodyfit'] = _bf3.apply_fit(outfit, loc_r, parents_r, F3, plans, HF3, K)
            bpy.context.view_layer.update()
            fh1 = _bf3.measure(outfit, loc_r, parents_r, F3)
            info['fit3_dev_after'] = {c: _bf3.deviation(fh1[c], V3['R'][c], c) for c in plans}
            hd1 = _bf3.hand_measure(outfit, loc_r, parents_r, HF3)
            info['fit3_hand_stats'] = {b: dict(before=hd.get(b), after=hd1.get(b), barbara=V3['hands'].get(b))
                                       for b in ('Bip001 L Hand', 'Bip001 R Hand', 'Bip001 L Finger21')}
        elif BODYFIT and BODYFIT.get('R') and BODYFIT['types'].get(job['display']) in BODYFIT['TP']:
            # body-shape fit v2: EVERY outfit (same body type too) takes Barbara's own body (bodyfit2.py)
            btype = BODYFIT['types'].get(job['display'])
            parents_r = {b.name: (b.parent.name if b.parent else None) for b in rig.data.bones}
            bpy.context.view_layer.update()
            info['body_type'] = btype
            loc_r = _np.array(rig.matrix_world.translation)
            SEGb, Fb = BODYFIT['SEG'], BODYFIT['F']
            prof0 = _bf2.profile(_bf.outfit_samples(outfit, loc_r, None, SEGb, Fb, parents_r), 20)
            if btype in BODYFIT['TQ']:
                Dbody = _bf2.donor_body_q(prof0, BODYFIT['R'], BODYFIT['TQ'][btype])
            else:
                Dbody = _bf2.donor_body(prof0, BODYFIT['TP'][btype])
            info['body_dev_before'] = _bf2.deviation(prof0, BODYFIT['R'])
            info['bodyfit'] = _bf2.apply_fit(outfit, loc_r, BODYFIT['R'], Dbody, SEGb, Fb, parents_r)
            bpy.context.view_layer.update()
            prof1 = _bf2.profile(_bf.outfit_samples(outfit, loc_r, None, SEGb, Fb, parents_r), 20)
            info['body_dev_after'] = _bf2.deviation(prof1, BODYFIT['R'])
        elif BODYFIT and not exact:
            # v1 (no Barbara reference in the profiles file): refit outfits -> Girl median (bodyfit.py)
            btype = BODYFIT['types'].get(job['display'])
            parents_r = {b.name: (b.parent.name if b.parent else None) for b in rig.data.bones}
            bpy.context.view_layer.update()
            info['body_type'] = btype
            info['bodyfit'] = _bf.apply_fit(outfit, _np.array(rig.matrix_world.translation), btype,
                                            BODYFIT['prepared'], BODYFIT['SEG'], BODYFIT['F'], parents_r)
        # Barbara's skin: skin tone and shading matched to hers
        import skinfix
        stype = (BODYFIT['types'].get(job['display']) if BODYFIT else None) or 'Girl'
        safe = re.sub(r'[^\w\-]+', '_', job['display'])
        ref = skinfix.face_skin_ref(faces[0], lit=True) if faces else None
        info['skin_ref'] = [round(float(c), 3) for c in ref] if ref is not None else None
        global BARBARA_SKIN_INFO
        if BARBARA_SKIN_INFO is None:
            BARBARA_SKIN_INFO = skinfix.barbara_skin_lm(SUM_BODY, SUM_FACE) or False
            if BARBARA_SKIN_INFO:
                BARBARA_SKIN_INFO['outline'] = next((m for m in bpy.data.materials
                                                     if m.name.endswith('Summertime Body Outlines')), None)
        global BODY_BVH
        if BODY_BVH is None:
            # Barbara's own body surface (Summertime: bare arms, legs, feet), without hair and head
            hz_ = BJ[HEAD].z
            vm_ = _np.zeros(len(SUM_BODY.data.vertices), bool)
            for p_ in SUM_BODY.data.polygons:
                mt_ = SUM_BODY.material_slots[p_.material_index].material
                if mt_ is not None and mt_.name.endswith((' Body', ' Dress')):
                    vm_[list(p_.vertices)] = True
            vm_ &= headacc.world_points(SUM_BODY)[:, 2] < hz_
            BODY_BVH = headacc.bvh_of([(SUM_BODY, vm_)])
        info['skin'] = {o.name: skinfix.fix_outfit(o, stype, os.path.join(TEX_DIR, 'skin'), f'{safe}_o{k}',
                                                   reuse=opts.get('reuse_tex') == '1', ref=ref,
                                                   barbara=BARBARA_SKIN_INFO or None, body_bvh=BODY_BVH,
                                                   no_skin_below=STOCKINGS.get(job['display']))
                        for k, o in enumerate(outfit)}
        if info.get('body_type') in HIP_TYPES and BODYFIT and BODYFIT.get('V4'):
            # nothing of the outfit inside her body around the hips (the fit cannot see the groin): "is between-legs
            # still bent?"
            import bodyskin
            bpy.context.view_layer.update()
            bodyskin.fill_inside(outfit, _np.array(rig.matrix_world.translation), BODYFIT['F4'], BODYFIT['V4']['R'],
                                 BODYFIT['ZC'], info)
        info['outfit_verts'] = sum(len(o.data.vertices) for o in outfit)
        hair = copy_obj(TPL_HAIR, f'{name} | Barbara Hair', coll)
        face = copy_obj(SUM_FACE, f'{name} | Barbara Face', coll)
        eye = copy_obj(SUM_EYE, f'{name} | Barbara EyeStar', coll)
        head_parts = [hair, face, eye]
        # Barbara's own neck: refit bodies, and same-body outfits whose donor neck didn't survive the head split
        if seam is not None:
            # the donor's neck is kept when it still touches the jaw seam. (A 70 %-coverage test was tried and dropped:
            # the face seam is mostly the jaw line, real donor necks covered < 10 % of it, Barbara's neck got added on
            # top and the neckwear fit scaled the donor's neck skin out through her back hair - "Barbara's hair
            # behind removed partially", Aloy, Amber, Keqing ...)
            info['neck_cover'] = round(len(seam_cov) / max(SEAM_N[0], 1), 2)
            neck_found = len(seam_cov) > 0
        if gimi_rig:
            # dump-based models carry the neck skin on the face part, which is never imported: only a collar can touch
            # the jaw there ("Sandrone neck does not exist") -> always Barbara's neck
            neck_found = False
        need_neck = (not exact) or (seam is not None and not neck_found)
        info['barbara_neck'] = need_neck
        head_parts.append(copy_obj(TPL_NECK, f'{name} | Barbara Neck', coll))
        for o in head_parts:
            o.parent = rig
            for m in o.modifiers:
                if m.type == 'ARMATURE':
                    m.object = rig
                    m.name = rig.name
        # stand-up collars / mantles behind the neck rising above her back hairline -> squashed down (Varka's fur)
        bpy.context.view_layer.update()
        info['back_collar'] = headacc.lower_back_collar(outfit, _np.array(BJ['Bip001 Neck']), BJ[HEAD].z)
        # outfit pieces poking into her head from below/behind (tall donors' collars and mantles: Varka) -> pushed out
        bpy.context.view_layer.update()
        hcB = headacc.head_centre(face)[0]
        HPB = headacc.world_points(hair)
        hbB = headacc.bvh_of([(hair, _np.abs(HPB[:, 0] - hcB[0]) < ACC_HAIR_X), (face, None)])
        if hbB is not None:
            info['head_clear'] = [headacc.clear_head(outfit, hbB, hcB, BJ[HEAD].z, skip_mats=('(skin ',),
                                                     push_from=hcB + _np.array([0.0, 0.02, 0.12]))
                                  for _ in range(2)]
        if acc_objs:
            bpy.context.view_layer.update()
            eb_ = ('+EyeBone L A02', '+EyeBone R A02')
            ties = None
            if job['display'] in WRAP_TIES:
                ties = dict(WRAP_TIES[job['display']], lock=[M[HEAD] @ Vector(p_) for p_ in lock_pts])
            info['head_acc_fit'] = fit_head_accessories(acc_objs, hair, face, faces[0] if faces else None,
                                                        cinfo['scale'], safe,
                                                        [M[HEAD] @ D[b] for b in eb_] if all(b in D for b in eb_) and
                                                        all(b in BJ for b in eb_) else None, outfit, head_parts[3],
                                                        ties, job['display'])
            if job['display'] in RIBBONS_UP:
                bpy.context.view_layer.update()
                info['ribbons_up'] = headacc.ribbons_up(outfit, acc_objs, BJ[HEAD].z)
        import neckseam
        bpy.context.view_layer.update()
        # neck-hugging pieces (chokers, high collars) sized for another neck -> Barbara's neck (only where her own neck
        # is used: with the donor's neck kept, the innermost layer IS that neck skin)
        if need_neck:
            info['neckwear'] = neckseam.fit_neckwear(head_parts[3], outfit)
        if need_neck:
            # blend Barbara's neck piece into the outfit: rim onto the outfit surface, normals, no seam outlines
            bpy.context.view_layer.update()
            info['neck_seam'] = neckseam.stitch(head_parts[3], outfit)
            info['neck_tuck'] = neckseam.tuck_neck(head_parts[3], outfit)
        else:
            nk = head_parts.pop()
            me_ = nk.data
            bpy.data.objects.remove(nk, do_unlink=True)
            if me_.users == 0:
                bpy.data.meshes.remove(me_)
        ho = copy_obj(SUM_HO, f'{name} | Head Origin', coll)
        kids = []
        for ch in SUM_HO.children:
            k = copy_obj(ch, f"{name} | {ch.name.split('.')[0]}", coll)
            k.parent = ho
            kids.append(k)
        for c in ho.constraints:
            if c.type == 'CHILD_OF':
                c.target = rig
        hf = [k for k in kids if 'Forward' in k.name][0]
        hu = [k for k in kids if 'Up' in k.name][0]
        for o in outfit + head_parts + acc_objs:
            set_lv(o, LD, ho, hf, hu)
        for o in outfit + acc_objs:
            map_outlines(o, info)
        fix_outlines_alpha_and_color(outfit + acc_objs, info, job['display'])
        bones = {b.name for b in rig.data.bones}
        miss = set()
        for o in outfit:
            vg = {g.index: g.name for g in o.vertex_groups}
            for v in o.data.vertices:
                for g in v.groups:
                    if g.weight > 0 and vg.get(g.group) not in bones:
                        miss.add(vg.get(g.group))
        info['unresolved_groups'] = sorted(miss)
        # self-check: the deformed outfit must be finite, person-sized and standing on its rig
        # (rest pose: the armature deformation is identity, so raw world positions ARE the final shape)
        # judged on the main outfit mesh only: small effect meshes (Neuvillette's water ribbon) may hang anywhere
        main = max(outfit, key=lambda o: len(o.data.vertices))
        pts = [main.matrix_world @ v.co for v in main.data.vertices]
        import math as _m
        ok = pts and all(_m.isfinite(c) for p_ in pts for c in p_)
        if ok:
            hgt = max(p_.z for p_ in pts) - min(p_.z for p_ in pts)
            wid = max(max(p_.x for p_ in pts) - min(p_.x for p_ in pts), max(p_.y for p_ in pts) - min(p_.y for p_ in pts))
            info['outfit_size'] = (round(wid, 2), round(hgt, 2))
            ok = 0.6 < hgt < 2.6 and wid < 3.5 and min(p_.z for p_ in pts) > -0.85
        if not ok:
            for o in list(coll.objects):
                bpy.data.objects.remove(o, do_unlink=True)
            bpy.data.collections.remove(coll)
            raise RuntimeError(f"degenerate result after refit (size {info.get('outfit_size')})")
        info['rig'] = rig.name
        info['status'] = 'ok'
        return info
    finally:
        for o in list(tmp.objects):
            bpy.data.objects.remove(o, do_unlink=True)
        bpy.data.collections.remove(tmp)


jobs = [j for j in json.load(open(JOBS)) if not j['rel'].replace('\\', '/').startswith('Barbara/')]
if ONLY:
    jobs = [j for j in jobs if any(s in j['display'].lower() for s in ONLY)]
if opts.get('part'):                      # part=k/n -> every n-th job starting at k (parallel measuring)
    _k, _n = (int(x) for x in opts['part'].split('/'))
    jobs = jobs[_k::_n]

entries = []          # (collection, rig, display)


def own_entry(number, rig, display):
    c = bpy.data.collections.new(f'{number:03d} {display}')
    sc.collection.children.link(c)
    for o in entry_objects(rig):
        if o is LD:
            continue
        for uc in list(o.users_collection):
            uc.objects.unlink(o)
        c.objects.link(o)
    entries.append((c, rig, display))


def drop_entry(rig):
    for o in entry_objects(rig):
        if o is not LD:
            bpy.data.objects.remove(o, do_unlink=True)


if SINGLE:
    if SINGLE == 'Barbara (Default)':
        own_entry(1, B_DEF, SINGLE)
        drop_entry(B_SUM)
        jobs = []
    elif SINGLE == 'Barbara (Summertime)':
        own_entry(2, B_SUM, SINGLE)
        drop_entry(B_DEF)
        jobs = []
    else:
        drop_entry(B_DEF)
        jobs = [j for j in jobs if j['display'] == SINGLE]
else:
    own_entry(1, B_DEF, 'Barbara (Default)')
    own_entry(2, B_SUM, 'Barbara (Summertime)')

idx = NUMBER if SINGLE else 3
for job in jobs:
    if not os.path.exists(job['out']):
        rep['skipped'].append(dict(display=job['display'], reason='staging failed (no staged file)'))
        continue
    try:
        info = build_entry(idx, job)
        rep['entries'].append(info)
        if MEASURE or SCANACC:
            p("MEASURED", info['name'], info.get('body_type'))
            if SCANACC:
                try:
                    bpy.data.orphans_purge(do_recursive=True)
                except Exception:
                    pass
            idx += 1
            continue
        entries.append((bpy.data.collections[info['name']], OB[info['rig']], job['display']))
        p("OK", info['name'], 'scale', info.get('scale'), 'extra bones', info.get('extra_bones'),
          'unresolved', info.get('unresolved_groups'), 'bodyfit', info.get('body_type'), info.get('bodyfit'))
        idx += 1
    except Exception as e:
        traceback.print_exc()
        rep['skipped'].append(dict(display=job['display'], reason=str(e)[:200]))
        p("SKIP", job['display'], e)
        for c in list(bpy.data.collections):
            if c.name.startswith(f'{idx:03d} ') and not c.objects:
                bpy.data.collections.remove(c)
        try:
            bpy.ops.object.mode_set(mode='OBJECT')
        except Exception:
            pass

if MEASURE or SCANACC:
    with open(REPORT, 'w') as f:
        json.dump(rep, f, default=str)
    p("MEASURE DONE", len(rep['entries']), "entries ->", REPORT)
    sys.exit(0)

try:
    sum_alive = B_SUM.name in OB
except ReferenceError:                    # already removed (single = Barbara (Default))
    sum_alive = False
if SINGLE and sum_alive and not any(r is B_SUM for _, r, _ in entries):
    drop_entry(B_SUM)                     # Summertime only served as the head template

# ------------------------------------------------------------------ 4. layout, labels, cleanup
for o in list(tpl_coll.objects):
    bpy.data.objects.remove(o, do_unlink=True)
bpy.data.collections.remove(tpl_coll)
n = len(entries)
for o in OB:
    if 'EyeStar' in o.name:
        o.hide_render = True
        try:
            o.hide_set(True)
        except Exception:
            pass
cam = OB.get('Camera')
if SINGLE:
    for coll, rig, disp in entries:
        rig.location = (0, 0, 0)
    if cam:
        cam.location = Vector((0, -3.4, 0.85))
        cam.rotation_euler = (Vector((0, 0, 0.78)) - cam.location).to_track_quat('-Z', 'Y').to_euler()
        cam.data.lens = 50
        sc.camera = cam
else:
    labels = bpy.data.collections.new('Labels (viewport only)')
    sc.collection.children.link(labels)
    cols = min(COLS, n)
    for i, (coll, rig, disp) in enumerate(entries):
        r, c = divmod(i, cols)
        x = (c - (cols - 1) / 2) * DX
        y = r * DY
        rig.location = (x, y, 0)
        cu = bpy.data.curves.new(f'label {i + 1:03d}', 'FONT')
        cu.body = f'{coll.name}'
        cu.size = 0.055
        cu.align_x = 'CENTER'
        t = bpy.data.objects.new(f'Label {coll.name}', cu)
        t.location = (x, y - 0.42, 0.001)
        t.hide_render = True
        labels.objects.link(t)
    rows = (n + cols - 1) // cols
    if cam:
        tgt = Vector((0, (rows - 1) * DY / 2, 0.6))
        cam.location = Vector((0, -6.0 - rows * 0.6, 3.2 + rows * 0.35))
        cam.rotation_euler = (tgt - cam.location).to_track_quat('-Z', 'Y').to_euler()
        cam.data.lens = 35
        sc.camera = cam
bpy.data.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
if SINGLE and entries:
    # self-contained for sharing: the character's collection holds everything its shading needs (incl. the
    # Light Direction empty), and every texture is packed into the .blend -> append/open anywhere without loss
    coll0 = entries[0][0]
    if LD.name not in coll0.objects:
        coll0.objects.link(LD)
        for uc in list(LD.users_collection):
            if uc is not coll0:
                uc.objects.unlink(LD)
    # images whose source file does not exist anywhere (e.g. IlCapitano's FBX references Avatar_Tex_Specular_Ramp.png on
    # its raw import material) have no data to keep and would make pack_all fail -> drop them
    gone = [im for im in bpy.data.images if im.source == 'FILE' and not im.packed_file and not im.has_data
            and not os.path.exists(bpy.path.abspath(im.filepath))]
    rep['dropped_missing_images'] = [im.filepath for im in gone]
    for im in gone:
        bpy.data.images.remove(im)
    bpy.ops.file.pack_all()
    rep['unpacked_images'] =[im.name for im in bpy.data.images
                              if im.source == 'FILE' and not im.packed_file and im.users]
rep['count'] = n
rep['numbering'] = {disp: coll.name[:3] for coll, _, disp in entries}
bpy.ops.wm.save_as_mainfile(filepath=OUT, compress=True)
with open(REPORT, 'w') as f:
    json.dump(rep, f, indent=1, default=str)
p("SAVED", OUT, "entries", n, "skipped", len(rep['skipped']))


def pack_tiles(tiles, margin=40, gap=60, thr=0.02):
    """views side by side, each cropped to its own content (alpha), `gap` px apart, `margin` px from the edges;
    rows cropped to the content of all views (same scale for every Barbara, canvas size varies)"""
    import numpy as np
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


def render_turnaround(png):
    """One PNG per Barbara: front | left | right | back (rendered after saving; the .blend keeps its front camera)."""
    import numpy as np
    r = sc.render
    # same scale as before (50 mm at 2.75 m, 1100 px = 1.98 m) on a taller, wider frame: hats and wide sleeves never
    # touch the frame; the sheet is then cropped to the content ("views closer to each other and to the image sides")
    r.resolution_x, r.resolution_y, r.resolution_percentage = 1100, 1300, 100
    r.image_settings.file_format = 'PNG'
    r.image_settings.color_mode = 'RGBA'
    try:
        sc.eevee.taa_render_samples = 32
    except Exception:
        pass
    cam.data.lens = 50
    cam.data.sensor_fit = 'VERTICAL'
    cam.data.sensor_height = 36.0 * 1300 / 1100
    # Compute full entry world bbox; keep exact standard framing (dist=2.75, tgt_z=0.94) unless wings/cloak would clip
    bpts = [o.matrix_world @ Vector(c) for o in entries[0][0].objects if o.type == 'MESH' and not o.hide_render for c in o.bound_box]
    dist, tgt_z = 2.75, 0.94
    if bpts:
        x_ext = max(abs(p_.x) for p_ in bpts)
        y_ext = max(abs(p_.y) for p_ in bpts)
        z_min = min(p_.z for p_ in bpts)
        z_max = max(p_.z for p_ in bpts)
        h_span = z_max - z_min
        w_span = 2.0 * max(x_ext, y_ext)
        # Standard frame at 2.75 m covers w=1.98 m, z in [-0.23, 2.11]
        if w_span > 1.85 or z_min < -0.18 or z_max > 2.05:
            tgt_z = 0.5 * (z_min + z_max)
            cam.data.sensor_height = 36.0
            d_w = (w_span * 1.08) * 50.0 / 36.0
            d_h = (h_span * 1.08) * 50.0 / 36.0
            dist = max(2.75, d_w, d_h)
            res = 2200 if dist > 4.0 else 1500
            r.resolution_x, r.resolution_y = res, res
    tgt = Vector((0, 0, tgt_z))
    views = [('front', Vector((0, -dist, tgt_z + 0.06))), ('left', Vector((dist, 0, tgt_z + 0.06))),
             ('right', Vector((-dist, 0, tgt_z + 0.06))), ('back', Vector((0, dist, tgt_z + 0.06)))]
    tiles = []
    for k, loc in views:
        cam.location = loc
        cam.rotation_euler = (tgt - loc).to_track_quat('-Z', 'Y').to_euler()
        fp = png[:-4] + f'_{k}_tmp.png'
        r.filepath = fp
        bpy.ops.render.render(write_still=True)
        im = bpy.data.images.load(fp)
        tiles.append(np.array(im.pixels[:], dtype=np.float32).reshape(im.size[1], im.size[0], 4))
        bpy.data.images.remove(im)
        os.remove(fp)
    s = pack_tiles(tiles)
    img = bpy.data.images.new('turnaround', s.shape[1], s.shape[0], alpha=True)
    img.pixels = s.ravel()
    img.filepath_raw = png
    img.file_format = 'PNG'
    img.save()
    p("PNG", png)


if SINGLE and cam and entries:
    render_turnaround(os.path.splitext(OUT)[0] + '.png')
