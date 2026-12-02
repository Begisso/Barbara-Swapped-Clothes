"""Per staged GI-Assets character: body type, armature (all bones: head/tail/roll-matrix/parent, rest pose, world)
and per vertex group weight sum + weighted centroid + spread (all meshes except Face/EyeStar). One JSON per model.
usage: blender -b --factory-startup --python ref_tables.py -- <out_dir> <stage1.blend> [<stage2.blend> ...]"""
import bpy, sys, os, json, re
import numpy as np

argv = sys.argv[sys.argv.index('--') + 1:]
OUTD, BLENDS = argv[0], argv[1:]
os.makedirs(OUTD, exist_ok=True)
for path in BLENDS:
    bpy.ops.wm.open_mainfile(filepath=path)
    arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
    m = re.search(r'Avatar_(Girl|Lady|Boy|Male|Loli)', arm.name)
    btype = m.group(1) if m else None
    aw = np.array(arm.matrix_world)
    bones = {}
    for b in arm.data.bones:
        h = aw[:3, :3] @ np.array(b.head_local) + aw[:3, 3]
        t = aw[:3, :3] @ np.array(b.tail_local) + aw[:3, 3]
        M = aw[:3, :3] @ np.array(b.matrix_local)[:3, :3]
        bones[b.name] = dict(head=h.tolist(), tail=t.tolist(), mat=M.tolist(),
                             parent=b.parent.name if b.parent else None)
    acc = {}
    for o in bpy.data.objects:
        if o.type != 'MESH' or o.name in ('Face', 'EyeStar') or not o.vertex_groups:
            continue
        mw = np.array(o.matrix_world)
        V = np.array([v.co for v in o.data.vertices]) @ mw[:3, :3].T + mw[:3, 3]
        names = [g.name for g in o.vertex_groups]
        for v in o.data.vertices:
            for ge in v.groups:
                if ge.weight <= 0:
                    continue
                a = acc.setdefault(names[ge.group], [0.0, np.zeros(3), np.zeros(3)])
                a[0] += ge.weight
                a[1] += ge.weight * V[v.index]
                a[2] += ge.weight * V[v.index] ** 2
    groups = {}
    for n, (w, s, s2) in acc.items():
        c = s / w
        var = np.maximum(s2 / w - c ** 2, 0)
        groups[n] = dict(w=w, c=c.tolist(), sd=np.sqrt(var).tolist())
    name = os.path.splitext(os.path.basename(path))[0]
    json.dump(dict(name=name, armature=arm.name, type=btype, bones=bones, groups=groups),
              open(os.path.join(OUTD, name + '.json'), 'w'))
    print('REF', name, btype, len(bones), len(groups), flush=True)
