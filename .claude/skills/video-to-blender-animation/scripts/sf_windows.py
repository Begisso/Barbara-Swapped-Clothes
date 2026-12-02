"""Per-frame zoom windows (x0, y0, s) so small, far-away Barbara fills ~60% of the 960x540 working image.
s = working px per full-res (1920x1080) px; s = 0.5 means the full frame.  usage: python -I sf_windows.py out.npy"""
import sys, os
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, 'pylibs'))
import numpy as np
import silcore as C
m = C.Model(os.path.join(HERE, 'kp', 'lbs.npz'))
WIN = np.zeros((m.N, 3))
for f in range(1, m.N + 1):
    G = m.fk(m.BASIS[f - 1])
    cam = C.Camera(m, f, 1920, 1080)
    uv, Pc, z = cam.project(m.skin(G)[::7])
    uv = uv[-Pc[:, 2] > 0.05]
    x0, y0 = np.clip(uv.min(0), [0, 0], [1920, 1080]); x1, y1 = np.clip(uv.max(0), [0, 0], [1920, 1080])
    h = max(y1 - y0, 1.0); w = max(x1 - x0, 1.0)
    s = min(324.0 / h, 540.0 / w, 2.0)
    s = max(s, 0.5)
    if s < 0.62:
        s = 0.5
    k = int(round(60.0 / s))          # window = 16k x 9k full-res px, exact 16:9, s = 60/k exactly
    s = 60.0 / k
    ww, wh = 16 * k, 9 * k
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    wx = int(round(np.clip(cx - ww / 2, 0, 1920 - ww))); wy = int(round(np.clip(cy - wh / 2, 0, 1080 - wh)))
    WIN[f - 1] = (wx, wy, s)
np.save(sys.argv[1], WIN)
z = WIN[:, 2] > 0.5
print("zoomed frames:", z.sum(), "scale range", WIN[z, 2].min() if z.any() else None, WIN[:, 2].max())
print("zoomed list:", ' '.join(str(f) for f in np.nonzero(z)[0][::10] + 1))
