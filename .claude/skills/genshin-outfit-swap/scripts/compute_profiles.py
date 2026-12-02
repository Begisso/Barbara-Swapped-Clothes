"""Measure body profiles per body type from the (unfitted) lineup. usage:
blender52 -b "Barbara Outfit Lineup.blend" --python compute_profiles.py -- <jobs.json> <out_profiles.json>"""
import bpy, sys, os, json, re
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bodyfit as bf

argv = sys.argv[sys.argv.index("--") + 1:]
JOBS, OUT = argv[0], argv[1]
TYPE_RE = re.compile(r'_(Girl|Lady|Boy|Male|Loli)_')


def body_type(job):
    st = job['out'] + '.status.json'
    names = []
    if os.path.exists(st):
        names = json.load(open(st)).get('material_data', {}).get('orig_mats', [])
    for f in os.listdir(job['dir']):
        if f.lower().endswith('.fbx'):
            names.append(f)
    for n in names:
        m = TYPE_RE.search(n)
        if m:
            return m.group(1)
    return None


jobs = json.load(open(JOBS))
types = {j['display']: body_type(j) for j in jobs}
bpy.context.view_layer.update()
bsum = bpy.data.objects['Avatar_Girl_Catalyst_BarbaraCostumeSummertime']
loc0 = np.array(bsum.location)
BJ = {b.name: tuple(float(x) for x in (np.array(bsum.matrix_world @ b.head_local) - loc0)) for b in bsum.data.bones}
parents = {b.name: (b.parent.name if b.parent else None) for b in bsum.data.bones}
SEG = bf.segments(BJ)
F = bf.frames(SEG)
per = []
counts = {}
for coll in bpy.data.collections:
    if not coll.name[:3].isdigit() or 'Barbara (' in coll.name:
        continue
    disp = coll.name[4:]
    T = types.get(disp)
    if T is None:
        continue
    rig = next((o for o in coll.objects if o.type == 'ARMATURE'), None)
    outfit = [o for o in coll.objects if o.type == 'MESH' and '| Outfit' in o.name]
    if rig is None or not outfit:
        continue
    for o in rig.data.bones:
        parents.setdefault(o.name, o.parent.name if o.parent else None)
    smp = bf.outfit_samples(outfit, np.array(rig.location), None, SEG, F, parents)
    per.append((T, bf.outfit_profile(smp)))
    counts[T] = counts.get(T, 0) + 1
prof = bf.type_profiles(per)
json.dump({'types': types, 'counts': counts, 'BJ': BJ,
           'profiles': {T: {k: v.tolist() for k, v in d.items()} for T, d in prof.items()}}, open(OUT, 'w'))
print("COUNTS", counts, flush=True)
for T in ('Lady', 'Male', 'Boy', 'Loli'):
    if T in prof:
        for reg in ('Bip001 Spine2', 'Bip001 Pelvis', 'Bip001 L Thigh', 'Bip001 L UpperArm'):
            if reg in prof[T] and reg in prof['Girl']:
                ratio = prof['Girl'][reg] / np.maximum(prof[T][reg], 1e-4)
                print(f"RATIO {T:5s} {reg:18s} median {np.median(ratio):.2f} min {ratio.min():.2f} max {ratio.max():.2f}", flush=True)
print("SAVED", OUT, flush=True)
