import json, os, sys, glob
rows = []
for f in sorted(glob.glob(os.path.join(sys.argv[1], '*.json'))):
    for e in json.load(open(f)).get('entries', []):
        for (obj, n, frac, hair, dz) in e.get('classified_head_v2') or []:
            rule = 'nape' if frac < 0.5 else ('hair' if hair else 'height')
            rows.append((e['display'], n, frac, hair, dz, rule))
from collections import Counter
print('by rule', Counter(r[5] for r in rows), 'verts', sum(r[1] for r in rows))
big = sorted([r for r in rows if r[1] >= 60], key=lambda r: -r[1])
print('islands >= 60 verts:')
for r in big:
    print('  ', r)
print('non-hair height rule:', [r for r in rows if r[5] == 'height'])
