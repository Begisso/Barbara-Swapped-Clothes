"""Save a self-contained copy of a .blend (all textures packed, compressed). usage: ... -- <out.blend>"""
import bpy, sys
OUT = sys.argv[sys.argv.index("--") + 1]
bpy.ops.file.pack_all()
left = [im.name for im in bpy.data.images if im.source == 'FILE' and not im.packed_file and im.users]
bpy.ops.wm.save_as_mainfile(filepath=OUT, compress=True, copy=True)
print("PACKED", OUT, "unpacked left:", left, flush=True)
