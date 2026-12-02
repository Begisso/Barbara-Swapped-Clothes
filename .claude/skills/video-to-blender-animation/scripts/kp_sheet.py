"""Auto-crop frames around the detected person and draw the skeleton. usage: python -I kp_sheet.py kp.npz frames_dir out.jpg f1 f2 ..."""
import sys, os
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'pylibs'))
import numpy as np
import cv2
from rtmlib import draw_skeleton
d = np.load(sys.argv[1])
K, S, start = d['K'], d['S'], int(d['start'])
fdir, out = sys.argv[2], sys.argv[3]
frames = [int(x) for x in sys.argv[4:]]
tiles = []
for f in frames:
    img = cv2.imread(os.path.join(fdir, 'f_%04d.jpg' % f))
    i = f - start
    k = K[i, 0]
    s = S[i, 0]
    if not np.isnan(k[0, 0]):
        img = draw_skeleton(img, k[None], s[None], kpt_thr=0.35)
        m = s[:23] > 0.3
        pts = k[:23][m] if m.sum() > 3 else k[:23]
        cx, cy = np.median(pts[:, 0]), np.median(pts[:, 1])
    else:
        cx, cy = 960, 540
    hw, hh = 260, 300
    x0 = int(np.clip(cx - hw, 0, 1920 - 2 * hw)); y0 = int(np.clip(cy - hh, 0, 1080 - 2 * hh))
    crop = img[y0:y0 + 2 * hh, x0:x0 + 2 * hw].copy()
    cv2.putText(crop, '%d  s=%.2f' % (f, float(s[:17].mean())), (8, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 0, 255), 2)
    tiles.append(cv2.resize(crop, (260, 300)))
cols = 7
while len(tiles) % cols:
    tiles.append(np.zeros_like(tiles[0]))
rows = [np.concatenate(tiles[i:i + cols], 1) for i in range(0, len(tiles), cols)]
cv2.imwrite(out, np.concatenate(rows, 0))
print("SAVED", out)
