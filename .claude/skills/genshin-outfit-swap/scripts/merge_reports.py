"""Combine the per-single build reports (single_logs/NNN.json) into one lineup-style report for make_readme.py.
usage: python -I merge_reports.py <numbering.json> <single_logs_dir> <out.json>"""
import json, os, sys

NUM, LOGS, OUT = sys.argv[1:4]
num = json.load(open(NUM))['numbering']
entries, skipped = [], []
for disp, n in sorted(num.items(), key=lambda t: t[1]):
    p = os.path.join(LOGS, f'{n}.json')
    try:
        r = json.load(open(p))
    except Exception as e:
        skipped.append(dict(display=disp, reason=f'no report: {e}'))
        continue
    entries += [e for e in r.get('entries', []) if e.get('display') == disp]
    skipped += r.get('skipped', [])
json.dump(dict(numbering=num, entries=entries, skipped=skipped), open(OUT, 'w'), indent=1)
print('entries', len(entries), 'skipped', len(skipped), [s['display'] for s in skipped])
