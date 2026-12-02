"""Build bodyfit3 reference R (+ hands) from ref3.json and the measuring pass; write profiles4.json; print outfit stats.
usage: python -I compute_ref3b.py"""
import sys, os, json, types, glob
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
for m in ('mathutils', 'mathutils.bvhtree'):
    sys.modules[m] = types.ModuleType(m)
sys.modules['mathutils'].Vector = None
sys.modules['mathutils.bvhtree'].BVHTree = None
import numpy as np
import bodyfit3 as bf3

pj = json.load(open(os.path.join(HERE, 'profiles3.json')))
ref = json.load(open(os.path.join(HERE, 'ref3.json')))
ents = []
for f in sorted(glob.glob(os.path.join(HERE, 'measure3', 'measure_*.json'))):
    ents += [e for e in json.load(open(f))['entries'] if 'fh0' in e]
print('entries', len(ents))
S = {c: bf3.median3(bf3.tab_np(t)) for c, t in ref['Sum']['fh'].items()}
Dd = {c: bf3.median3(bf3.tab_np(t)) for c, t in ref['Def']['fh'].items()}
girl = [e for e in ents if e.get('body_type') == 'Girl']
print('girl outfits', len(girl))
R, GP = {}, {}
for c in bf3.CHAINS:
    st = np.stack([bf3.median3(bf3.tab_np(e['fh0'][c])) for e in girl])
    with np.errstate(all='ignore'):
        import warnings
        warnings.simplefilter('ignore')
        gp = np.nanpercentile(st, 20, axis=0)
    gp = bf3.fill(gp)
    GP[c] = gp
    with np.errstate(all='ignore'):
        qs, qd = S[c] / gp, Dd[c] / gp
    oks = np.isfinite(qs) & (qs <= 1.12) & (qs >= 0.75)
    okd = np.isfinite(qd) & (qd <= 1.12) & (qd >= 0.75)
    cb = float(np.median(qs[oks])) if oks.sum() > 50 else 1.0
    r = np.where(oks, S[c], np.where(okd, Dd[c], gp * cb))
    R[c] = bf3.smooth(bf3.fill(r), 1)
    print(f'{c:6s} Sum ok {oks.mean():.2f} Def-fill {(~oks & okd).mean():.2f} prior-fill {(~oks & ~okd).mean():.2f} '
          f'Barbara/GirlP {cb:.3f}')
# hands: Summertime (bare hands)
hands = ref['Sum']['hands']
pj['v3'] = dict(R={c: t.tolist() for c, t in R.items()}, hands=hands)
json.dump(pj, open(os.path.join(HERE, 'profiles4.json'), 'w'))
print('SAVED profiles4.json')

# per outfit: how far is the body from Barbara (before fit)
print('\nname                       type  chain  valid  q05  q50  q95  >qmax')
rows = []
for e in sorted(ents, key=lambda e: e['name']):
    line = []
    for c in bf3.CHAINS:
        D = bf3.median3(bf3.tab_np(e['fh0'][c]))
        with np.errstate(all='ignore'):
            q = D / R[c]
        fin = np.isfinite(q)
        qm = bf3.QMAX[bf3.kind(c)]
        v = fin & (q >= bf3.QMIN) & (q <= qm)
        if v.sum() < 20:
            line.append(f'{c}: -')
            continue
        p = np.percentile(q[v], [5, 50, 95])
        line.append(f'{c}: {v.mean():.2f} {p[0]:.2f}/{p[1]:.2f}/{p[2]:.2f} hi{(fin & (q > qm)).mean():.2f}')
    print(f"{e['name'][:26]:26s} {str(e.get('body_type'))[:5]:5s} | " + ' | '.join(line[:3]) + ' | ' + line[3])
# Hands
print('\nhands (palm half-width / half-thickness mm, finger21 r mm):  Barbara',
      round(hands['Bip001 L Hand']['hw'] * 1000, 1), round(hands['Bip001 L Hand']['hn'] * 1000, 1),
      round(hands['Bip001 L Finger21']['r'] * 1000, 2))
for e in sorted(ents, key=lambda e: e['name']):
    h = e.get('hand0', {}).get('Bip001 L Hand')
    f = e.get('hand0', {}).get('Bip001 L Finger21')
    print(f"  {e['name'][:26]:26s} {str(e.get('body_type'))[:5]:5s}",
          (round(h['hw'] * 1000, 1), round(h['hn'] * 1000, 1), h['cnt']) if h else '-',
          round(f['r'] * 1000, 2) if f else '-')
