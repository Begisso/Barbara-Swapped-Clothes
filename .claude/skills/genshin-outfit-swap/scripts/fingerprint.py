"""Fingerprint of a .blend's content: packed file bytes, mesh geometry, object/material/image names (for before/after checks)."""
import bpy, sys, hashlib, json
h = {}
for i in bpy.data.images:
    if i.packed_file:
        h['img:' + i.name] = hashlib.md5(bytes(i.packed_file.data)).hexdigest()
for m in bpy.data.meshes:
    import numpy as np
    co = np.empty(len(m.vertices) * 3, np.float32); m.vertices.foreach_get('co', co)
    h['mesh:' + m.name] = hashlib.md5(co.tobytes()).hexdigest() + f'/{len(m.polygons)}'
h['objects'] = sorted(o.name for o in bpy.data.objects)
h['materials'] = sorted(m.name for m in bpy.data.materials)
h['actions'] = sorted(a.name for a in bpy.data.actions)
open(sys.argv[sys.argv.index('--') + 1], 'w').write(json.dumps(h, sort_keys=True))
