import json, sys
rep = json.load(open(sys.argv[1]))
prof = json.load(open(sys.argv[2]))['types']
by = {}
for e in rep['entries']:
    t = prof.get(e['display'], '?')
    sk = e.get('skin') or {}
    applied = sum(1 for o in sk.values() if isinstance(o, dict) for v in o.values() if isinstance(v, dict))
    sm = sum(v.get('smoothed_verts', 0) for o in sk.values() if isinstance(o, dict) for v in o.values() if isinstance(v, dict))
    by.setdefault(t, []).append((e['display'], applied, sm, e.get('skin_ref') is not None))
for t, L in sorted(by.items()):
    none = [d for d, a, s, r in L if a == 0]
    print(f'{t}: {len(L)} entries, skin applied on {sum(1 for x in L if x[1])}; no skin: {none}')
    if t in ('Male', 'Boy'):
        print('   smoothed:', [(d, s) for d, a, s, r in L if s])
