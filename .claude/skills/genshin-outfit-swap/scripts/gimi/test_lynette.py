"""Open stage/Linette.blend; compare the GIMI Lynette dump with it: axis transform, UVs, and ground-truth
blend-index -> bone-name mapping (via coincident vertices). Writes JSON.
usage: blender -b Linette.blend --python test_lynette.py -- <gimi_char_dir> <out.json>"""
import bpy, sys, os, json
import numpy as np
from mathutils.kdtree import KDTree
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gimi_mesh as gm

CH, OUT = sys.argv[sys.argv.index('--') + 1:][:2]
ref = [o for o in bpy.data.objects if o.type == 'MESH' and o.name == 'Body'][0]
mw = np.array(ref.matrix_world)
V = np.array([v.co for v in ref.data.vertices]) @ mw[:3, :3].T + mw[:3, 3]
kd = KDTree(len(V))
for i, p in enumerate(V):
    kd.insert(p, i)
kd.balance()
gnames = [g.name for g in ref.vertex_groups]
RW = [dict() for _ in range(len(V))]
for v in ref.data.vertices:
    for ge in v.groups:
        RW[v.index][gnames[ge.group]] = ge.weight
uvr = np.zeros((len(ref.data.loops), 2))
ref.data.uv_layers['UV0'].data.foreach_get('uv', uvr.ravel())
lv = np.empty(len(ref.data.loops), np.int64)
ref.data.loops.foreach_get('vertex_index', lv)
UVR = np.zeros((len(V), 2))
UVR[lv] = uvr

res = {'parts': {}}
cache = {}
co = {}
for name, ibp, vbp in gm.parts(CH):
    if vbp not in cache:
        cache[vbp] = gm.parse_vb(vbp)
    sem = cache[vbp]
    first, count, tris = gm.parse_ib(ibp)
    used = np.unique(tris)
    P, _ = gm.to_blender(sem)
    raw = sem['POSITION'][:, :3]
    # try alternative transforms on a sample
    alts = {'-x,-z,y': P}
    for lab, A in (('x,-z,y', [[1, 0, 0], [0, 0, -1], [0, 1, 0]]), ('x,z,y', [[1, 0, 0], [0, 0, 1], [0, 1, 0]]),
                   ('-x,z,y', [[-1, 0, 0], [0, 0, 1], [0, 1, 0]])):
        alts[lab] = raw @ np.array(A, float).T
    samp = used[:: max(1, len(used) // 2000)]
    dists = {lab: float(np.median([kd.find(Q[i])[2] for i in samp])) for lab, Q in alts.items()}
    d = np.array([kd.find(P[i])[2] for i in used])
    nn = np.array([kd.find(P[i])[1] for i in used])
    good = d < 1e-3
    uverr = {}
    for key in ('TEXCOORD', 'TEXCOORD1', 'TEXCOORD2'):
        if key not in sem:
            continue
        for flip in (0, 1):
            uvg = sem[key][used, :2].copy()
            if flip:
                uvg[:, 1] = 1 - uvg[:, 1]
            uverr[f'{key} flip{flip}'] = round(float(np.median(np.linalg.norm(uvg[good] - UVR[nn[good]], axis=1))), 4)
    bi = sem['BLENDINDICES'][used].astype(int)
    bw = sem['BLENDWEIGHT'][used]
    for k in np.nonzero(good)[0]:
        rw = RW[nn[k]]
        for j in range(4):
            if bw[k, j] > 0:
                for gname, w in rw.items():
                    if abs(w - bw[k, j]) < 0.01:
                        key = (int(bi[k, j]), gname)
                        co[key] = co.get(key, 0) + w
    res['parts'][name] = dict(n=int(len(used)), tris=int(len(tris)), median_dist_by_axis=dists,
                              coincident=float(good.mean()), uv_err=uverr)
best = {}
for (g, n), w in co.items():
    tot = sum(v for (g2, _), v in co.items() if g2 == g)
    if g not in best or w > best[g][1]:
        best[g] = (n, w, tot)
res['map'] = {str(g): dict(bone=n, purity=round(w / max(t, 1e-9), 3)) for g, (n, w, t) in sorted(best.items())}
json.dump(res, open(OUT, 'w'), indent=1)
print('PARTS', json.dumps(res['parts'], indent=1))
print('MAPPED', len(best), 'low purity', [(g, v) for g, v in res['map'].items() if v['purity'] < 0.9])

