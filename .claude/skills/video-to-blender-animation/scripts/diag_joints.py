"""Draw main-view detections (red), fitted joints (green) and the applied rig's joints (blue) on video frames.
usage: python -I diag_joints.py kp_dir rig.npz out.jpg f1 f2 ..."""
import sys, os
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'pylibs'))
import numpy as np
import cv2
sys.argv = [sys.argv[0], sys.argv[1], 'none'] + sys.argv[2:]
import importlib.util
spec = importlib.util.spec_from_file_location('tf', os.path.join(HERE, 'track_fit.py'))
tf = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tf)
KD = sys.argv[1]
rig = np.load(sys.argv[3])['J']
out = sys.argv[4]
frames = [int(x) for x in sys.argv[5:]]
fit = np.load(os.path.join(KD, 'fit.npz'))['J']
JOINTS = [0, 1, 2, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16]
tiles = []
for f in frames:
    img = cv2.imread(os.path.join(HERE, 'frames_full', 'f_%04d.jpg' % f))
    R, t, fx = tf.main_cam(f)
    ref = tf.project(tf.JP[f - 1], R, t, fx)[0]
    K, S = tf.pick('main', f, ref)
    pf = tf.project(fit[f - 1], R, t, fx)[0]
    pr = tf.project(rig[f - 1], R, t, fx)[0]
    for j in JOINTS:
        if K is not None and S[j] > 0.35:
            cv2.circle(img, tuple(int(v) for v in K[j]), 9, (0, 0, 255), 3)
        cv2.circle(img, tuple(int(v) for v in pf[j]), 6, (0, 255, 0), -1)
        cv2.circle(img, tuple(int(v) for v in pr[j]), 4, (255, 80, 0), -1)
    cv2.putText(img, '%d  red=detected green=fit blue=rig' % f, (20, 60), cv2.FONT_HERSHEY_SIMPLEX, 1.4, (0, 0, 255), 3)
    tiles.append(cv2.resize(img, (960, 540)))
while len(tiles) % 2:
    tiles.append(np.zeros_like(tiles[0]))
cv2.imwrite(out, np.concatenate([np.concatenate(tiles[i:i + 2], 1) for i in range(0, len(tiles), 2)], 0))
print("SAVED", out)
