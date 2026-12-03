import bpy, sys, os, glob, numpy as np
D = sys.argv[sys.argv.index('--') + 1]
def mask(p):
    im = bpy.data.images.load(p); w, h = im.size
    m = np.array(im.pixels[:], np.float32).reshape(h, w, 4)[..., 3] > 0.5
    bpy.data.images.remove(im); return m
ref = {v: mask(os.path.join(D, f'002_{v}.png')) for v in ('front', 'top')}
# hand direction in image space: from the reference mask, wrist side = where the mask is widest... use principal axis
rows = []
for f in sorted(glob.glob(os.path.join(D, '*_front.png'))):
    n = os.path.basename(f)[:3]
    sc = []
    for v in ('front', 'top'):
        m = mask(os.path.join(D, f'{n}_{v}.png')); r = ref[v]
        iou = (m & r).sum() / max((m | r).sum(), 1)
        # fingertip: farthest masked pixel from the image centre along the reference hand's principal direction
        ys, xs = np.nonzero(r); P = np.stack([xs, ys], 1).astype(float); mu = P.mean(0)
        u = np.linalg.svd(P - mu, full_matrices=False)[2][0]
        if (P - mu) @ u @ np.ones(len(P)) < 0: u = -u
        tip_r = ((P - mu) @ u).max()
        ys2, xs2 = np.nonzero(m)
        tip_m = ((np.stack([xs2, ys2], 1) - mu) @ u).max() if len(xs2) else 0
        sc += [round(float(iou), 3), round(float(tip_m - tip_r) * 0.2 / 300 * 1000, 1)]
    rows.append((n, *sc))
rows.sort(key=lambda r: r[1] + r[3])
print('SCORES n | front IoU, tip mm | top IoU, tip mm')
for r in rows: print('S', *r)
