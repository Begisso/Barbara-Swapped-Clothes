"""video | overlay(A) | overlay(B) rows.  usage: python -I compose_cmp.py video_dir rdirA rdirB out.jpg w h f1 f2 ... [--crop cx,cy,cw,ch]"""
import sys, os
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'pylibs'))
import numpy as np
import cv2
args = sys.argv[1:]
crop = None
if '--crop' in args:
    i = args.index('--crop'); crop = [int(v) for v in args[i + 1].split(',')]; args = args[:i] + args[i + 2:]
vdir, ra, rb, out, w, h = args[0], args[1], args[2], args[3], int(args[4]), int(args[5])
frames = [int(x) for x in args[6:]]
rows = []
for f in frames:
    v = cv2.imread(os.path.join(vdir, 'f_%04d.jpg' % f))
    if crop:
        cx, cy, cw, ch = crop
        s = v.shape[1] / 1920.0
        v = v[int((cy - ch / 2) * s):int((cy + ch / 2) * s), int((cx - cw / 2) * s):int((cx + cw / 2) * s)]
    v = cv2.resize(v, (w, h)).astype(np.float32)
    row = [v]
    for k, rd in enumerate((ra, rb)):
        plain = rd.startswith('plain:')
        rd = rd[6:] if plain else rd
        r = cv2.imread(os.path.join(rd, 'r_%04d.png' % f), cv2.IMREAD_UNCHANGED)
        r = cv2.resize(r, (w, h)).astype(np.float32)
        a = r[:, :, 3:4] / 255.0
        if plain:
            ov = 40 * (1 - a) + r[:, :, :3] * a
        else:
            ov = v * (1 - 0.55 * a) + r[:, :, :3] * 0.55 * a
        row.append(ov)
    rr = np.clip(np.concatenate(row, 1), 0, 255).astype(np.uint8)
    cv2.putText(rr, '%d   video | hand-keyed | tracked' % f, (8, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
    rows.append(rr)
cv2.imwrite(out, np.concatenate(rows, 0).astype(np.uint8))
print("SAVED", out)
