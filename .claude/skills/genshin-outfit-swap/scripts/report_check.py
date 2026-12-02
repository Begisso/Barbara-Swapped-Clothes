import json, glob, os, sys
D = sys.argv[1]
fails = []
for f in sorted(glob.glob(os.path.join(D, '*.json'))):
    r = json.load(open(f))
    n = os.path.basename(f)[:3]
    if r.get('skipped'): print(n, 'SKIPPED', r['skipped'])
    for e in r['entries']:
        if e.get('unmapped_outlines'): print(n, 'UNMAPPED', e['unmapped_outlines'])
        if e.get('unresolved_groups'): print(n, 'UNRES', str(e['unresolved_groups'])[:120])
        nw = e.get('neckwear') or {}
        pu = nw.get('pushed') or {}
        h = e.get('head_acc_fit') or {}
        big = [k for k, v in pu.items() if v[1] > 12]
        if nw.get('max_mm', 0) and nw['max_mm'] > 16 or big: print(n, e['display'], 'neck max', nw.get('max_mm'), 'push', pu, 'ratio', nw.get('ratio'))
        lo = h.get('loose')
        if lo: print(n, e['display'], 'loose', str(lo)[:140])
        t = h.get('tuck') or {}
        if t.get('max_mm', 0) > 110: print(n, e['display'], 'tuck', t)
        for s in h.get('seat', []):
            if s.get('gap_p25_mm') is not None and (s['gap_p25_mm'] > 9 or s.get('inside', 0) > 0.2 or s['scale'] > 1.15): print(n, e['display'], 'seat', {k: s[k] for k in ('cover','move_mm','scale','inside','gap_p25_mm')})
