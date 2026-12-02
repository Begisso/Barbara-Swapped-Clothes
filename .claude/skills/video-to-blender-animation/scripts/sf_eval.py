"""Evaluate silhouette-fit results over the whole sequence: per-frame IoU / outline error against the video mask
(mask trimmed to 28 px around the model, as in the fitter) and frame-to-frame jitter of projected landmarks,
for the raw fit vs. a 3-tap temporal blend.  usage: python -I sf_eval.py chunk1.npz chunk2.npz ..."""
import sys, os
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, 'pylibs'))
import numpy as np, cv2
import silcore as C
W, H = 960, 540
m = C.Model(os.path.join(HERE, 'kp', 'lbs.npz'))
MWS = [os.path.join(HERE, 'kp', 'masks_win_%d.npz' % a) for a in (1, 106, 211)]
if all(os.path.exists(p) for p in MWS):
    WIN = np.load(os.path.join(HERE, 'kp', 'win.npy'))
    MASKS = np.zeros((m.N, H, W), np.uint8)
    for p in MWS:
        d = np.load(p); MASKS[int(d['start']) - 1:int(d['end'])] = d['M']
else:
    WIN = np.tile([0.0, 0.0, 0.5], (m.N, 1))
    MASKS = np.load(os.path.join(HERE, 'kp', 'masks.npz'))['M']
N = m.N
B = m.BASIS.copy()
have = np.zeros(N, bool)
for p in sys.argv[1:]:
    d = np.load(p)
    F0 = int(d['F0'])
    B[F0 - 1:F0 - 1 + len(d['BASIS'])] = d['BASIS']
    have[F0 - 1:F0 - 1 + len(d['BASIS'])] = True
print("fitted frames", have.sum(), "/", N)
CUTS = (47,)


def blend3(Bm):
    out = Bm.copy()
    segs = [(1, 46), (47, N)]
    from silcore import rlog, qexp
    for s, e in segs:
        for f in range(s, e + 1):
            a, b, c = max(f - 1, s), f, min(f + 1, e)
            for bi in range(len(m.names)):
                R = Bm[b - 1, bi][:3, :3]
                # average rotations in the tangent space of the centre frame
                w = 0.25 * rlog(R.T @ Bm[a - 1, bi][:3, :3]) + 0.25 * rlog(R.T @ Bm[c - 1, bi][:3, :3])
                out[f - 1, bi][:3, :3] = R @ qexp(w)
                out[f - 1, bi][:3, 3] = 0.25 * Bm[a - 1, bi][:3, 3] + 0.5 * Bm[b - 1, bi][:3, 3] + 0.25 * Bm[c - 1, bi][:3, 3]
    return out


def raster(uv, front):
    img = np.zeros((H, W), np.uint8)
    tri = m.T[front[m.T].all(1)]
    pts = np.round(uv[tri] * 4).astype(np.int32)
    mn, mx = pts.min(1), pts.max(1)
    ok = (mx[:, 0] >= 0) & (mn[:, 0] < W * 4) & (mx[:, 1] >= 0) & (mn[:, 1] < H * 4)
    for t in pts[ok]:
        cv2.fillConvexPoly(img, t, 255, cv2.LINE_8, 2)
    return img


TRACK = ['Bip001 Head', 'Bip001 L Hand', 'Bip001 R Hand', '+HairS L F03', '+HairS R F03', 'Bip001 L Foot', 'Bip001 R Foot']
TI = [m.idx[n] for n in TRACK]


def evaluate(Bm, label):
    ious, tracks = [], []
    for f in range(1, N + 1):
        G = m.fk(Bm[f - 1])
        cam = C.Camera(m, f, W, H)
        # tips of tracked bones (full-frame 960x540 pixels, so jitter is comparable across shots)
        tips = np.array([G[b] @ np.array([0, m.length[b], 0, 1.0]) for b in TI])[:, :3]
        tracks.append(cam.project(tips)[0])
        if f % 2 and label != 'prior-skip':
            camw = C.Camera(m, f, W, H, win=tuple(WIN[f - 1]))
            uv, Pc, z = camw.project(m.skin(G))
            S = raster(uv, -Pc[:, 2] > 0.05)
            vm = (MASKS[f - 1] > 127).astype(np.uint8)
            n, lab = cv2.connectedComponents(vm)
            near = cv2.dilate(S, np.ones((57, 57), np.uint8)) > 0
            keep = np.zeros(n, bool); keep[np.unique(lab[near & (vm > 0)])] = True; keep[0] = False
            vm = keep[lab] & near
            ious.append((f, ((S > 0) & vm).sum() / max(((S > 0) | vm).sum(), 1)))
    tracks = np.array(tracks)                  # (N, k, 2) pixels
    acc = np.zeros(len(TRACK)); cnt = 0
    jit = []
    for s, e in ((1, 46), (47, N)):
        seg = tracks[s - 1:e]
        a2 = seg[2:] - 2 * seg[1:-1] + seg[:-2]
        jit.append(np.linalg.norm(a2, axis=2))
    jit = np.concatenate(jit)
    ious = np.array(ious)
    print("%-8s IoU mean %.3f median %.3f  p10 %.3f | jitter px (2nd diff, median/p95) %s" % (
        label, ious[:, 1].mean(), np.median(ious[:, 1]), np.percentile(ious[:, 1], 10),
        '  '.join('%s %.1f/%.1f' % (n.split()[-1] if n.startswith('Bip') else n[-6:], np.median(jit[:, i]), np.percentile(jit[:, i], 95))
                  for i, n in enumerate(TRACK))), flush=True)
    return ious


i0 = evaluate(m.BASIS, 'before')
i1 = evaluate(B, 'raw fit')
i2 = evaluate(blend3(B), 'blend3')
worst = i1[np.argsort(i1[:, 1])[:12]]
print("worst raw-fit frames:", ' '.join('f%d:%.2f' % (f, v) for f, v in worst))
np.savez(os.path.join(HERE, 'kp', 'sf_eval.npz'), before=i0, raw=i1, blend=i2)
