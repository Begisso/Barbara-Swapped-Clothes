"""Parse GIMI (3DMigoto) txt dumps into Blender meshes. Pure data parsing: nothing from the download is executed.

Coordinates: the dump is Unity mesh space (left-handed, Y up, character faces +Z, its left at -X).
Blender (right-handed, Z up, faces -Y, left at +X):  (x, y, z) -> (-x, -z, y). Positions verified against
GI-Assets (Lynette, 0.003 mm). Triangle winding must be reversed (build_mesh swaps two indices).
"""
import os, re, json, glob
import numpy as np

AXIS = np.array([[-1, 0, 0], [0, 0, -1], [0, 1, 0]], dtype=np.float64)   # blender = AXIS @ unity


def parse_vb(path):
    """-> dict semantic -> (n, k) float array; BLENDINDICES as int."""
    sem = {}
    n = None
    with open(path, encoding='utf-8', errors='replace') as f:
        for line in f:
            if line.startswith('vertex count:'):
                n = int(line.split(':')[1])
            if line.startswith('vertex-data:'):
                break
        rows = {}
        for line in f:
            if not line.startswith('vb'):
                continue
            head, _, vals = line.partition(': ')
            # vb0[123]+012 NORMAL
            i0 = head.index('[') + 1
            idx = int(head[i0:head.index(']')])
            name = head.split(' ', 1)[1].strip()
            rows.setdefault(name, []).append((idx, vals))
    for name, lst in rows.items():
        lst.sort(key=lambda t: t[0])
        arr = np.array([[float(v) for v in vals.split(',')] for _, vals in lst], dtype=np.float64)
        sem[{'BLENDWEIGHTS': 'BLENDWEIGHT'}.get(name, name)] = arr     # newer dumps say BLENDWEIGHTS
    sem['_n'] = n
    return sem


def parse_ib(path):
    first = count = None
    tris = []
    with open(path, encoding='utf-8', errors='replace') as f:
        for line in f:
            if line.startswith('first index:'):
                first = int(line.split(':')[1])
            elif line.startswith('index count:'):
                count = int(line.split(':')[1])
            else:
                p = line.split()
                if len(p) == 3 and all(s.isdigit() for s in p):
                    tris.append((int(p[0]), int(p[1]), int(p[2])))
    return first, count, np.array(tris, dtype=np.int64).reshape(-1, 3)


def parts(char_dir):
    """[(part_name, ib_path, vb_path)] e.g. ('EscoffierBody', ..ib.., ..vb0..). vb0 found by hash in the folder."""
    out = []
    hj = _hash_json(char_dir)
    for ib in sorted(glob.glob(os.path.join(char_dir, '**', '*-ib=*.txt'), recursive=True)):
        name = os.path.basename(ib).split('-ib=')[0]
        d = os.path.dirname(ib)
        ibh = os.path.basename(ib).split('-ib=')[1][:-4]
        vbh = [c.get(k) for c in hj if c.get('ib') == ibh for k in ('position_vb', 'draw_vb') if c.get(k)]
        cand = glob.glob(os.path.join(d, name + '-vb0=*.txt'))
        if not cand:      # sibling parts of one component share one vertex buffer (only one copy downloaded)
            cand = [p for h in vbh for p in glob.glob(os.path.join(d, f'*-vb0={h}.txt'))]
        if not cand:      # older dumps: the vb0 file hash is none of the above -> the sibling with the same ib hash
            for sib in glob.glob(os.path.join(d, f'*-ib={ibh}.txt')):
                cand += glob.glob(os.path.join(d, os.path.basename(sib).split('-ib=')[0] + '-vb0=*.txt'))
        if cand:
            out.append((name, ib, cand[0]))
    # one canonical file per vertex-buffer hash (copies of one buffer under several part names = one palette)
    canon = {}
    for _, _, vb in out:
        h = (os.path.dirname(vb), os.path.basename(vb).split('-vb0=')[1])
        canon[h] = min(canon.get(h, vb), vb)
    return [(n, ib, canon[(os.path.dirname(vb), os.path.basename(vb).split('-vb0=')[1])]) for n, ib, vb in out]


def _hash_json(char_dir):
    try:
        return json.load(open(os.path.join(char_dir, 'hash.json')))
    except Exception:
        return []


def to_blender(sem):
    P = sem['POSITION'][:, :3] @ AXIS.T
    N = sem['NORMAL'][:, :3] @ AXIS.T if 'NORMAL' in sem else None
    return P, N


def build_mesh(bpy, name, sem, tris, used_only=True):
    """Blender mesh object (not linked) with UV0..2 (raw, not flipped), Col (corner byte colour), custom normals and
    vertex groups 'VG <index>'."""
    P, N = to_blender(sem)
    # the axis reflection does NOT fix the winding by itself: dumped normals disagree with every triangle's
    # winding normal unless two indices are swapped (checked on Escoffier: agreement 0.0 -> 1.0)
    tris = tris[:, [0, 2, 1]]
    if used_only:
        used = np.unique(tris)
        remap = -np.ones(len(P), np.int64)
        remap[used] = np.arange(len(used))
        tris = remap[tris]
    else:
        used = np.arange(len(P))
    me = bpy.data.meshes.new(name)
    me.from_pydata(P[used].tolist(), [], tris.tolist())
    me.update()
    loops_v = np.empty(len(me.loops), np.int64)
    me.loops.foreach_get('vertex_index', loops_v)
    for k, key in enumerate(('TEXCOORD', 'TEXCOORD1', 'TEXCOORD2')):
        if key in sem:
            uv = sem[key][used][:, :2].copy()      # as-is: equals GI-Assets UV0 exactly (Lynette); textures get flipped
            lay = me.uv_layers.new(name=f'UV{k}')
            lay.data.foreach_set('uv', uv[loops_v].ravel())
    if 'COLOR' in sem:
        ca = me.color_attributes.new('Col', 'BYTE_COLOR', 'CORNER')
        ca.data.foreach_set('color', sem['COLOR'][used][loops_v, :4].ravel())
    if N is not None:
        nn = N[used]
        nn = nn / np.maximum(np.linalg.norm(nn, axis=1, keepdims=True), 1e-9)
        me.normals_split_custom_set_from_vertices(nn.tolist())
    ob = bpy.data.objects.new(name, me)
    if 'BLENDINDICES' in sem and 'BLENDWEIGHT' in sem:
        bi = sem['BLENDINDICES'][used].astype(np.int64)
        bw = sem['BLENDWEIGHT'][used]
        groups = {}
        for v in range(len(used)):
            for j in range(bi.shape[1]):
                w = bw[v, j]
                if w > 0:
                    groups.setdefault(int(bi[v, j]), []).append((v, float(w)))
        for gi in sorted(groups):
            g = ob.vertex_groups.new(name=f'VG {gi}')
            for v, w in groups[gi]:
                g.add([v], w, 'ADD')
    return ob


def group_stats(sem, tris):
    """per blend index: (weight sum, weighted centroid in blender coords)."""
    P, _ = to_blender(sem)
    used = np.unique(tris)
    bi = sem['BLENDINDICES'][used].astype(np.int64)
    bw = sem['BLENDWEIGHT'][used]
    Pu = P[used]
    st = {}
    for j in range(bi.shape[1]):
        for g in np.unique(bi[:, j]):
            m = (bi[:, j] == g) & (bw[:, j] > 0)
            if not m.any():
                continue
            w = bw[m, j]
            s = st.setdefault(int(g), [0.0, np.zeros(3)])
            s[0] += float(w.sum())
            s[1] += (Pu[m] * w[:, None]).sum(0)
    return {g: (w, c / max(w, 1e-12)) for g, (w, c) in st.items()}
