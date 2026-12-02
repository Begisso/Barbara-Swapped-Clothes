"""Body-type priors for bodyfit v2 from the measuring pass. Pure Python (Blender's python, no bpy).
usage: python compute_priors.py <profiles2.json> <out profiles3.json> <measure_0.json> [<measure_k.json> ...]"""
import json, sys, os
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import types as _t
sys.modules.setdefault('mathutils', _t.SimpleNamespace(Vector=None))   # bodyfit imports mathutils.Vector
import bodyfit2 as bf2

PIN, POUT, MEAS = sys.argv[1], sys.argv[2], sys.argv[3:]
pj = json.load(open(PIN))
R = {k: np.array(v, dtype=float) for k, v in pj['barbara_ref'].items()}
by = {}
for m in MEAS:
    for e in json.load(open(m))['entries']:
        if e.get('prof0') and e.get('body_type'):
            prof = {k: np.array([[np.nan if x is None else x for x in row] for row in v], dtype=float)
                    for k, v in e['prof0'].items()}
            by.setdefault(e['body_type'], []).append(prof)
# Barbara's own outfits hide parts of her body (sleeves over both forearms, a dress over the waist). Where the Girl
# body (low percentile over 46 Girl outfits, same skeleton) disagrees with her measured profile by > 10 %, the Girl
# body is the better estimate of Barbara's real body there.
qG = bf2.type_body_prior(by['Girl'], R)
for reg in list(R):
    if reg in qG:
        f = np.where(np.abs(qG[reg] - 1) > 0.10, qG[reg], 1.0)
        f = bf2.smooth_circ(f, 1)
        print(f'R fix {reg:20s} replaced bins {int((np.abs(qG[reg] - 1) > 0.10).sum()):3d}/{f.size} '
              f'median factor {np.median(f):.3f}')
        R[reg] = R[reg] * f
pj['barbara_ref'] = {k: v.tolist() for k, v in R.items()}
pri = {}
for T, profs in by.items():
    pri[T] = bf2.type_body_prior(profs, R)
    print(T, len(profs), {k.replace('Bip001 ', ''): round(float(np.median(v)), 2) for k, v in sorted(pri[T].items())})
pj['type_body_q'] = {T: {k: v.tolist() for k, v in d.items()} for T, d in pri.items()}
json.dump(pj, open(POUT, 'w'))
print('SAVED', POUT)
