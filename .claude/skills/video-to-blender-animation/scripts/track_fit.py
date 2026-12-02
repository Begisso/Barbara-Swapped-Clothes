"""Multi-view, prior-guided per-frame 3D joint fitting.
usage: python -I track_fit.py <kp_dir> <stage: sync|calib|fit> [diag_dir]
Inputs in kp_dir: prior.npz (from export_prior.py), kp_frames_full.npz, kp_back_full.npz, kp_side_full.npz
"""
import sys, os, json
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'pylibs'))
import numpy as np
import cv2

KD = sys.argv[1]
STAGE = sys.argv[2]
DIAG = sys.argv[3] if len(sys.argv) > 3 else KD
W, H = 1920, 1080
BODY = list(range(5, 17)) + list(range(17, 23))
PAIRS = [(1, 2), (3, 4), (5, 6), (7, 8), (9, 10), (11, 12), (13, 14), (15, 16), (17, 20), (18, 21), (19, 22)] + \
        [(91 + i, 112 + i) for i in range(21)]
SWAP = np.arange(133)
for a, b in PAIRS:
    SWAP[a], SWAP[b] = b, a

P = np.load(os.path.join(KD, 'prior.npz'))
JP = P['J'].astype(np.float64)          # (314,133,3) prior landmarks (world)
JM = P['Jmask']
CAMM = P['CAMM'].astype(np.float64)
LENS = P['LENS'].astype(np.float64)
NF = JP.shape[0]


def load_view(name):
    d = np.load(os.path.join(KD, 'kp_%s.npz' % name))
    return dict(K=d['K'].astype(np.float64), S=d['S'].astype(np.float64), start=int(d['start']), end=int(d['end']))


VIEWS = {'main': load_view('frames_full')}
for n in ('back_full', 'side_full'):
    if os.path.exists(os.path.join(KD, 'kp_%s.npz' % n)):
        VIEWS[n.split('_')[0]] = load_view(n)


# ------------------------------------------------------------------ cameras (OpenCV convention)
CAMFIX = None
if os.path.exists(os.path.join(KD, 'camfix.npz')) and STAGE != 'camfix':
    CAMFIX = np.load(os.path.join(KD, 'camfix.npz'))['CAMM'].astype(np.float64)


def main_cam(f):
    M = CAMM[f - 1] if CAMFIX is None else CAMFIX[f - 1]
    R = M[:3, :3]
    t = M[:3, 3]
    Rcv = np.diag([1, -1, -1]) @ R.T
    tcv = -Rcv @ t
    fx = LENS[f - 1] / 36.0 * W
    return Rcv, tcv, fx


def project(X, R, t, fx):
    Xc = X @ R.T + t
    z = Xc[..., 2]
    u = fx * Xc[..., 0] / z + W / 2
    v = fx * Xc[..., 1] / z + H / 2
    return np.stack([u, v], -1), z


def det_at(view, b, k=0):
    """keypoints/scores of detection k at (possibly fractional) frame b; linear interp between frames"""
    V = VIEWS[view]
    i0 = int(np.floor(b)) - V['start']
    a = b - np.floor(b)
    if i0 < 0 or i0 + 1 >= V['K'].shape[0]:
        return None, None
    K0, S0 = V['K'][i0], V['S'][i0]
    K1, S1 = V['K'][i0 + 1], V['S'][i0 + 1]
    return (K0, S0, K1, S1, a)


def pick(view, b, ref2d=None, thr=0.3):
    """choose detection + L/R labeling at frame b best matching ref2d (133x2) or biggest person"""
    V = VIEWS[view]
    out = []
    for bb in (int(np.floor(b)), int(np.floor(b)) + 1):
        i = bb - V['start']
        if i < 0 or i >= V['K'].shape[0]:
            return None, None
        best = None
        for k in range(4):
            Kk, Sk = V['K'][i, k], V['S'][i, k]
            if np.isnan(Kk[0, 0]) or Sk[:17].mean() < 0.15:
                continue
            for sw in (False, True):
                Kx = Kk[SWAP] if sw else Kk
                Sx = Sk[SWAP] if sw else Sk
                if ref2d is not None:
                    m = (Sx[BODY] > thr)
                    if m.sum() < 4:
                        continue
                    e = np.median(np.linalg.norm(Kx[BODY][m] - ref2d[BODY][m], axis=1))
                    score = -e
                else:
                    if sw:
                        continue
                    ys = Kk[:17, 1][Sk[:17] > 0.3]
                    score = (ys.max() - ys.min() if len(ys) > 3 else 0) * Sk[:17].mean()
                if best is None or score > best[0]:
                    best = (score, Kx, Sx)
        if best is None:
            return None, None
        out.append(best)
    a = b - np.floor(b)
    K = out[0][1] * (1 - a) + out[1][1] * a
    S = np.minimum(out[0][2], out[1][2])
    return K, S


# ------------------------------------------------------------------ sync signal
def signal(K, S):
    if K is None:
        return np.nan, np.nan
    need = [5, 6, 11, 12]
    if (S[need] < 0.3).any():
        return np.nan, np.nan
    sh = K[[5, 6]].mean(0)
    hp = K[[11, 12]].mean(0)
    sc = np.linalg.norm(sh - hp) + 1e-6
    w = [i for i in (9, 10) if S[i] > 0.3]
    a = [i for i in (15, 16) if S[i] > 0.3]
    s1 = (K[w, 1].mean() - sh[1]) / sc if w else np.nan
    s2 = (K[a, 1].mean() - hp[1]) / sc if a else np.nan
    return s1, s2


def view_signal(view, frames):
    return np.array([signal(*pick(view, b)) for b in frames])


def ncc(a, b):
    m = ~(np.isnan(a) | np.isnan(b))
    if m.sum() < 20:
        return -1
    a, b = a[m] - a[m].mean(), b[m] - b[m].mean()
    return float((a * b).sum() / (np.sqrt((a * a).sum() * (b * b).sum()) + 1e-9))


STATE_F = os.path.join(KD, 'track_state.json')
state = json.load(open(STATE_F)) if os.path.exists(STATE_F) else {}

# main -> back initial map (manual sync points)
BACK_MAP0 = [(47, 170), (94, 220), (104, 228), (130, 254), (177, 312), (216, 338)]


def interp_map(pts, f):
    xs, ys = zip(*pts)
    return float(np.interp(f, xs, ys, left=ys[0] + (f - xs[0]), right=ys[-1] + (f - xs[-1])))


if STAGE == 'sync':
    fb = np.arange(160, 345)
    sb = view_signal('back', fb)
    best = None
    for off in range(20, 121):
        ss = view_signal('side', fb + off) if False else None
    # side signal once over its full range
    V = VIEWS['side']
    fs_all = np.arange(V['start'], V['end'])
    ss_all = view_signal('side', fs_all)
    res = []
    for off in range(20, 121):
        idx = fb + off - V['start']
        ok = (idx >= 0) & (idx < len(ss_all))
        s = np.full_like(sb, np.nan)
        s[ok] = ss_all[idx[ok]]
        c = 0.6 * ncc(sb[:, 0], s[:, 0]) + 0.4 * ncc(sb[:, 1], s[:, 1])
        res.append((c, off))
    res.sort(reverse=True)
    print("SYNC side = back + offset; top:", res[:5])
    state['side_offset'] = res[0][1]
    # main vs back (wrist signal) correlation for global offset sanity
    fm = np.arange(108, 216)
    sm = view_signal('main', fm)
    res2 = []
    for off in range(100, 150):
        s = view_signal('back', fm + off)
        res2.append((ncc(sm[:, 0], s[:, 0]), off))
    res2.sort(reverse=True)
    print("SYNC back = main + offset (108-215); top:", res2[:5])
    json.dump(state, open(STATE_F, 'w'), indent=1)
    # diagnostic plot
    img = np.full((400, 1000, 3), 255, np.uint8)
    off = state['side_offset']
    sside = np.array([signal(*pick('side', b + off)) for b in fb])
    for arr, col in ((sb[:, 0], (255, 0, 0)), (sside[:, 0], (0, 0, 255)), (sb[:, 1], (255, 150, 0)), (sside[:, 1], (0, 150, 255))):
        pts = [(int(i * 1000 / len(fb)), int(200 - 60 * v)) for i, v in enumerate(arr) if not np.isnan(v)]
        for p, q in zip(pts[:-1], pts[1:]):
            cv2.line(img, p, q, col, 1)
    cv2.imwrite(os.path.join(DIAG, 'sync.png'), img)
    print("DIAG", os.path.join(DIAG, 'sync.png'))


def view_map(view, f):
    bm = state.get('back_map')
    if bm and bm[0][0] <= f <= bm[0][-1]:
        m = float(np.interp(f, bm[0], bm[1]))
    else:
        m = interp_map(BACK_MAP0, f)
    if view == 'side':
        return m + state['side_offset']
    return m


def calibrate(view, frames, iters=4):
    best = None
    for vfov in (35, 40, 45, 50, 55, 60):
        fx = (W / 2) / np.tan(np.radians(vfov) / 2) * (H / W)  # vfov -> fx with square pixels
        fx = (H / 2) / np.tan(np.radians(vfov) / 2)
        Kmat = np.array([[fx, 0, W / 2], [0, fx, H / 2], [0, 0, 1]])
        rvec = tvec = None
        for it in range(iters):
            obj, img = [], []
            for f in frames:
                b = view_map(view, f)
                ref = None
                if rvec is not None:
                    R = cv2.Rodrigues(rvec)[0]
                    ref = project(JP[f - 1], R, tvec.ravel(), fx)[0]
                K, S = pick(view, b, ref)
                if K is None:
                    continue
                for j in range(5, 17):
                    if S[j] > 0.6:
                        obj.append(JP[f - 1, j])
                        img.append(K[j])
            obj = np.array(obj, np.float64)
            img = np.array(img, np.float64)
            if len(obj) < 30:
                break
            ok, rvec, tvec, inl = cv2.solvePnPRansac(obj, img, Kmat, None, reprojectionError=12.0, iterationsCount=500,
                                                     flags=cv2.SOLVEPNP_EPNP)
            if not ok:
                break
            rvec, tvec = cv2.solvePnPRefineLM(obj[inl.ravel()], img[inl.ravel()], Kmat, None, rvec, tvec)
        if rvec is None:
            continue
        R = cv2.Rodrigues(rvec)[0]
        pr = project(obj, R, tvec.ravel(), fx)[0]
        err = np.median(np.linalg.norm(pr - img, axis=1))
        print("  CAL %s vfov %d: median err %.1f px, n=%d" % (view, vfov, err, len(obj)))
        if best is None or err < best[0]:
            best = (err, vfov, rvec.ravel().tolist(), tvec.ravel().tolist(), fx)
    return best


if STAGE == 'calib':
    frames = list(range(52, 212, 2))
    for view in ('back', 'side'):
        if view not in VIEWS:
            continue
        best = calibrate(view, frames)
        print("CALIB", view, "vfov", best[1], "err %.1f" % best[0])
        R = cv2.Rodrigues(np.array(best[2]))[0]
        t = np.array(best[3])
        C = -R.T @ t
        print("   camera centre (world)", np.round(C, 2))
        state['cam_' + view] = dict(rvec=best[2], tvec=best[3], fx=best[4], vfov=best[1])
    # refine time maps with DP over per-frame cost
    for view in ('back',):
        cam = state['cam_' + view]
        R = cv2.Rodrigues(np.array(cam['rvec']))[0]
        t = np.array(cam['tvec'])
        fs = list(range(47, 216))
        offs = np.arange(-14, 15)
        cost = np.full((len(fs), len(offs)), 50.0)
        for i, f in enumerate(fs):
            ref = project(JP[f - 1], R, t, cam['fx'])[0]
            base = interp_map(BACK_MAP0, f)
            for k, o in enumerate(offs):
                K, S = pick(view, base + o, ref)
                if K is None:
                    continue
                m = S[BODY] > 0.4
                if m.sum() < 5:
                    continue
                cost[i, k] = np.median(np.linalg.norm(K[BODY][m] - ref[BODY][m], axis=1))
        # DP: offset changes by at most 1 per frame, penalise change
        acc = cost.copy()
        bp = np.zeros_like(cost, dtype=int)
        for i in range(1, len(fs)):
            for k in range(len(offs)):
                cand = [(acc[i - 1, kk] + 3.0 * abs(kk - k), kk) for kk in (k - 1, k, k + 1) if 0 <= kk < len(offs)]
                c, kk = min(cand)
                acc[i, k] += c
                bp[i, k] = kk
        k = int(np.argmin(acc[-1]))
        path = [k]
        for i in range(len(fs) - 1, 0, -1):
            k = bp[i, k]
            path.append(k)
        path = path[::-1]
        o = np.convolve(np.array([offs[k] for k in path], float), np.ones(9) / 9, mode='same')
        bm = [(f, interp_map(BACK_MAP0, f) + oo) for f, oo in zip(fs, o)]
        state['back_map'] = [list(x) for x in zip(*bm)]
        print("TIMEMAP back: offsets along burst", np.round(o[::10], 1))
    json.dump(state, open(STATE_F, 'w'), indent=1)


def static_cam(view):
    c = state['cam_' + view]
    return cv2.Rodrigues(np.array(c['rvec']))[0], np.array(c['tvec']), c['fx']


def jac(X, R, t, fx):
    Xc = R @ X + t
    z = Xc[2]
    du = fx / z * (R[0] - Xc[0] / z * R[2])
    dv = fx / z * (R[1] - Xc[1] / z * R[2])
    uv = np.array([fx * Xc[0] / z + W / 2, fx * Xc[1] / z + H / 2])
    return uv, np.stack([du, dv])


def savgol(y, win=9, order=2):
    """Savitzky-Golay along axis 0 with edge handling (nan-free input)"""
    half = win // 2
    x = np.arange(-half, half + 1)
    A = np.vander(x, order + 1, increasing=True)
    c = np.linalg.pinv(A)[0]
    yp = np.concatenate([y[:1].repeat(half, 0), y, y[-1:].repeat(half, 0)], 0)
    out = np.zeros_like(y)
    for i in range(len(y)):
        out[i] = np.tensordot(c, yp[i:i + win], axes=(0, 0))
    return out


def lookat_cv(C, T, up=(0, 0, 1)):
    C, T, up = np.array(C, float), np.array(T, float), np.array(up, float)
    z = T - C
    z /= np.linalg.norm(z)
    x = np.cross(z, up)
    x /= np.linalg.norm(x)
    y = np.cross(z, x)
    R = np.stack([x, y, z])
    return R, -R @ C


def track_cam(view, frames, C0, T0, vfov=45.0, J3=None):
    """per-frame PnP camera for a moving gameplay camera, warm-started from the previous frame"""
    J3 = JP if J3 is None else J3
    fx = (H / 2) / np.tan(np.radians(vfov) / 2)
    Kmat = np.array([[fx, 0, W / 2], [0, fx, H / 2], [0, 0, 1]])
    R, t = lookat_cv(C0, T0)
    rvec, tvec = cv2.Rodrigues(R)[0], t.reshape(3, 1)
    out = {}
    for f in frames:
        b = view_map(view, f)
        Rr = cv2.Rodrigues(rvec)[0]
        ref = project(J3[f - 1], Rr, tvec.ravel(), fx)[0]
        K, S = pick(view, b, ref)
        if K is None:
            continue
        js = [j for j in list(range(0, 17)) + list(range(17, 23)) if S[j] > 0.5]
        if len(js) < 7:
            continue
        obj = J3[f - 1, js].astype(np.float64)
        img = K[js].astype(np.float64)
        ok, rv, tv = cv2.solvePnP(obj, img, Kmat, None, rvec.copy(), tvec.copy(), useExtrinsicGuess=True,
                                  flags=cv2.SOLVEPNP_ITERATIVE)
        if not ok:
            continue
        pr = project(obj, cv2.Rodrigues(rv)[0], tv.ravel(), fx)[0]
        err = float(np.median(np.linalg.norm(pr - img, axis=1)))
        Cc = (-cv2.Rodrigues(rv)[0].T @ tv).ravel()
        # reject jumps (camera teleport) - keep previous
        if err < 35 and np.linalg.norm(Cc - (-cv2.Rodrigues(rvec)[0].T @ tvec).ravel()) < 1.5:
            rvec, tvec = rv, tv
            out[f] = (rv.ravel(), tv.ravel(), err)
    return out, fx


def smooth_cams(cams, frames, win=21):
    fs = [f for f in frames if f in cams]
    if len(fs) < 5:
        return {}
    Cs = np.array([(-cv2.Rodrigues(cams[f][0])[0].T @ cams[f][1]) for f in fs])
    Rv = np.array([cams[f][0] for f in fs])
    allf = np.arange(frames[0], frames[-1] + 1)
    Ci = np.stack([np.interp(allf, fs, Cs[:, k]) for k in range(3)], 1)
    Ri = np.stack([np.interp(allf, fs, Rv[:, k]) for k in range(3)], 1)
    Ci = savgol(Ci, win, 2)
    Ri = savgol(Ri, win, 2)
    out = {}
    for i, f in enumerate(allf):
        R = cv2.Rodrigues(Ri[i])[0]
        out[int(f)] = (R, -R @ Ci[i])
    return out


def track_cam_windows(view, frames, C0, T0, vfov=45.0, win=12, step=4, J3=None):
    """camera per sliding window (static inside window), warm-started; returns {centre_frame: (rv, tv, err)}"""
    J3 = JP if J3 is None else J3
    fx = (H / 2) / np.tan(np.radians(vfov) / 2)
    Kmat = np.array([[fx, 0, W / 2], [0, fx, H / 2], [0, 0, 1]])
    R, t = lookat_cv(C0, T0)
    rvec, tvec = cv2.Rodrigues(R)[0], t.reshape(3, 1)
    out = {}
    for c in range(frames[0], frames[-1] + 1, step):
        fs = [f for f in range(c - win // 2, c + win // 2 + 1) if frames[0] <= f <= frames[-1]]
        obj, img = [], []
        Rr = cv2.Rodrigues(rvec)[0]
        for f in fs:
            ref = project(J3[f - 1], Rr, tvec.ravel(), fx)[0]
            K, S = pick(view, view_map(view, f), ref)
            if K is None:
                continue
            for j in range(0, 23):
                if S[j] > 0.5 and np.linalg.norm(K[j] - ref[j]) < 120:
                    obj.append(J3[f - 1, j]); img.append(K[j])
        if len(obj) < 40:
            continue
        obj = np.array(obj, np.float64); img = np.array(img, np.float64)
        ok, rv, tv, inl = cv2.solvePnPRansac(obj, img, Kmat, None, rvec.copy(), tvec.copy(), useExtrinsicGuess=True,
                                             reprojectionError=15.0, iterationsCount=300, flags=cv2.SOLVEPNP_ITERATIVE)
        if not ok or inl is None or len(inl) < 20:
            continue
        rv, tv = cv2.solvePnPRefineLM(obj[inl.ravel()], img[inl.ravel()], Kmat, None, rv, tv)
        pr = project(obj, cv2.Rodrigues(rv)[0], tv.ravel(), fx)[0]
        err = float(np.median(np.linalg.norm(pr - img, axis=1)))
        Cc = (-cv2.Rodrigues(rv)[0].T @ tv).ravel()
        if err < 20 and 0.3 < Cc[2] < 5.0:
            rvec, tvec = rv, tv
            out[c] = (rv.ravel(), tv.ravel(), err)
    return out, fx


FIT_JOINTS = list(range(0, 23)) + [91, 95, 96, 99, 100, 103, 108, 112, 116, 117, 120, 121, 124, 129]

if STAGE == 'calib3':
    frames = list(range(47, 216))
    guesses = {'back': [((0.0, 6.0, 1.7), (0, 0, 1.1)), ((1.5, 5.8, 1.7), (0, 0, 1.1)), ((-1.5, 5.8, 1.7), (0, 0, 1.1))],
               'side': [((6.0, 0.0, 1.7), (0, 0, 1.1)), ((-6.0, 0.0, 1.7), (0, 0, 1.1)), ((4.2, -4.2, 1.7), (0, 0, 1.1)),
                        ((-4.2, -4.2, 1.7), (0, 0, 1.1)), ((4.2, 4.2, 1.7), (0, 0, 1.1)), ((-4.2, 4.2, 1.7), (0, 0, 1.1))]}
    for view in ('back', 'side'):
        best = None
        for C0, T0 in guesses[view]:
            for vfov in (40, 45, 50):
                cams, fx = track_cam_windows(view, frames, C0, T0, vfov)
                if not cams:
                    continue
                errs = [c[2] for c in cams.values()]
                cover = len(cams) / len(range(frames[0], frames[-1] + 1, 4))
                score = np.median(errs) + 40.0 * (1 - cover)
                print("  %s C0=%s vfov %d: windows %d (cover %.0f%%), median err %.1f px" % (view, C0, vfov, len(cams), 100 * cover, np.median(errs)))
                if best is None or score < best[0]:
                    best = (score, C0, vfov, cams, fx)
        _, C0, vfov, cams, fx = best
        sm = smooth_cams(cams, frames, win=9)
        state['cams_' + view] = {str(f): [cv2.Rodrigues(R)[0].ravel().tolist(), t.tolist()] for f, (R, t) in sm.items()}
        state['fx_' + view] = fx
        state['cams_err_' + view] = {str(k): v[2] for k, v in cams.items()}
        ks = sorted(cams)
        print("CAMTRACK %s: vfov %d, %d windows, err median %.1f; centres:" % (view, vfov, len(cams), np.median([cams[k][2] for k in ks])))
        for k in ks[::6]:
            R = cv2.Rodrigues(cams[k][0])[0]
            print("    f%d C=%s err %.1f" % (k, np.round(-R.T @ cams[k][1], 2), cams[k][2]))
    json.dump(state, open(STATE_F, 'w'), indent=1)

if STAGE == 'calib2':
    state.pop('back_map', None)
    frames = list(range(47, 216))
    guesses = {'back': [((0.0, 6.0, 1.7), (0, 0, 1.1))],
               'side': [((6.0, 0.0, 1.7), (0, 0, 1.1)), ((-6.0, 0.0, 1.7), (0, 0, 1.1)),
                        ((4.2, 4.2, 1.7), (0, 0, 1.1)), ((-4.2, 4.2, 1.7), (0, 0, 1.1)),
                        ((4.2, -4.2, 1.7), (0, 0, 1.1)), ((-4.2, -4.2, 1.7), (0, 0, 1.1))]}
    for view in ('back', 'side'):
        if view not in VIEWS:
            continue
        best = None
        for C0, T0 in guesses[view]:
            for vfov in (40, 45, 50):
                cams, fx = track_cam(view, frames, C0, T0, vfov)
                if not cams:
                    continue
                errs = [c[2] for c in cams.values()]
                score = np.median(errs) + 60.0 * (1 - len(cams) / len(frames))
                print("  %s guess C0=%s vfov %d: tracked %d/%d frames, median err %.1f px" % (view, C0, vfov, len(cams), len(frames), np.median(errs)))
                if best is None or score < best[0]:
                    best = (score, C0, T0, vfov, cams, fx)
        _, C0, T0, vfov, cams, fx = best
        sm = smooth_cams(cams, frames)
        state['cams_' + view] = {str(f): [cv2.Rodrigues(R)[0].ravel().tolist(), t.tolist()] for f, (R, t) in sm.items()}
        state['fx_' + view] = fx
        c47 = -sm[frames[0]][0].T @ sm[frames[0]][1]
        c130 = -sm[130][0].T @ sm[130][1]
        print("CAMTRACK %s: vfov %d, %d frames, centre@47 %s centre@130 %s" % (view, vfov, len(cams), np.round(c47, 2), np.round(c130, 2)))
    json.dump(state, open(STATE_F, 'w'), indent=1)
BURST = (47, 215)
SEGMENTS = [(1, 46), (47, NF)]

if STAGE == 'fit':
    cams = {}
    AUX_MAX_ERR = 11.0
    for v in ('back', 'side'):
        if 'cams_' + v in state:
            good = [int(k) for k, e in state.get('cams_err_' + v, {}).items() if e < AUX_MAX_ERR]
            per = {}
            for k, (r, t) in state['cams_' + v].items():
                k = int(k)
                if good and min(abs(k - g) for g in good) <= 4:
                    per[k] = (cv2.Rodrigues(np.array(r))[0], np.array(t), state['fx_' + v])
            cams[v] = per
            print("AUX", v, "usable frames", len(per))
    sig_px, sig_prior, huber = 5.0, 0.10, 12.0

    def fit_pass(JR, gate_m_main=0.15, gate_m_aux=0.10):
        JF = JR.copy()
        NOBS = np.zeros((NF, 133), np.int32)
        stats = {v: [[], []] for v in ['main'] + list(cams)}
        for f in range(1, NF + 1):
            views = []
            Rm, tm, fxm = main_cam(f)
            views.append(('main', f, Rm, tm, fxm))
            if BURST[0] <= f <= BURST[1]:
                for v, per in cams.items():
                    if f in per:
                        R, t, fx = per[f]
                        views.append((v, view_map(v, f), R, t, fx))
            obs = []
            for v, b, R, t, fx in views:
                ref, z = project(JR[f - 1], R, t, fx)
                K, S = pick(v, b, ref)
                if K is None:
                    continue
                for j in FIT_JOINTS:
                    if S[j] < 0.35 or z[j] <= 0.05:
                        continue
                    u, vv = ref[j]
                    if not (-10 < u < W + 10 and -10 < vv < H + 10):
                        continue
                    du, dv = K[j]
                    if not (30 < du < W - 30 and 30 < dv < H - 30):
                        continue          # detections hugging the frame edge are usually guesses
                    g = max(20.0, (gate_m_main if v == 'main' else gate_m_aux) * fx / z[j])
                    if np.linalg.norm(K[j] - ref[j]) > g:
                        continue
                    w = S[j] ** 2 if v == 'main' else 0.25 * S[j] ** 2
                    obs.append((j, K[j], w, R, t, fx, v))
            byj = {}
            for o in obs:
                byj.setdefault(o[0], []).append(o)
            for j, ol in byj.items():
                Xp = JR[f - 1, j]
                X = Xp.copy()
                for it in range(6):
                    Hm = np.eye(3) / sig_prior ** 2
                    gr = (X - Xp) / sig_prior ** 2
                    for (_, uv, w, R, t, fx, v) in ol:
                        p, Jc = jac(X, R, t, fx)
                        r = p - uv
                        rn = np.linalg.norm(r)
                        hw = 1.0 if rn < huber else huber / rn
                        ww = w * hw / sig_px ** 2
                        Hm += ww * Jc.T @ Jc
                        gr += ww * Jc.T @ r
                    dX = -np.linalg.solve(Hm, gr)
                    X = X + dX
                    if np.linalg.norm(dX) < 1e-5:
                        break
                JF[f - 1, j] = X
                NOBS[f - 1, j] = len(set(o[6] for o in ol))
                for (_, uv, w, R, t, fx, v) in ol:
                    stats[v][0].append(np.linalg.norm(project(JP[f - 1, j][None], R, t, fx)[0][0] - uv))
                    stats[v][1].append(np.linalg.norm(project(X[None], R, t, fx)[0][0] - uv))
        JS = JF.copy()
        for s, e in SEGMENTS:
            JS[s - 1:e] = savgol(JF[s - 1:e], 15, 3)
        return JF, JS, NOBS, stats

    JR = JP
    for PASS in range(2):
        JF, JS, NOBS, stats = fit_pass(JR, gate_m_main=0.25 if PASS == 0 else 0.15)
        for v, (a, b) in stats.items():
            if a:
                print("PASS %d REPROJ %-5s prior median %.1f px -> fit %.1f px  (n=%d)" % (PASS, v, np.median(a), np.median(b), len(a)))
        JR = JS
    np.savez_compressed(os.path.join(KD, 'fit.npz'), J=JS, Jraw=JF, NOBS=NOBS, Jprior=JP)
    d = np.linalg.norm(JS - JP, axis=2)
    for j in (5, 7, 9, 11, 13, 15):
        print("DELTA joint %2d mean %.3f m max %.3f m" % (j, d[:, j].mean(), d[:, j].max()))
    print("FIT saved")


# ------------------------------------------------------------------ main camera correction
def cv_to_blender(Rcv, tcv):
    D = np.diag([1.0, -1.0, -1.0])
    R = Rcv.T @ D
    C = -Rcv.T @ tcv
    M = np.eye(4)
    M[:3, :3] = R
    M[:3, 3] = C
    return M


if STAGE == 'camfix':
    # 3-DOF per-frame correction: image shift (-> camera pan/tilt) + scale (-> dolly), smoothed + clamped
    CUTS = [47]
    LMS = (0, 1, 2, 3, 4, 5, 6, 11, 12)
    P = np.full((NF, 3), np.nan)     # s, dx, dy
    e_before, e_after = [], []
    for f in range(1, NF + 1):
        R, t, fx = main_cam(f)
        ref, z = project(JP[f - 1], R, t, fx)
        K, S = pick('main', f, ref)
        if K is None:
            continue
        js = [j for j in LMS if S[j] > 0.45 and 30 < K[j, 0] < W - 30 and 30 < K[j, 1] < H - 30
              and -10 < ref[j, 0] < W + 10 and -10 < ref[j, 1] < H + 10]
        if len(js) < 4:
            continue
        q = ref[js] - np.array([W / 2, H / 2])
        p = K[js] - np.array([W / 2, H / 2])
        w = S[js] ** 2
        # p = s*q + d  (weighted LSQ)
        A = np.zeros((2 * len(js), 3)); b = np.zeros(2 * len(js)); ww = np.repeat(w, 2)
        A[0::2, 0] = q[:, 0]; A[0::2, 1] = 1; b[0::2] = p[:, 0]
        A[1::2, 0] = q[:, 1]; A[1::2, 2] = 1; b[1::2] = p[:, 1]
        sol = np.linalg.lstsq(A * ww[:, None] ** 0.5, b * ww ** 0.5, rcond=None)[0]
        s, dx, dy = sol
        if not (0.8 < s < 1.25):
            continue
        P[f - 1] = (s, dx, dy)
        e_before.append(np.median(np.linalg.norm(p - q, axis=1)))
        e_after.append(np.median(np.linalg.norm(p - (s * q + [dx, dy]), axis=1)))
    print("CAMFIX frames with correction %d / %d; landmark error median %.1f px -> %.1f px" %
          (int((~np.isnan(P[:, 0])).sum()), NF, np.median(e_before), np.median(e_after)))
    out = CAMM.copy()
    edges = [1] + CUTS + [NF + 1]
    for s0, e0 in zip(edges[:-1], edges[1:]):
        idx = np.arange(s0 - 1, e0 - 1)
        ok = ~np.isnan(P[idx, 0])
        if ok.sum() < 3:
            continue
        for k in range(3):
            P[idx, k] = np.interp(idx, idx[ok], P[idx[ok], k])
        win = min(41, (len(idx) // 2) * 2 - 1)
        if win >= 5:
            P[idx] = savgol(P[idx], win, 2)
    for i in range(NF):
        if np.isnan(P[i, 0]):
            continue
        s, dx, dy = P[i]
        s = float(np.clip(s, 0.85, 1.18))
        R, t, fx = main_cam(i + 1)
        lim = 0.08 * W
        dx, dy = float(np.clip(dx, -lim, lim)), float(np.clip(dy, -lim, lim))
        a = np.array([dx / fx, dy / fx, 1.0]); a /= np.linalg.norm(a)
        # rotation taking the optical axis (0,0,1) onto a  -> projections shift by ~(dx,dy)
        v = np.cross([0, 0, 1.0], a); sn = np.linalg.norm(v); cs = a[2]
        if sn > 1e-9:
            vx = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
            Rc = np.eye(3) + vx + vx @ vx * ((1 - cs) / sn ** 2)
        else:
            Rc = np.eye(3)
        # x_new = Rc x_old maps the old optical axis to a  -> content projects shifted by +(dx,dy)
        R2 = Rc @ R
        C = -R.T @ t
        T = JP[i, [5, 6, 11, 12]].mean(0)
        dist = np.dot(T - C, R[2])
        C2 = C + R[2] * dist * (1 - 1 / s)
        out[i] = cv_to_blender(R2, -R2 @ C2)
    np.savez_compressed(os.path.join(KD, 'camfix.npz'), CAMM=out)
    print("CAMFIX saved; scale range %.3f..%.3f, shift px |d| mean %.1f" %
          (np.nanmin(P[:, 0]), np.nanmax(P[:, 0]), np.nanmean(np.linalg.norm(P[:, 1:], axis=1))))
