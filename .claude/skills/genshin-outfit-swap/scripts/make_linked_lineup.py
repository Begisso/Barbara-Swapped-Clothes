"""Release lineup: a small .blend that LINKS every Barbara from 'Barbara Swaps/NNN Name.blend' (relative paths) and
places collection instances on a grid. No texture is duplicated; extract all release parts into one folder.
usage: blender52 -b "<root>/Barbara Swaps/002 Barbara (Summertime).blend" --python make_linked_lineup.py -- <root>"""
import bpy, sys, os
from mathutils import Vector

ROOT = sys.argv[sys.argv.index("--") + 1:][0]
SW = os.path.join(ROOT, 'Barbara Swaps')
OUT = os.path.join(ROOT, 'Barbara Outfit Lineup.blend')
COLS, DX, DY = 12, 1.0, 1.7
sc = bpy.context.scene

# keep the scene settings of a real swap file, drop its content
keep_cam = next((o for o in sc.objects if o.type == 'CAMERA'), None)
keep_light = next((o for o in sc.objects if o.type == 'LIGHT'), None)
for o in list(bpy.data.objects):
    if o not in (keep_cam, keep_light):
        bpy.data.objects.remove(o, do_unlink=True)
for c in list(bpy.data.collections):
    bpy.data.collections.remove(c)
for o in (keep_cam, keep_light):
    if o and o.name not in sc.collection.objects:
        sc.collection.objects.link(o)
bpy.data.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
# become the lineup file first: Blender refuses to link from the file that is currently open (002 is also linked),
# and relative library paths are then computed from the release root
bpy.ops.wm.save_as_mainfile(filepath=OUT, relative_remap=True, compress=True)

files = sorted(f for f in os.listdir(SW) if f.lower().endswith('.blend') and f[:3].isdigit())
inst_coll = bpy.data.collections.new('Barbara Lineup (linked from Barbara Swaps)')
lab_coll = bpy.data.collections.new('Labels (viewport only)')
sc.collection.children.link(inst_coll)
sc.collection.children.link(lab_coll)
n = 0
for i, f in enumerate(files):
    name = os.path.splitext(f)[0]
    path = os.path.join(SW, f)
    with bpy.data.libraries.load(path, link=True, relative=True) as (src, dst):
        dst.collections = [c for c in src.collections if c[:3].isdigit()]
    for coll in [c for c in dst.collections if c is not None]:
        r, cidx = divmod(n, COLS)
        x = (cidx - (COLS - 1) / 2) * DX
        y = r * DY
        e = bpy.data.objects.new(coll.name, None)
        e.instance_type = 'COLLECTION'
        e.instance_collection = coll
        e.location = (x, y, 0)
        inst_coll.objects.link(e)
        cu = bpy.data.curves.new(f'label {coll.name}', 'FONT')
        cu.body = coll.name
        cu.size = 0.055
        cu.align_x = 'CENTER'
        t = bpy.data.objects.new(f'Label {coll.name}', cu)
        t.location = (x, y - 0.42, 0.001)
        t.hide_render = True
        lab_coll.objects.link(t)
        n += 1
rows = (n + COLS - 1) // COLS
if keep_cam:
    tgt = Vector((0, (rows - 1) * DY / 2, 0.6))
    keep_cam.location = Vector((0, -6.0 - rows * 0.6, 3.2 + rows * 0.35))
    keep_cam.rotation_euler = (tgt - keep_cam.location).to_track_quat('-Z', 'Y').to_euler()
    keep_cam.data.lens = 35
    sc.camera = keep_cam
for lib in bpy.data.libraries:                      # portable on macOS/Linux too
    lib.filepath = lib.filepath.replace('\\', '/')
bpy.ops.wm.save_as_mainfile(filepath=OUT, relative_remap=True, compress=True)
print("LINKED", n, "->", OUT, [l.filepath for l in bpy.data.libraries][:3], flush=True)
