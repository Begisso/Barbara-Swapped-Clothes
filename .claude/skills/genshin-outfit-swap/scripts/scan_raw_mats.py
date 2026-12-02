"""List face-used materials that are not HoYoverse toon materials, for every staged .blend."""
import bpy, os, sys, glob, collections
D = sys.argv[sys.argv.index('--') + 1]
for f in sorted(glob.glob(os.path.join(D, '*.blend'))):
    bpy.ops.wm.open_mainfile(filepath=f)
    out = collections.Counter()
    for o in bpy.data.objects:
        if o.type != 'MESH' or not o.material_slots: continue
        cnt = collections.Counter(p.material_index for p in o.data.polygons)
        for i, s in enumerate(o.material_slots):
            m = s.material
            if m and cnt.get(i) and not m.name.startswith('HoYoverse - '):
                out[(o.name[:40], m.name)] += cnt[i]
    if out:
        print('RAW', os.path.basename(f), dict(out), flush=True)
print('SCAN DONE', flush=True)
