"""Add the staged GIMI / local characters to the lineup inputs as NEW files (the originals stay untouched):
jobs2.json, profiles7.json, lineup_report_numbering2.json. New characters are numbered 129+ alphabetically.
usage: python -I make_integration.py <Name> [<Name> ...]   (only names that staged OK and passed QA)"""
import os, sys, json

S = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
L = os.path.join(S, 'lineup')
GS = os.path.join(S, 'gimi_stage')
LOCAL = {'Lauma': (r"<ART>\Avatar_Lady_Catalyst_Lauma", 'Lady')}
names = sorted(sys.argv[1:], key=str.lower)
jobs = json.load(open(os.path.join(L, 'jobs.json')))
prof = json.load(open(os.path.join(L, 'profiles6.json')))
numf = json.load(open(os.path.join(L, 'lineup_report_numbering.json')))
taken = set(numf['numbering'])
nxt = max(int(v) for v in numf['numbering'].values()) + 1
added = []
for n in names:
    if n in taken:
        continue
    out = os.path.join(GS, n + '.blend')
    if not os.path.exists(out):
        print('not staged:', n)
        continue
    if n in LOCAL:
        cdir, btype = LOCAL[n]
    else:
        cdir = os.path.join(S, 'gimi_chars', n)
        btype = json.load(open(os.path.join(S, 'gimi_chars', n + '_gimi_report.json')))['type']
    jobs.append(dict(rel=n, display=n, dir=cdir, out=out, log=os.path.join(GS, n + '.log'),
                     cache=os.path.join(GS, n + '.cache.json')))
    prof['types'][n] = btype
    numf['numbering'][n] = f'{nxt:03d}'
    added.append((f'{nxt:03d}', n, btype))
    nxt += 1
json.dump(jobs, open(os.path.join(L, 'jobs2.json'), 'w'), indent=1)
json.dump(prof, open(os.path.join(L, 'profiles7.json'), 'w'))
json.dump(numf, open(os.path.join(L, 'lineup_report_numbering2.json'), 'w'), indent=1)
for a in added:
    print(*a)
print('total', len(numf['numbering']))
