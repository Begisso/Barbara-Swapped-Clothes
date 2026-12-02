"""Clothes swap: Barbara (Summertime) <-> Noelle, both in one .blend.
usage: blender -b Barbara.blend --python build_swap.py -- <Noelle.blend> <out.blend> <report.json>

Character 1  "Barbara (Noelle Outfit)"            = Barbara head/hair/face  + Noelle body & outfit, Noelle skeleton + Barbara hair bones
Character 2  "Noelle (Barbara Summertime Outfit)" = Noelle head/hair/face   + Barbara Summertime body & outfit, Barbara skeleton + Noelle hair bones
The original Barbara.blend / Noelle.blend are only read, never written.
"""
import bpy, bmesh, sys, json, os
from mathutils import Matrix

argv = sys.argv[sys.argv.index("--") + 1:]
NOEL_BLEND, OUT_BLEND, REPORT = argv[0], argv[1], argv[2]
X_SPACING = 0.5          # characters at x = -0.5 / +0.5
NECK_SKIN_TOP = 1.33     # skin pieces starting below this height (m, rest pose) are neck -> outfit side; ears start ~1.35


def p(*a):
    print(*a, flush=True)


rep = {}
sc = bpy.context.scene
B_ARM = 'Avatar_Girl_Catalyst_BarbaraCostumeSummertime'
N_ARM = 'NPC_Avatar_Girl_Claymore_Noel'
HEAD = 'Bip001 Head'

# ------------------------------------------------------------------ 1. prune Barbara.blend to the Summertime set
keep = {B_ARM, 'Body', 'Face', 'EyeStar', 'Head Origin', 'Head Forward', 'Head Up', 'Light Direction', 'Light', 'Camera'}
removed = []
for o in list(bpy.data.objects):
    if o.name not in keep:
        removed.append(o.name)
        bpy.data.objects.remove(o, do_unlink=True)
p("removed objects:", len(removed))
for old, new in [(B_ARM, 'B_Rig'), ('Body', 'B_Body'), ('Face', 'B_Face'), ('EyeStar', 'B_EyeStar'),
                 ('Head Origin', 'B_Head Origin'), ('Head Forward', 'B_Head Forward'), ('Head Up', 'B_Head Up')]:
    bpy.data.objects[old].name = new
LD = bpy.data.objects['Light Direction']           # shared light direction (Barbara's tuned one)

# ------------------------------------------------------------------ 2. append Noelle
want = [N_ARM, 'Body', 'Face', 'EyeStar', 'Head Origin', 'Head Forward', 'Head Up']
noel_outline_mats = ['HoYoverse - Noel Hair Outlines', 'HoYoverse - Noel Body Outlines',
                     'HoYoverse - Noel Face Outlines', 'HoYoverse - Noel Dress Outlines']
with bpy.data.libraries.load(NOEL_BLEND, link=False) as (src, dst):
    dst.objects = list(want)          # the loader swaps names->IDs inside this list in place
    dst.materials = [m for m in noel_outline_mats if m in src.materials]
coll = bpy.data.collections['Collection']
N = {}
for name, o in zip(want, dst.objects):
    coll.objects.link(o)
    N[name] = o
for old, new in [(N_ARM, 'N_Rig'), ('Body', 'N_Body'), ('Face', 'N_Face'), ('EyeStar', 'N_EyeStar'),
                 ('Head Origin', 'N_Head Origin'), ('Head Forward', 'N_Head Forward'), ('Head Up', 'N_Head Up')]:
    N[old].name = new
OB = bpy.data.objects
B_Rig, N_Rig = OB['B_Rig'], OB['N_Rig']
p("appended:", [o.name for o in dst.objects])


# ------------------------------------------------------------------ 3. classify Body verts: head side vs outfit side (per loose part)
def classify(obj, rig):
    me = obj.data
    vg = {g.index: g.name for g in obj.vertex_groups}
    head_bones = {HEAD} | {b.name for b in rig.data.bones[HEAD].children_recursive}
    nv = len(me.vertices)
    dom = [None] * nv
    for v in me.vertices:
        best, bw = None, -1.0
        for g in v.groups:
            if g.weight > bw:
                bw, best = g.weight, vg.get(g.group)
        dom[v.index] = best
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
    vmat = [0] * nv
    for poly in me.polygons:
        for vi in poly.vertices:
            vmat[vi] = poly.material_index
    skin_slots = {i for i, s in enumerate(obj.material_slots) if s.material and s.material.name.endswith(' Body')}
    mw = obj.matrix_world
    is_head = [False] * nv
    mixed = []
    neck_skin = []
    for comp in comps.values():
        hc = sum(1 for i in comp if dom[i] in head_bones)
        frac = hc / len(comp)
        has_neck = any(dom[i] == 'Bip001 Neck' for i in comp)
        head = frac >= 0.98 or (frac >= 0.5 and not has_neck)
        # Neck skin always travels with the outfit as one complete set (the models split the neck differently:
        # Noelle's upper-neck/nape and under-chin pieces are weighted to the head). Skin reaching below the
        # face's lower edge (z ~1.30-1.36) is neck; only the ears (entirely above it) stay with the head.
        skin = sum(1 for i in comp if vmat[i] in skin_slots) > len(comp) / 2
        zmin = min((mw @ me.vertices[i].co).z for i in comp)
        if head and skin and zmin < NECK_SKIN_TOP:
            head = False
            neck_skin.append(dict(n=len(comp), zmin=round(zmin, 3), head_frac=round(frac, 2)))
        for i in comp:
            is_head[i] = head
        if 0.02 < frac < 0.98:
            mixed.append(dict(n=len(comp), head_frac=round(frac, 2), neck=has_neck, to_head=head))
    return is_head, dict(parts=len(comps), head_verts=sum(is_head), outfit_verts=nv - sum(is_head),
                         mixed=mixed, neck_skin_moved_to_outfit=neck_skin)


def make_part(src, keep_mask, name):
    o = src.copy()
    o.data = src.data.copy()
    o.name = name
    o.data.name = name
    for c in src.users_collection:
        c.objects.link(o)
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bm.verts.ensure_lookup_table()
    dele = [bm.verts[i] for i in range(len(bm.verts)) if not keep_mask[i]]
    bmesh.ops.delete(bm, geom=dele, context='VERTS')
    bm.to_mesh(o.data)
    bm.free()
    o.data.update()
    return o


bpy.context.view_layer.update()          # appended Noelle objects need evaluated matrix_world (mesh is Y-up local)
bh, rep['barbara_split'] = classify(OB['B_Body'], B_Rig)
nh, rep['noelle_split'] = classify(OB['N_Body'], N_Rig)
p("Barbara split:", rep['barbara_split'])
p("Noelle split:", rep['noelle_split'])
B_Hair = make_part(OB['B_Body'], bh, 'Barbara Hair')
B_Outfit = make_part(OB['B_Body'], [not x for x in bh], 'Barbara Summertime Outfit')
N_Hair = make_part(OB['N_Body'], nh, 'Noelle Hair')
N_Outfit = make_part(OB['N_Body'], [not x for x in nh], 'Noelle Outfit')

# headwear is outfit too: Summertime sailor cap <-> maid headdress (own hat kept as a disabled alternate)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hatsel import barbara_cap_mask, noelle_headdress_mask, noelle_roses_mask
bpy.context.view_layer.update()          # new copies need evaluated matrix_world (Noelle's mesh is Y-up local)
cap_m = barbara_cap_mask(B_Hair)
hd_m = noelle_headdress_mask(N_Hair)
ro_m = [r and not h for r, h in zip(noelle_roses_mask(N_Hair), hd_m)]   # few tiny shared bits stay with the headdress
B_Cap = make_part(B_Hair, cap_m, 'B_Cap')            # -> worn by Noelle
B_Cap_orig = make_part(B_Hair, cap_m, 'B_Cap_orig')  # -> Barbara, disabled
N_Hd = make_part(N_Hair, hd_m, 'N_Hd')               # -> worn by Barbara
N_Hd_orig = make_part(N_Hair, hd_m, 'N_Hd_orig')     # -> Noelle, disabled
N_Ro = make_part(N_Hair, ro_m, 'N_Ro')               # roses -> worn by Barbara
N_Ro_orig = make_part(N_Hair, ro_m, 'N_Ro_orig')     # roses -> Noelle, disabled


def trim(o, keep_mask):
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bm.verts.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[bm.verts[i] for i in range(len(bm.verts)) if not keep_mask[i]], context='VERTS')
    bm.to_mesh(o.data)
    bm.free()
    o.data.update()


trim(B_Hair, [not x for x in cap_m])
trim(N_Hair, [not (a or b) for a, b in zip(hd_m, ro_m)])
for o in (B_Hair, B_Outfit, N_Hair, N_Outfit, B_Cap, N_Hd, N_Ro):
    rep.setdefault('parts', {})[o.name] = dict(verts=len(o.data.vertices),
                                                custom_normals=o.data.has_custom_normals)


# ------------------------------------------------------------------ 4. skeletons
def set_active(o):
    for x in bpy.context.view_layer.objects:
        x.select_set(False)
    bpy.context.view_layer.objects.active = o
    o.select_set(True)


def snapshot(rig):
    set_active(rig)
    bpy.ops.object.mode_set(mode='EDIT')
    d = {}
    for eb in rig.data.edit_bones:
        d[eb.name] = dict(head=eb.head.copy(), tail=eb.tail.copy(), roll=eb.roll,
                          parent=eb.parent.name if eb.parent else None, use_connect=eb.use_connect,
                          use_deform=eb.use_deform, inherit_scale=eb.inherit_scale,
                          use_inherit_rotation=eb.use_inherit_rotation, use_local_location=eb.use_local_location)
    bpy.ops.object.mode_set(mode='OBJECT')
    for n in d:
        d[n]['rotation_mode'] = rig.pose.bones[n].rotation_mode
    return d


def hair_bones(rig):
    out = [b.name for b in rig.data.bones[HEAD].children_recursive
           if not b.name.startswith(('+EyeBone', '+ToothBone'))]
    return out


def depth(d, n):
    k = 0
    while d[n]['parent']:
        n = d[n]['parent']
        k += 1
    return k


B_snap, N_snap = snapshot(B_Rig), snapshot(N_Rig)
B_hairb, N_hairb = hair_bones(B_Rig), hair_bones(N_Rig)
rep['barbara_hair_bones'], rep['noelle_hair_bones'] = B_hairb, N_hairb


def outfit_weight_on(obj, bones):
    idx = {g.index for g in obj.vertex_groups if g.name in bones}
    tot = 0.0
    nv = 0
    for v in obj.data.vertices:
        w = sum(g.weight for g in v.groups if g.group in idx)
        if w > 0:
            tot += w
            nv += 1
    return dict(verts=nv, weight_sum=round(tot, 3))


rep['noelle_outfit_weight_on_noelle_hair_bones'] = outfit_weight_on(N_Outfit, set(N_hairb))
rep['barbara_outfit_weight_on_barbara_hair_bones'] = outfit_weight_on(B_Outfit, set(B_hairb))
p("outfit weight on removed hair bones:", rep['noelle_outfit_weight_on_noelle_hair_bones'],
  rep['barbara_outfit_weight_on_barbara_hair_bones'])


def swap_hair_bones(rig, remove, add_snap, add_names):
    set_active(rig)
    bpy.ops.object.mode_set(mode='EDIT')
    ebs = rig.data.edit_bones
    for n in sorted(remove, key=lambda n: -len(ebs[n].parent_recursive)):
        ebs.remove(ebs[n])
    for n in sorted(add_names, key=lambda n: depth(add_snap, n)):
        s = add_snap[n]
        eb = ebs.new(n)
        eb.head, eb.tail, eb.roll = s['head'], s['tail'], s['roll']
        eb.parent = ebs[s['parent']]
        eb.use_connect = s['use_connect']
        eb.use_deform = s['use_deform']
        eb.inherit_scale = s['inherit_scale']
        eb.use_inherit_rotation = s['use_inherit_rotation']
        eb.use_local_location = s['use_local_location']
    bpy.ops.object.mode_set(mode='OBJECT')
    for n in add_names:
        rig.pose.bones[n].rotation_mode = add_snap[n]['rotation_mode']


swap_hair_bones(N_Rig, N_hairb, B_snap, B_hairb)   # -> Barbara (Noelle outfit)
swap_hair_bones(B_Rig, B_hairb, N_snap, N_hairb)   # -> Noelle (Barbara outfit)
R1, R2 = N_Rig, B_Rig


# ------------------------------------------------------------------ 5. re-target meshes and helpers
def attach(o, rig):
    o.parent = rig                     # both rigs are at identity here, parent inverse stays valid
    for m in o.modifiers:
        if m.type == 'ARMATURE':
            m.object = rig
            m.name = rig.name if False else m.name


def retarget_childof(empty, old_head_mat, new_rig):
    c = [c for c in empty.constraints if c.type == 'CHILD_OF'][0]
    Tnew = new_rig.matrix_world @ new_rig.data.bones[HEAD].matrix_local
    c.inverse_matrix = Tnew.inverted() @ old_head_mat @ c.inverse_matrix
    c.target = new_rig
    c.subtarget = HEAD


B_head_rest = B_Rig.matrix_world @ Matrix(B_Rig.data.bones[HEAD].matrix_local)   # unchanged by the bone swap
N_head_rest = N_Rig.matrix_world @ Matrix(N_Rig.data.bones[HEAD].matrix_local)
rep['head_bone_rest_angle_deg'] = round(
    B_head_rest.to_quaternion().rotation_difference(N_head_rest.to_quaternion()).angle * 57.2958, 2)

PARTS1 = (OB['B_Face'], OB['B_EyeStar'], B_Hair, N_Outfit, N_Hd, N_Ro, B_Cap_orig)        # Barbara character
PARTS2 = (OB['N_Face'], OB['N_EyeStar'], N_Hair, B_Outfit, B_Cap, N_Hd_orig, N_Ro_orig)   # Noelle character
for o in PARTS1:
    attach(o, R1)
for o in PARTS2:
    attach(o, R2)
retarget_childof(OB['B_Head Origin'], B_head_rest, R1)
retarget_childof(OB['N_Head Origin'], N_head_rest, R2)


def set_light_vectors(o, ld, ho, hf, hu):
    n = 0
    for m in o.modifiers:
        if m.type == 'NODES' and m.node_group and m.node_group.name.startswith('Light Vectors'):
            ins = m.properties.inputs
            ins.Input_3.value = ld
            ins.Input_4.value = ho
            ins.Input_5.value = hf
            ins.Input_6.value = hu
            n += 1
    return n


for o in PARTS1:
    set_light_vectors(o, LD, OB['B_Head Origin'], OB['B_Head Forward'], OB['B_Head Up'])
for o in PARTS2:
    set_light_vectors(o, LD, OB['N_Head Origin'], OB['N_Head Forward'], OB['N_Head Up'])

# outlines on Noelle's parts (Barbara's parts already have them) so each character is outlined uniformly
ref = [m for m in OB['B_Body'].modifiers if m.type == 'NODES' and m.node_group
       and m.node_group.name.startswith('HoYoverse - Genshin Impact Outlines')][0]
og = ref.node_group
COPY = ['Input_12', 'Input_13', 'Input_3', 'Input_6', 'Input_8', 'Input_7', 'Input_20', 'Input_22', 'Input_21', 'Input_23']
MAT = bpy.data.materials
noel_pairs = {'Input_10': 'HoYoverse - Noel Hair', 'Input_5': 'HoYoverse - Noel Hair Outlines',
              'Input_11': 'HoYoverse - Noel Body', 'Input_9': 'HoYoverse - Noel Body Outlines',
              'Input_14': 'HoYoverse - Noel Face', 'Input_15': 'HoYoverse - Noel Face Outlines',
              'Input_18': 'HoYoverse - Noel Dress', 'Input_19': 'HoYoverse - Noel Dress Outlines'}
rep['noelle_outline_mats_found'] = {k: (v in MAT) for k, v in noel_pairs.items()}
if all(v in MAT for v in noel_pairs.values()):
    for o, label in ((OB['N_Face'], 'Face'), (N_Hair, 'Body'), (N_Outfit, 'Body'), (N_Hd, 'Body'), (N_Hd_orig, 'Body'),
                     (N_Ro, 'Body'), (N_Ro_orig, 'Body')):
        m = o.modifiers.new('Outlines ' + label, 'NODES')
        m.node_group = og
        ri, mi = ref.properties.inputs, m.properties.inputs
        for k in COPY:
            getattr(mi, k).value = getattr(ri, k).value
        for k, v in noel_pairs.items():
            getattr(mi, k).value = MAT[v]
    rep['noelle_outlines_added'] = True
else:
    rep['noelle_outlines_added'] = False

# ------------------------------------------------------------------ 5b. hand-painted headwear shadows on the hair
# Genshin paints hat shadows into the hair lightmap (green) + darker diffuse. Remove the old headwear's shadow and
# paint the new headwear's shadow (geometric coverage, calibrated on Barbara's cap). Rigs still at rest/origin here.
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'lineup'))
from hairshadow import bvh_from, adapt_hair_textures
bpy.context.view_layer.update()
TEX_DIR = os.path.join(os.path.dirname(OUT_BLEND), 'Generated Textures')
zmin = B_head_rest.translation.z + 0.05


def hair_slot(o):
    return [i for i, s in enumerate(o.material_slots) if s.material and s.material.name.endswith(' Hair')][0]


rep['hair_shadows'] = {}
_, rep['hair_shadows']['Barbara'] = adapt_hair_textures(
    B_Hair, hair_slot(B_Hair), bvh_from([(B_Cap_orig, None)]), bvh_from([(N_Hd, None), (N_Ro, None)]),
    TEX_DIR, 'Barbara Summertime - Noelle Headdress', zmin)
_, rep['hair_shadows']['Noelle'] = adapt_hair_textures(
    N_Hair, hair_slot(N_Hair), bvh_from([(N_Hd_orig, None), (N_Ro_orig, None)]), bvh_from([(B_Cap, None)]),
    TEX_DIR, 'Noelle - Barbara Sailor Cap', zmin)
p("hair shadows:", rep['hair_shadows'])

# ------------------------------------------------------------------ 6. cleanup + names + layout
for n in ('B_Body', 'N_Body'):
    bpy.data.objects.remove(OB[n], do_unlink=True)
for o in list(bpy.data.objects):
    if o.name.startswith('Light Direction') and o is not LD:
        bpy.data.objects.remove(o, do_unlink=True)

R1.name = R1.data.name = 'Barbara (Noelle Outfit)'
R2.name = R2.data.name = 'Noelle (Barbara Summertime Outfit)'
for old, new in [('B_Face', 'Barbara Face'), ('B_EyeStar', 'Barbara EyeStar'),
                 ('B_Head Origin', 'Barbara Head Origin'), ('B_Head Forward', 'Barbara Head Forward'), ('B_Head Up', 'Barbara Head Up'),
                 ('N_Face', 'Noelle Face'), ('N_EyeStar', 'Noelle EyeStar'),
                 ('N_Head Origin', 'Noelle Head Origin'), ('N_Head Forward', 'Noelle Head Forward'), ('N_Head Up', 'Noelle Head Up'),
                 ('Barbara Hair', 'Barbara Hair'), ('Barbara Summertime Outfit', 'Noelle Outfit (Barbara Summertime)'),
                 ('Noelle Hair', 'Noelle Hair'), ('Noelle Outfit', 'Barbara Outfit (Noelle Maid)'),
                 ('N_Hd', 'Barbara Hat (Noelle Maid Headdress)'), ('B_Cap_orig', 'Barbara Hat (Own Sailor Cap)'),
                 ('B_Cap', 'Noelle Hat (Barbara Sailor Cap)'), ('N_Hd_orig', 'Noelle Hat (Own Maid Headdress)'),
                 ('N_Ro', 'Barbara Roses (Noelle)'), ('N_Ro_orig', 'Noelle Roses (Own)')]:
    OB[old].name = new
    if OB[new].type == 'MESH':
        OB[new].data.name = new
for o in (R1, R2):
    for m in [m for c in o.children for m in c.modifiers if m.type == 'ARMATURE']:
        m.name = o.name

c1 = bpy.data.collections.new('Barbara (Noelle Outfit)')
c2 = bpy.data.collections.new('Noelle (Barbara Summertime Outfit)')
sc.collection.children.link(c1)
sc.collection.children.link(c2)
c1_alt = bpy.data.collections.new('Barbara - own sailor cap (tick to swap back)')
c2_alt = bpy.data.collections.new('Noelle - own headdress & roses (tick to swap back)')
c1.children.link(c1_alt)
c2.children.link(c2_alt)
groups = {c1: [R1, OB['Barbara Face'], OB['Barbara EyeStar'], B_Hair, N_Outfit, N_Hd, N_Ro,
               OB['Barbara Head Origin'], OB['Barbara Head Forward'], OB['Barbara Head Up']],
          c2: [R2, OB['Noelle Face'], OB['Noelle EyeStar'], N_Hair, B_Outfit, B_Cap,
               OB['Noelle Head Origin'], OB['Noelle Head Forward'], OB['Noelle Head Up']],
          c1_alt: [B_Cap_orig], c2_alt: [N_Hd_orig, N_Ro_orig]}
for c, objs in groups.items():
    for o in objs:
        for uc in list(o.users_collection):
            uc.objects.unlink(o)
        c.objects.link(o)


def layer_coll(lc, name):
    if lc.collection.name == name:
        return lc
    for ch in lc.children:
        r = layer_coll(ch, name)
        if r:
            return r


for c in (c1_alt, c2_alt):
    layer_coll(bpy.context.view_layer.layer_collection, c.name).exclude = True

R1.location = (-X_SPACING, 0, 0)
R2.location = (X_SPACING, 0, 0)
cam = OB['Camera']
cam.location = (0.0, -4.6, 0.78)
cam.rotation_euler = (1.5708, 0.0, 0.0)
cam.data.lens = 50
sc.camera = cam

# eye-star highlight overlays: hidden in viewport (eye icon) as well as render (after collection moves,
# since relinking an object creates a fresh view-layer base and would drop the hide flag)
for n in ('Barbara EyeStar', 'Noelle EyeStar'):
    OB[n].hide_render = True
    OB[n].hide_set(True)
rep['eyestar_hidden'] = {n: (OB[n].hide_get(), OB[n].hide_render) for n in ('Barbara EyeStar', 'Noelle EyeStar')}

bpy.data.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)

# ------------------------------------------------------------------ 7. report + save
rep['objects'] = {o.name: dict(type=o.type, parent=o.parent.name if o.parent else None,
                               coll=[c.name for c in o.users_collection],
                               mods=[(m.name, m.type, getattr(m, 'object', None) and m.object.name) for m in o.modifiers])
                  for o in bpy.data.objects}
rep['bones'] = {R1.name: len(R1.data.bones), R2.name: len(R2.data.bones)}
# every deforming vertex group must resolve to a bone of its rig
missing = {}
for rig in (R1, R2):
    names = {b.name for b in rig.data.bones}
    for o in rig.children:
        if o.type != 'MESH':
            continue
        used = set()
        for v in o.data.vertices:
            for g in v.groups:
                if g.weight > 0:
                    used.add(o.vertex_groups[g.group].name)
        miss = sorted(used - names)
        if miss:
            missing[o.name] = miss
rep['weighted_groups_without_bone'] = missing
bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND)
rep['saved'] = OUT_BLEND
with open(REPORT, 'w') as f:
    json.dump(rep, f, indent=1, default=str)
p("REPORT", json.dumps({k: rep[k] for k in rep if k not in ('objects',)}, default=str))
p("DONE")
