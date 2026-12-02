"""Open the linked release lineup (run with --factory-startup): every library must resolve, every instance must
point at a non-missing collection, and the linked characters must have packed (non-missing) images."""
import bpy, os
libs = list(bpy.data.libraries)
bad_libs = [l.filepath for l in libs if not os.path.exists(bpy.path.abspath(l.filepath))]
miss = [i.name for coll in (bpy.data.collections, bpy.data.objects, bpy.data.meshes, bpy.data.materials, bpy.data.images)
        for i in coll if getattr(i, 'is_missing', False)]
inst = [o for o in bpy.data.objects if o.instance_type == 'COLLECTION']
empty_inst = [o.name for o in inst if o.instance_collection is None or not o.instance_collection.all_objects]
unpacked = [im.name for im in bpy.data.images if im.library and im.source == 'FILE' and not im.packed_file]
print('LIBS', len(libs), 'slashes ok', all('\\' not in l.filepath for l in libs), 'bad', bad_libs[:3], flush=True)
print('INSTANCES', len(inst), 'empty', empty_inst[:3], 'MISSING IDS', len(miss), miss[:5], flush=True)
print('LINKED IMAGES unpacked', len(unpacked), unpacked[:5], flush=True)
print('LINKED OK' if not bad_libs and not miss and not empty_inst and not unpacked and len(inst) == 128 else 'LINKED BAD',
      flush=True)
