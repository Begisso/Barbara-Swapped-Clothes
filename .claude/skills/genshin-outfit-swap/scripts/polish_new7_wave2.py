"""Final polish, image deduplication, and posed-rig verification for Barbara Swaps 108-114.

Applies:
  - 108 Alice: C1-lifts trailing rear coat-tail tips below shoe sole height so coat tails
    kiss the floor cleanly alongside her heels without dipping underground.
  - 111 La Signora: raises her Harbinger crown (+22 mm Y back onto hairline, +30 mm Z up)
    so the scalloped filigree diadem sits cleanly above Barbara's eyebrows without blocking
    her eyes, and C1-lifts the trailing rear silk train & cape tips to shoe-sole level.
  - All 7 blends (108-114): deduplicates identical packed images by MD5, purges orphan
    materials/images, verifies posed-rig deformation (0 NaN/Inf, bounded bbox), resets rest
    pose, and re-renders updated turnaround PNGs where geometry changed.

Usage:
  blender -b --factory-startup --python polish_new7_wave2.py -- <builds_dir>
"""
import bpy, os, sys, hashlib
import numpy as np
from mathutils import Vector, Euler

argv = sys.argv[sys.argv.index("--") + 1:]
BUILDS_DIR = argv[0]

FILES = [
    ("108", "108 Alice.blend"),
    ("109", "109 Charlotte (Hurlock Variations).blend"),
    ("110", "110 Citlali (Stars and Smoke).blend"),
    ("111", "111 La Signora.blend"),
    ("112", "112 Lumine (Heaven and Earth).blend"),
    ("113", "113 Odette.blend"),
    ("114", "114 Xiangling (New Year's Cheer).blend"),
]


def dedup_and_purge(tag):
    active_mats = set()
    for o in bpy.data.objects:
        if o.type == 'MESH':
            active_mats.update(s.material for s in o.material_slots if s.material)
        for mod in o.modifiers:
            if mod.type == 'NODES' and mod.node_group:
                ins = mod.properties.inputs
                for it in mod.node_group.interface.items_tree:
                    if it.item_type == 'SOCKET' and it.in_out == 'INPUT':
                        inp = getattr(ins, it.identifier, None)
                        if inp is not None:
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
    def collect_nt_imgs(nt, seen):
        if not nt or nt in seen:
            return
        seen.add(nt)
        for n in nt.nodes:
            if n.type == 'TEX_IMAGE' and n.image:
                active_imgs.add(n.image)
            elif n.type == 'GROUP' and n.node_tree:
                collect_nt_imgs(n.node_tree, seen)
    seen_c = set()
    for m in active_mats:
        collect_nt_imgs(m.node_tree, seen_c)

    for im in list(bpy.data.images):
        if im not in active_imgs and im.name != 'Render Result':
            im.use_fake_user = False
            if im.users == 0:
                bpy.data.images.remove(im)

    bpy.data.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
    bpy.ops.file.pack_all()
    print(f"[polish:{tag}] deduped {len(remap_img)} images -> mats={len(bpy.data.materials)} imgs={len(bpy.data.images)}", flush=True)


def posed_rig_check(tag):
    arm = next((o for o in bpy.data.objects if o.type == 'ARMATURE'), None)
    assert arm is not None, f"{tag}: missing armature"
    pb = arm.pose.bones
    test_rots = {
        'Bip001 Head': (0.15, 0.0, 0.35),
        'Bip001 Spine2': (0.12, 0.0, -0.10),
        'Bip001 L UpperArm': (0.0, 0.0, 0.45),
        'Bip001 R UpperArm': (0.0, 0.0, -0.45),
        'Bip001 L Thigh': (0.30, 0.0, 0.0),
        'Bip001 R Thigh': (-0.20, 0.0, 0.0),
    }
    saved = {}
    for bn, rot in test_rots.items():
        if bn in pb:
            b = pb[bn]
            saved[bn] = (b.rotation_mode, b.rotation_quaternion.copy(), b.rotation_euler.copy())
            b.rotation_mode = 'XYZ'
            b.rotation_euler = Euler(rot, 'XYZ')
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    max_r = 0.0
    for o in bpy.data.objects:
        if o.type != 'MESH' or o.hide_render:
            continue
        eo = o.evaluated_get(dg)
        me = eo.to_mesh()
        nv = len(me.vertices)
        if nv:
            co = np.empty(nv * 3, np.float32)
            me.vertices.foreach_get('co', co)
            co = co.reshape(nv, 3)
            assert np.isfinite(co).all(), f"{tag}: NaN/Inf in {o.name} under pose!"
            mw = np.array(eo.matrix_world)
            Pw = co @ mw[:3, :3].T + mw[:3, 3]
            r = float(np.linalg.norm(Pw - np.array([0.0, 0.0, 0.9]), axis=1).max())
            max_r = max(max_r, r)
        eo.to_mesh_clear()
    for bn, (rm, rq, re_) in saved.items():
        b = pb[bn]
        b.rotation_mode = rm
        b.rotation_quaternion = rq
        b.rotation_euler = re_
    bpy.context.view_layer.update()
    assert max_r < 3.5, f"{tag}: exploded vertex under pose (max_r={max_r:.2f}m)!"
    print(f"[polish:{tag}] posed rig test PASS (max_r={max_r:.2f}m, 0 NaN/Inf)", flush=True)


def lift_floor_train(outfit_obj, z_blend_top=0.32, y_rear_min=0.06, tag=""):
    """C1-lift trailing rear coat/gown vertices that dip below actual shoe-sole Z so they kiss the floor cleanly."""
    me = outfit_obj.data
    mw = outfit_obj.matrix_world
    mwi = mw.inverted()
    vg = {g.index: g.name for g in outfit_obj.vertex_groups}
    pts = np.array([list(mw @ v.co) for v in me.vertices])

    # Measure true shoe-sole Z from Foot/Toe0 vertices near the foot footprint (|y| < 0.14)
    shoe_z_list = []
    foot_idxs = set()
    for v in me.vertices:
        if any(vg[g.group] in ('Bip001 L Foot', 'Bip001 R Foot', 'Bip001 L Toe0', 'Bip001 R Toe0') and g.weight > 0.3 for g in v.groups):
            foot_idxs.add(v.index)
            if abs(pts[v.index, 1]) < 0.14 and abs(pts[v.index, 0]) < 0.16:
                shoe_z_list.append(pts[v.index, 2])
    if not shoe_z_list:
        return False
    z_floor = float(min(shoe_z_list))
    # Rear coat/train candidates (not foot-weighted, or behind the heels y > y_rear_min)
    cand = [i for i in range(len(pts)) if (pts[i, 1] > y_rear_min or i not in foot_idxs) and pts[i, 2] < z_blend_top]
    if not cand:
        return False
    z_min = float(pts[cand, 2].min())
    if z_min >= z_floor - 0.002:
        print(f"[polish:{tag}] floor check OK (z_floor={z_floor:+.4f}, train z_min={z_min:+.4f})", flush=True)
        return False

    # Smooth C1 compression from [z_min, z_blend_top] -> [z_floor, z_blend_top]
    d_old = z_blend_top - z_min
    d_new = z_blend_top - z_floor
    a = d_old
    b = d_new - d_old  # negative -> monotonic as long as 2*d_new > d_old
    moved = 0
    for i in cand:
        # Smooth fade in Y across [y_rear_min - 0.04, y_rear_min + 0.04] if near feet
        wy = 1.0 if i not in foot_idxs else float(np.clip((pts[i, 1] - (y_rear_min - 0.02)) / 0.06, 0.0, 1.0))
        if wy <= 0.0:
            continue
        z_raw = pts[i, 2]
        u = (z_blend_top - z_raw) / d_old
        z_tgt = z_blend_top - (a * u + b * u * u) if (2.0 * d_new > d_old) else (z_blend_top - d_new * u)
        z_new = z_raw + wy * (z_tgt - z_raw)
        if z_new > z_raw + 1e-5:
            wp = Vector((pts[i, 0], pts[i, 1], z_new))
            me.vertices[i].co = mwi @ wp
            moved += 1
    me.update()
    print(f"[polish:{tag}] lifted {moved} trailing hem verts from z_min={z_min:+.4f} -> z_floor={z_floor:+.4f}", flush=True)
    return moved > 0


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


def render_turnaround_current(png):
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
    bpts = [o.matrix_world @ Vector(c) for o in bpy.data.objects if o.type == 'MESH' and not o.hide_render for c in o.bound_box]
    dist, tgt_z = 2.75, 0.94
    if bpts:
        x_ext = max(abs(p_.x) for p_ in bpts)
        y_ext = max(abs(p_.y) for p_ in bpts)
        z_min = min(p_.z for p_ in bpts)
        z_max = max(p_.z for p_ in bpts)
        h_span = z_max - z_min
        w_span = 2.0 * max(x_ext, y_ext)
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
        a = np.empty(im.size[0] * im.size[1] * 4, np.float32)
        im.pixels.foreach_get(a)
        tiles.append(a.reshape(im.size[1], im.size[0], 4))
        bpy.data.images.remove(im)
        os.remove(fp)
    s = pack_tiles(tiles)
    img = bpy.data.images.new('turnaround', s.shape[1], s.shape[0], alpha=True)
    img.pixels.foreach_set(s.ravel())
    img.filepath_raw = png
    img.file_format = 'PNG'
    img.save()
    bpy.data.images.remove(img)
    print(f"[polish] RENDERED {png}", flush=True)


for num, fn in FILES:
    path = os.path.join(BUILDS_DIR, fn)
    bpy.ops.wm.open_mainfile(filepath=path)
    rerender = False

    if num == "108":
        for o in bpy.data.objects:
            if o.type == 'MESH' and '| Outfit' in o.name:
                if lift_floor_train(o, z_blend_top=0.35, y_rear_min=0.08, tag="108"):
                    rerender = True

    if num == "111":
        # 1. Lift Harbinger Crown cleanly above Barbara's eyebrows & seat slightly closer to her hairline
        ha = bpy.data.objects.get("111 La Signora | Head Accessories")
        if ha is not None:
            me = ha.data
            mw = ha.matrix_world
            mwi = mw.inverted()
            shift = Vector((0.0, 0.022, 0.030))
            for v in me.vertices:
                v.co = mwi @ ((mw @ v.co) + shift)
            me.update()
            rerender = True
            print(f"[polish:111] lifted Harbinger Crown ({len(me.vertices)} verts) by (0, +22, +30) mm", flush=True)
        # 2. Level trailing rear silk train & crimson cape tips to shoe-sole floor level
        for o in bpy.data.objects:
            if o.type == 'MESH' and '| Outfit' in o.name:
                if lift_floor_train(o, z_blend_top=0.35, y_rear_min=0.08, tag="111"):
                    rerender = True

    dedup_and_purge(num)
    posed_rig_check(num)

    cam = bpy.data.objects.get("Camera")
    if cam is not None:
        cam.location = Vector((0.0, -2.75, 1.0))
        cam.rotation_euler = (Vector((0.0, 0.0, 0.94)) - cam.location).to_track_quat('-Z', 'Y').to_euler()
    bpy.ops.wm.save_as_mainfile(filepath=path, compress=True)
    size_mb = os.path.getsize(path) / (1024 * 1024)
    print(f"[polish:{num}] SAVED {fn} ({size_mb:.1f} MB)", flush=True)

    if rerender:
        render_turnaround_current(os.path.splitext(path)[0] + ".png")

print("[polish] ALL 7 POLISHED & VERIFIED!", flush=True)
