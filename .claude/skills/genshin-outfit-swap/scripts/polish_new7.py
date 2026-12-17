"""Final polish, image deduplication, and posed-rig verification for Barbara Swaps 101-107.

Applies:
  - 107 Vodyanitsa: removes the two floating cyan floral tattoo decal overlay islands
    (left shoulder 46v on Outfit 7, left thigh 29v on Outfit 6 — bare Barbara skin lies
    continuously underneath both) and gently lifts the right-front white flower (+1.1 cm Z,
    -0.5 cm X) so Barbara's right eyebrow/eyelash stays completely unobstructed.
  - All 7 blends (101-107): deduplicates identical packed images by MD5, removes unused
    orphan materials/images, runs an in-memory posed-rig deformation sanity check (then
    restores rest pose), and re-renders updated turnaround PNGs where geometry changed.

Usage:
  blender -b --factory-startup --python polish_new7.py -- <builds_dir>
"""
import bpy, bmesh, os, sys, hashlib, math
import numpy as np
from mathutils import Vector, Euler

argv = sys.argv[sys.argv.index("--") + 1:]
BUILDS_DIR = argv[0]

FILES = [
    ("101", "101 Anastasya.blend"),
    ("102", "102 Danica.blend"),
    ("103", "103 La Signora (Crimson Witch).blend"),
    ("104", "104 Rhinedottir.blend"),
    ("105", "105 Ronova.blend"),
    ("106", "106 Vesna.blend"),
    ("107", "107 Vodyanitsa.blend"),
]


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


def iter_gn_inputs(mod):
    if mod.type != 'NODES' or not mod.node_tree if hasattr(mod, 'node_tree') else False:
        return
    if mod.type != 'NODES' or not mod.node_group:
        return
    ins = mod.properties.inputs
    for it in mod.node_group.interface.items_tree:
        if it.item_type == 'SOCKET' and it.in_out == 'INPUT':
            inp = getattr(ins, it.identifier, None)
            if inp is not None:
                yield inp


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
    """Apply a test pose to core bones, evaluate depsgraph, check finite & sane bbox, then reset."""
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
    # Reset pose cleanly
    for bn, (rm, rq, re_) in saved.items():
        b = pb[bn]
        b.rotation_mode = rm
        b.rotation_quaternion = rq
        b.rotation_euler = re_
    bpy.context.view_layer.update()
    assert max_r < 3.5, f"{tag}: exploded vertex under pose (max_r={max_r:.2f}m)!"
    print(f"[polish:{tag}] posed rig test PASS (max_r={max_r:.2f}m, 0 NaN/Inf)", flush=True)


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

    if num == "107":
        # 1. Remove the 2 floating cyan floral tattoo decal overlay islands (bare Barbara skin is continuous underneath!)
        for on, target_n, z_lo, z_hi in [
            ("107 Vodyanitsa | Outfit 6", 29, 0.50, 0.76),  # left thigh tattoo decal
            ("107 Vodyanitsa | Outfit 7", 46, 1.15, 1.28),  # left shoulder tattoo decal
        ]:
            o = bpy.data.objects.get(on)
            if o is None:
                continue
            me = o.data
            drop_v = set()
            for comp in islands_of(me):
                if len(comp) != target_n:
                    continue
                pts = np.array([list(o.matrix_world @ me.vertices[i].co) for i in comp])
                if pts[:, 0].min() > 0.01 and pts[:, 2].min() >= z_lo and pts[:, 2].max() <= z_hi:
                    cset = set(comp)
                    mats = {o.material_slots[p.material_index].material.name
                            for p in me.polygons if p.vertices[0] in cset and o.material_slots[p.material_index].material}
                    if any("Body01 (Barbara skin)" in m for m in mats):
                        drop_v.update(comp)
            if drop_v:
                bm = bmesh.new()
                bm.from_mesh(me)
                bm.verts.ensure_lookup_table()
                bmesh.ops.delete(bm, geom=[bm.verts[i] for i in drop_v], context='VERTS')
                bm.to_mesh(me)
                bm.free()
                me.update()
                rerender = True
                print(f"[polish:107] {on}: removed {len(drop_v)} cyan tattoo decal overlay verts", flush=True)

        # 2. Lift right-front white flower slightly (+1.1 cm Z, -0.5 cm X) so Barbara's right eyebrow is unobstructed
        ha = bpy.data.objects.get("107 Vodyanitsa | Head Accessories")
        if ha is not None:
            me = ha.data
            mw = ha.matrix_world
            mwi = mw.inverted()
            # Find the front-right flower (83 verts at x in [-0.11, 0.0], y < -0.05) + any small flower-center gems within 2.5 cm
            comps = islands_of(me)
            flower_pts = None
            move_comps = []
            for comp in comps:
                pts = np.array([list(mw @ me.vertices[i].co) for i in comp])
                if 70 <= len(comp) <= 100 and pts[:, 0].mean() < -0.02 and pts[:, 1].mean() < -0.07 and pts[:, 2].min() < 1.362:
                    flower_pts = pts
                    move_comps.append(comp)
            if flower_pts is not None:
                fctr = flower_pts.mean(0)
                for comp in comps:
                    if comp in move_comps or len(comp) > 35:
                        continue
                    pts = np.array([list(mw @ me.vertices[i].co) for i in comp])
                    if np.linalg.norm(pts.mean(0) - fctr) < 0.045:
                        move_comps.append(comp)
                shift = Vector((-0.005, 0.0, 0.011))
                moved_n = 0
                for comp in move_comps:
                    for vi in comp:
                        wp = mw @ me.vertices[vi].co
                        me.vertices[vi].co = mwi @ (wp + shift)
                        moved_n += 1
                me.update()
                rerender = True
                print(f"[polish:107] lifted right-front flower ({len(move_comps)} islands, {moved_n} verts) by (-5, 0, +11) mm", flush=True)

    dedup_and_purge(num)
    posed_rig_check(num)

    # Save cleaned .blend (keep camera on front view!)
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
