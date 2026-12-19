"""Stage Genshin Impact 6.x FBX models (hiragara format: NPC_Avatar_* with Material JSONs & 256x20 Shadow Ramps)
into Blender 5.2 Festivity v3.4 .blend files ready for build_lineup.py.

Usage:
  blender -b --factory-startup --python stage_hiragara.py -- \
    <char_dir> <short_name> <template_festivity.blend> <neutral_ramp.png> <stage_out.blend>
"""
import bpy, bmesh, os, sys, json, re
import numpy as np
from collections import Counter
from mathutils import Matrix, Vector

argv = sys.argv[sys.argv.index("--") + 1:]
CHAR_DIR, SHORT, TPL_BLEND, NEUTRAL_RAMP, STAGE_OUT = argv[:5]
os.makedirs(os.path.dirname(os.path.abspath(STAGE_OUT)), exist_ok=True)


def log(*a):
    print(f"[stage_hiragara:{SHORT}]", *a, flush=True)


bpy.ops.wm.read_factory_settings(use_empty=True)

fbx_files = [f for f in os.listdir(CHAR_DIR) if f.lower().endswith(".fbx")]
assert fbx_files, f"No FBX in {CHAR_DIR}"
fbx_path = os.path.join(CHAR_DIR, fbx_files[0])
PREFIX = os.path.splitext(fbx_files[0])[0]
bpy.ops.import_scene.fbx(filepath=fbx_path)
bpy.context.view_layer.update()

arm = [o for o in bpy.data.objects if o.type == 'ARMATURE'][0]
arm_mw = arm.matrix_world.copy()

# Drop donor-only eye/brow/effect/skill objects (keep Face for skinfix + headacc face-box/seam)
DROP_OBJS = {'EffectMesh', 'EyeStar', 'Brow', 'Face_Eye', 'Pupil', 'Eff_001', 'Eff_002'}
# On Anastasya, Shell is a Unity fur-shell overlay without fur-shell alpha mask; check Fur vs Shell
if SHORT == 'Anastasya':
    DROP_OBJS.add('Shell')

for o in list(bpy.data.objects):
    base_n = o.name.split('.')[0]
    if o.type == 'MESH' and (base_n in DROP_OBJS or base_n.startswith('SkillObj_')):
        me_ = o.data
        bpy.data.objects.remove(o, do_unlink=True)
        if me_.users == 0:
            bpy.data.meshes.remove(me_)

meshes = [o for o in bpy.data.objects if o.type == 'MESH']

# Bake transforms cleanly into world-space meters (armature + meshes at Identity)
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

# ------------------------------------------------------------------ 1. Weld split vertices & standardize UVs / Col
def prep_mesh(o):
    me = o.data
    # Ensure UV0 and UV1 exist
    if not me.uv_layers:
        me.uv_layers.new(name="UV0")
    elif "UV0" not in me.uv_layers:
        me.uv_layers[0].name = "UV0"
    if "UV1" not in me.uv_layers:
        uv1 = me.uv_layers.new(name="UV1")
        uv0_data = np.empty(len(me.loops) * 2, np.float32)
        me.uv_layers["UV0"].data.foreach_get("uv", uv0_data)
        uv1.data.foreach_set("uv", uv0_data)
    me.uv_layers.active = me.uv_layers["UV0"]
    me.uv_layers["UV0"].active_render = True

    # Standardize vertex color attribute -> 'Col'
    if "Col" not in me.color_attributes:
        if me.color_attributes:
            ca = me.color_attributes[0]
            ca.name = "Col"
        else:
            ca = me.color_attributes.new(name="Col", type='BYTE_COLOR', domain='CORNER')
            cols = np.tile(np.array([1.0, 0.5, 0.5, 0.5], np.float32), (len(me.loops), 1))
            ca.data.foreach_set("color", cols.ravel())
    me.color_attributes.active_color = me.color_attributes["Col"]
    me.color_attributes.render_color_index = 0

    # Split edges across different materials BEFORE welding so Hair / Body / Dress NEVER fuse together!
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    nv0, nf0 = len(bm.verts), len(bm.faces)
    cross_edges = [e for e in bm.edges if len({f.material_index for f in e.link_faces}) > 1]
    if cross_edges:
        bmesh.ops.split_edges(bm, edges=cross_edges)
    # Build per-vertex (material_index, bone_class) buckets using raw vertex groups
    dvert_lay = bm.verts.layers.deform.active
    vg_names = {g.index: g.name for g in o.vertex_groups}

    def _bclass(v):
        if dvert_lay is None or not v[dvert_lay]:
            return 'other'
        gi = max(v[dvert_lay].items(), key=lambda kv: kv[1])[0]
        bn = vg_names.get(gi, '')
        if re.match(r'^Bone_(Ear0|Plume)', bn):
            return 'ear'
        if re.match(r'^Bone_(Hat|HeadFabric)', bn):
            return 'hat'
        if re.match(r'^Bone_(Hair|EarHair|FaceHair)', bn):
            # Keep character-specific non-hair accessory bones distinct from hair strands
            if SHORT == 'Danica' and bn.startswith('Bone_HairBProp'):
                return 'acc'
            if SHORT == 'Rhinedottir' and bn.startswith('Bone_HairBackFabric'):
                return 'hat'
            if SHORT == 'Vesna' and re.match(r'^Bone_Hair[GK]', bn):
                return 'acc'
            return 'hair'
        return 'other'

    buckets = {}
    for v in bm.verts:
        mats_v = {f.material_index for f in v.link_faces}
        if len(mats_v) != 1:
            continue
        mi = next(iter(mats_v))
        buckets.setdefault((mi, _bclass(v)), []).append(v)
    for bverts in buckets.values():
        if len(bverts) > 1:
            bmesh.ops.remove_doubles(bm, verts=bverts, dist=1e-4)
    bm.to_mesh(me)
    bm.free()
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    me.update()
    log(f"  mesh {o.name:10s}: per-mat/bone welded verts {nv0}->{len(me.vertices)} faces {nf0}->{len(me.polygons)}")


# Alice: separate Bone_Hat* white witch-hat feather plume islands from Body BEFORE welding
# (otherwise remove_doubles merges their Bip001 Head base into the scalp Hair island!)
if SHORT == 'Alice':
    bo_a = bpy.data.objects.get("Body")
    if bo_a is not None:
        me_a = bo_a.data
        hat_ids = {g.index for g in bo_a.vertex_groups if g.name.startswith('Bone_Hat')}
        vs_hat = {v.index for v in me_a.vertices if any(g.group in hat_ids and g.weight > 0.01 for g in v.groups)}
        if vs_hat and me_a.uv_layers:
            uv0_a = me_a.uv_layers[0].data
            vuv = {}
            for p_ in me_a.polygons:
                for li in p_.loop_indices:
                    vi = me_a.loops[li].vertex_index
                    if vi not in vuv:
                        vuv[vi] = (round(uv0_a[li].uv.x, 3), round(uv0_a[li].uv.y, 3))
            par = list(range(len(me_a.vertices)))
            def _fnd(x):
                while par[x] != x:
                    par[x] = par[par[x]]
                    x = par[x]
                return x
            kmap = {}
            for v_ in me_a.vertices:
                k_ = (round(v_.co.x, 4), round(v_.co.y, 4), round(v_.co.z, 4), vuv.get(v_.index, (0, 0)))
                kmap.setdefault(k_, []).append(v_.index)
            for grp in kmap.values():
                r0 = _fnd(grp[0])
                for x in grp[1:]:
                    rx = _fnd(x)
                    if r0 != rx:
                        par[rx] = r0
            for e_ in me_a.edges:
                a_, b_ = _fnd(e_.vertices[0]), _fnd(e_.vertices[1])
                if a_ != b_:
                    par[a_] = b_
            comps = {}
            for i in range(len(me_a.vertices)):
                comps.setdefault(_fnd(i), []).append(i)
            plume_v = set()
            for c_ in comps.values():
                if any(i in vs_hat for i in c_):
                    plume_v.update(c_)
            if plume_v:
                po = bo_a.copy()
                po.data = bo_a.data.copy()
                po.name = po.data.name = "HatPlume"
                bpy.context.scene.collection.objects.link(po)
                for ob_, keep_plume in ((bo_a, False), (po, True)):
                    bm_ = bmesh.new()
                    bm_.from_mesh(ob_.data)
                    bm_.verts.ensure_lookup_table()
                    del_v = [bm_.verts[i] for i in range(len(bm_.verts)) if (i in plume_v) != keep_plume]
                    if del_v:
                        bmesh.ops.delete(bm_, geom=del_v, context='VERTS')
                    bm_.to_mesh(ob_.data)
                    bm_.free()
                    ob_.data.update()
                # Ensure HatPlume is weighted to Bone_HatA01_R so headacc keeps all 15 feather islands cleanly!
                po.vertex_groups.clear()
                pg = po.vertex_groups.new(name='Bone_HatA01_R')
                pg.add(list(range(len(po.data.vertices))), 1.0, 'REPLACE')
                meshes.append(po)
                log(f"  Alice HatPlume: separated {len(plume_v)} white feather verts from Body before welding")

for o in meshes:
    prep_mesh(o)

# ------------------------------------------------------------------ 2. Character-specific cleanup (tail / veil / bones)
def islands_of(me):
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


# Vodyanitsa: remove mermaid fish tail & hip fins from 'Tail'/'TailDress' and ear-fin ribbons from 'Ribbon'
if SHORT == 'Vodyanitsa':
    for obj_n, rule in (('Tail', 'tail'), ('TailDress', 'fin'), ('Ribbon', 'ear_ribbon')):
        to = bpy.data.objects.get(obj_n)
        if to is None:
            continue
        me = to.data
        vg = {g.index: g.name for g in to.vertex_groups}
        dom = [vg[max(v.groups, key=lambda g: g.weight).group] if v.groups else '' for v in me.vertices]
        drop_v = set()
        for comp in islands_of(me):
            tail_share = sum(1 for i in comp if any(k in dom[i] for k in ('Bone_Tail', 'Bone_Ring', 'Bone_Fin'))) / len(comp)
            fin_share = sum(1 for i in comp if 'Bone_Fin' in dom[i]) / len(comp)
            rib_share = sum(1 for i in comp if 'Ribbon' in dom[i]) / len(comp)
            zs = [me.vertices[i].co.z for i in comp]
            if rule == 'tail' and (tail_share >= 0.15 or (rib_share < 0.1 and min(zs) < 0.5)):
                drop_v.update(comp)
            elif rule == 'fin' and fin_share >= 0.30:
                drop_v.update(comp)
            elif rule == 'ear_ribbon' and max(zs) > 1.25:
                drop_v.update(comp)
        if drop_v:
            bm = bmesh.new()
            bm.from_mesh(me)
            bm.verts.ensure_lookup_table()
            bmesh.ops.delete(bm, geom=[bm.verts[i] for i in drop_v], context='VERTS')
            bm.to_mesh(me)
            bm.free()
            me.update()
            log(f"  Vodyanitsa {obj_n}: dropped {len(drop_v)} verts ({rule}), kept {len(me.vertices)} verts")
            if len(me.vertices) == 0:
                bpy.data.objects.remove(to, do_unlink=True)
                meshes.remove(to)

# Anastasya, Vesna & Alice: delete elf-ear geometry (Body + Crystal/Cloth01_Extra verts weighted to Bone_Ear01_*)
# directly at staging time, re-parenting Anastasya's dangling earrings -> Bip001 Head, and re-parenting
# Anastasya's long hanging black back ribbons (Bone_BowknotB01_M) -> Bip001 Spine2 so they stay outfit-scaled!
if SHORT in ('Anastasya', 'Vesna', 'Alice'):
    bpy.context.view_layer.objects.active = arm
    arm.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    ebs = arm.data.edit_bones
    if SHORT == 'Anastasya':
        for en in ('Bone_EarringsA01_L', 'Bone_EarringsA01_R'):
            if en in ebs and 'Bip001 Head' in ebs:
                ebs[en].parent = ebs['Bip001 Head']
        if 'Bone_BowknotB01_M' in ebs and 'Bip001 Spine2' in ebs:
            ebs['Bone_BowknotB01_M'].parent = ebs['Bip001 Spine2']
            log("  Anastasya: re-parented Bone_EarringsA01_L/R -> Head and Bone_BowknotB01_M -> Spine2")
    for bn in [b.name for b in list(ebs) if re.match(r'^Bone_Ear0', b.name)]:
        ebs.remove(ebs[bn])
    bpy.ops.object.mode_set(mode='OBJECT')

    for ob in list(meshes):
        if ob.name == 'Face':
            continue
        ear_gs = [g for g in ob.vertex_groups if re.match(r'^Bone_Ear0', g.name)]
        if ear_gs:
            ear_ids = {g.index for g in ear_gs}
            me_e = ob.data
            drop_v = {v.index for v in me_e.vertices
                      if any(g.group in ear_ids and g.weight > 0.05 for g in v.groups)}
            if drop_v:
                bm = bmesh.new()
                bm.from_mesh(me_e)
                bm.verts.ensure_lookup_table()
                bmesh.ops.delete(bm, geom=[bm.verts[i] for i in drop_v], context='VERTS')
                bm.to_mesh(me_e)
                bm.free()
                me_e.update()
                log(f"  {SHORT} {ob.name}: deleted {len(drop_v)} elf-ear/ear-crystal verts")
            for g in ear_gs:
                ob.vertex_groups.remove(g)
            if len(ob.data.vertices) == 0:
                bpy.data.objects.remove(ob, do_unlink=True)
                meshes.remove(ob)

    if SHORT == 'Anastasya':
        # On Gauze (long hanging black back ribbons), move top-row Bone_BowknotA01_M weights -> Bone_BowknotB01_M
        # so the entire hanging ribbon pair stays on the outfit side (no head-accessory blow-up past her shoes)!
        gz = bpy.data.objects.get("Gauze")
        if gz is not None:
            ga = gz.vertex_groups.get('Bone_BowknotA01_M')
            gb = gz.vertex_groups.get('Bone_BowknotB01_M') or gz.vertex_groups.new(name='Bone_BowknotB01_M')
            if ga is not None:
                moved_g = 0
                for v in gz.data.vertices:
                    wa = next((g.weight for g in v.groups if g.group == ga.index), 0.0)
                    if wa > 0.0:
                        wb = next((g.weight for g in v.groups if g.group == gb.index), 0.0)
                        gb.add([v.index], wb + wa, 'REPLACE')
                        ga.remove([v.index])
                        moved_g += 1
                gz.vertex_groups.remove(ga)
                log(f"  Anastasya Gauze: moved {moved_g} Bone_BowknotA01_M verts -> Bone_BowknotB01_M (outfit side)")
        # On Cloth01 (hanging ribbon knot/tails whose island is dominated by Bone_BowknotB*), transfer ALL
        # Bone_BowknotA01_M weights in those islands -> Bone_BowknotB01_M so outfit has zero unresolved bones!
        co = bpy.data.objects.get("Cloth01")
        if co is not None:
            ga = co.vertex_groups.get('Bone_BowknotA01_M')
            gb = co.vertex_groups.get('Bone_BowknotB01_M')
            if ga is not None and gb is not None:
                vg_c = {g.index: g.name for g in co.vertex_groups}
                dom_c = [vg_c[max(v.groups, key=lambda g: g.weight).group] if v.groups else '' for v in co.data.vertices]
                moved_c = 0
                for comp in islands_of(co.data):
                    b_share = sum(1 for i in comp if dom_c[i].startswith('Bone_BowknotB')) / len(comp)
                    if b_share >= 0.45:
                        for vi in comp:
                            v = co.data.vertices[vi]
                            wa = next((g.weight for g in v.groups if g.group == ga.index), 0.0)
                            if wa > 0.0:
                                wb = next((g.weight for g in v.groups if g.group == gb.index), 0.0)
                                gb.add([vi], wb + wa, 'REPLACE')
                                ga.remove([vi])
                                moved_c += 1
                if moved_c:
                    log(f"  Anastasya Cloth01: moved {moved_c} Bone_BowknotA01_M weights on BowknotB* islands -> B01_M")

# Vesna: stained-glass inner wing panes (Mat_Wing, 428 triangles) are single-sided front-facing only (ny<0).
# Duplicate them with flipped normals (+0.4 mm along -normal) so the back view shows vibrant stained glass, never black!
if SHORT == 'Vesna':
    wo = bpy.data.objects.get("Wing")
    if wo is not None:
        w_slots = {i for i, s in enumerate(wo.material_slots)
                   if s.material and s.material.name.split('_Mat_')[-1] == 'Wing'}
        if w_slots:
            me_w = wo.data
            bm = bmesh.new()
            bm.from_mesh(me_w)
            bm.faces.ensure_lookup_table()
            src_faces = [f for f in bm.faces if f.material_index in w_slots]
            if src_faces:
                res = bmesh.ops.duplicate(bm, geom=src_faces)
                dup_faces = [g for g in res['geom'] if isinstance(g, bmesh.types.BMFace)]
                dup_verts = [g for g in res['geom'] if isinstance(g, bmesh.types.BMVert)]
                # Offset duplicated backside slightly along -normal (towards +Y back) before flipping
                for v in dup_verts:
                    n_avg = Vector((0.0, 0.0, 0.0))
                    for f in v.link_faces:
                        n_avg += f.normal
                    if n_avg.length > 1e-6:
                        v.co -= n_avg.normalized() * 0.0004
                bmesh.ops.reverse_faces(bm, faces=dup_faces)
                bm.to_mesh(me_w)
                bm.free()
                me_w.update()
                log(f"  Vesna Wing: duplicated {len(dup_faces)} single-sided stained-glass faces for clean double-sided back")

# Rhinedottir: white-and-blue hood lining in Body (mat=Body) shares Bone_HairBackA01_M / A02_M with blonde hair (mat=Hair),
# and 29 hood-edge verts carry secondary Bone_HairBackShapeA01_L/R weights.
# Clone Bone_HairBackA01_M / A02_M -> +Hood BackA01_M / A02_M and move secondary HairBackShape weights -> Bip001 Head!
if SHORT == 'Rhinedottir':
    bo = bpy.data.objects.get("Body")
    if bo is not None:
        hood_src_bones = ['Bone_HairBackA01_M', 'Bone_HairBackA02_M']
        bpy.context.view_layer.objects.active = arm
        arm.select_set(True)
        bpy.ops.object.mode_set(mode='EDIT')
        ebs = arm.data.edit_bones
        hclone = {}
        for hn in hood_src_bones:
            if hn in ebs:
                nn = "+Hood " + hn[len("Bone_Hair"):]
                src = ebs[hn]
                eb = ebs.new(nn)
                eb.head = src.head.copy()
                eb.tail = src.tail.copy()
                eb.roll = src.roll
                hclone[hn] = nn
        for hn, nn in hclone.items():
            par = ebs[hn].parent
            if par and par.name in hclone:
                ebs[nn].parent = ebs[hclone[par.name]]
            elif par and par.name in ebs:
                ebs[nn].parent = ebs[par.name]
        bpy.ops.object.mode_set(mode='OBJECT')
        # Remap weights ONLY on vertices exclusively belonging to non-Hair materials (Body)
        me_b = bo.data
        hair_slots = {i for i, s in enumerate(bo.material_slots)
                      if s.material and s.material.name.split('_Mat_')[-1] == 'Hair'}
        v_is_hair = set()
        for p in me_b.polygons:
            if p.material_index in hair_slots:
                v_is_hair.update(p.vertices)
        new_vg = {hn: bo.vertex_groups.new(name=nn) for hn, nn in hclone.items()}
        old_vg = {hn: bo.vertex_groups.get(hn) for hn in hclone}
        shape_gs = [g for g in bo.vertex_groups if g.name.startswith('Bone_HairBackShape')]
        hb_g = bo.vertex_groups.get('Bip001 Head')
        moved, moved_sh = 0, 0
        for v in me_b.vertices:
            if v.index in v_is_hair:
                continue
            for hn, og in old_vg.items():
                if og is None:
                    continue
                for g in list(v.groups):
                    if g.group == og.index and g.weight > 0.0:
                        w = g.weight
                        new_vg[hn].add([v.index], w, 'REPLACE')
                        og.remove([v.index])
                        moved += 1
                        break
            if hb_g is not None and shape_gs:
                s_ids = {g.index: g for g in shape_gs}
                w_sh = sum(g.weight for g in v.groups if g.group in s_ids)
                if w_sh > 0.0:
                    w_h = next((g.weight for g in v.groups if g.group == hb_g.index), 0.0)
                    hb_g.add([v.index], w_h + w_sh, 'REPLACE')
                    for sg in shape_gs:
                        sg.remove([v.index])
                    moved_sh += 1
        log(f"  Rhinedottir Hood lining: cloned {len(hclone)} +Hood BackA* bones, remapped {moved} weights, {moved_sh} HairBackShape -> Head")

# Ronova: Veil mesh + Body's scalloped Dress back-cape + Body's crimson/silver back head crest share Bone_HairBA/BR/BX/BZ!
# Clone Bone_HairBA/BR/BX/BZ -> +Veil_* (under Spine2) for Veil & Body's Dress scalloped cape,
# and clone Bone_HairBR01_L -> +Crown BackCrest (under Bip001 Head) for Body's crimson/silver back head crest!
ronova_veil_bones = []
if SHORT == 'Ronova':
    vo = bpy.data.objects.get("Veil")
    bo = bpy.data.objects.get("Body")
    veil_src = set()
    if vo is not None:
        veil_src.update(g.name for g in vo.vertex_groups if g.name.startswith("Bone_Hair"))
    for b in arm.data.bones:
        if re.match(r'^Bone_Hair(BA|BR|BX|BZ)', b.name):
            veil_src.add(b.name)
    if veil_src:
        bpy.context.view_layer.objects.active = arm
        arm.select_set(True)
        bpy.ops.object.mode_set(mode='EDIT')
        ebs = arm.data.edit_bones
        created = {}
        for hn in sorted(veil_src):
            if hn in ebs:
                new_n = "+Veil_" + hn[len("Bone_Hair"):]
                src = ebs[hn]
                eb = ebs.new(new_n)
                eb.head = src.head.copy()
                eb.tail = src.tail.copy()
                eb.roll = src.roll
                created[hn] = new_n
                ronova_veil_bones.append(new_n)
        for hn, new_n in created.items():
            par = ebs[hn].parent
            ebs[new_n].parent = ebs[created[par.name]] if (par and par.name in created) else ebs['Bip001 Spine2']
        # Also create +Crown BackCrest under Bip001 Head from Bone_HairBR01_L
        crest_bone = None
        if 'Bone_HairBR01_L' in ebs and 'Bip001 Head' in ebs:
            eb = ebs.new('+Crown BackCrest')
            src = ebs['Bone_HairBR01_L']
            eb.head = src.head.copy()
            eb.tail = src.tail.copy()
            eb.roll = src.roll
            eb.parent = ebs['Bip001 Head']
            crest_bone = '+Crown BackCrest'
        bpy.ops.object.mode_set(mode='OBJECT')
        if vo is not None:
            for g in vo.vertex_groups:
                if g.name in created:
                    g.name = created[g.name]
        # Remap Body's Dress-slot (scalloped back cape) -> +Veil_*, and Body's Body-slot islands dominated by
        # Bone_HairBR01_L (crimson/silver back head crest, n=405 + n=140, NOT her white hair) -> +Crown BackCrest!
        if bo is not None:
            me_b = bo.data
            dress_slots = {i for i, s in enumerate(bo.material_slots)
                           if s.material and s.material.name.split('_Mat_')[-1] == 'Dress'}
            body_slots = {i for i, s in enumerate(bo.material_slots)
                          if s.material and s.material.name.split('_Mat_')[-1] == 'Body'}
            v_dress, v_body = set(), set()
            for p in me_b.polygons:
                if p.material_index in dress_slots:
                    v_dress.update(p.vertices)
                elif p.material_index in body_slots:
                    v_body.update(p.vertices)
            v_dress -= v_body
            new_vg = {hn: bo.vertex_groups.new(name=nn) for hn, nn in created.items()}
            old_vg = {hn: bo.vertex_groups.get(hn) for hn in created}
            moved_dress = 0
            for vi in v_dress:
                v = me_b.vertices[vi]
                for hn, og in old_vg.items():
                    if og is None:
                        continue
                    for g in list(v.groups):
                        if g.group == og.index and g.weight > 0.0:
                            new_vg[hn].add([vi], g.weight, 'REPLACE')
                            og.remove([vi])
                            moved_dress += 1
                            break
            # Find Body-slot islands dominated by Bone_HairBR01_L (her crimson/silver back head crest)
            moved_crest = 0
            if crest_bone and 'Bone_HairBR01_L' in old_vg and old_vg['Bone_HairBR01_L'] is not None:
                vg_map = {g.index: g.name for g in bo.vertex_groups}
                dom = [vg_map[max(v.groups, key=lambda g: g.weight).group] if v.groups else '' for v in me_b.vertices]
                cg = bo.vertex_groups.new(name=crest_bone)
                br_g = old_vg['Bone_HairBR01_L']
                for comp in islands_of(me_b):
                    if not (set(comp) <= v_body):
                        continue
                    br_share = sum(1 for i in comp if dom[i] in ('Bone_HairBR01_L', 'Bone_HairBA01_L', 'Bone_HairBX01_R', 'Bone_HairBZ01_L')) / len(comp)
                    if br_share >= 0.5 and len(comp) < 1000:
                        for vi in comp:
                            v = me_b.vertices[vi]
                            w_sum = 0.0
                            for hn, og in old_vg.items():
                                if og is None:
                                    continue
                                for g in list(v.groups):
                                    if g.group == og.index and g.weight > 0.0:
                                        w_sum += g.weight
                                        og.remove([vi])
                                        break
                            if w_sum > 0.0:
                                cg.add([vi], w_sum, 'REPLACE')
                                moved_crest += 1
            log(f"  Ronova Veil/Crest: cloned {len(created)} +Veil_* bones (Body Dress remapped={moved_dress}), +Crown BackCrest remapped={moved_crest}")

# ------------------------------------------------------------------ 3. Rename bones to standard Genshin '+' conventions
rename_map = {}
for b in arm.data.bones:
    n = b.name
    if n.startswith("Bip001") or n.startswith("+"):
        continue
    # Character-specific accessory bones named Bone_Hair* by Genshin 6.x riggers -> +Hairpin / +Hood!
    if SHORT == 'Danica' and n.startswith('Bone_HairBProp'):
        rename_map[n] = "+Hairpin " + n[len("Bone_Hair"):]
    elif SHORT == 'Rhinedottir' and n.startswith('Bone_HairBackFabric'):
        rename_map[n] = "+Hood " + n[len("Bone_Hair"):]
    elif SHORT == 'Vesna' and re.match(r'^Bone_Hair[GK]', n):
        rename_map[n] = "+Hairpin " + n[len("Bone_"):]
    # Donor hair chains -> +Hair ...
    elif re.match(r'^Bone_(Hair|EarHair|FaceHair)', n):
        rename_map[n] = "+Hair " + n[len("Bone_"):]
    # Elf / fin ears -> +Ear ... (dropped by headacc BODY_BONE!); preserve earrings (Bone_EarDrop*)
    elif re.match(r'^Bone_EarDrop', n, re.I):
        rename_map[n] = "+Earring " + n[len("Bone_"):]
    elif re.match(r'^Bone_(Ear0|Plume)', n):
        rename_map[n] = "+Ear " + n[len("Bone_"):]
    # Danica maid hat -> +Hat ...
    elif re.match(r'^Bone_Hat', n):
        rename_map[n] = "+Hat " + n[len("Bone_"):]
    # Rhinedottir hood -> +Hood ...
    elif re.match(r'^Bone_HeadFabric', n):
        rename_map[n] = "+Hood " + n[len("Bone_"):]
    # Remaining tail bones -> +Tail ...
    elif re.match(r'^Bone_(Tail|Fin)', n):
        rename_map[n] = "+Tail " + n[len("Bone_"):]

bpy.context.view_layer.objects.active = arm
arm.select_set(True)
bpy.ops.object.mode_set(mode='EDIT')
ebs = arm.data.edit_bones

# Rhinedottir: re-parent Bone_Sun01_R (floating golden sun halo) from Root -> Bip001 Spine2
if SHORT == 'Rhinedottir' and 'Bone_Sun01_R' in ebs and 'Bip001 Spine2' in ebs:
    ebs['Bone_Sun01_R'].parent = ebs['Bip001 Spine2']
    log("  Rhinedottir: re-parented Bone_Sun01_R -> Bip001 Spine2")

for old, new in rename_map.items():
    if old in ebs:
        ebs[old].name = "__TMP__" + new
for old, new in rename_map.items():
    if ("__TMP__" + new) in ebs:
        ebs["__TMP__" + new].name = new
bpy.ops.object.mode_set(mode='OBJECT')

for o in meshes:
    for vg in o.vertex_groups:
        if vg.name in rename_map:
            vg.name = "__TMP__" + rename_map[vg.name]
    for vg in o.vertex_groups:
        if vg.name.startswith("__TMP__"):
            vg.name = vg.name[len("__TMP__"):]

log(f"  Renamed {len(rename_map)} bones (+Hair/+Ear/+Hat/+Hood/+Tail)")

# ------------------------------------------------------------------ 4. Load Festivity v3.4 templates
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

# ------------------------------------------------------------------ 5. Build Festivity materials from Material JSONs
mdir = os.path.join(CHAR_DIR, "Materials")
tex_files = {f.lower(): os.path.join(CHAR_DIR, f) for f in os.listdir(CHAR_DIR) if f.lower().endswith(".png")}
img_cache = {}


def load_img(path, colorspace='sRGB'):
    key = (path.lower(), colorspace)
    if key in img_cache:
        return img_cache[key]
    im = bpy.data.images.load(path)
    im.colorspace_settings.name = colorspace
    im.alpha_mode = 'CHANNEL_PACKED'
    img_cache[key] = im
    return im


def find_tex(name):
    if not name:
        return None
    p = tex_files.get(name.lower() + ".png")
    return p


def load_rgba_or_split(base_name, colorspace='sRGB'):
    """Load standard RGBA PNG, or assemble split-channel Models-Resource PNGs (_Diffuse + _a, _Lightmap_r/g/b/a, _Normalmap + _b)."""
    if not base_name:
        return None
    low = base_name.lower()
    key = ("__split__", low, colorspace)
    if key in img_cache:
        return img_cache[key]

    p_main = tex_files.get(low + ".png")
    p_a = tex_files.get(low + "_a.png")
    p_r = tex_files.get(low + "_r.png")
    p_g = tex_files.get(low + "_g.png")
    p_b = tex_files.get(low + "_b.png")

    def _arr(path):
        im_ = bpy.data.images.load(path)
        w_, h_ = im_.size
        a_ = np.empty(w_ * h_ * 4, np.float32)
        im_.pixels.foreach_get(a_)
        bpy.data.images.remove(im_)
        return a_.reshape(h_, w_, 4)

    # Case 1: Split 4-channel lightmap (_r, _g, _b, _a without combined .png)
    if p_main is None and p_r and p_g and p_b:
        ar = _arr(p_r); ag = _arr(p_g); ab = _arr(p_b)
        aa = _arr(p_a) if p_a else np.ones_like(ar)
        h, w = ar.shape[:2]
        out = np.empty((h, w, 4), np.float32)
        out[..., 0] = ar[..., 0]
        out[..., 1] = ag[..., 0]
        out[..., 2] = ab[..., 0]
        out[..., 3] = aa[..., 0]
        im = bpy.data.images.new(base_name + ".png", w, h, alpha=True)
        im.colorspace_settings.name = colorspace
        im.alpha_mode = 'CHANNEL_PACKED'
        im.pixels.foreach_set(out.ravel())
        im.pack()
        img_cache[key] = im
        log(f"  Assembled split RGBA texture {base_name} ({w}x{h})")
        return im

    # Case 2: Main PNG + separate _a.png (Diffuse + alpha) or _b.png (Normalmap + blue)
    if p_main and (p_a or p_b):
        am = _arr(p_main)
        h, w = am.shape[:2]
        if p_a:
            aa = _arr(p_a)
            am[..., 3] = aa[..., 0]
        if p_b:
            ab = _arr(p_b)
            am[..., 2] = ab[..., 0]
        im = bpy.data.images.new(base_name + ".png", w, h, alpha=True)
        im.colorspace_settings.name = colorspace
        im.alpha_mode = 'CHANNEL_PACKED'
        im.pixels.foreach_set(am.ravel())
        im.pack()
        img_cache[key] = im
        log(f"  Merged channel PNG into {base_name} ({w}x{h})")
        return im

    if p_main:
        return load_img(p_main, colorspace)
    return None


def read_mat_json(mat_name):
    jp = os.path.join(mdir, mat_name + ".json")
    if not os.path.exists(jp):
        jp = os.path.join(mdir, mat_name + ".txt")
    if not os.path.exists(jp):
        return {}, {}
    jd = json.load(open(jp, encoding='utf-8'))
    props = jd.get('m_SavedProperties', {})
    te = props.get('m_TexEnvs', {})
    fl = props.get('m_Floats', {}) or {}
    tmap = {}
    if isinstance(te, dict):
        for k, v in te.items():
            tn = (v.get('m_Texture') or {}).get('Name', '')
            if tn:
                tmap[k] = tn
    elif isinstance(te, list):
        for it in te:
            tn = (it.get('Value', {}).get('m_Texture') or {}).get('Name', '')
            if tn:
                tmap[it.get('Key')] = tn
    return tmap, fl


def make_flat_lm(tag):
    key = ("__flat_lm__", tag)
    if key in img_cache:
        return img_cache[key]
    im = bpy.data.images.new(f"flat_lm_{tag}", 4, 4, alpha=True)
    im.colorspace_settings.name = 'Non-Color'
    im.alpha_mode = 'CHANNEL_PACKED'
    arr = np.tile(np.array([0.0, 0.5, 0.0, 0.0], np.float32), (16, 1))
    im.pixels.foreach_set(arr.ravel())
    im.pack()
    img_cache[key] = im
    return im


# Find fallback ramp for this character
char_ramps = [p for k, p in tex_files.items() if 'body_shadow_ramp' in k]
fallback_ramp_path = char_ramps[0] if char_ramps else NEUTRAL_RAMP
alpha_blend_mats = set()


def make_toon_mat(new_name, orig_mat_name):
    tmap, fl = read_mat_json(orig_mat_name)
    df_im = load_rgba_or_split(tmap.get('_MainTex'), 'sRGB')
    lm_loaded = load_rgba_or_split(tmap.get('_LightMapTex'), 'Non-Color')
    nm_im = load_rgba_or_split(tmap.get('_BumpMap'), 'Non-Color')
    rm_p = find_tex(tmap.get('_PackedShadowRampTex')) or fallback_ramp_path

    # Special case: Ronova Eff_Glow crimson orbs in her wings (vertex-colored crimson glow, no texture)
    if orig_mat_name.startswith("Eff_Glow"):
        m = bpy.data.materials.new(new_name)
        m.use_backface_culling = False
        nt = m.node_tree
        nt.nodes.clear()
        out = nt.nodes.new('ShaderNodeOutputMaterial')
        em = nt.nodes.new('ShaderNodeEmission')
        em.inputs['Color'].default_value = (1.0, 0.06, 0.14, 1.0)
        em.inputs['Strength'].default_value = 2.2
        nt.links.new(em.outputs[0], out.inputs[0])
        om = tpl_outl.copy()
        om.name = f"{new_name} Outlines"
        om.use_backface_culling = True
        return m, om

    # Determine alpha & shadow-ramp usage directly from Unity Material JSON
    au = float(fl.get('_MainTexAlphaUse', 0.0))
    cutoff = float(fl.get('_MainTexAlphaCutoff', fl.get('_Cutoff', 0.5)))
    src_blend = float(fl.get('_SrcBlendMode', 1.0))
    dst_blend = float(fl.get('_DstBlendMode', 0.0))
    is_alpha_blend = (abs(src_blend - 5.0) < 0.1 and abs(dst_blend - 10.0) < 0.1)
    use_ramp = float(fl.get('_UseShadowRamp', 1.0))
    use_alpha = 0.0
    alpha_mode = 0.0  # 0=Emission, 1=Transparency
    emit_str = 1.2
    if is_alpha_blend:
        # Smooth alpha-blended gauzes, ribbons, veils: handled via MixShader(Transparent, BSDF, Diffuse.Alpha) below!
        use_alpha, alpha_mode = 0.0, 0.0
    elif au == 1.0:
        use_alpha, alpha_mode = 1.0, 1.0
    elif au == 2.0:
        use_alpha, alpha_mode = 1.0, 0.0

    m = tpl_body.copy()
    m.name = new_name
    m.use_backface_culling = False
    lm_im = lm_loaded if lm_loaded is not None else make_flat_lm(new_name)
    rm_im = load_img(rm_p, 'sRGB')

    df_node = None
    body_grp = None
    for n in m.node_tree.nodes:
        if n.type == 'TEX_IMAGE':
            if 'Diffuse' in n.name:
                n.image = df_im
                if 'UV0' in n.name or df_node is None:
                    df_node = n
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
            body_grp = n
            ins = n.inputs
            ins['Use Alpha'].default_value = use_alpha
            ins['0 = Emission, 1 = Transparency'].default_value = alpha_mode
            ins['Transparency Cutoff'].default_value = cutoff
            ins['Emission Strength'].default_value = emit_str
            ins['Use Normal Map'].default_value = 1.0 if nm_im else 0.0
            ins['Use Lightmap AO'].default_value = 1.0 if lm_loaded is not None else 0.0
            # Never apply vertex-color AO shadow offset on shadowless / flat-lightmap translucent ribbons (e.g. Vodyanitsa TailDress)
            ins['Use Vertex Color AO'].default_value = 0.0 if (is_alpha_blend and (lm_loaded is None or use_ramp < 0.5)) else 1.0
            ins['Use Shadow Ramp'].default_value = 1.0 if use_ramp >= 0.5 else 0.0

    # Smooth alpha blending for Unity SrcAlpha/OneMinusSrcAlpha translucent ribbons/gauzes/veils
    if is_alpha_blend and df_node is not None and body_grp is not None:
        nt = m.node_tree
        out_n = next((n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL'), None)
        if out_n is not None and out_n.inputs['Surface'].is_linked:
            src_sock = out_n.inputs['Surface'].links[0].from_socket
            nt.links.remove(out_n.inputs['Surface'].links[0])
            tr = nt.nodes.new('ShaderNodeBsdfTransparent')
            mx = nt.nodes.new('ShaderNodeMixShader')
            nt.links.new(df_node.outputs['Alpha'], mx.inputs['Fac'])
            nt.links.new(tr.outputs[0], mx.inputs[1])
            nt.links.new(src_sock, mx.inputs[2])
            nt.links.new(mx.outputs[0], out_n.inputs['Surface'])

    if is_alpha_blend or (SHORT == 'Vesna' and orig_mat_name.endswith('_Mat_Wing')):
        # Transparent outline material so alpha-blended ribbons/gauzes/veils and Vesna's thin glass panes never get black outline patches!
        om = bpy.data.materials.new(f"{new_name} Outlines")
        om.use_backface_culling = True
        nt = om.node_tree
        nt.nodes.clear()
        out_o = nt.nodes.new('ShaderNodeOutputMaterial')
        tr_o = nt.nodes.new('ShaderNodeBsdfTransparent')
        nt.links.new(tr_o.outputs[0], out_o.inputs['Surface'])
        if is_alpha_blend:
            alpha_blend_mats.add(m)
        return m, om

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
            n.inputs['Use Alpha'].default_value = 1.0 if (use_alpha > 0.5 and alpha_mode > 0.5) else 0.0
            n.inputs['Transparency Cutoff'].default_value = cutoff
            for k in ('Use Material 2', 'Use Material 3', 'Use Material 4', 'Use Material 5'):
                if k in n.inputs:
                    n.inputs[k].default_value = 1.0
    return m, om


# Build Face material
face_obj = bpy.data.objects.get("Face")
if face_obj is not None:
    orig_fmat = face_obj.material_slots[0].material.name if face_obj.material_slots and face_obj.material_slots[0].material else ""
    tmap_f, _ = read_mat_json(orig_fmat)
    fp = find_tex(tmap_f.get('_MainTex'))
    m_face = tpl_face.copy()
    m_face.name = f"HoYoverse - {SHORT} Face"
    if fp:
        fim = load_img(fp, 'sRGB')
        for n in m_face.node_tree.nodes:
            if n.type == 'TEX_IMAGE' and 'Diffuse' in n.name:
                n.image = fim
    face_obj.data.materials.clear()
    face_obj.data.materials.append(m_face)

# Map every non-Face mesh's materials -> clean Festivity materials!
# Rule: preserve ' Body' suffix for main Body mat and ' Hair' suffix ONLY for actual Hair on Bang/Body!
# Non-hair objects sharing Mat_Hair (like Anastasya's Fur) get a distinct non-Hair material name so classify() keeps them!
mat_cache = {}
outl_of = {}


def slot_suffix(obj_name, orig_name):
    if orig_name.startswith("Eff_Glow"):
        return "WingGlow"
    parts = orig_name.split("_Mat_")
    suf = parts[-1] if len(parts) > 1 else orig_name
    # Non-hair outfit/hat objects that happen to reuse _Mat_Hair (Anastasya's shoulder Fur, Alice's Hat!)
    if suf == "Hair" and obj_name == "Fur":
        return "Fur"
    if suf == "Hair" and obj_name in ("Hat", "HatPlume"):
        return "HatTrim"
    return suf


for o in meshes:
    if o is face_obj:
        continue
    # Replace slots in place
    for s in o.material_slots:
        if not s.material:
            continue
        orig_n = s.material.name
        suf = slot_suffix(o.name, orig_n)
        key = (suf, orig_n)
        if key not in mat_cache:
            new_n = f"HoYoverse - {SHORT} {suf}"
            m, om = make_toon_mat(new_n, orig_n)
            mat_cache[key] = m
            outl_of[m] = om
        s.material = mat_cache[key]
    # Compact unused slots
    orig_mi = [p.material_index for p in o.data.polygons]
    used_idx = sorted(set(orig_mi))
    new_mats, remap = [], {}
    for oi in used_idx:
        m = o.material_slots[oi].material
        if m not in new_mats:
            new_mats.append(m)
        remap[oi] = new_mats.index(m)
    o.data.materials.clear()
    for m in new_mats:
        o.data.materials.append(m)
    for p, oi in zip(o.data.polygons, orig_mi):
        p.material_index = remap[oi]
    o.data.update()

# ------------------------------------------------------------------ 6. Split any mesh with > 5 materials (Outlines GN has 5 non-Face pairs!)
def split_if_over5(o):
    mats = [s.material for s in o.material_slots if s.material]
    if len(mats) <= 5:
        return [o]
    # Keep first 5 materials on o, move remaining materials into o + "_Extra"
    keep_idx = set(range(5))
    o2 = o.copy()
    o2.data = o.data.copy()
    o2.name = o2.data.name = o.name + "_Extra"
    bpy.context.scene.collection.objects.link(o2)

    for ob, keep_fn in ((o, lambda mi: mi in keep_idx), (o2, lambda mi: mi not in keep_idx)):
        bm = bmesh.new()
        bm.from_mesh(ob.data)
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if not keep_fn(f.material_index)], context='FACES')
        dv = [v for v in bm.verts if not v.link_faces]
        if dv:
            bmesh.ops.delete(bm, geom=dv, context='VERTS')
        bm.to_mesh(ob.data)
        bm.free()
        ob.data.update()
        orig_mi = [p.material_index for p in ob.data.polygons]
        used = sorted(set(orig_mi))
        nm_, rm_ = [], {}
        for oi in used:
            m = ob.material_slots[oi].material
            if m not in nm_:
                nm_.append(m)
            rm_[oi] = nm_.index(m)
        ob.data.materials.clear()
        for m in nm_:
            ob.data.materials.append(m)
        for p, oi in zip(ob.data.polygons, orig_mi):
            p.material_index = rm_[oi]
        ob.data.update()
    log(f"  Split {o.name} (>5 mats) -> {o.name} ({len(o.material_slots)} mats) + {o2.name} ({len(o2.material_slots)} mats)")
    return [o, o2]


def split_alpha_blend(o):
    mats = [s.material for s in o.material_slots if s.material]
    ab_idx = {i for i, m in enumerate(mats) if m in alpha_blend_mats}
    if not ab_idx or len(ab_idx) == len(mats):
        return [o]
    o2 = o.copy()
    o2.data = o.data.copy()
    o2.name = o2.data.name = o.name + "_Alpha"
    bpy.context.scene.collection.objects.link(o2)
    for ob, keep_fn in ((o, lambda mi: mi not in ab_idx), (o2, lambda mi: mi in ab_idx)):
        bm = bmesh.new()
        bm.from_mesh(ob.data)
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if not keep_fn(f.material_index)], context='FACES')
        dv = [v for v in bm.verts if not v.link_faces]
        if dv:
            bmesh.ops.delete(bm, geom=dv, context='VERTS')
        bm.to_mesh(ob.data)
        bm.free()
        ob.data.update()
        orig_mi = [p.material_index for p in ob.data.polygons]
        used = sorted(set(orig_mi))
        nm_, rm_ = [], {}
        for oi in used:
            m = ob.material_slots[oi].material
            if m not in nm_:
                nm_.append(m)
            rm_[oi] = nm_.index(m)
        ob.data.materials.clear()
        for m in nm_:
            ob.data.materials.append(m)
        for p, oi in zip(ob.data.polygons, orig_mi):
            p.material_index = rm_[oi]
        ob.data.update()
    log(f"  Split alpha-blend from {o.name} -> {o.name} ({len(o.material_slots)} opaque) + {o2.name} ({len(o2.material_slots)} alpha)")
    return [o, o2]


final_meshes = []
for o in meshes:
    if o is face_obj:
        final_meshes.append(o)
    else:
        for sub in split_alpha_blend(o):
            final_meshes.extend(split_if_over5(sub))

# Remove unused template materials
for tm in (tpl_body, tpl_outl, tpl_face):
    if tm.users == 0:
        bpy.data.materials.remove(tm)

# ------------------------------------------------------------------ 7. Attach Light Vectors & Outlines GN modifiers
SLOTS_ORDER = [
    ('Body', 'Body Outline'),
    ('Hair', 'Hair Outline'),
    ('Dress', 'Dress Outline'),
    ('Dress 2', 'Dress 2 Outline'),
    ('Other', 'Other Outline'),
]

for o in final_meshes:
    mlv = o.modifiers.new("Light Vectors " + o.name, 'NODES')
    mlv.node_group = ng_lv
    if o is face_obj:
        continue
    mats = [s.material for s in o.material_slots if s.material]
    # Pure alpha-blended ribbons/gauzes/veils get no Outlines GN (no opaque edge shell around wispy alpha!)
    if mats and all(m in alpha_blend_mats for m in mats):
        log(f"  FINAL {o.name:14s}: verts={len(o.data.vertices):5d} mats={[m.name.split()[-1] for m in mats]} (alpha-blend, no outlines)")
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
    mats = [s.material for s in o.material_slots if s.material]
    for (ka, kb), m in zip(SLOTS_ORDER, mats):
        if ka in ids and kb in ids:
            getattr(ins, ids[ka]).value = m
            getattr(ins, ids[kb]).value = outl_of[m]
    log(f"  FINAL {o.name:14s}: verts={len(o.data.vertices):5d} mats={[m.name.split()[-1] for m in mats]}")

bpy.data.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
bpy.ops.file.pack_all()
bpy.ops.wm.save_as_mainfile(filepath=STAGE_OUT, compress=True)
log("SAVED", STAGE_OUT, "bones:", len(arm.data.bones))
