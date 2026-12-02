"""Head close-ups of every staged donor, named like the singles. usage: python qa_donors.py <numbering.json> <jobs.json> <out_dir> [workers]"""
import os, sys, json, subprocess
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__))
NUM, JOBS, OUT = sys.argv[1:4]
N = int(sys.argv[4]) if len(sys.argv) > 4 else 2
B = r"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe"
os.makedirs(OUT, exist_ok=True)
num = json.load(open(NUM))['numbering']
jobs = json.load(open(JOBS))
jobs = jobs if isinstance(jobs, list) else jobs['jobs']
src = {j['display']: j['out'] for j in jobs}
def run(t):
    d, n = t
    safe = ''.join(c for c in d if c not in '<>:"/\\|?*').strip()
    png = os.path.join(OUT, f'{n} {safe}.png')
    if d not in src or not os.path.exists(src[d]):
        return d, 'no stage'
    if not os.path.exists(png):
        subprocess.run([B, '-b', src[d], '--python', os.path.join(HERE, 'render_head.py'), '--', png],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=300)
    return d, 'ok' if os.path.exists(png) else 'FAIL'
with ThreadPoolExecutor(N) as ex:
    res = list(ex.map(run, sorted(num.items(), key=lambda t: t[1])))
print([r for r in res if r[1] != 'ok'])
