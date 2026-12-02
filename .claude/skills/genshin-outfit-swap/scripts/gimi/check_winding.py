"""Fraction of triangles whose winding normal agrees with the dumped vertex normals (after the axis transform).
usage: python -I check_winding.py <gimi_char_dir>"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import gimi_mesh as gm
for name, ibp, vbp in gm.parts(sys.argv[1]):
    sem = gm.parse_vb(vbp)
    _, _, T = gm.parse_ib(ibp)
    P, N = gm.to_blender(sem)
    fn = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
    vn = N[T].sum(1)
    agree = (np.einsum('ij,ij->i', fn, vn) > 0).mean()
    print(name, 'agree', round(float(agree), 3))
