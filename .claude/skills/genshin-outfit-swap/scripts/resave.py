import bpy, sys
out = sys.argv[sys.argv.index('--') + 1]
miss = [i.name for i in bpy.data.images if i.source == 'FILE' and i.packed_file is None]
libs = [l.filepath for l in bpy.data.libraries]
bpy.ops.wm.save_as_mainfile(filepath=out, compress=True, relative_remap=False)
print('RESAVED', out, 'unpacked', miss, 'libraries', libs, 'objects', len(bpy.data.objects), 'images', len(bpy.data.images))
