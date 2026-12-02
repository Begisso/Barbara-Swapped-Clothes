"""Finite-difference check of the analytic skinning Jacobian + label-map sanity check."""
import sys, os
HERE = os.path.dirname(os.path.abspath(__file__))
sys.argv = [sys.argv[0], '100', '100', os.path.join(HERE, 'kp', 'chk.npz')]
sys.path.insert(0, HERE)
import numpy as np
import silfit as S
m = S.m
basis = m.BASIS[99].copy()
G = m.fk(basis)
rng = np.random.default_rng(0)
vi = rng.choice(len(m.V), 400, replace=False)
P0 = m.skin(G)[vi]
active = np.ones(len(S.GROUPS), bool)
Ja = S.dP_dtheta(G, active, vi=vi, X=m.skin_parts(G, vi))
eps = 1e-5
worst = 0
for k in range(S.NP):
    x = np.zeros(S.NP); x[k] = eps
    P1 = m.skin(m.fk(S.apply_step(basis, G, x, active)))[vi]
    Jn = (P1 - P0) / eps
    err = np.abs(Jn - Ja[:, :, k]).max(); scale = np.abs(Jn).max() + 1e-9
    worst = max(worst, err / scale if scale > 1e-6 else 0)
    if err / scale > 1e-3 and scale > 1e-6:
        print("col", k, "rel err", err / scale)
print("worst relative jacobian error", worst, "NP", S.NP)
# label map sanity
img = np.zeros((S.H, S.W), bool); img[100, 200] = True; img[300, 700] = True
d, ny, nx = S.nearest_map(img)
print("nearest of (210,105):", (nx[105, 210], ny[105, 210]), "nearest of (690,320):", (nx[320, 690], ny[320, 690]))
