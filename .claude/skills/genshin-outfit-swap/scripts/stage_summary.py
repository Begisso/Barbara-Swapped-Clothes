import json, os, sys
L = sys.argv[1]
jobs = json.load(open(os.path.join(L, 'jobs.json')))
ok, bad = 0, []
for j in jobs:
    st = j['out'] + '.status.json'
    if not os.path.exists(j['out']) or not os.path.exists(st):
        bad.append((j['display'], 'NO OUTPUT'))
        continue
    s = json.load(open(st))
    errs = {k: v for k, v in s.items() if k != 'material_data' and not str(v).startswith("{'FINISHED'}")}
    md = s.get('material_data', {})
    if errs or not md.get('files'):
        bad.append((j['display'], errs, 'matjson=%d' % len(md.get('files', []))))
    else:
        ok += 1
print(len(jobs), 'jobs;', ok, 'clean')
for b in bad:
    print('  ', b)
