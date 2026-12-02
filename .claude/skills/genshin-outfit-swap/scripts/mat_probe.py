"""List mesh materials with their image textures (and which faces use them) in a staged file."""
import bpy
for o in bpy.data.objects:
    if o.type != 'MESH':
        continue
    cnt = {}
    for p in o.data.polygons:
        cnt[p.material_index] = cnt.get(p.material_index, 0) + 1
    for i, s in enumerate(o.material_slots):
        m = s.material
        if m is None:
            continue
        imgs = sorted({(n.name, n.image.name if n.image else None) for n in m.node_tree.nodes if n.type == 'TEX_IMAGE'}) \
            if m.node_tree else []
        print('MAT', o.name, i, m.name, 'faces', cnt.get(i, 0), imgs[:12], flush=True)
