"""Build one .blend + one turnaround PNG per Barbara, numbered like the lineup.
usage: python run_singles.py <lineup_report.json> <jobs.json> <Barbara.blend> <out_dir> <tex_dir>"""
import os, sys, json, subprocess, time
from concurrent.futures import ThreadPoolExecutor

REPORT, JOBS, BARB, OUTD, TEX = sys.argv[1:6]
HERE = os.path.dirname(os.path.abspath(__file__))
PROFILES = sys.argv[6] if len(sys.argv) > 6 else os.path.join(HERE, 'profiles3.json')
B52 = r"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe"
os.makedirs(OUTD, exist_ok=True)
LOGS = sys.argv[7] if len(sys.argv) > 7 else os.path.join(HERE, 'single_logs')
os.makedirs(LOGS, exist_ok=True)
numbering = json.load(open(REPORT))['numbering']       # display -> 'NNN'


def safe(s):
    return ''.join(c for c in s if c not in '<>:"/\\|?*').strip()


tasks = sorted(((num, disp) for disp, num in numbering.items()), key=lambda t: t[0])


def run(t):
    num, disp = t
    out = os.path.join(OUTD, f'{num} {safe(disp)}.blend')
    if os.path.exists(out) and os.path.exists(out[:-6] + '.png'):
        return num, disp, 'exists', 0
    t0 = time.time()
    log = os.path.join(LOGS, f'{num}.log')
    with open(log, 'w', encoding='utf-8', errors='replace') as lf:
        r = subprocess.run([B52, '-b', BARB, '--python', os.path.join(HERE, 'build_lineup.py'), '--',
                            JOBS, out, os.path.join(LOGS, f'{num}.json'), f'tex={TEX}', 'reuse_tex=1',
                            f"profiles={PROFILES}",
                            f'single={disp}', f'number={int(num)}'],
                           stdout=lf, stderr=subprocess.STDOUT, timeout=1800)
    ok = os.path.exists(out) and os.path.exists(out[:-6] + '.png')
    return num, disp, ('ok' if ok and r.returncode == 0 else f'FAIL rc={r.returncode}'), round(time.time() - t0, 1)


with ThreadPoolExecutor(max_workers=8) as ex:
    for num, disp, st, dt in ex.map(run, tasks):
        print(f'{num} {disp}: {st} {dt}s', flush=True)
print('ALL DONE', flush=True)
