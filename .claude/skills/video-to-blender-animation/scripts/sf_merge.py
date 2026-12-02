"""Merge silfit chunks -> one per-frame pose file.
1) frames whose fit failed (no usable mask / IoU below threshold) are bridged from the nearest good fitted frames
   on both sides, carried along by the prior's own motion and cross-faded (no frozen poses, no pops);
2) optional light temporal blend (0.25, 0.5, 0.25) inside each shot (never across the cut).
usage: python -I sf_merge.py out.npz [--minq 0.5] [--noblend] chunk.npz ..."""
import sys, os
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, 'pylibs'))
import numpy as np
import silcore as C
args = sys.argv[1:]
OUT = args[0]
MINQ = float(args[args.index('--minq') + 1]) if '--minq' in args else 0.5
BLEND = '--noblend' not in args
files = [a for a in args[1:] if a.endswith('.npz')]
m = C.Model(os.path.join(HERE, 'kp', 'lbs.npz'))
N, nb = m.N, len(m.names)
P = m.BASIS
B = P.copy()
q = np.zeros(N)
for p in files:
    d = np.load(p)
    F0 = int(d['F0'])
    B[F0 - 1:F0 - 1 + len(d['BASIS'])] = d['BASIS']
    for row in d['log']:
        f = int(row[0])
        q[f - 1] = row[2]
        if len(row) > 8 and row[8] > 0 and row[7] >= 9 and 0 <= row[5] < 6.0 * row[9] / 0.5:
            q[f - 1] = MINQ          # keypoints-only fit with enough confident body keypoints: trust it
good = q >= MINQ
SEGS = [(1, 46), (47, N)]


def carry(Bsrc, fs, f):
    """pose at f = fitted pose at fs carried by the prior's motion fs -> f"""
    out = Bsrc[fs - 1].copy()
    for b in range(nb):
        out[b][:3, :3] = Bsrc[fs - 1, b][:3, :3] @ (P[fs - 1, b][:3, :3].T @ P[f - 1, b][:3, :3])
        out[b][:3, 3] = Bsrc[fs - 1, b][:3, 3] + (P[f - 1, b][:3, 3] - P[fs - 1, b][:3, 3])
    return out


def mix(A, Bm, w):
    out = A.copy()
    for b in range(nb):
        out[b][:3, :3] = A[b][:3, :3] @ C.qexp(w * C.rlog(A[b][:3, :3].T @ Bm[b][:3, :3]))
        out[b][:3, 3] = (1 - w) * A[b][:3, 3] + w * Bm[b][:3, 3]
    return out


R = B.copy()
filled = []
for s, e in SEGS:
    f = s
    while f <= e:
        if good[f - 1]:
            f += 1
            continue
        g0 = f
        while f <= e and not good[f - 1]:
            f += 1
        g1 = f - 1                                 # bad run g0..g1
        a = g0 - 1 if g0 - 1 >= s else None        # good frame before
        b = g1 + 1 if g1 + 1 <= e else None        # good frame after
        for t in range(g0, g1 + 1):
            if a is not None and b is not None:
                w = (t - a) / float(b - a)
                w = w * w * (3 - 2 * w)
                R[t - 1] = mix(carry(B, a, t), carry(B, b, t), w)
            elif a is not None:
                R[t - 1] = carry(B, a, t)
            elif b is not None:
                R[t - 1] = carry(B, b, t)
        filled.append((g0, g1))
print("bridged runs:", ' '.join('%d-%d' % r if r[0] != r[1] else '%d' % r[0] for r in filled))
print("good frames %d / %d (minq %.2f)" % (good.sum(), N, MINQ))
if BLEND:
    Rb = R.copy()
    for s, e in SEGS:
        for f in range(s, e + 1):
            a, c = max(f - 1, s), min(f + 1, e)
            for b in range(nb):
                Rc = R[f - 1, b][:3, :3]
                w = 0.25 * C.rlog(Rc.T @ R[a - 1, b][:3, :3]) + 0.25 * C.rlog(Rc.T @ R[c - 1, b][:3, :3])
                Rb[f - 1, b][:3, :3] = Rc @ C.qexp(w)
                Rb[f - 1, b][:3, 3] = 0.25 * R[a - 1, b][:3, 3] + 0.5 * R[f - 1, b][:3, 3] + 0.25 * R[c - 1, b][:3, 3]
    R = Rb
np.savez_compressed(OUT, BASIS=R, F0=1, F1=N, names=np.array(m.names), quality=q, good=good,
                    log=np.array([(f, 0, q[f - 1], 0, 0, 0, 0) for f in range(1, N + 1)]))
print("MERGED", OUT)
