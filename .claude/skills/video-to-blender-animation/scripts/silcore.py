"""numpy skinning / FK / projection core for the silhouette fitter (runs outside Blender)."""
import numpy as np


def qexp(w):
    """rotation vector(s) (...,3) -> 3x3 matrices"""
    w = np.asarray(w, np.float64)
    th = np.linalg.norm(w, axis=-1, keepdims=True)
    k = np.where(th > 1e-12, w / np.maximum(th, 1e-12), 0.0)
    K = np.zeros(w.shape[:-1] + (3, 3))
    K[..., 0, 1] = -k[..., 2]; K[..., 0, 2] = k[..., 1]
    K[..., 1, 0] = k[..., 2]; K[..., 1, 2] = -k[..., 0]
    K[..., 2, 0] = -k[..., 1]; K[..., 2, 1] = k[..., 0]
    th = th[..., None]
    I = np.broadcast_to(np.eye(3), K.shape)
    return I + np.sin(th) * K + (1 - np.cos(th)) * (K @ K)


def rlog(R):
    """3x3 rotation -> rotation vector"""
    c = np.clip((np.trace(R) - 1) / 2, -1, 1)
    th = np.arccos(c)
    v = np.array([R[2, 1] - R[1, 2], R[0, 2] - R[2, 0], R[1, 0] - R[0, 1]])
    if th < 1e-6:
        return 0.5 * v
    if th > np.pi - 1e-4:
        # near 180: use the symmetric part
        A = (R + np.eye(3)) / 2
        ax = A[np.argmax(np.diag(A))]
        ax = ax / np.linalg.norm(ax)
        return ax * th
    return v * th / (2 * np.sin(th))


class Model:
    def __init__(self, path):
        d = np.load(path, allow_pickle=True)
        self.d = d
        self.names = [str(n) for n in d['names']]
        self.idx = {n: i for i, n in enumerate(self.names)}
        self.parent = d['parent']
        self.rest = d['rest']
        self.rest_inv = np.linalg.inv(self.rest)
        nb = len(self.names)
        self.restrel = np.zeros_like(self.rest)
        for b in range(nb):
            p = self.parent[b]
            self.restrel[b] = self.rest[b] if p < 0 else self.rest_inv[p] @ self.rest[b]
        self.length = d['length']
        self.V = d['V']
        self.Vh = np.concatenate([self.V, np.ones((len(self.V), 1))], 1)
        self.Wi = d['Wi']
        self.Ww = d['Ww']
        self.T = d['T']
        self.OBJ = d['OBJ']
        self.BASIS = d['BASIS'].astype(np.float64)
        self.CAMM = d['CAMM']
        self.LENS = d['LENS']
        self.sensor = float(d['sensor'])
        self.res = d['res']
        self.ARMW = d['ARMW']
        self.N = len(self.BASIS)
        # subtree membership: sub[b, c] = True if c in subtree of b
        sub = np.zeros((nb, nb), bool)
        for c in range(nb):
            a = c
            while a >= 0:
                sub[a, c] = True
                a = self.parent[a]
        self.sub = sub
        # per-vertex subtree weight for every bone: WS[b, v] = sum of weights of v on bones in subtree(b)
        WS = np.zeros((nb, len(self.V)))
        for k in range(4):
            WS += sub[:, self.Wi[:, k]] * self.Ww[:, k][None]
        self.WS = WS

    def fk(self, basis):
        nb = len(self.names)
        G = np.zeros((nb, 4, 4))
        for b in range(nb):
            p = self.parent[b]
            G[b] = (self.restrel[b] if p < 0 else G[p] @ self.restrel[b]) @ basis[b]
        return G

    def skin_parts(self, G, vsel):
        """per-influence transformed positions X (n,4,3) for the selected vertices"""
        S = G @ self.rest_inv
        Wi, Vh = self.Wi[vsel], self.Vh[vsel]
        X = np.zeros((len(Vh), 4, 3))
        for k in range(4):
            X[:, k] = np.einsum('nij,nj->ni', S[Wi[:, k]][:, :3, :], Vh)
        return X

    def skin(self, G, vsel=None):
        S = G @ self.rest_inv              # (nb,4,4)
        Wi = self.Wi if vsel is None else self.Wi[vsel]
        Ww = self.Ww if vsel is None else self.Ww[vsel]
        Vh = self.Vh if vsel is None else self.Vh[vsel]
        out = np.zeros((len(Vh), 3))
        for k in range(4):
            Mk = S[Wi[:, k]]               # (n,4,4)
            out += Ww[:, k:k + 1] * np.einsum('nij,nj->ni', Mk[:, :3, :], Vh)
        return out


class Camera:
    def __init__(self, model, f, W, H, win=None):
        """pixel projection at working resolution W x H (Blender HORIZONTAL sensor fit).
        win = (x0, y0, s): working image = full-res (1920x1080) window at (x0,y0) scaled by s."""
        CW = model.CAMM[f - 1]
        self.view = np.linalg.inv(CW) @ model.ARMW      # armature space -> camera space
        self.R = self.view[:3, :3]
        self.t = self.view[:3, 3]
        if win is None:
            self.fpx = model.LENS[f - 1] / model.sensor * W
            self.cx, self.cy = W / 2.0, H / 2.0
        else:
            x0, y0, s = win
            self.fpx = model.LENS[f - 1] / model.sensor * 1920.0 * s
            self.cx, self.cy = (960.0 - x0) * s, (540.0 - y0) * s

    def project(self, P):
        Pc = P @ self.R.T + self.t
        z = np.maximum(-Pc[:, 2], 1e-4)
        u = self.cx + self.fpx * Pc[:, 0] / z
        v = self.cy - self.fpx * Pc[:, 1] / z
        return np.stack([u, v], 1), Pc, z

    def jac(self, Pc, z):
        """d(u,v)/d(P_armature) -> (n,2,3)"""
        n = len(Pc)
        Jc = np.zeros((n, 2, 3))
        Jc[:, 0, 0] = self.fpx / z
        Jc[:, 0, 2] = self.fpx * Pc[:, 0] / z ** 2
        Jc[:, 1, 1] = -self.fpx / z
        Jc[:, 1, 2] = -self.fpx * Pc[:, 1] / z ** 2
        return Jc @ self.R
