import json, sys, os
L = os.path.dirname(os.path.abspath(__file__))
D = sys.argv[1]
for n in sys.argv[2:]:
    e = json.load(open(os.path.join(L, D, f'{n}.json')))['entries'][0]
    h = e.get('head_acc_fit') or {}
    print('=====', n, e['display'], 'haircol', [round(x, 2) for x in e.get('donor_hair_colour') or []], 'hid', e.get('donor_hair_id'))
    print('  seat', [(s.get('cover'), s.get('move_mm'), s.get('scale')) for s in h.get('seat', [])], 'loose', h.get('loose'), 'groups', [tuple(g[1:]) for g in (h.get('groups') or [])])
    agg = {}
    for a in e['head_acc']:
        k = (a['ok'], a['why'], a['mat'], tuple(round(c, 1) for c in a['col']), round(a['id'] or 0, 1), a['bone'][:22] if a['why'] in ('bone', 'earhorn', 'hairbone') else '')
        v = agg.setdefault(k, [0, 9, -9, 0, []])
        v[0] += a['n']; v[1] = min(v[1], a['z'][0]); v[2] = max(v[2], a['z'][1]); v[3] += 1; v[4].append(a['hl'])
    for k, v in sorted(agg.items(), key=lambda t: (not t[0][0], -t[1][0])):
        if k[1] in ('far', 'hairbone', 'flesh', 'earhorn') or (k[1] == 'hairid' and sum(v[4]) / len(v[4]) > 0.6): continue
        print('  ', 'KEEP' if k[0] else 'drop', *k[1:], 'n', v[0], 'isl', v[3], 'z', v[1], v[2], 'hl', round(sum(v[4]) / len(v[4]), 2))
