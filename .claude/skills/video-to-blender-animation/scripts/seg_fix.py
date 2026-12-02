"""Second segmentation pass for frames whose windowed mask is (nearly) empty: tight portrait crop around Barbara,
sparkle removal (grey opening, growing kernel), accept the first mask whose area is plausible vs. the model's
projected area.  Results are written back into kp/masks_win_*.npz (working-window coordinates)."""
import sys, os, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, 'pylibs'))
import numpy as np, cv2, onnxruntime as ort
import silcore as C
W, H = 960, 540
m = C.Model(os.path.join(HERE, 'kp', 'lbs.npz'))
sess = ort.InferenceSession(os.path.join(HERE, 'models', 'anime_seg', 'isnetis.onnx'), providers=['CPUExecutionProvider'])
WIN = np.load(os.path.join(HERE, 'kp', 'win.npy'))
FILES = [os.path.join(HERE, 'kp', 'masks_win_%d.npz' % a) for a in (1, 106, 211)]
DATA = [dict(np.load(p)) for p in FILES]
M = np.zeros((m.N, H, W), np.uint8)
for d in DATA:
    M[int(d['start']) - 1:int(d['end'])] = d['M']


def seg(img):
    rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
    h0, w0 = rgb.shape[:2]; S = 1024
    h, w = (S, int(S * w0 / h0)) if h0 > w0 else (int(S * h0 / w0), S)
    ph, pw = S - h, S - w
    inp = np.zeros((S, S, 3), np.float32); inp[ph // 2:ph // 2 + h, pw // 2:pw // 2 + w] = cv2.resize(rgb, (w, h))
    mk = sess.run(None, {'img': inp.transpose(2, 0, 1)[None]})[0][0, 0][ph // 2:ph // 2 + h, pw // 2:pw // 2 + w]
    return cv2.resize(mk, (w0, h0))


def model_mask_full(f):
    """prior model silhouette in full-res pixels (for crop placement + area check)"""
    G = m.fk(m.BASIS[f - 1])
    cam = C.Camera(m, f, 1920, 1080)
    uv, Pc, z = cam.project(m.skin(G))
    img = np.zeros((1080, 1920), np.uint8)
    tri = m.T[(-Pc[:, 2] > 0.05)[m.T].all(1)]
    for t in np.round(uv[tri] * 4).astype(np.int32):
        cv2.fillConvexPoly(img, t, 255, cv2.LINE_8, 2)
    return img


fixed, failed = [], []
t0 = time.time()
for f in range(1, m.N + 1):
    if (M[f - 1] > 127).mean() >= 0.01:
        continue
    full = cv2.imread(os.path.join(HERE, 'frames_full', 'f_%04d.jpg' % f))
    mm = model_mask_full(f)
    ys, xs = np.nonzero(mm)
    if len(ys) == 0:
        failed.append(f); continue
    area = len(ys)
    cy, cx = (ys.min() + ys.max()) / 2, (xs.min() + xs.max()) / 2
    hh = int((ys.max() - ys.min()) * 1.5) + 40; ww = int(hh * 0.75)
    ax0 = int(np.clip(cx - ww / 2, 0, max(0, 1920 - ww))); ay0 = int(np.clip(cy - hh / 2, 0, max(0, 1080 - hh)))
    crop = full[ay0:ay0 + hh, ax0:ax0 + ww]
    got = None
    for kern in (5, 7, 9, 11):
        img = cv2.morphologyEx(crop, cv2.MORPH_OPEN, np.ones((kern, kern), np.uint8))
        mk = (seg(img) > 0.5).astype(np.uint8)
        a = mk.sum()
        if 0.35 * area <= a <= 2.5 * area:
            got = (kern, mk); break
    if got is None:
        failed.append(f); continue
    canvas = np.zeros((1080, 1920), np.uint8)
    canvas[ay0:ay0 + mk.shape[0], ax0:ax0 + mk.shape[1]] = got[1] * 255
    x0, y0, s = WIN[f - 1]; k = int(round(60 / s))
    M[f - 1] = cv2.resize(canvas[int(y0):int(y0) + 9 * k, int(x0):int(x0) + 16 * k], (W, H), interpolation=cv2.INTER_LINEAR)
    fixed.append((f, got[0]))
    print("fixed f%d (open %d) %.1fs" % (f, got[0], time.time() - t0), flush=True)
for d, p in zip(DATA, FILES):
    d['M'] = M[int(d['start']) - 1:int(d['end'])]
    np.savez_compressed(p, **d)
print("FIXED", len(fixed), "STILL EMPTY", len(failed), failed)
