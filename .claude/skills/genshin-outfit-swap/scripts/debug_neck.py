"""List skin pieces near the neck in a staged file: head-dominance, neck weights, distance to the face seam."""
import bpy, sys
from collections import Counter
from mathutils.kdtree import KDTree
bpy.context.view_layer.update()
arm = [o for o in bpy.data.objects if o.type == 'ARMATURE'][0]
HEAD = 'Bip001 Head'
hz = (arm.matrix_world @ arm.data.bones[HEAD].head_local).z
nz = (arm.matrix_world @ arm.data.bones['Bip001 Neck'].head_local).z
head_bones = {HEAD} | {b.name for b in arm.data.bones[HEAD].children_recursive}
face = [o for o in bpy.data.objects if o.type == 'MESH' and o.name.startswith('Face')][0]
fme = face.data
ec = Counter(ek for poly in fme.polygons for ek in poly.edge_keys)
pts = [face.matrix_world @ fme.vertices[v].co for ek, c in ec.items() if c == 1 for v in ek]
pts = [q for q in pts if q.z < hz + 0.035]
print(f"head joint {hz:.3f} neck joint {nz:.3f} face seam pts {len(pts)} z {min(q.z for q in pts):.3f}..{max(q.z for q in pts):.3f}", flush=True)
kd = KDTree(len(pts))
for i, q in enumerate(pts):
    kd.insert(q, i)
kd.balance()
for o in [x for x in bpy.data.objects if x.type == 'MESH' and not x.name.startswith(('Face', 'EyeStar'))]:
    me = o.data
    vg = {g.index: g.name for g in o.vertex_groups}
    skin = {i for i, s in enumerate(o.material_slots) if s.material and s.material.name.endswith(' Body')}
    vmat = [0] * len(me.vertices)
    for poly in me.polygons:
        for vi in poly.vertices:
            vmat[vi] = poly.material_index
    par = list(range(len(me.vertices)))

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
    for i in range(len(me.vertices)):
        comps.setdefault(find(i), []).append(i)
    mw = o.matrix_world
    for comp in comps.values():
        ws = [mw @ me.vertices[i].co for i in comp]
        zmin, zmax = min(w.z for w in ws), max(w.z for w in ws)
        if zmax < nz - 0.02 or zmin > hz + 0.05:
            continue
        if sum(1 for i in comp if vmat[i] in skin) < len(comp) / 2:
            continue
        dom = Counter()
        neckw = 0
        for i in comp:
            gs = [(vg[g.group], g.weight) for g in me.vertices[i].groups]
            if gs:
                dom[max(gs, key=lambda t: t[1])[0]] += 1
            neckw += sum(w for n, w in gs if n == 'Bip001 Neck')
        hf = sum(c for n, c in dom.items() if n in head_bones) / len(comp)
        dseam = min(kd.find(w)[2] for w in ws)
        cx = sum(w.x for w in ws) / len(ws)
        print(f"  {o.name} n={len(comp)} z={zmin:.3f}..{zmax:.3f} cx={cx:+.3f} headfrac={hf:.2f} neckW={neckw:.1f} seam_dist={dseam*1000:.1f}mm dom={dom.most_common(2)}", flush=True)
