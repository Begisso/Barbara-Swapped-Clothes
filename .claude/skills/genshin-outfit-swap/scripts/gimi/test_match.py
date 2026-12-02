"""Blind test of gimi_skel on a character that also exists in GI-Assets (its own ref excluded).
usage: python -I test_match.py <gimi_char_dir> <refs_dir> <truth.json> <exclude_ref_name>"""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import gimi_mesh as gm
import gimi_skel as gs

CH, REFS, TRUTH, EXC = sys.argv[1:5]
refs = gs.load_refs(REFS, exclude=(EXC,))
print('types', {t: len(r['models']) for t, r in refs.items()})
cache = {}
stats = {}
for name, ibp, vbp in gm.parts(CH):
    if vbp not in cache:
        cache[vbp] = gm.parse_vb(vbp)
    _, _, tris = gm.parse_ib(ibp)
    for g, (w, c) in gm.group_stats(cache[vbp], tris).items():
        s = stats.setdefault(g, [0.0, np.zeros(3)])
        s[0] += w
        s[1] += w * c
stats = {g: (w, c / w) for g, (w, c) in stats.items()}
t, m, rep, _ = gs.choose_type(stats, refs)
print('type', t, rep)
truth = {int(k): v['bone'] for k, v in json.load(open(TRUTH))['map'].items()}
ok = bad = miss = 0
for g, b in sorted(truth.items()):
    if not b.startswith('Bip001'):
        if g in m:
            print('  extra->core', g, b, '->', m[g])
            bad += 1
        continue
    got = m.get(g)
    if got == b:
        ok += 1
    elif got is None:
        miss += 1
        print('  missed', g, b, 'w', round(stats.get(g, (0,))[0], 2))
    else:
        bad += 1
        print('  WRONG', g, b, '->', got)
print(f'core ok {ok} wrong {bad} missed {miss}')
