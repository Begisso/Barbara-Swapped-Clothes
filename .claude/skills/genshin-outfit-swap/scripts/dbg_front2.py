import sys, os, json, types, glob
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
for m in ('mathutils', 'mathutils.bvhtree'): sys.modules[m] = types.ModuleType(m)
sys.modules['mathutils'].Vector = None; sys.modules['mathutils.bvhtree'].BVHTree = None
import numpy as np, bodyfit3 as bf3
pj = json.load(open(os.path.join(HERE, 'profiles4.json')))
ref = json.load(open(os.path.join(HERE, 'ref3.json')))
R = np.array(pj['v3']['R']['torso'])
S = bf3.tab_np(ref['Sum']['fh']['torso']); Dd = bf3.tab_np(ref['Def']['fh']['torso'])
ents = {}
for f in sorted(glob.glob(os.path.join(HERE, 'measure3', 'measure_*.json'))):
    for e in json.load(open(f))['entries']:
        if 'fh0' in e: ents[e['display']] = e
names = sys.argv[1].split(',')
girl = [bf3.tab_np(e['fh0']['torso']) for e in ents.values() if e.get('body_type') == 'Girl']
med = np.nanmedian(np.stack(girl), 0)
for i in (36, 40, 42, 44):
    print('row', i, 'angles -100..100 step 10 (0 = front)')
    js = [int(round((np.deg2rad(a) + np.pi) / (2 * np.pi) * 72 - 0.5)) % 72 for a in range(-100, 101, 10)]
    for nm, T in [('R', R), ('Sum', S), ('Def', Dd), ('GirlMed', med)] + [(n, bf3.tab_np(ents[n]['fh0']['torso'])) for n in names]:
        print(f'  {nm[:8]:8s}', ' '.join(f'{T[i, j]*100:5.1f}' if np.isfinite(T[i, j]) else '  nan' for j in js))
