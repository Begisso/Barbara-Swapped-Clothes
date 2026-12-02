"""Per-frame silhouette + keypoint fit of the Barbara rig to the video (no post smoothing).
Articulated 2D ICP on the mesh outline (both directions) + RTMW body/hand keypoints, damped Gauss-Newton with
analytic skinning Jacobians.  Each frame starts from the previous solved frame, propagated by the prior's motion,
with a weak pull toward that prediction (continuity) and a weaker pull toward the prior pose.
usage: python -I silfit.py start end out.npz [--iters N] [--nofingers] [--dbg DIR]
inputs: kp/lbs.npz (export_lbs.py), kp/masks.npz (seg_frames.py), kp/kp_frames_full.npz (detect_all.py)"""
import sys, os, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, 'pylibs'))
import numpy as np
import cv2
import silcore as C

W, H = 960, 540
KP_SCALE = 0.5                      # detections are in 1920x1080 pixels
CUTS = (47,)                        # body/camera cut: re-initialise from the prior
HUD = [(10, 112, 185, 152), (395, 488, 565, 514), (830, 515, 935, 538)]   # x0,y0,x1,y1 at 960x540

args = sys.argv[1:]
F0, F1, OUT = int(args[0]), int(args[1]), args[2]
ITERS = int(args[args.index('--iters') + 1]) if '--iters' in args else 14
FINGERS = '--nofingers' not in args
DBG = args[args.index('--dbg') + 1] if '--dbg' in args else None
W_PRIOR = float(args[args.index('--wprior') + 1]) if '--wprior' in args else 0.15
W_TEMP = float(args[args.index('--wtemp') + 1]) if '--wtemp' in args else 0.6
TRIM = int(args[args.index('--trim') + 1]) if '--trim' in args else 28       # px: mask farther than this from the model is ignored
TRIM_AT = int(args[args.index('--trimat') + 1]) if '--trimat' in args else 4  # iteration at which trimming happens
CUTOFF = float(args[args.index('--cutoff') + 1]) if '--cutoff' in args else 40.0

m = C.Model(os.path.join(HERE, 'kp', 'lbs.npz'))
I = m.idx
WINF = os.path.join(HERE, 'kp', 'win.npy')
MWS = [os.path.join(HERE, 'kp', 'masks_win_%d.npz' % a) for a in (1, 106, 211)]
if '--nowin' not in args and os.path.exists(WINF) and all(os.path.exists(p) for p in MWS):
    WIN = np.load(WINF)
    MASKS = np.zeros((m.N, H, W), np.uint8)
    for p in MWS:
        d = np.load(p); MASKS[int(d['start']) - 1:int(d['end'])] = d['M']
else:
    WIN = np.tile([0.0, 0.0, 0.5], (m.N, 1))
    MASKS = np.load(os.path.join(HERE, 'kp', 'masks.npz'))['M']
MK0 = 1
KD = np.load(os.path.join(HERE, 'kp', 'kp_frames_full.npz'))
KPS, KSC, KD0 = KD['K'], KD['S'], int(KD['start'])

# ------------------------------------------------------------------ landmarks (bone, local point)
def rl(bone, p):
    b = I[bone]
    return (bone, (m.rest_inv[b] @ np.array([p[0], p[1], p[2], 1.0]))[:3])
def head(bone):
    return (bone, np.zeros(3))
def tail(bone):
    return (bone, np.array([0.0, m.length[I[bone]], 0.0]))
LM = {0: rl('Bip001 Head', (0.0, -0.112, 1.352)), 1: rl('Bip001 Head', (0.040, -0.090, 1.381)),
      2: rl('Bip001 Head', (-0.040, -0.090, 1.381)), 3: rl('Bip001 Head', (0.075, -0.025, 1.365)),
      4: rl('Bip001 Head', (-0.075, -0.025, 1.365))}
for s, o in (('L', 0), ('R', 1)):
    LM[5 + o] = head('Bip001 %s UpperArm' % s); LM[7 + o] = head('Bip001 %s Forearm' % s)
    LM[9 + o] = head('Bip001 %s Hand' % s); LM[11 + o] = head('Bip001 %s Thigh' % s)
    LM[13 + o] = head('Bip001 %s Calf' % s); LM[15 + o] = head('Bip001 %s Foot' % s)
for s, base, sx in (('L', 17, 1), ('R', 20, -1)):
    toe = m.rest[I['Bip001 %s Toe0' % s]][:3, 3]; ank = m.rest[I['Bip001 %s Foot' % s]][:3, 3]
    fb = 'Bip001 %s Foot' % s
    LM[base] = rl(fb, (toe[0] - 0.01 * sx, toe[1] - 0.07, 0.01))
    LM[base + 1] = rl(fb, (toe[0] + 0.03 * sx, toe[1] - 0.04, 0.01))
    LM[base + 2] = rl(fb, (ank[0], ank[1] + 0.04, 0.01))
for s, base in (('L', 91), ('R', 112)):
    LM[base] = head('Bip001 %s Hand' % s)
    for k in range(5):
        segs = ['Bip001 %s Finger%d' % (s, k), 'Bip001 %s Finger%d1' % (s, k), 'Bip001 %s Finger%d2' % (s, k)]
        LM[base + 1 + 4 * k] = head(segs[0]); LM[base + 2 + 4 * k] = head(segs[1])
        LM[base + 3 + 4 * k] = head(segs[2]); LM[base + 4 + 4 * k] = tail(segs[2])
LM_IDX = np.array(sorted(LM))
LM_B = np.array([I[LM[k][0]] for k in LM_IDX])
LM_P = np.array([np.append(LM[k][1], 1.0) for k in LM_IDX])
KW = np.zeros(133)
KW[[0, 1, 2]] = 1.0; KW[[3, 4]] = 0.5; KW[[5, 6]] = 0.7; KW[[7, 8, 9, 10]] = 1.0; KW[[11, 12]] = 0.35
KW[[13, 14, 15, 16]] = 0.8; KW[17:23] = 0.4; KW[91:133] = 0.6

# ------------------------------------------------------------------ parameter groups
GROUPS = []          # (name, side, [(bone, coef)], dof: 3 or local axis vector, reg)
GROUPS.append(('root', '', [('Bip001', 1.0)], 3, 30.0))
GROUPS.append(('spine', '', [('Bip001 Spine', 0.34), ('Bip001 Spine1', 0.33), ('Bip001 Spine2', 0.33)], 3, 60.0))
GROUPS.append(('head', '', [('Bip001 Neck', 0.4), ('Bip001 Head', 0.6)], 3, 40.0))
for s in 'LR':
    GROUPS.append(('clav', s, [('Bip001 %s Clavicle' % s, 1.0)], 3, 150.0))
    GROUPS.append(('uarm', s, [('Bip001 %s UpperArm' % s, 1.0)], 3, 20.0))
    GROUPS.append(('farm', s, [('Bip001 %s Forearm' % s, 1.0)], 3, 20.0))
    GROUPS.append(('hand', s, [('Bip001 %s Hand' % s, 1.0)], 3, 25.0))
    GROUPS.append(('thigh', s, [('Bip001 %s Thigh' % s, 1.0)], 3, 30.0))
    GROUPS.append(('calf', s, [('Bip001 %s Calf' % s, 1.0)], 3, 30.0))
    GROUPS.append(('foot', s, [('Bip001 %s Foot' % s, 1.0)], 3, 50.0))
PHYS_FIT = '--nophysfit' not in args
if PHYS_FIT:
    # secondary chains fitted to the outline too (regularised toward the simulated pose)
    for s in 'LR':
        for k, rg in (('1', 25.0), ('2', 15.0), ('3', 10.0)):
            GROUPS.append(('hairF' + k, 'P', [('+HairS %s F0%s' % (s, k), 1.0)], 3, rg))
        for k in ('1', '2'):
            GROUPS.append(('hairA' + k, 'P', [('+HairS %s A0%s' % (s, k), 1.0)], 3, 40.0))
        for ch in ('SkirtF', 'SkirtS', 'SkirtB'):
            for k, rg in (('1', 30.0), ('2', 20.0)):
                GROUPS.append((ch + k, 'P', [('+%s %s B0%s' % (ch, s, k), 1.0)], 3, rg))
        for k in ('1', '2', '3'):
            GROUPS.append(('amice' + k, 'P', [('+AmiceB %s D1%s' % (s, k), 1.0)], 3, 25.0))
    GROUPS.append(('bag', 'P', [('+WaistBagS L A01', 1.0)], 3, 30.0))
if FINGERS:
    for s in 'LR':
        GROUPS.append(('thumb', s + 'F', [('Bip001 %s Finger0' % s, 1.0)], 3, 30.0))
        for k in range(5):
            segs = [('Bip001 %s Finger%d%s' % (s, k, x), 1.0) for x in (('', '1', '2') if k else ('1', '2'))]
            GROUPS.append(('curl%d' % k, s + 'F', segs, np.array([0.0, 0.0, 1.0]), 8.0))
            if k:
                GROUPS.append(('spread%d' % k, s + 'F', segs[:1], np.array([1.0, 0.0, 0.0]), 25.0))
GROUPS = [(n, sd, [(I[b], c) for b, c in bl], dof, reg) for n, sd, bl, dof, reg in GROUPS]
COLS = []
_c = 3                               # first 3 columns = root translation (armature space)
for g in GROUPS:
    nd = 3 if isinstance(g[3], int) else 1
    COLS.append((_c, nd)); _c += nd
NP = _c
FINGER_GROUPS = {s: [gi for gi, g in enumerate(GROUPS) if g[1] == s + 'F'] for s in 'LR'}
ROOT = I['Bip001']
R_ROOT = m.rest[ROOT][:3, :3]
PHYS_PREFIXES = ('+HairS', '+SkirtB', '+SkirtF', '+SkirtS', '+AmiceB', '+WaistBagS')
PHYS_V = np.array([m.names[b].startswith(PHYS_PREFIXES) for b in m.Wi[:, 0]]) if PHYS_FIT else np.zeros(len(m.V), bool)


def skew_cols(d):
    """columns of (e_a x d) for a = x,y,z -> (n,3,3) with [:, :, a]"""
    n = len(d)
    J = np.zeros((n, 3, 3))
    J[:, 1, 0] = -d[:, 2]; J[:, 2, 0] = d[:, 1]
    J[:, 0, 1] = d[:, 2]; J[:, 2, 1] = -d[:, 0]
    J[:, 0, 2] = -d[:, 1]; J[:, 1, 2] = d[:, 0]
    return J


def dP_dtheta(G, active, vi=None, X=None, P=None, lmb=None):
    """Jacobian of points w.r.t. parameters -> (n,3,NP).
    skinned vertices: vi (indices) + X (n,4,3) per-influence positions;  rigid landmarks: P (n,3) + lmb (n,) bone."""
    if vi is not None:
        Bv, Wv = m.Wi[vi], m.Ww[vi]
        n = len(vi)
    else:
        n = len(P)
    J = np.zeros((n, 3, NP))
    J[:, :, 0:3] = np.eye(3)[None]
    for gi, (name, sd, bl, dof, reg) in enumerate(GROUPS):
        if not active[gi]:
            continue
        c0, nd = COLS[gi]
        for b, c in bl:
            h = G[b][:3, 3]
            if vi is not None:
                mw = m.sub[b][Bv] * Wv                      # (n,4) weights of influences inside subtree(b)
                ws = mw.sum(1)
                if not np.any(ws):
                    continue
                d = (mw[:, :, None] * X).sum(1) - ws[:, None] * h
            else:
                ws = m.sub[b, lmb].astype(float)
                if not np.any(ws):
                    continue
                d = ws[:, None] * (P - h)
            if nd == 3:
                J[:, :, c0:c0 + 3] += c * skew_cols(d)
            else:
                u = G[b][:3, :3] @ dof
                J[:, :, c0] += c * np.cross(u[None], d)
    return J


def apply_step(basis, G, x, active):
    nb = basis.copy()
    nb[ROOT][:3, 3] += R_ROOT.T @ x[0:3]
    for gi, (name, sd, bl, dof, reg) in enumerate(GROUPS):
        if not active[gi]:
            continue
        c0, nd = COLS[gi]
        for b, c in bl:
            wloc = G[b][:3, :3].T @ (c * x[c0:c0 + 3]) if nd == 3 else dof * (c * x[c0])
            nb[b][:3, :3] = nb[b][:3, :3] @ C.qexp(wloc)
    return nb


# ------------------------------------------------------------------ raster helpers
def raster(uv, front):
    img = np.zeros((H, W), np.uint8)
    tri = m.T[front[m.T].all(1)]
    pts = np.round(uv[tri] * 4).astype(np.int32)
    mn, mx = pts.min(1), pts.max(1)
    ok = (mx[:, 0] >= 0) & (mn[:, 0] < W * 4) & (mx[:, 1] >= 0) & (mn[:, 1] < H * 4)
    for t in pts[ok]:
        cv2.fillConvexPoly(img, t, 255, cv2.LINE_8, 2)
    return img


def hud_work(win):
    """HUD rectangles (defined at full-frame 960x540) in working-image pixels"""
    x0, y0, s = win
    return [((2 * a - x0) * s, (2 * b - y0) * s, (2 * c - x0) * s, (2 * d - y0) * s) for a, b, c, d in HUD]


CUR_HUD = hud_work((0, 0, 0.5))


def edge_pixels(mask):
    er = cv2.erode(mask, np.ones((3, 3), np.uint8))
    e = (mask > 0) & (er == 0)
    e[:3, :] = False; e[-3:, :] = False; e[:, :3] = False; e[:, -3:] = False
    for x0, y0, x1, y1 in CUR_HUD:
        e[max(int(y0), 0):max(int(np.ceil(y1)), 0), max(int(x0), 0):max(int(np.ceil(x1)), 0)] = False
    return e


def nearest_map(pts_img):
    """bool image -> (dist, ny, nx): nearest True pixel for every pixel"""
    src = np.where(pts_img, 0, 255).astype(np.uint8)
    dist, lab = cv2.distanceTransformWithLabels(src, cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
    zy, zx = np.nonzero(src == 0)
    lut_y = np.zeros(len(zy) + 1, np.int32); lut_x = np.zeros(len(zx) + 1, np.int32)
    lut_y[1:] = zy; lut_x[1:] = zx
    return dist, lut_y[lab], lut_x[lab]


def in_hud(uv):
    bad = np.zeros(len(uv), bool)
    for x0, y0, x1, y1 in CUR_HUD:
        bad |= (uv[:, 0] >= x0) & (uv[:, 0] < x1) & (uv[:, 1] >= y0) & (uv[:, 1] < y1)
    return bad


def huber_w(r, d):
    a = np.linalg.norm(r, axis=1)
    return np.where(a <= d, 1.0, d / np.maximum(a, 1e-9))


# ------------------------------------------------------------------ keypoints
POS = {k: j for j, k in enumerate(LM_IDX)}


def to_work(Kfull, win):
    x0, y0, s = win
    return (Kfull - np.array([x0, y0])) * s


def keypoints_for(f, uv_lm, win):
    i = f - KD0
    if i < 0 or i >= len(KPS):
        return None
    best, bestc = None, 1e18
    body = [k for k in range(23) if k in POS]
    for d in range(KPS.shape[1]):
        K = to_work(KPS[i, d], win); S = KSC[i, d].copy()
        # detections at / beyond the frame edge are guesses for off-screen limbs: drop them
        Kf = KPS[i, d]
        edge = (Kf[:, 0] < 12) | (Kf[:, 0] > 1908) | (Kf[:, 1] < 12) | (Kf[:, 1] > 1068) | ~np.isfinite(Kf).all(1)
        S[edge] = 0
        if not np.isfinite(K[:23]).all() or S[:17].mean() < 0.3:
            continue
        good = [k for k in body if S[k] > 0.4]
        if len(good) < 4:
            continue
        c = np.median([np.linalg.norm(K[k] - uv_lm[POS[k]]) for k in good])
        if c < bestc:
            best, bestc = d, c
    if best is None or bestc > 120 * win[2] / 0.5:
        return None
    K = to_work(KPS[i, best], win); S = KSC[i, best].copy()
    Kf = KPS[i, best]
    S[(Kf[:, 0] < 12) | (Kf[:, 0] > 1908) | (Kf[:, 1] < 12) | (Kf[:, 1] > 1068) | ~np.isfinite(Kf).all(1)] = 0

    def cost(ids, Kx, Sx):
        v = [np.linalg.norm(Kx[k] - uv_lm[POS[k]]) for k in ids if k in POS and Sx[k] > 0.3]
        return np.mean(v) if v else 0.0
    sets = [([5, 7, 9] + list(range(91, 112)), [6, 8, 10] + list(range(112, 133))),
            ([11, 13, 15, 17, 18, 19], [12, 14, 16, 20, 21, 22])]
    K = K.copy()
    for a, b in sets:
        Ks = K.copy(); Ss = S.copy()
        Ks[a], Ks[b] = K[b], K[a]; Ss[a], Ss[b] = S[b], S[a]
        if cost(a + b, Ks, Ss) < 0.6 * cost(a + b, K, S):
            K, S = Ks, Ss
    return K, S


# ------------------------------------------------------------------ one frame
def fit_frame(f, basis_init, reg_targets, iters):
    global CUR_HUD
    win = tuple(WIN[f - 1])
    CUR_HUD = hud_work(win)
    cam = C.Camera(m, f, W, H, win=win)
    vm = (MASKS[f - MK0] > 127).astype(np.uint8) * 255
    basis = basis_init.copy()
    G = m.fk(basis)
    uv, Pc, z = cam.project(m.skin(G))
    S0 = raster(uv, -Pc[:, 2] > 0.05)
    # keep only the mask components touching the (dilated) model silhouette (drops VFX blobs / UI)
    n, lab = cv2.connectedComponents(vm)
    near = cv2.dilate(S0, np.ones((61, 61), np.uint8)) > 0
    keep = np.zeros(n, bool)
    keep[np.unique(lab[near & (vm > 0)])] = True
    keep[0] = False
    vm = (keep[lab] * 255).astype(np.uint8)
    ve = edge_pixels(vm)
    nosil = ve.sum() < 50                 # no usable mask: keypoints-only fit
    if nosil:
        vqy = vqx = np.zeros((H, W), np.int32)
        vsamp = np.zeros((0, 2), np.int64)
    else:
        _, vqy, vqx = nearest_map(ve)
        vey, vex = np.nonzero(ve)
        step = max(1, len(vey) // 1500)
        vsamp = np.stack([vex[::step], vey[::step]], 1)
    lm0 = np.einsum('nij,nj->ni', G[LM_B][:, :3, :], LM_P)
    kp = keypoints_for(f, cam.project(lm0)[0], win)
    active = np.ones(len(GROUPS), bool)
    hand_ok = {}
    for s, base in (('L', 91), ('R', 112)):
        ok = kp is not None and kp[1][base:base + 21].mean() > 0.55
        if ok:
            ok = np.ptp(kp[0][base:base + 21], axis=0).max() > 18
        hand_ok[s] = bool(ok)
        for gi in FINGER_GROUPS.get(s, []):
            active[gi] = ok
    rng = np.random.default_rng(f)

    def linearize(basis):
        G = m.fk(basis)
        P = m.skin(G)
        uv, Pc, z = cam.project(P)
        front = -Pc[:, 2] > 0.05
        S = raster(uv, front)
        inside = (uv[:, 0] >= 1) & (uv[:, 0] < W - 1) & (uv[:, 1] >= 1) & (uv[:, 1] < H - 1) & front
        din = cv2.distanceTransform(S, cv2.DIST_L2, 3)
        ui = np.clip(np.round(uv).astype(int), 0, [W - 1, H - 1])
        cont = inside & (din[ui[:, 1], ui[:, 0]] <= 1.5) & ~in_hud(uv)
        allc = np.nonzero(cont)[0]
        if len(allc) < 20 and not nosil:
            return None
        if nosil:
            allc = allc[:0]
        cidx = rng.choice(allc, 1500, replace=False) if len(allc) > 1500 else allc
        # A: model outline -> nearest video outline pixel
        ua = ui[cidx]
        qa = np.stack([vqx[ua[:, 1], ua[:, 0]], vqy[ua[:, 1], ua[:, 0]]], 1).astype(np.float64)
        ra = uv[cidx] - qa
        da = np.linalg.norm(ra, axis=1)
        wa = huber_w(ra, 3.0) * (da < np.where(PHYS_V[cidx], 3.0 * CUTOFF, CUTOFF))
        # B: video outline sample -> nearest model outline vertex
        if nosil:
            bidx, qb = np.zeros(0, int), np.zeros((0, 2))
        else:
            cimg = np.full((H, W), -1, np.int32)
            cimg[ui[allc, 1], ui[allc, 0]] = allc
            _, my, mx = nearest_map(cimg >= 0)
            bidx = cimg[my[vsamp[:, 1], vsamp[:, 0]], mx[vsamp[:, 1], vsamp[:, 0]]]
            okb = bidx >= 0
            bidx, qb = bidx[okb], vsamp[okb].astype(np.float64)
        rb = uv[bidx] - qb
        db = np.linalg.norm(rb, axis=1)
        wb = huber_w(rb, 3.0) * (db < CUTOFF)
        inter = ((S > 0) & (vm > 0)).sum(); uni = ((S > 0) | (vm > 0)).sum()
        if nosil:
            st = dict(iou=0.0, ch=99.0, med=-1.0)
        else:
            st = dict(iou=inter / max(uni, 1), ch=0.5 * (np.mean(np.minimum(da, 70)) + np.mean(np.minimum(db, 70))),
                      med=0.5 * (np.median(da) + np.median(db)))
        # keypoints
        lm = np.einsum('nij,nj->ni', G[LM_B][:, :3, :], LM_P)
        uvl, Pcl, zl = cam.project(lm)
        rk, wk, kj = [], [], []
        if kp is not None:
            K, Sk = kp
            for j, k in enumerate(LM_IDX):
                if KW[k] == 0 or not np.isfinite(K[k]).all() or Sk[k] < 0.5:
                    continue
                if 92 <= k < 112 and not hand_ok['L']:
                    continue
                if 113 <= k < 133 and not hand_ok['R']:
                    continue
                if in_hud(K[k][None])[0]:
                    continue
                rk.append(uvl[j] - K[k]); wk.append(KW[k] * Sk[k]); kj.append(j)
        rk = np.array(rk).reshape(-1, 2); wk = np.array(wk); kj = np.array(kj, int)
        st['nkp'] = int(sum(1 for k in LM_IDX[kj] if k < 23)) if len(kj) else 0
        if nosil and st['nkp'] < 6:
            return None
        if len(rk):
            wk = wk * huber_w(rk, 5.0)
            st['kperr'] = float(np.median(np.linalg.norm(rk, axis=1)))
        # Jacobians
        vi = np.concatenate([cidx, bidx])
        Jv = dP_dtheta(G, active, vi=vi, X=m.skin_parts(G, vi))
        Jv = np.einsum('nij,njk->nik', cam.jac(Pc[vi], z[vi]), Jv)
        sw = np.concatenate([np.sqrt(wa / max(len(cidx), 1)), np.sqrt(wb / max(len(bidx), 1))])
        rows_r = [(np.concatenate([ra, rb]) * sw[:, None]).reshape(-1)]
        rows_J = [(Jv * sw[:, None, None]).reshape(-1, NP)]
        if len(kj):
            Jl = dP_dtheta(G, active, P=lm[kj], lmb=LM_B[kj])
            Jl = np.einsum('nij,njk->nik', cam.jac(Pcl[kj], zl[kj]), Jl)
            swk = np.sqrt(0.08 * wk)
            rows_r.append((rk * swk[:, None]).reshape(-1)); rows_J.append((Jl * swk[:, None, None]).reshape(-1, NP))
        for target, scale in reg_targets:
            for gi, (name, sd, bl, dof, reg) in enumerate(GROUPS):
                if not active[gi]:
                    continue
                c0, nd = COLS[gi]
                sq = np.sqrt(reg * scale)
                for b, c in bl:
                    e = C.rlog(target[b][:3, :3].T @ basis[b][:3, :3])
                    Jrow = np.zeros((3, NP))
                    if nd == 3:
                        Jrow[:, c0:c0 + 3] = c * G[b][:3, :3].T
                    else:
                        Jrow[:, c0] = c * dof
                    rows_r.append(sq * e); rows_J.append(sq * Jrow)
            dt = R_ROOT @ (basis[ROOT][:3, 3] - target[ROOT][:3, 3])
            sq = np.sqrt(2000.0 * scale)
            rows_r.append(sq * dt); rows_J.append(np.hstack([sq * np.eye(3), np.zeros((3, NP - 3))]))
        rr = np.concatenate(rows_r); JJ = np.vstack(rows_J)
        return dict(r=rr, J=JJ, G=G, cost=float(rr @ rr), st=st, S=S)

    cur = linearize(basis)
    if cur is None:
        return basis, dict(iou0=0, iou=0, ch0=99, ch=99, hands='', kp=False, skipped=True), vm
    st0 = cur['st']
    lam = 1e-3
    nacc = 0
    for it in range(iters):
        if it == TRIM_AT:
            # drop mask regions the converging model cannot explain (summon VFX attached to her outline)
            near = cv2.dilate(cur['S'], np.ones((2 * TRIM + 1, 2 * TRIM + 1), np.uint8)) > 0
            vm2 = vm.copy(); vm2[~near] = 0
            ve2 = edge_pixels(vm2)
            if ve2.sum() >= 50:
                vm, ve = vm2, ve2
                _, vqy, vqx = nearest_map(ve)
                vey, vex = np.nonzero(ve)
                step = max(1, len(vey) // 1500)
                vsamp = np.stack([vex[::step], vey[::step]], 1)
                cur = linearize(basis)
        A = cur['J'].T @ cur['J']
        g = cur['J'].T @ cur['r']
        A[np.diag_indices_from(A)] += lam * np.diag(A) + 1e-6
        x = -np.linalg.solve(A, g)
        cand_b = apply_step(basis, cur['G'], x, active)
        cand = linearize(cand_b)
        if cand is not None and cand['cost'] < cur['cost']:
            basis, cur = cand_b, cand
            nacc += 1
            lam = max(lam * 0.3, 1e-5)
            if np.abs(x).max() < 3e-4:
                break
        else:
            lam *= 10
            if lam > 1e3:
                break
    st = dict(iou0=st0['iou'], ch0=st0['ch'], iou=cur['st']['iou'], ch=cur['st']['ch'],
              kperr=cur['st'].get('kperr', -1), hands=''.join(s for s in 'LR' if hand_ok[s]), kp=kp is not None,
              nacc=nacc, it=it + 1, med=cur['st']['med'], nkp=cur['st'].get('nkp', 0), kponly=nosil)
    if DBG:
        fr = cv2.imread(os.path.join(HERE, 'frames_full', 'f_%04d.jpg' % f))
        wx, wy, wsc = win
        kk = int(round(60.0 / wsc))
        fr = cv2.resize(fr[int(wy):int(wy) + 9 * kk, int(wx):int(wx) + 16 * kk], (W, H))
        ov = fr.copy()
        ov[cur['S'] > 0] = (0.55 * ov[cur['S'] > 0] + 0.45 * np.array([60, 60, 255])).astype(np.uint8)
        ov[ve] = (0, 255, 0)
        a = fr.copy()
        a[S0 > 0] = (0.55 * a[S0 > 0] + 0.45 * np.array([60, 60, 255])).astype(np.uint8)
        a[ve] = (0, 255, 0)
        cv2.putText(a, 'before f%d IoU %.3f' % (f, st['iou0']), (10, 25), 0, 0.7, (255, 255, 255), 2)
        cv2.putText(ov, 'after IoU %.3f' % st['iou'], (10, 25), 0, 0.7, (255, 255, 255), 2)
        os.makedirs(DBG, exist_ok=True)
        cv2.imwrite(os.path.join(DBG, 'sf_%04d.jpg' % f), np.concatenate([a, ov], 1))
    return basis, st, vm


# ------------------------------------------------------------------ sequence
if __name__ == '__main__':
    BASIS_OUT = m.BASIS[F0 - 1:F1].copy()
    log = []
    t0 = time.time()
    prev = None
    WARM = int(args[args.index('--warm') + 1]) if '--warm' in args else 0
    FS = F0
    if F0 not in CUTS:
        FS = max(1, F0 - WARM)
        for c in CUTS:
            if FS < c <= F0:
                FS = c
    for f in range(FS, F1 + 1):
        prior_f = m.BASIS[f - 1]
        if prev is None or f in CUTS:
            init = prior_f.copy(); its = ITERS + 10
            regs = [(prior_f, W_PRIOR)]
        else:
            prior_p = m.BASIS[f - 2]
            init = prev.copy()
            for b in range(len(m.names)):
                init[b][:3, :3] = prev[b][:3, :3] @ (prior_p[b][:3, :3].T @ prior_f[b][:3, :3])
            init[ROOT][:3, 3] = prev[ROOT][:3, 3] + (prior_f[ROOT][:3, 3] - prior_p[ROOT][:3, 3])
            its = ITERS
            regs = [(prior_f, W_PRIOR), (init.copy(), W_TEMP)]
        sol, st, _ = fit_frame(f, init, regs, its)
        prev = sol
        if f < F0:
            print("warm-up f%d IoU %.3f" % (f, st['iou']), flush=True)
            continue
        BASIS_OUT[f - F0] = sol
        log.append((f, st['iou0'], st['iou'], st['ch0'], st['ch'], st.get('kperr', -1), st.get('med', -1),
                    st.get('nkp', 0), float(st.get('kponly', False)), WIN[f - 1, 2]))
        print("f%3d IoU %.3f -> %.3f  outline %.1f -> %.1f px (median %.1f)  kp %.1f px  hands=%s  steps %d/%d  %.1fs" %
              (f, st['iou0'], st['iou'], st['ch0'], st['ch'], st.get('med', -1), st.get('kperr', -1), st['hands'],
               st.get('nacc', 0), st.get('it', 0), time.time() - t0), flush=True)
    np.savez_compressed(OUT, BASIS=BASIS_OUT, F0=F0, F1=F1, log=np.array(log), names=np.array(m.names))
    print("SILFIT_DONE", OUT, "%.1fs" % (time.time() - t0))
