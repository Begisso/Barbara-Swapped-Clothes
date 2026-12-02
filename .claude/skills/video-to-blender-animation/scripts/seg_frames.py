"""Anime-character segmentation of video frames (skytnt ISNet, isnetis.onnx).
usage: python -I seg_frames.py model.onnx frames_dir start end out.npz [W H]
saves uint8 masks (N, H, W) at the working resolution (default 960x540)."""
import sys, os, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'pylibs'))
import numpy as np
import cv2
import onnxruntime as ort

model, fdir, s, e, out = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), sys.argv[5]
_pos = [a for a in sys.argv[6:8] if not a.startswith('--')]
W, H = (int(_pos[0]), int(_pos[1])) if len(_pos) == 2 else (960, 540)
opt = ort.SessionOptions()
opt.intra_op_num_threads = int(os.environ.get('ORT_THREADS', max(1, os.cpu_count() or 4)))
sess = ort.InferenceSession(model, opt, providers=['CPUExecutionProvider'])
S = 1024
M = np.zeros((e - s + 1, H, W), np.uint8)
WIN = np.load(sys.argv[sys.argv.index('--win') + 1]) if '--win' in sys.argv else None
BASE = np.load(sys.argv[sys.argv.index('--base') + 1])['M'] if '--base' in sys.argv else None
t0 = time.time()
for i, f in enumerate(range(s, e + 1)):
    if WIN is not None and WIN[f - 1, 2] <= 0.5 and BASE is not None:
        M[i] = BASE[f - 1]            # full-frame window: reuse the existing full-frame mask
        continue
    img = cv2.imread(os.path.join(fdir, 'f_%04d.jpg' % f))
    if img is None:
        continue
    if WIN is not None:
        wx, wy, sc = WIN[f - 1]
        x0, y0, k = int(round(wx)), int(round(wy)), int(round(60.0 / sc))
        img = img[y0:y0 + 9 * k, x0:x0 + 16 * k]
    rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
    h0, w0 = rgb.shape[:2]
    h, w = (S, int(S * w0 / h0)) if h0 > w0 else (int(S * h0 / w0), S)
    ph, pw = S - h, S - w
    inp = np.zeros((S, S, 3), np.float32)
    inp[ph // 2:ph // 2 + h, pw // 2:pw // 2 + w] = cv2.resize(rgb, (w, h))
    inp = inp.transpose(2, 0, 1)[None]
    m = sess.run(None, {'img': inp})[0][0, 0]
    m = m[ph // 2:ph // 2 + h, pw // 2:pw // 2 + w]
    m = cv2.resize(m, (W, H), interpolation=cv2.INTER_LINEAR)
    M[i] = np.clip(m * 255, 0, 255).astype(np.uint8)
    if i % 25 == 0:
        print(f, "%.1fs" % (time.time() - t0), flush=True)
np.savez_compressed(out, M=M, start=s, end=e)
print("SEG_DONE", out, "%.1fs" % (time.time() - t0), flush=True)
