"""Stage every character folder (leaf dir with an .fbx) through the setup wizard in Blender 5.1, 4 at a time.
usage: python run_stage_all.py <characters_root> <lineup_dir>"""
import os, sys, json, subprocess, time
from concurrent.futures import ThreadPoolExecutor

ROOT, L = sys.argv[1], sys.argv[2]
B51 = r"C:\Program Files\Blender Foundation\Blender 5.1\blender.exe"
STAGE = os.path.join(L, 'stage')
os.makedirs(STAGE, exist_ok=True)
SKIP = {os.path.join('Barbara', 'Default'), os.path.join('Barbara', 'Summer')}   # taken from the user's Barbara.blend

jobs = []
for dirpath, dirs, files in os.walk(ROOT):
    dirs.sort()
    if any(f.lower().endswith('.fbx') for f in files):
        rel = os.path.relpath(dirpath, ROOT)
        if rel in SKIP:
            continue
        parts = rel.split(os.sep)
        display = parts[0] if len(parts) == 1 or parts[-1] == 'Default' else f"{parts[0]} ({parts[-1]})"
        safe = rel.replace(os.sep, '__').replace(' ', '_')
        jobs.append(dict(rel=rel, display=display, dir=dirpath, out=os.path.join(STAGE, safe + '.blend'),
                         log=os.path.join(STAGE, safe + '.log'), cache=os.path.join(STAGE, safe + '.cache.json')))
with open(os.path.join(L, 'jobs.json'), 'w') as f:
    json.dump(jobs, f, indent=1)
print(f"{len(jobs)} jobs", flush=True)


def run(j):
    if os.path.exists(j['out']) and os.path.exists(j['out'] + '.status.json'):
        return j['rel'], 'cached', 0
    t = time.time()
    with open(j['log'], 'w', encoding='utf-8', errors='replace') as lf:
        r = subprocess.run([B51, '-b', '--factory-startup', '--python', os.path.join(L, 'stage_wizard.py'), '--',
                            j['dir'], j['out'], j['cache']], stdout=lf, stderr=subprocess.STDOUT, timeout=900)
    return j['rel'], r.returncode, round(time.time() - t, 1)


with ThreadPoolExecutor(max_workers=4) as ex:
    for rel, rc, dt in ex.map(run, jobs):
        print(f"{rel}: rc={rc} {dt}s", flush=True)
print("ALL DONE", flush=True)
