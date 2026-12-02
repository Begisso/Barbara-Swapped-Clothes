"""bodyfit4 target R: Barbara Summertime where it is body (within 10 % of the Girl median), else her Default, else the
Girl median (her sleeves hide her arms). Mirror-averaged. Writes profiles6.json. usage: python -I compute_ref4b.py"""
import sys, os, json, types, glob, warnings
warnings.simplefilter('ignore')
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
for m in ('mathutils', 'mathutils.bvhtree'):
    sys.modules[m] = types.ModuleType(m)
sys.modules['mathutils'].Vector = None
sys.modules['mathutils.bvhtree'].BVHTree = None
import numpy as np
import bodyfit3 as bf3
import bodyfit4 as bf4

pj = json.load(open(os.path.join(HERE, 'profiles5.json')))
ref = json.load(open(os.path.join(HERE, 'ref4.json')))
ents = []
for f in sorted(glob.glob(os.path.join(HERE, 'measure4', 'measure_*.json'))):
    ents += [e for e in json.load(open(f))['entries'] if 'fh4' in e]
girl = [e for e in ents if e.get('body_type') == 'Girl' and e.get('exact_body')]
print('entries', len(ents), 'exact girl', len(girl))
R = {}
for c in bf3.CHAINS:
    S = bf3.median3(bf3.tab_np(ref['Sum']['fh'][c]))
    D = bf3.median3(bf3.tab_np(ref['Def']['fh'][c]))
    G = bf3.fill(np.nanmedian(np.stack([bf3.median3(bf3.tab_np(e['fh4'][c])) for e in girl]), 0))
    with np.errstate(all='ignore'):
        okS = np.isfinite(S) & (np.abs(S / G - 1) <= 0.10)
        okD = np.isfinite(D) & (np.abs(D / G - 1) <= 0.10)
    r = np.where(okS, S, np.where(okD, D, G))
    R[c] = bf3.smooth(bf3.fill(r), 1)
    print(f'{c:6s} Summertime {okS.mean():.2f}  Default {(~okS & okD).mean():.2f}  Girl median {(~okS & ~okD).mean():.2f}')
R = bf4.symmetric_ref(R)
pj['v4'] = dict(zc=ref['zc'], off=ref.get('off'), R={c: t.tolist() for c, t in R.items()}, hands=ref['Sum']['hands'])
json.dump(pj, open(os.path.join(HERE, 'profiles6.json'), 'w'))
print('SAVED profiles6.json')
# preview: how far every outfit is from Barbara before the fit (large-scale), worst first
rows = []
for e in ents:
    D = {c: bf3.tab_np(e['fh4'][c]) for c in bf3.CHAINS}
    dev = {c: bf4.deviation(D[c], R[c], c) for c in bf3.CHAINS}
    _, st = bf4.plans(D, R)
    rows.append((max((v[0] for v in dev.values() if v), default=0), e['name'], dev, st))
rows.sort(reverse=True)
for w, n, dev, st in rows[:25]:
    print(f'{n[:26]:26s} {w:.3f} ' + ' '.join(f'{c}:{v[0] if v else None}' for c, v in dev.items()) + f' | {st}')
