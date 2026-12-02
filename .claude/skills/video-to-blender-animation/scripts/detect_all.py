"""Run RTMW wholebody (133 kpts) on frame ranges; keep up to 4 detections per frame.
usage: python -I detect_all.py out.npz dir1:start:end [dir2:start:end ...]  (one npz per job, suffix = dir name)"""
import sys, os, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'pylibs'))
import numpy as np
import cv2
from rtmlib import Wholebody

out_base = sys.argv[1]
jobs = sys.argv[2:]
model = Wholebody(mode='balanced', backend='onnxruntime', device='cpu')
for job in jobs:
    d, s, e = job.rsplit(':', 2)
    s, e = int(s), int(e)
    K = np.full((e - s + 1, 4, 133, 2), np.nan, dtype=np.float32)
    S = np.zeros((e - s + 1, 4, 133), dtype=np.float32)
    t0 = time.time()
    for i, f in enumerate(range(s, e + 1)):
        img = cv2.imread(os.path.join(d, 'f_%04d.jpg' % f))
        if img is None:
            continue
        kps, scores = model(img)
        if len(kps):
            order = np.argsort(-scores[:, :17].mean(axis=1))[:4]
            for j, k in enumerate(order):
                K[i, j] = kps[k]
                S[i, j] = scores[k]
        if i % 50 == 0:
            print(os.path.basename(d), f, "n=%d" % len(kps), "%.1fs" % (time.time() - t0), flush=True)
    out = out_base.replace('.npz', '_%s.npz' % os.path.basename(d))
    np.savez_compressed(out, K=K, S=S, start=s, end=e)
    print("SAVED", out, "%.1fs" % (time.time() - t0), flush=True)
