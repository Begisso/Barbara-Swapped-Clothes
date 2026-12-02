import sys, os, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'pylibs'))
import numpy as np
import cv2
from rtmlib import Wholebody, draw_skeleton

frames = sys.argv[1:-1]
out = sys.argv[-1]
t = time.time()
model = Wholebody(mode='balanced', backend='onnxruntime', device='cpu')
print("MODEL LOADED %.1fs" % (time.time() - t), flush=True)
tiles = []
for p in frames:
    img = cv2.imread(p)
    t = time.time()
    kps, scores = model(img)
    dt = time.time() - t
    print("FRAME", os.path.basename(os.path.dirname(p)), os.path.basename(p), "people", len(kps), "time %.2fs" % dt,
          "mean body score %.2f" % (float(scores[0][:17].mean()) if len(kps) else -1), flush=True)
    vis = draw_skeleton(img.copy(), kps, scores, kpt_thr=0.3)
    vis = cv2.resize(vis, (960, 540))
    tiles.append(vis)
while len(tiles) % 2:
    tiles.append(np.zeros_like(tiles[0]))
rows = [np.concatenate(tiles[i:i + 2], axis=1) for i in range(0, len(tiles), 2)]
cv2.imwrite(out, np.concatenate(rows, axis=0))
print("SAVED", out)
