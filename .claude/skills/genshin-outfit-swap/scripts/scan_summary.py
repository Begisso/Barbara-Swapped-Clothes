"""Summarise the accessory scan: per character, kept accessory islands (verts, why, colour, ID) + hair continuations."""
import json, glob, os, sys
L = os.path.dirname(os.path.abspath(__file__))
rows = []
for f in sorted(glob.glob(os.path.join(L, 'scan_acc_*.json'))):
    rows += json.load(open(f))['entries']
rows.sort(key=lambda e: e['number'])
detail = len(sys.argv) > 1
tot = 0
for e in rows:
    acc = [a for a in e.get('head_acc', []) if a['ok']]
    nv = sum(a['n'] for a in acc)
    tot += bool(acc)
    hc = e.get('donor_hair_colour')
    print(f"{e['number']:03d} {e['display'][:24]:24s} acc {len(acc):3d} isl {nv:6d} v  hair {hc} id {e.get('donor_hair_id')}"
          f"  cont {e.get('hair_continuations', '-')}")
    if detail and (not sys.argv[1:] or any(s.lower() in e['display'].lower() for s in sys.argv[1:])):
        for a in sorted(acc, key=lambda a: -a['n'])[:12]:
            print('      ', a['n'], a['why'], a['mat'], a['col'], 'id', a.get('id'), 'z', a['z'], a['bone'])
print('characters with accessories:', tot, 'of', len(rows))
